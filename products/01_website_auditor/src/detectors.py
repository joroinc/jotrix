"""High-precision detectors for CMPs, pre-consent pixels, cookies, legal pages, tech stack & headers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .models import (
    ConsentInfo,
    LegalPagesInfo,
    SecurityHeadersInfo,
    TrackerFinding,
)


# ---------------------------------------------------------------------------
# 1. Consent Management Platform (CMP) & Cookie Banner Detectors
# ---------------------------------------------------------------------------

CMP_SIGNATURES: dict[str, list[str]] = {
    "OneTrust": [
        "cdn.cookielaw.org",
        "optanon",
        "onetrust",
        "ot-sdk-btn",
    ],
    "Cookiebot": [
        "consent.cookiebot.com",
        "cookiebot",
        "cybotcookiebot",
    ],
    "CookieYes": [
        "cdn-cookieyes.com",
        "cookieyes",
        "cky-consent",
    ],
    "Usercentrics": [
        "app.usercentrics.eu",
        "usercentrics",
        "uc-cmp",
    ],
    "Complianz": [
        "complianz-gdpr",
        "cmplz-",
        "cmplz_banner",
    ],
    "Quantcast Choice": [
        "quantcast.mgr.consensu.org",
        "qc-cmp",
    ],
    "Didomi": [
        "sdk.privacy-center.org",
        "didomi",
    ],
    "Iubenda": [
        "cdn.iubenda.com",
        "iubenda_cs",
        "iubenda-cs",
    ],
    "Borlabs Cookie": [
        "borlabs-cookie",
        "borlabscookie",
    ],
    "Termly": [
        "app.termly.io",
        "termly-code-snippet",
    ],
    "Osano": [
        "cmp.osano.com",
        "osano-cm",
    ],
    "TrustArc": [
        "consent.trustarc.com",
        "truste-consent",
    ],
    "Axeptio": [
        "static.axeptio.eu",
        "axeptio",
    ],
    "CookieScript": [
        "cdn.cookie-script.com",
        "cookiescript",
    ],
    "Consentmanager": [
        "consentmanager.net",
        "cmpbox",
    ],
    "CookieFirst": [
        "consent.cookiefirst.com",
        "cookiefirst",
    ],
    "Klaro": [
        "klaro.js",
        "klaro-config",
    ],
    "Real Cookie Banner": [
        "real-cookie-banner",
        "rcb-banner",
    ],
    "Sourcepoint": [
        "sp-prod.net",
        "sourcepoint",
    ],
    "Pandectes": [
        "pandectes-gdpr",
    ],
    "Shopify Privacy": [
        "shopify-privacy",
        "customer-privacy-api",
        "shopify_cmp",
    ],
    "Ketch": [
        "global.ketchcdn.com",
        "ketch-consent",
    ],
}

GENERIC_BANNER_PATTERNS = [
    re.compile(r'id=["\'][^"\']*(cookie[-_]?banner|cookie[-_]?notice|cookie[-_]?consent|gdpr[-_]?banner|consent[-_]?banner)[^"\']*["\']', re.I),
    re.compile(r'class=["\'][^"\']*(cookie[-_]?banner|cookie[-_]?notice|cookie[-_]?consent|gdpr[-_]?banner|cc-banner|cc-window)[^"\']*["\']', re.I),
    re.compile(r"(we use cookies|this website uses cookies|wir verwenden cookies|nous utilisons des cookies|използваме бисквитки)", re.I),
]

GOOGLE_CONSENT_MODE_PATTERNS = [
    re.compile(r"gtag\s*\(\s*['\"]consent['\"]\s*,\s*['\"]default['\"]", re.I),
    re.compile(r"['\"]ad_user_data['\"]\s*:\s*['\"]denied['\"]", re.I),
    re.compile(r"['\"]analytics_storage['\"]\s*:\s*['\"]denied['\"]", re.I),
]


# ---------------------------------------------------------------------------
# 2. Tracker / Pixel / Cookie Signatures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrackerRule:
    name: str
    category: str
    url_patterns: tuple[str, ...]
    inline_patterns: tuple[str, ...]
    cookie_prefixes: tuple[str, ...]
    is_privacy_friendly: bool = False


TRACKER_RULES: list[TrackerRule] = [
    TrackerRule(
        name="Meta Pixel",
        category="advertising",
        url_patterns=("connect.facebook.net", "fbevents.js", "facebook.com/tr"),
        inline_patterns=("fbq('init'", 'fbq("init"', "fbq('track'", 'fbq("track"'),
        cookie_prefixes=("_fbp", "_fbc", "fr"),
    ),
    TrackerRule(
        name="Google Analytics 4",
        category="analytics",
        url_patterns=(
            "googletagmanager.com/gtag/js?id=g-",
            "google-analytics.com/g/collect",
            "google-analytics.com/analytics.js",
            "google-analytics.com/ga.js",
        ),
        inline_patterns=("gtag('config', 'g-", 'gtag("config", "g-', "gtag('config','g-"),
        cookie_prefixes=("_ga", "_gid", "_gat"),
    ),
    TrackerRule(
        name="Google Tag Manager",
        category="tag_manager",
        url_patterns=("googletagmanager.com/gtm.js",),
        inline_patterns=("googletagmanager.com/gtm.js",),
        cookie_prefixes=(),
    ),
    TrackerRule(
        name="Google Ads",
        category="advertising",
        url_patterns=(
            "googleadservices.com/pagead/conversion",
            "googletagmanager.com/gtag/js?id=aw-",
            "doubleclick.net",
        ),
        inline_patterns=("gtag('config', 'aw-", 'gtag("config", "aw-', "google_conversion_id"),
        cookie_prefixes=("_gcl_au", "_gcl_aw", "ide"),
    ),
    TrackerRule(
        name="TikTok Pixel",
        category="advertising",
        url_patterns=("analytics.tiktok.com",),
        inline_patterns=("ttq.load(", "ttq.page("),
        cookie_prefixes=("_ttp", "_tt_enable_cookie"),
    ),
    TrackerRule(
        name="LinkedIn Insight Tag",
        category="advertising",
        url_patterns=("snap.licdn.com/li.lms-analytics", "px.ads.linkedin.com"),
        inline_patterns=("_linkedin_data_partner_id", "_linkedin_partner_id"),
        cookie_prefixes=("li_fat_id", "li_sugr", "bcookie"),
    ),
    TrackerRule(
        name="Microsoft Ads (UET)",
        category="advertising",
        url_patterns=("bat.bing.com/bat.js",),
        inline_patterns=("uetq",),
        cookie_prefixes=("_uetsid", "_uetvid"),
    ),
    TrackerRule(
        name="Hotjar",
        category="session_replay",
        url_patterns=("static.hotjar.com", "script.hotjar.com"),
        inline_patterns=("_hjsettings", "hjid"),
        cookie_prefixes=("_hjsession", "_hjid", "_hjfirstseen"),
    ),
    TrackerRule(
        name="Microsoft Clarity",
        category="session_replay",
        url_patterns=("clarity.ms/tag",),
        inline_patterns=("clarity.ms/tag",),
        cookie_prefixes=("_clck", "_clsk"),
    ),
    TrackerRule(
        name="FullStory",
        category="session_replay",
        url_patterns=("edge.fullstory.com", "fullstory.com/s/fs.js"),
        inline_patterns=("_fs_org",),
        cookie_prefixes=("fs_uid",),
    ),
    TrackerRule(
        name="HubSpot",
        category="marketing_crm",
        url_patterns=("js.hs-scripts.com", "js-eu1.hs-scripts.com", "js.hs-analytics.net"),
        inline_patterns=("hs-script-loader",),
        cookie_prefixes=("hubspotutk", "__hstc", "__hssc"),
    ),
    TrackerRule(
        name="Klaviyo",
        category="marketing_crm",
        url_patterns=("static.klaviyo.com/onsite/js",),
        inline_patterns=("_learnq",),
        cookie_prefixes=("__kla_id",),
    ),
    TrackerRule(
        name="Intercom",
        category="marketing_crm",
        url_patterns=("widget.intercom.io",),
        inline_patterns=("intercomsettings",),
        cookie_prefixes=("intercom-id-", "intercom-session-"),
    ),
    TrackerRule(
        name="Segment",
        category="analytics",
        url_patterns=("cdn.segment.com/analytics.js",),
        inline_patterns=("analytics.load(",),
        cookie_prefixes=("ajs_anonymous_id", "ajs_user_id"),
    ),
    TrackerRule(
        name="Mixpanel",
        category="analytics",
        url_patterns=("cdn.mxpnl.com", "mixpanel.com"),
        inline_patterns=("mixpanel.init(",),
        cookie_prefixes=("mp_",),
    ),
    TrackerRule(
        name="Pinterest Tag",
        category="advertising",
        url_patterns=("s.pinimg.com/ct/core.js", "ct.pinterest.com"),
        inline_patterns=("pintrk('load'", 'pintrk("load"'),
        cookie_prefixes=("_pin_unauth", "_pinterest_ct_ua"),
    ),
    TrackerRule(
        name="Snap Pixel",
        category="advertising",
        url_patterns=("sc-static.net/scevent.min.js",),
        inline_patterns=("snaptr('init'", 'snaptr("init"'),
        cookie_prefixes=("_scid",),
    ),
    TrackerRule(
        name="X / Twitter Pixel",
        category="advertising",
        url_patterns=("static.ads-twitter.com/uwt.js",),
        inline_patterns=("twq('init'", 'twq("init"'),
        cookie_prefixes=("muc_ads",),
    ),
    TrackerRule(
        name="Criteo",
        category="advertising",
        url_patterns=("static.criteo.net", "dynamic.criteo.com"),
        inline_patterns=("criteo_q",),
        cookie_prefixes=("cto_bundle",),
    ),
    TrackerRule(
        name="Plausible Analytics",
        category="privacy_analytics",
        url_patterns=("plausible.io/js/",),
        inline_patterns=(),
        cookie_prefixes=(),
        is_privacy_friendly=True,
    ),
    TrackerRule(
        name="Fathom Analytics",
        category="privacy_analytics",
        url_patterns=("cdn.usefathom.com",),
        inline_patterns=(),
        cookie_prefixes=(),
        is_privacy_friendly=True,
    ),
]


# Attributes commonly used by CMPs to block script execution until consent is granted
CONSENT_BLOCKING_SCRIPT_TYPES = {"text/plain", "text/javascript/blocked", "application/javascript/blocked"}
CONSENT_BLOCKING_ATTRS = (
    "data-cookieconsent",
    "data-cookiecategory",
    "data-consent",
    "data-usercentrics",
    "data-cmplz-src",
    "data-borlabs-cookie",
    "data-ot-ignore",
    "data-categories",
)


# ---------------------------------------------------------------------------
# 3. Legal Pages & Tech Stack Signatures
# ---------------------------------------------------------------------------

LEGAL_LINK_PATTERNS: dict[str, re.Pattern[str]] = {
    "privacy_policy": re.compile(
        r"(privacy[-_\s]?policy|privacy[-_\s]?notice|\bprivacy\b|datenschutz|"
        r"confidentialit|privacidad|informativa[-_\s]?privacy|поверителност|лични[-_\s]?данни)",
        re.I,
    ),
    "terms_of_service": re.compile(
        r"(terms[-_\s]?of[-_\s]?(service|use)|terms[-_\s]?(&|and)[-_\s]?conditions|"
        r"\bterms\b|\bagb\b|nutzungsbedingungen|\bcgu\b|\bcgv\b|condiciones|общи[-_\s]?условия)",
        re.I,
    ),
    "cookie_policy": re.compile(
        r"(cookie[-_\s]?policy|cookie[-_\s]?notice|cookie[-_\s]?settings|"
        r"cookies[-_\s]?policy|политика[-_\s]?за[-_\s]?бисквитки|\bcookies\b)",
        re.I,
    ),
    "imprint": re.compile(
        r"(\bimprint\b|\bimpressum\b|mentions[-_\s]?l[eé]gales|aviso[-_\s]?legal|"
        r"legal[-_\s]?notice|note[-_\s]?legali)",
        re.I,
    ),
}

PRIVACY_EMAIL_RE = re.compile(
    r"\b((?:privacy|dpo|gdpr|datenschutz|legal|compliance|dataprotection)@[a-z0-9.-]+\.[a-z]{2,})\b",
    re.I,
)


TECH_SIGNATURES: dict[str, tuple[str, ...]] = {
    "Shopify": ("cdn.shopify.com", "shopify.theme", "x-shopid"),
    "WordPress": ("/wp-content/", "/wp-includes/", 'name="generator" content="wordpress'),
    "WooCommerce": ("woocommerce", "wc-ajax"),
    "Webflow": ("assets.website-files.com", "cdn.prod.website-files.com", "data-wf-site"),
    "Wix": ("static.wixstatic.com", "x-wix-request-id"),
    "Squarespace": ("static1.squarespace.com", "squarespace.com"),
    "Magento": ("mage/cookies", "x-magento-"),
    "PrestaShop": ("prestashop",),
    "Next.js": ("/_next/static/", "__next_data__"),
    "Nuxt.js": ("/_nuxt/", "__nuxt__"),
    "Cloudflare": ("cf-ray", "cloudflare"),
    "Vercel": ("x-vercel-id",),
    "Netlify": ("x-nf-request-id",),
    "Stripe": ("js.stripe.com",),
    "HubSpot CMS": ("hs-sites.com", "hubspot"),
}


# ---------------------------------------------------------------------------
# 4. Security Headers Scoring
# ---------------------------------------------------------------------------

SECURITY_HEADER_WEIGHTS: dict[str, int] = {
    "strict-transport-security": 25,
    "content-security-policy": 25,
    "x-content-type-options": 15,
    "x-frame-options": 15,
    "referrer-policy": 10,
    "permissions-policy": 10,
}


def analyze_security_headers(headers: dict[str, str]) -> SecurityHeadersInfo:
    lower_headers = {k.lower(): v for k, v in headers.items()}
    present: dict[str, bool] = {}
    missing: list[str] = []
    score = 0

    for header_name, weight in SECURITY_HEADER_WEIGHTS.items():
        # CSP frame-ancestors satisfies X-Frame-Options modern equivalent
        has_header = header_name in lower_headers
        if header_name == "x-frame-options" and not has_header:
            csp = lower_headers.get("content-security-policy", "").lower()
            if "frame-ancestors" in csp:
                has_header = True
        present[header_name] = has_header
        if has_header:
            score += weight
        else:
            missing.append(header_name)

    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 55:
        grade = "C"
    elif score >= 35:
        grade = "D"
    else:
        grade = "F"

    return SecurityHeadersInfo(
        grade=grade,
        score=score,
        present=present,
        missing=missing,
    )


def analyze_consent(html: str, soup: BeautifulSoup) -> ConsentInfo:
    lower_html = html.lower()
    detected_cmps: list[str] = []

    for cmp_name, patterns in CMP_SIGNATURES.items():
        if any(p in lower_html for p in patterns):
            detected_cmps.append(cmp_name)

    has_generic = any(p.search(html) for p in GENERIC_BANNER_PATTERNS)
    has_gcm_v2 = any(p.search(html) for p in GOOGLE_CONSENT_MODE_PATTERNS)

    consent_gated_found = False
    for script in soup.find_all("script"):
        s_type = (script.get("type") or "").strip().lower()
        if s_type in CONSENT_BLOCKING_SCRIPT_TYPES:
            consent_gated_found = True
            break
        if any(script.has_attr(attr) for attr in CONSENT_BLOCKING_ATTRS):
            consent_gated_found = True
            break

    return ConsentInfo(
        has_cookie_banner=bool(detected_cmps or has_generic),
        cmp_detected=sorted(set(detected_cmps)),
        google_consent_mode_v2=has_gcm_v2,
        consent_gated_scripts_found=consent_gated_found,
    )


def analyze_trackers(
    html: str,
    soup: BeautifulSoup,
    cookie_names: list[str],
    consent_info: ConsentInfo,
    observed_network_urls: list[str] | None = None,
) -> list[TrackerFinding]:
    """Detect trackers from active <script> tags, inline JS, Set-Cookie headers, and optional browser requests."""
    lower_cookies = [c.lower() for c in cookie_names]
    network_urls_lower = [u.lower() for u in (observed_network_urls or [])]

    # Collect active vs consent-blocked script sources and inline bodies
    active_script_srcs: list[str] = []
    blocked_script_srcs: list[str] = []
    active_inline_chunks: list[str] = []
    blocked_inline_chunks: list[str] = []

    for script in soup.find_all("script"):
        s_type = (script.get("type") or "").strip().lower()
        is_blocked = (
            s_type in CONSENT_BLOCKING_SCRIPT_TYPES
            or any(script.has_attr(attr) for attr in CONSENT_BLOCKING_ATTRS)
        )
        src = (script.get("src") or "").strip().lower()
        body = (script.string or script.get_text() or "").strip().lower()

        if src:
            if is_blocked:
                blocked_script_srcs.append(src)
            else:
                active_script_srcs.append(src)
        if body:
            if is_blocked:
                blocked_inline_chunks.append(body)
            else:
                active_inline_chunks.append(body)

    # Also inspect active <img> / <iframe> tracking beacons (excluding <noscript> fallbacks)
    active_img_srcs = [
        (el.get("src") or "").strip().lower()
        for el in soup.find_all(["img", "iframe"])
        if el.get("src") and el.find_parent("noscript") is None
    ]

    active_src_blob = "\n".join(active_script_srcs + active_img_srcs)
    blocked_src_blob = "\n".join(blocked_script_srcs)
    active_inline_blob = "\n".join(active_inline_chunks)
    blocked_inline_blob = "\n".join(blocked_inline_chunks)
    network_blob = "\n".join(network_urls_lower)

    findings: list[TrackerFinding] = []

    for rule in TRACKER_RULES:
        evidence: list[str] = []
        matched_cookies: list[str] = []
        loaded_before_consent = False

        # 1. Active network requests (from Deep Browser mode, highest certainty!)
        for pat in rule.url_patterns:
            if pat in network_blob:
                evidence.append(f"network:{pat}")
                loaded_before_consent = True

        # 2. Active (non-consent-gated) <script src=...>
        for pat in rule.url_patterns:
            if pat in active_src_blob:
                evidence.append(f"active_script:{pat}")
                loaded_before_consent = True
            elif pat in blocked_src_blob:
                evidence.append(f"consent_gated_script:{pat}")

        # 3. Active inline initialization snippets
        for pat in rule.inline_patterns:
            if pat in active_inline_blob:
                evidence.append(f"inline:{pat}")
                # Avoid false positives on generic "gtm-" / "aw-" unless paired with script or GA/GTM context
                if pat not in ("gtm-", "aw-"):
                    loaded_before_consent = True
            elif pat in blocked_inline_blob:
                evidence.append(f"consent_gated_inline:{pat}")

        # 4. Pre-consent cookies dropped immediately on initial visit
        for raw_cookie, low_cookie in zip(cookie_names, lower_cookies):
            for prefix in rule.cookie_prefixes:
                if low_cookie == prefix or low_cookie.startswith(prefix):
                    matched_cookies.append(raw_cookie)
                    loaded_before_consent = True
                    break

        if not evidence and not matched_cookies:
            continue

        # Nuance: If Google Consent Mode v2 default-denied is active AND no Google cookies were dropped,
        # treat Google tags as consent-aware rather than hard pre-consent violations.
        if (
            rule.name in ("Google Analytics 4", "Google Tag Manager", "Google Ads")
            and consent_info.google_consent_mode_v2
            and not matched_cookies
            and not any(e.startswith("network:") for e in evidence)
        ):
            loaded_before_consent = False
            evidence.append("gated_by:google_consent_mode_v2")

        # Privacy-friendly cookie-less analytics (Plausible, Fathom) are not pre-consent violations
        if rule.is_privacy_friendly:
            loaded_before_consent = False

        findings.append(
            TrackerFinding(
                name=rule.name,
                category=rule.category,  # type: ignore[arg-type]
                loaded_before_consent=loaded_before_consent,
                is_privacy_friendly=rule.is_privacy_friendly,
                evidence=sorted(set(evidence))[:6],
                pre_consent_cookies=sorted(set(matched_cookies)),
            )
        )

    return findings


def _root_host(host: str) -> str:
    host = host.lower().strip(".")
    return host[4:] if host.startswith("www.") else host


def analyze_legal_pages(html: str, soup: BeautifulSoup, base_url: str) -> LegalPagesInfo:
    urls: dict[str, str] = {}
    base_host = _root_host(urlparse(base_url).hostname or "")

    for anchor in soup.find_all("a", href=True):
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        text = anchor.get_text(" ", strip=True)
        combined = f"{text} {href}"
        full_url = urljoin(base_url, href)
        parsed = urlparse(full_url)
        if parsed.scheme not in ("http", "https"):
            continue

        # Prefer links on the same registrable domain/subdomains or major hosted legal providers
        link_host = _root_host(parsed.hostname or "")
        is_relevant_host = (
            link_host == base_host
            or link_host.endswith(f".{base_host}")
            or base_host.endswith(f".{link_host}")
            or any(h in link_host for h in ("iubenda.com", "termly.io", "notion.site", "shopify.com"))
        )
        if not is_relevant_host:
            continue

        for key, pattern in LEGAL_LINK_PATTERNS.items():
            if key not in urls and pattern.search(combined):
                urls[key] = full_url

    email_match = PRIVACY_EMAIL_RE.search(html)
    privacy_email = email_match.group(1).lower() if email_match else None

    return LegalPagesInfo(
        privacy_policy="privacy_policy" in urls,
        terms_of_service="terms_of_service" in urls,
        cookie_policy="cookie_policy" in urls,
        imprint="imprint" in urls,
        privacy_email=privacy_email,
        urls=urls,
    )


def analyze_tech_stack(html: str, headers: dict[str, str]) -> list[str]:
    lower_html = html.lower()
    header_blob = "\n".join(f"{k.lower()}: {v.lower()}" for k, v in headers.items())
    combined = f"{header_blob}\n{lower_html[:250_000]}"

    detected: list[str] = []
    for tech, patterns in TECH_SIGNATURES.items():
        if any(pat in combined for pat in patterns):
            detected.append(tech)
    return sorted(set(detected))
