"""Pydantic data models for JOTRIX EU Company & KYB Compliance Enricher."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

KYBRiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
EntityStatus = Literal["ACTIVE", "INACTIVE", "DISSOLVED", "INSOLVENCY", "UNKNOWN"]
ViesStatus = Literal["VALID", "INVALID", "FORMAT_INVALID", "MEMBER_STATE_BUSY", "NOT_CHECKED"]


class OfficerInfo(BaseModel):
    name: str
    role: str | None = None
    nationality: str | None = None
    birth_year: str | None = None


class AddressInfo(BaseModel):
    full_address: str | None = None
    street: str | None = None
    postal_code: str | None = None
    city: str | None = None
    country_code: str | None = None


class VATVerification(BaseModel):
    vat_number: str | None = None
    country_code: str | None = None
    format_valid: bool = False
    vies_status: ViesStatus = "NOT_CHECKED"
    vies_valid: bool | None = None
    registered_name: str | None = None
    registered_address: str | None = None
    checked_at: str | None = None
    note: str | None = None


class SanctionsMatch(BaseModel):
    source: str
    matched_name: str
    program: str | None = None
    entity_type: str | None = None
    match_score: float = 0.0
    reference_id: str | None = None


class SanctionsScreening(BaseModel):
    checked: bool = False
    hit: bool = False
    sources_checked: list[str] = Field(default_factory=list)
    matches: list[SanctionsMatch] = Field(default_factory=list)


class KYBFlagSummary(BaseModel):
    entity_found: bool = False
    is_active: bool = False
    has_insolvency_or_liquidation: bool = False
    vat_valid: bool | None = None
    has_lei: bool = False
    sanctions_hit: bool = False
    officers_found: int = 0
    sources_matched_count: int = 0


class KYBRiskFinding(BaseModel):
    code: str
    severity: Literal["critical", "high", "medium", "low", "info"]
    title: str
    detail: str


class CompanyKYBResult(BaseModel):
    # Input & metadata
    query: str
    country_code: str | None = None
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_ms: int = 0
    success: bool = True
    error: str | None = None

    # Executive KYB verdict (top-level flat fields for Apify Table / Clay / CRM / AI Agents)
    legal_name: str | None = None
    entity_status: EntityStatus = "UNKNOWN"
    registration_number: str | None = None
    lei_code: str | None = None
    vat_number: str | None = None
    vies_status: ViesStatus = "NOT_CHECKED"
    sanctions_hit: bool = False
    kyb_trust_score: int = 0
    risk_level: KYBRiskLevel = "HIGH"
    sources_used: list[str] = Field(default_factory=list)
    kyb_summary: str = ""

    # Core firmographics
    legal_form: str | None = None
    incorporation_date: str | None = None
    industry_code: str | None = None
    industry_description: str | None = None
    employee_count: str | None = None
    website: str | None = None
    bic_codes: list[str] = Field(default_factory=list)
    address: AddressInfo = Field(default_factory=AddressInfo)
    officers: list[OfficerInfo] = Field(default_factory=list)

    # Verification blocks
    flags: KYBFlagSummary = Field(default_factory=KYBFlagSummary)
    vat: VATVerification = Field(default_factory=VATVerification)
    sanctions: SanctionsScreening = Field(default_factory=SanctionsScreening)
    findings: list[KYBRiskFinding] = Field(default_factory=list)


class CompanyLookupItem(BaseModel):
    query: str | None = Field(
        default=None,
        description="Company name, registration number (SIREN, OrgNr, Company No, LEI), or VAT number.",
    )
    vat_number: str | None = Field(
        default=None,
        description="Optional EU VAT number (e.g. DE129273398, FR40303265045, BG123456789).",
    )
    country_code: str | None = Field(
        default=None,
        description="Optional 2-letter ISO country code (e.g. FR, NO, FI, GB, DE, NL, CH, ES, IT, BG).",
    )


class CompanyBatchRequest(BaseModel):
    companies: list[CompanyLookupItem] = Field(..., min_length=1, max_length=200)
    check_sanctions: bool = True
    check_vies: bool = True
    concurrency: int = Field(default=6, ge=1, le=15)
