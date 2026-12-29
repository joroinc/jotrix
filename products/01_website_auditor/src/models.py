"""Pydantic data models for JOTRIX Website Compliance, GDPR, Pixel & Security Auditor."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


Severity = Literal["critical", "high", "medium", "low"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
AuditMode = Literal["fast", "deep"]
IssueCategory = Literal[
    "gdpr_consent",
    "pre_consent_tracking",
    "legal_pages",
    "security_headers",
    "ssl",
]


class AuditIssue(BaseModel):
    code: str
    severity: Severity
    category: IssueCategory
    title: str
    detail: str
    recommendation: str


class SSLInfo(BaseModel):
    valid: bool = False
    protocol: str | None = None
    issuer: str | None = None
    expires_at: str | None = None
    days_until_expiry: int | None = None
    error: str | None = None


class SecurityHeadersInfo(BaseModel):
    grade: str = "F"
    score: int = 0
    present: dict[str, bool] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)


class LegalPagesInfo(BaseModel):
    privacy_policy: bool = False
    terms_of_service: bool = False
    cookie_policy: bool = False
    imprint: bool = False
    privacy_email: str | None = None
    urls: dict[str, str] = Field(default_factory=dict)


class ConsentInfo(BaseModel):
    has_cookie_banner: bool = False
    cmp_detected: list[str] = Field(default_factory=list)
    google_consent_mode_v2: bool = False
    consent_gated_scripts_found: bool = False


class TrackerFinding(BaseModel):
    name: str
    category: Literal[
        "advertising",
        "analytics",
        "privacy_analytics",
        "session_replay",
        "marketing_crm",
        "tag_manager",
    ]
    loaded_before_consent: bool = False
    is_privacy_friendly: bool = False
    evidence: list[str] = Field(default_factory=list)
    pre_consent_cookies: list[str] = Field(default_factory=list)


class SummaryFlags(BaseModel):
    has_ssl: bool = False
    has_cookie_banner: bool = False
    has_privacy_policy: bool = False
    has_terms: bool = False
    has_cookie_policy: bool = False
    has_imprint: bool = False
    has_pre_consent_trackers: bool = False
    has_pre_consent_cookies: bool = False
    pre_consent_tracker_count: int = 0
    total_trackers_count: int = 0
    issue_count: int = 0
    critical_or_high_issues: int = 0


class DomainAuditResult(BaseModel):
    # Identification & metadata
    domain: str
    input_url: str
    final_url: str | None = None
    http_status: int | None = None
    audit_mode: AuditMode = "fast"
    audited_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    duration_ms: int = 0
    success: bool = True
    error: str | None = None

    # Executive scores (top-level flat fields for Clay / HubSpot / Sheets / AI Agents)
    compliance_score: int = 0
    risk_level: RiskLevel = "CRITICAL"
    security_grade: str = "F"
    cmp_detected: list[str] = Field(default_factory=list)
    trackers_detected: list[str] = Field(default_factory=list)
    pre_consent_trackers: list[str] = Field(default_factory=list)
    pre_consent_cookies: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    outreach_hook: str = ""

    # Flat boolean flags
    flags: SummaryFlags = Field(default_factory=SummaryFlags)

    # Structured details
    ssl: SSLInfo = Field(default_factory=SSLInfo)
    security_headers: SecurityHeadersInfo = Field(default_factory=SecurityHeadersInfo)
    legal_pages: LegalPagesInfo = Field(default_factory=LegalPagesInfo)
    consent: ConsentInfo = Field(default_factory=ConsentInfo)
    tracker_details: list[TrackerFinding] = Field(default_factory=list)
    issues: list[AuditIssue] = Field(default_factory=list)


class AuditRequest(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=500)
    mode: AuditMode = "fast"
    verify_legal_links: bool = True
    concurrency: int = Field(default=8, ge=1, le=25)
    timeout_seconds: float = Field(default=15.0, ge=3.0, le=45.0)
    include_issues: bool = True
