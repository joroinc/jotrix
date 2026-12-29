"""Unified JOTRIX B2B Compliance & Intelligence API Gateway (RapidAPI + Direct Stripe API).

Mounts all JOTRIX products under one single FastAPI service so hosting stays minimal ($0-$5/mo):
  - Product #1: /v1/audit & /v1/audit/batch   (Website Compliance, GDPR, Pixel & Security Auditor)
  - Product #2: /v1/company/...               (EU Company & KYB Enricher — coming next)
  - Product #3: /v1/tenders/...               (EU Public Tenders Intelligence — coming next)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

REPO_ROOT = Path(__file__).resolve().parents[1]
AUDITOR_ROOT = REPO_ROOT / "products" / "01_website_auditor"
if str(AUDITOR_ROOT) not in sys.path:
    sys.path.insert(0, str(AUDITOR_ROOT))

from src.engine import audit_domains_batch  # noqa: E402
from src.models import AuditMode, AuditRequest, DomainAuditResult  # noqa: E402

from .mcp_router import router as mcp_router  # noqa: E402

app = FastAPI(
    title="JOTRIX — B2B Compliance & European Data Intelligence API",
    description=(
        "Unified REST API by JOTRIX powering Website GDPR & Pre-Consent Pixel Audits, "
        "European Company KYB/Compliance Verification, and EU Public Procurement Intelligence."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(mcp_router)


def verify_access(
    x_rapidapi_proxy_secret: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Enforce RapidAPI proxy secret or direct JOTRIX API key when configured via environment vars."""
    expected_rapidapi = os.getenv("JOTRIX_RAPIDAPI_SECRET", "").strip()
    allowed_keys_raw = os.getenv("JOTRIX_API_KEYS", "").strip()
    allowed_keys = {k.strip() for k in allowed_keys_raw.split(",") if k.strip()}

    if not expected_rapidapi and not allowed_keys:
        return

    if expected_rapidapi and x_rapidapi_proxy_secret == expected_rapidapi:
        return

    if allowed_keys and x_api_key in allowed_keys:
        return

    raise HTTPException(status_code=401, detail="Invalid or missing API credentials.")


@app.get("/health", tags=["System"])
async def health() -> dict[str, str]:
    return {"status": "ok", "brand": "JOTRIX", "version": "1.0.0"}


@app.get("/.well-known/ai-catalog.json", tags=["System"])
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
                "name": "jotrix-website-compliance-auditor",
                "title": "JOTRIX Website Compliance, GDPR, Pixel & Security Auditor",
                "description": (
                    "Audit websites for GDPR cookie consent banners (22+ CMPs), pre-consent tracking "
                    "pixels (Meta, GA4, TikTok, LinkedIn, Hotjar, Clarity), privacy & imprint legal "
                    "pages, SSL certificates, HTTP security headers, and tech stack."
                ),
                "url": "https://jotrix-api.onrender.com/mcp",
                "transport": "streamable-http",
                "repository": "https://github.com/joroinc/jotrix",
                "homepage": "https://apify.com/jotrix/website-compliance-auditor",
            }
        ],
    }


@app.get("/", tags=["System"])
async def root() -> dict[str, object]:
    return {
        "brand": "JOTRIX",
        "products": {
            "website_compliance_auditor": {
                "single_audit": "GET /v1/audit?url=stripe.com",
                "batch_audit": "POST /v1/audit/batch",
                "apify_store": "https://apify.com/jotrix/website-compliance-auditor",
            }
        },
        "docs": "/docs",
    }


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
