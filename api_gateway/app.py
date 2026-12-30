"""Unified JOTRIX B2B Compliance & Intelligence API Gateway (RapidAPI + Direct Stripe API + MCP).

Mounts all JOTRIX products under one single FastAPI service ($0-$5/mo total hosting):
  - Product #1: /v1/audit & /v1/audit/batch          (Website Compliance, GDPR, Pixel & Security Auditor)
  - Product #2: /v1/company/verify, /v1/vat/validate (EU Company Registry, VIES VAT, GLEIF & Sanctions KYB)
  - Product #3: /v1/tenders/...                      (EU Public Procurement Intelligence — next)
"""

from __future__ import annotations

import importlib
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from .loader import load_product_package

# Load isolated product packages without `src` namespace collisions
load_product_package("jotrix_auditor", "01_website_auditor")
load_product_package("jotrix_kyb", "02_eu_company_kyb")
load_product_package("jotrix_tenders", "03_eu_tenders")

_auditor_engine = importlib.import_module("jotrix_auditor.engine")
_auditor_models = importlib.import_module("jotrix_auditor.models")
_kyb_engine = importlib.import_module("jotrix_kyb.engine")
_kyb_models = importlib.import_module("jotrix_kyb.models")
_kyb_registries = importlib.import_module("jotrix_kyb.registries")
_tenders_engine = importlib.import_module("jotrix_tenders.engine")
_tenders_models = importlib.import_module("jotrix_tenders.models")

audit_domains_batch = _auditor_engine.audit_domains_batch
AuditMode = _auditor_models.AuditMode
AuditRequest = _auditor_models.AuditRequest
DomainAuditResult = _auditor_models.DomainAuditResult

verify_companies_batch = _kyb_engine.verify_companies_batch
CompanyBatchRequest = _kyb_models.CompanyBatchRequest
CompanyKYBResult = _kyb_models.CompanyKYBResult
CompanyLookupItem = _kyb_models.CompanyLookupItem
VATVerification = _kyb_models.VATVerification
check_eu_vies = _kyb_registries.check_eu_vies

search_european_tenders = _tenders_engine.search_european_tenders
NoticeFilterMode = _tenders_models.NoticeFilterMode
PortalSource = _tenders_models.PortalSource
TenderSearchResponse = _tenders_models.TenderSearchResponse

from .mcp_router import router as mcp_router  # noqa: E402

app = FastAPI(
    title="JOTRIX — B2B Compliance & European Data Intelligence API",
    description=(
        "Unified REST & MCP API by JOTRIX powering Website GDPR & Pre-Consent Pixel Audits, "
        "European Company KYB/Compliance Verification (VIES VAT, National Registries, GLEIF, Sanctions), "
        "and EU Public Procurement Intelligence."
    ),
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(mcp_router)

_BOOT_TIME = datetime.now(timezone.utc).isoformat()
_REQUEST_COUNTS: dict[str, int] = defaultdict(int)
_ERROR_COUNTS: dict[str, int] = defaultdict(int)


@app.middleware("http")
async def track_usage_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    path = request.url.path
    response = await call_next(request)
    if path.startswith("/v1/audit"):
        bucket = "01_website_auditor"
    elif path.startswith("/v1/company") or path.startswith("/v1/vat"):
        bucket = "02_eu_company_kyb"
    elif path.startswith("/v1/tenders"):
        bucket = "03_eu_tenders"
    elif path == "/mcp" and request.method == "POST":
        bucket = "mcp_calls"
    else:
        return response

    _REQUEST_COUNTS[bucket] += 1
    if response.status_code >= 400:
        _ERROR_COUNTS[bucket] += 1
    return response


def verify_access(
    x_rapidapi_proxy_secret: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Enforce RapidAPI proxy secret(s) (comma-separated) or direct JOTRIX API key when configured."""
    expected_rapidapi_raw = os.getenv("JOTRIX_RAPIDAPI_SECRET", "").strip()
    expected_rapidapi_set = {s.strip() for s in expected_rapidapi_raw.split(",") if s.strip()}
    allowed_keys_raw = os.getenv("JOTRIX_API_KEYS", "").strip()
    allowed_keys = {k.strip() for k in allowed_keys_raw.split(",") if k.strip()}

    if not expected_rapidapi_set and not allowed_keys:
        return

    if expected_rapidapi_set and x_rapidapi_proxy_secret in expected_rapidapi_set:
        return

    if allowed_keys and x_api_key in allowed_keys:
        return

    raise HTTPException(status_code=401, detail="Invalid or missing API credentials.")


@app.get("/health", tags=["System"], include_in_schema=False)
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "brand": "JOTRIX",
        "version": "1.2.0",
        "booted_at": _BOOT_TIME,
        "requests_since_boot": dict(_REQUEST_COUNTS),
        "errors_since_boot": dict(_ERROR_COUNTS),
    }


@app.get("/.well-known/ai-catalog.json", tags=["System"], include_in_schema=False)
async def ai_catalog() -> dict[str, object]:
    """PulseMCP / AI Catalog auto-discovery manifest for all JOTRIX MCP endpoints."""
    return {
        "schema_version": "1.0",
        "publisher": {
            "name": "JOTRIX",
            "url": "https://github.com/joroinc/jotrix",
        },
        "servers": [
            {
                "name": "jotrix-compliance-mcp",
                "title": "JOTRIX B2B Compliance, EU Company KYB & Public Tenders MCP",
                "description": (
                    "All-in-one European B2B compliance & intelligence MCP server: "
                    "(1) Website GDPR, CMP, pre-consent pixel & security audits; "
                    "(2) EU Company KYB across VIES VAT (27 states), FR/NO/FI/UK registries, GLEIF LEI & OFAC sanctions; "
                    "(3) EU Public Tenders & Contract Award Signals (EU TED, UK Find a Tender, France BOAMP, Switzerland Simap)."
                ),
                "url": "https://jotrix-api.onrender.com/mcp",
                "transport": "streamable-http",
                "repository": "https://github.com/joroinc/jotrix",
                "homepage": "https://apify.com/jotrix",
            }
        ],
    }


@app.get("/", tags=["System"], include_in_schema=False)
async def root() -> dict[str, object]:
    return {
        "brand": "JOTRIX",
        "version": "1.2.0",
        "products": {
            "website_compliance_auditor": {
                "single_audit": "GET /v1/audit?url=stripe.com",
                "batch_audit": "POST /v1/audit/batch",
                "apify_store": "https://apify.com/jotrix/website-compliance-auditor",
            },
            "eu_company_kyb_enricher": {
                "verify_company": "GET /v1/company/verify?query=Equinor&country_code=NO",
                "verify_batch": "POST /v1/company/verify/batch",
                "validate_vat": "GET /v1/vat/validate?vat_number=DE129273398",
                "apify_store": "https://apify.com/jotrix/eu-company-kyb-enricher",
            },
            "eu_public_tenders": {
                "search_tenders": "GET /v1/tenders/search?query=software&days_back=14&limit=10",
                "award_signals": "GET /v1/tenders/awards?query=cloud&days_back=14&limit=10",
                "apify_store": "https://apify.com/jotrix/eu-public-tenders-awards-api",
            },
        },
        "mcp_endpoint": "POST /mcp",
        "docs": "/docs",
    }


# ---------------------------------------------------------------------------
# Product #1: Website Compliance, GDPR, Pixel & Security Auditor
# ---------------------------------------------------------------------------

@app.get(
    "/v1/audit",
    response_model=DomainAuditResult,
    dependencies=[Depends(verify_access)],
    tags=["Website Compliance Auditor"],
    summary="Audit a single website for GDPR, pre-consent pixels, legal pages, SSL & security headers",
)
async def audit_single(
    url: str = Query(..., description="Domain or URL to audit (e.g. stripe.com or https://example.com)"),
    mode: AuditMode = Query(default="fast", description="fast (HTTP-first) or deep (browser)"),
    verify_legal_links: bool = Query(default=True, description="Verify Privacy Policy link returns HTTP 200"),
    include_issues: bool = Query(default=True, description="Include detailed issue list & recommendations"),
) -> DomainAuditResult:
    results = await audit_domains_batch(
        urls=[url],
        mode=mode,
        verify_legal_links=verify_legal_links,
        concurrency=1,
        include_issues=include_issues,
    )
    return results[0]


@app.post(
    "/v1/audit/batch",
    response_model=list[DomainAuditResult],
    dependencies=[Depends(verify_access)],
    tags=["Website Compliance Auditor"],
    summary="Audit up to 500 websites concurrently",
)
async def audit_batch(request: AuditRequest) -> list[DomainAuditResult]:
    return await audit_domains_batch(
        urls=request.urls,
        mode=request.mode,
        verify_legal_links=request.verify_legal_links,
        concurrency=request.concurrency,
        timeout_seconds=request.timeout_seconds,
        include_issues=request.include_issues,
    )


# ---------------------------------------------------------------------------
# Product #2: EU Company Registry, VIES VAT, GLEIF & Sanctions KYB Enricher
# ---------------------------------------------------------------------------

@app.get(
    "/v1/company/verify",
    response_model=CompanyKYBResult,
    dependencies=[Depends(verify_access)],
    tags=["EU Company & KYB Enricher"],
    summary="Verify a European company across official registries, VIES VAT, GLEIF LEI & OFAC sanctions",
)
async def verify_company_single(
    query: str | None = Query(
        default=None,
        description="Company name, registration ID (SIREN, OrgNr, LEI), or EU VAT number (e.g. Equinor, Siemens AG)",
    ),
    country_code: str | None = Query(
        default=None,
        description="Optional 2-letter ISO country code (FR, NO, FI, GB, DE, NL, CH, ES, IT, BG...)",
    ),
    vat_number: str | None = Query(
        default=None,
        description="Optional EU VAT number (e.g. DE129273398, FR40303265045)",
    ),
    check_sanctions: bool = Query(default=True, description="Run official OFAC sanctions screening"),
    check_vies: bool = Query(default=True, description="Run live European Commission VIES VAT check"),
) -> CompanyKYBResult:
    if not (query or vat_number):
        raise HTTPException(status_code=422, detail="Provide either 'query' or 'vat_number'.")
    results = await verify_companies_batch(
        companies=[CompanyLookupItem(query=query, vat_number=vat_number, country_code=country_code)],
        check_sanctions=check_sanctions,
        check_vies=check_vies,
        concurrency=1,
    )
    return results[0]


@app.post(
    "/v1/company/verify/batch",
    response_model=list[CompanyKYBResult],
    dependencies=[Depends(verify_access)],
    tags=["EU Company & KYB Enricher"],
    summary="Verify up to 200 European companies concurrently",
)
async def verify_company_batch(request: CompanyBatchRequest) -> list[CompanyKYBResult]:
    return await verify_companies_batch(
        companies=request.companies,
        check_sanctions=request.check_sanctions,
        check_vies=request.check_vies,
        concurrency=request.concurrency,
    )


@app.get(
    "/v1/vat/validate",
    response_model=VATVerification,
    dependencies=[Depends(verify_access)],
    tags=["EU Company & KYB Enricher"],
    summary="Validate an EU VAT number live against the official European Commission VIES API",
)
async def validate_eu_vat_endpoint(
    vat_number: str = Query(..., description="EU VAT number (e.g. DE129273398, IE6388047V, FR40303265045)"),
) -> VATVerification:
    import httpx

    async with httpx.AsyncClient(headers={"User-Agent": "JOTRIX-EU-KYB/1.0"}) as client:
        return await check_eu_vies(vat_number, client)


# ---------------------------------------------------------------------------
# Product #3: EU Public Tenders & Contract Award Signals (TED, UK, FR, CH)
# ---------------------------------------------------------------------------

def _parse_sources_param(sources: str | None) -> list[PortalSource] | None:
    if not sources or not sources.strip():
        return None
    allowed = {"EU_TED", "UK_FTS", "FR_BOAMP", "CH_SIMAP"}
    parsed = [s.strip().upper() for s in sources.split(",") if s.strip().upper() in allowed]
    return parsed or None  # type: ignore[return-value]


@app.get(
    "/v1/tenders/search",
    response_model=TenderSearchResponse,
    dependencies=[Depends(verify_access)],
    tags=["EU Public Tenders & Award Signals"],
    summary="Search live European public tenders & contract awards across EU TED, UK FTS, France BOAMP & Swiss Simap",
)
async def search_tenders_endpoint(
    query: str | None = Query(default=None, description="Keyword filter (e.g. software, cloud, medical, solar)"),
    notice_mode: NoticeFilterMode = Query(
        default="all", description="all, open_tenders (active RFPs), or award_signals (winning vendors)"
    ),
    sources: str | None = Query(
        default=None,
        description="Comma-separated portals: EU_TED,UK_FTS,FR_BOAMP,CH_SIMAP (default: all)",
    ),
    country_code: str | None = Query(
        default=None, description="Optional 2-letter ISO country code (DE, FR, GB, CH, NL, ES, IT, PL, BG...)"
    ),
    cpv_code: str | None = Query(
        default=None, description="Optional CPV sector prefix (e.g. 72 for IT, 45 Construction, 33 Medical)"
    ),
    days_back: int = Query(default=14, ge=1, le=90, description="Lookback window in days (1-90)"),
    limit: int = Query(default=20, ge=1, le=100, description="Max results to return (1-100)"),
) -> TenderSearchResponse:
    return await search_european_tenders(
        query=query,
        sources=_parse_sources_param(sources),
        country_code=country_code,
        cpv_prefix=cpv_code,
        notice_mode=notice_mode,
        days_back=days_back,
        max_results=limit,
    )


@app.get(
    "/v1/tenders/awards",
    response_model=TenderSearchResponse,
    dependencies=[Depends(verify_access)],
    tags=["EU Public Tenders & Award Signals"],
    summary="Fetch recent B2B contract award signals (companies that just won European government contracts)",
)
async def contract_awards_endpoint(
    query: str | None = Query(default=None, description="Keyword filter (e.g. software, consulting, construction)"),
    sources: str | None = Query(
        default=None,
        description="Comma-separated portals: EU_TED,UK_FTS,FR_BOAMP,CH_SIMAP (default: all)",
    ),
    country_code: str | None = Query(
        default=None, description="Optional 2-letter ISO country code (DE, FR, GB, CH, NL, ES, IT, BG...)"
    ),
    cpv_code: str | None = Query(default=None, description="Optional CPV sector prefix (e.g. 72, 45, 33, 79)"),
    days_back: int = Query(default=14, ge=1, le=90, description="Lookback window in days (1-90)"),
    limit: int = Query(default=20, ge=1, le=100, description="Max results to return (1-100)"),
) -> TenderSearchResponse:
    return await search_european_tenders(
        query=query,
        sources=_parse_sources_param(sources),
        country_code=country_code,
        cpv_prefix=cpv_code,
        notice_mode="award_signals",
        days_back=days_back,
        max_results=limit,
    )
