"""FastAPI REST server for RapidAPI Hub & standalone Stripe API distribution."""

from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .engine import audit_domains_batch
from .models import AuditMode, AuditRequest, DomainAuditResult

app = FastAPI(
    title="JOTRIX Website Compliance, GDPR, Pixel & Security Auditor API",
    description=(
        "High-speed B2B API auditing websites for GDPR cookie banners/CMPs, pre-consent tracking "
        "pixels (Meta, GA4, TikTok, LinkedIn, Hotjar, Clarity), privacy/legal pages, SSL validity, "
        "HTTP security headers, and tech stack."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


def _verify_access(
    x_rapidapi_proxy_secret: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Optional auth gate enabled automatically when JOTRIX_RAPIDAPI_SECRET or JOTRIX_API_KEYS is set."""
    expected_rapidapi = os.getenv("JOTRIX_RAPIDAPI_SECRET", "").strip()
    allowed_keys_raw = os.getenv("JOTRIX_API_KEYS", "").strip()
    allowed_keys = {k.strip() for k in allowed_keys_raw.split(",") if k.strip()}

    # If neither env var is set, run open (local dev / sandbox mode)
    if not expected_rapidapi and not allowed_keys:
        return

    if expected_rapidapi and x_rapidapi_proxy_secret == expected_rapidapi:
        return

    if allowed_keys and x_api_key in allowed_keys:
        return

    raise HTTPException(status_code=401, detail="Invalid or missing API credentials.")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "jotrix-website-auditor", "version": "1.0.0"}


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "brand": "JOTRIX",
        "product": "Website Compliance, GDPR, Pixel & Security Auditor",
        "docs": "/docs",
        "quick_audit_example": "/v1/audit?url=example.com",
    }


@app.get(
    "/v1/audit",
    response_model=DomainAuditResult,
    dependencies=[Depends(_verify_access)],
)
async def audit_single_get(
    url: str = Query(..., description="Domain or URL to audit (e.g. shopify.com or https://example.com)"),
    mode: AuditMode = Query(default="fast", description="fast (HTTP-first) or deep (Playwright browser)"),
    verify_legal_links: bool = Query(default=True, description="Verify Privacy Policy URL returns HTTP 200"),
    include_issues: bool = Query(default=True, description="Include detailed issue descriptions"),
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
    dependencies=[Depends(_verify_access)],
)
async def audit_batch_post(request: AuditRequest) -> list[DomainAuditResult]:
    return await audit_domains_batch(
        urls=request.urls,
        mode=request.mode,
        verify_legal_links=request.verify_legal_links,
        concurrency=request.concurrency,
        timeout_seconds=request.timeout_seconds,
        include_issues=request.include_issues,
    )
