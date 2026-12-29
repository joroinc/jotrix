"""Compliance & Risk scoring engine + B2B outreach hook generator."""

from __future__ import annotations

from .models import (
    AuditIssue,
    ConsentInfo,
    LegalPagesInfo,
    RiskLevel,
    SSLInfo,
    SecurityHeadersInfo,
    SummaryFlags,
    TrackerFinding,
)


def evaluate_compliance(
    domain: str,
    ssl_info: SSLInfo,
    security_headers: SecurityHeadersInfo,
    legal_pages: LegalPagesInfo,
    consent: ConsentInfo,
    trackers: list[TrackerFinding],
    privacy_url_broken: bool = False,
) -> tuple[int, RiskLevel, list[AuditIssue], SummaryFlags, str]:
    """Compute a 0-100 compliance score, risk tier, structured issues, flat flags, and B2B outreach hook."""
    score = 100
    issues: list[AuditIssue] = []

    non_privacy_trackers = [t for t in trackers if not t.is_privacy_friendly]
    pre_consent_trackers = [t for t in trackers if t.loaded_before_consent]
    pre_consent_cookies = sorted(
        {c for t in trackers for c in t.pre_consent_cookies}
    )

    # 1. Pre-consent tracking & pixel leaks (Highest GDPR/ePrivacy impact: up to -40 pts)
    if pre_consent_trackers:
        ad_or_replay = [
            t for t in pre_consent_trackers
            if t.category in ("advertising", "session_replay")
        ]
        names_str = ", ".join(t.name for t in pre_consent_trackers[:5])
        if ad_or_replay:
            penalty = min(35, 18 + 6 * len(ad_or_replay))
            score -= penalty
            issues.append(
                AuditIssue(
                    code="PRE_CONSENT_AD_TRACKING",
                    severity="critical",
                    category="pre_consent_tracking",
                    title="Advertising or session-replay trackers load before consent",
                    detail=(
                        f"{len(pre_consent_trackers)} tracking script(s) ({names_str}) appear to "
                        f"load immediately without consent gating."
                    ),
                    recommendation=(
                        "Block advertising and session-replay scripts until explicit user opt-in "
                        "via a Consent Management Platform (CMP) and configure Google Consent Mode v2."
                    ),
                )
            )
        else:
            penalty = min(22, 12 + 4 * len(pre_consent_trackers))
            score -= penalty
            issues.append(
                AuditIssue(
                    code="PRE_CONSENT_ANALYTICS",
                    severity="high",
                    category="pre_consent_tracking",
                    title="Analytics or marketing scripts load before consent",
                    detail=(
                        f"{len(pre_consent_trackers)} tracker(s) ({names_str}) load without "
                        f"detected consent gating."
                    ),
                    recommendation=(
                        "Gate analytics/CRM scripts behind your CMP or implement Google Consent Mode v2 "
                        "with default denied signals."
                    ),
                )
            )

    if pre_consent_cookies:
        score -= 10
        issues.append(
            AuditIssue(
                code="PRE_CONSENT_TRACKING_COOKIES",
                severity="critical",
                category="pre_consent_tracking",
                title="Non-essential tracking cookies set before user consent",
                detail=(
                    f"Tracking cookies dropped on initial unconsented visit: "
                    f"{', '.join(pre_consent_cookies[:6])}."
                ),
                recommendation=(
                    "Prevent third-party and marketing cookies from being set prior to explicit opt-in."
                ),
            )
        )

    # 2. Cookie Banner / CMP presence (up to -20 pts when trackers exist)
    if non_privacy_trackers and not consent.has_cookie_banner:
        score -= 20
        issues.append(
            AuditIssue(
                code="MISSING_COOKIE_BANNER",
                severity="high",
                category="gdpr_consent",
                title="No cookie consent banner or CMP detected despite active trackers",
                detail=(
                    f"Detected {len(non_privacy_trackers)} tracker(s) "
                    f"({', '.join(t.name for t in non_privacy_trackers[:4])}) with no visible CMP."
                ),
                recommendation=(
                    "Deploy a GDPR/ePrivacy-compliant CMP (e.g., Cookiebot, OneTrust, CookieYes, "
                    "Usercentrics) with an equally prominent Reject All option."
                ),
            )
        )

    # 3. Legal Pages (up to -20 pts)
    if not legal_pages.privacy_policy:
        score -= 15
        issues.append(
            AuditIssue(
                code="MISSING_PRIVACY_POLICY",
                severity="high",
                category="legal_pages",
                title="Privacy Policy link not found on homepage",
                detail="No clear link to a Privacy Policy / Datenschutz page was detected.",
                recommendation=(
                    "Add a clearly visible Privacy Policy link in the global footer detailing data "
                    "processing, cookies, and user rights."
                ),
            )
        )
    elif privacy_url_broken:
        score -= 12
        issues.append(
            AuditIssue(
                code="BROKEN_PRIVACY_POLICY_LINK",
                severity="high",
                category="legal_pages",
                title="Privacy Policy link returns an HTTP error",
                detail=(
                    f"Linked Privacy Policy ({legal_pages.urls.get('privacy_policy')}) "
                    f"did not return a valid HTTP 200 status."
                ),
                recommendation="Fix the broken Privacy Policy URL immediately.",
            )
        )

    if not legal_pages.cookie_policy and non_privacy_trackers:
        score -= 4
        issues.append(
            AuditIssue(
                code="MISSING_COOKIE_POLICY",
                severity="low",
                category="legal_pages",
                title="Dedicated Cookie Policy link not found",
                detail="No standalone Cookie Policy link detected in homepage navigation/footer.",
                recommendation="Publish a clear Cookie Policy listing active cookies, purposes, and retention periods.",
            )
        )

    if not legal_pages.terms_of_service:
        score -= 3
        issues.append(
            AuditIssue(
                code="MISSING_TERMS_OF_SERVICE",
                severity="low",
                category="legal_pages",
                title="Terms of Service link not found on homepage",
                detail="No Terms of Service / AGB link detected on homepage.",
                recommendation="Add a Terms of Service / Terms & Conditions link in the website footer.",
            )
        )

    # 4. SSL / TLS (up to -20 pts)
    if not ssl_info.valid:
        score -= 20
        issues.append(
            AuditIssue(
                code="INVALID_SSL",
                severity="critical",
                category="ssl",
                title="Invalid or unreachable HTTPS/SSL certificate",
                detail=ssl_info.error or "SSL certificate check failed.",
                recommendation="Install and auto-renew a valid TLS 1.2/1.3 certificate.",
            )
        )
    elif ssl_info.days_until_expiry is not None and ssl_info.days_until_expiry < 14:
        score -= 8
        issues.append(
            AuditIssue(
                code="SSL_EXPIRING_SOON",
                severity="medium",
                category="ssl",
                title=f"SSL certificate expires in {ssl_info.days_until_expiry} days",
                detail=f"Certificate expires on {ssl_info.expires_at}.",
                recommendation="Enable automated certificate renewal (e.g., Let's Encrypt / managed TLS).",
            )
        )

    # 5. Security Headers (up to -12 pts)
    if security_headers.score < 40:
        score -= 10
        issues.append(
            AuditIssue(
                code="WEAK_SECURITY_HEADERS",
                severity="medium",
                category="security_headers",
                title=f"Weak HTTP security headers (Grade {security_headers.grade})",
                detail=f"Missing headers: {', '.join(security_headers.missing)}.",
                recommendation=(
                    "Configure Strict-Transport-Security, Content-Security-Policy, "
                    "X-Content-Type-Options, and Referrer-Policy at the CDN/server layer."
                ),
            )
        )
    elif security_headers.score < 70:
        score -= 5
        issues.append(
            AuditIssue(
                code="INCOMPLETE_SECURITY_HEADERS",
                severity="low",
                category="security_headers",
                title=f"Incomplete HTTP security headers (Grade {security_headers.grade})",
                detail=f"Missing headers: {', '.join(security_headers.missing)}.",
                recommendation="Add the missing HTTP response security headers to harden against XSS and clickjacking.",
            )
        )

    score = max(0, min(100, score))

    critical_count = sum(1 for i in issues if i.severity == "critical")
    high_count = sum(1 for i in issues if i.severity == "high")

    if score < 45 or critical_count >= 2:
        risk_level: RiskLevel = "CRITICAL"
    elif score < 70 or critical_count == 1:
        risk_level = "HIGH"
    elif score < 88 or high_count >= 1:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    flags = SummaryFlags(
        has_ssl=ssl_info.valid,
        has_cookie_banner=consent.has_cookie_banner,
        has_privacy_policy=legal_pages.privacy_policy and not privacy_url_broken,
        has_terms=legal_pages.terms_of_service,
        has_cookie_policy=legal_pages.cookie_policy,
        has_imprint=legal_pages.imprint,
        has_pre_consent_trackers=bool(pre_consent_trackers),
        has_pre_consent_cookies=bool(pre_consent_cookies),
        pre_consent_tracker_count=len(pre_consent_trackers),
        total_trackers_count=len(trackers),
        issue_count=len(issues),
        critical_or_high_issues=critical_count + high_count,
    )

    outreach_hook = _build_outreach_hook(
        domain=domain,
        score=score,
        risk_level=risk_level,
        pre_consent_trackers=[t.name for t in pre_consent_trackers],
        has_non_privacy_trackers=bool(non_privacy_trackers),
        has_banner=consent.has_cookie_banner,
        has_privacy=legal_pages.privacy_policy and not privacy_url_broken,
        ssl_valid=ssl_info.valid,
        sec_grade=security_headers.grade,
        issue_count=len(issues),
    )

    return score, risk_level, issues, flags, outreach_hook


def _build_outreach_hook(
    domain: str,
    score: int,
    risk_level: RiskLevel,
    pre_consent_trackers: list[str],
    has_non_privacy_trackers: bool,
    has_banner: bool,
    has_privacy: bool,
    ssl_valid: bool,
    sec_grade: str,
    issue_count: int,
) -> str:
    """Generate a factual, concise 1-sentence B2B summary for agency outreach / CRM enrichment."""
    highlights: list[str] = []
    if pre_consent_trackers:
        shown = ", ".join(pre_consent_trackers[:3])
        extra = f" (+{len(pre_consent_trackers) - 3} more)" if len(pre_consent_trackers) > 3 else ""
        highlights.append(f"fires {shown}{extra} before user consent")
    if has_non_privacy_trackers and not has_banner:
        highlights.append("has no detected cookie banner/CMP")
    if not has_privacy:
        highlights.append("is missing a valid homepage Privacy Policy link")
    if not ssl_valid:
        highlights.append("has an invalid or unreachable SSL certificate")
    if sec_grade in ("D", "F"):
        highlights.append(f"scores Grade {sec_grade} on HTTP security headers")

    if not highlights:
        if issue_count == 0:
            return f"{domain} passed core compliance checks with a {score}/100 score ({risk_level} risk)."
        return f"{domain} scored {score}/100 ({risk_level} risk) with {issue_count} minor compliance improvement(s)."

    joined = "; ".join(highlights)
    return f"{domain} scored {score}/100 ({risk_level} risk): {joined}."
