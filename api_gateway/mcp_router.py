"""Stateless Streamable HTTP MCP (Model Context Protocol) router for JOTRIX API Gateway.

Exposes all live JOTRIX B2B Compliance & Intelligence tools over one clean Streamable HTTP endpoint:
  - Product #1: audit_website_compliance, audit_websites_batch
  - Product #2: verify_eu_company_kyb, validate_eu_vat
"""

from __future__ import annotations

import importlib
import json
import os
import time
from collections import defaultdict, deque
from typing import Any

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from .loader import load_product_package

load_product_package("jotrix_auditor", "01_website_auditor")
load_product_package("jotrix_kyb", "02_eu_company_kyb")
load_product_package("jotrix_tenders", "03_eu_tenders")

_auditor_engine = importlib.import_module("jotrix_auditor.engine")
_kyb_engine = importlib.import_module("jotrix_kyb.engine")
_kyb_models = importlib.import_module("jotrix_kyb.models")
_kyb_registries = importlib.import_module("jotrix_kyb.registries")
_tenders_engine = importlib.import_module("jotrix_tenders.engine")

audit_domains_batch = _auditor_engine.audit_domains_batch
verify_companies_batch = _kyb_engine.verify_companies_batch
CompanyLookupItem = _kyb_models.CompanyLookupItem
check_eu_vies = _kyb_registries.check_eu_vies
search_european_tenders = _tenders_engine.search_european_tenders

router = APIRouter(tags=["MCP"])

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {
    "name": "jotrix-compliance-mcp",
    "version": "1.2.0",
}

FREE_CALLS_PER_HOUR = 3
_ip_call_timestamps: dict[str, deque[float]] = defaultdict(deque)

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "audit_website_compliance",
        "description": (
            "Audit a single website for GDPR cookie consent banners (22+ CMPs including OneTrust, "
            "Cookiebot, Usercentrics, Sourcepoint), pre-consent tracking pixels (Meta Pixel, GA4, "
            "Google Ads, TikTok, LinkedIn, Hotjar, Clarity, HubSpot, etc.), legal pages "
            "(Privacy Policy, Terms, Cookie Policy, Impressum/Imprint), SSL/TLS certificate validity, "
            "HTTP security headers (Grade A-F), and tech stack."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Target website domain or URL (e.g. 'stripe.com' or 'https://example.com').",
                },
                "mode": {
                    "type": "string",
                    "enum": ["fast", "deep"],
                    "default": "fast",
                    "description": "Audit mode: 'fast' (HTTP-first, recommended) or 'deep'.",
                },
                "verify_legal_links": {
                    "type": "boolean",
                    "default": True,
                    "description": "Verify that the Privacy Policy link returns an HTTP 200 status.",
                },
            },
            "required": ["url"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Audit Single Website Compliance",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "audit_websites_batch",
        "description": (
            "Audit multiple websites concurrently for GDPR cookie consent banners, pre-consent "
            "tracking pixels, privacy/legal pages, SSL certificates, HTTP security headers, and tech stack."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 25,
                    "description": "List of domains or URLs to audit concurrently (max 25 per call).",
                },
                "mode": {
                    "type": "string",
                    "enum": ["fast", "deep"],
                    "default": "fast",
                    "description": "Audit mode: 'fast' (recommended) or 'deep'.",
                },
                "include_issues": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include detailed issues & recommendations.",
                },
            },
            "required": ["urls"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Audit Multiple Websites Batch",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "verify_eu_company_kyb",
        "description": (
            "Verify and enrich a European company across official government registries (France INPI/SIRENE, "
            "Norway Brreg, Finland PRH, UK Companies House, GLEIF LEI across all EU states), live European "
            "Commission VIES VAT validation, and official US OFAC sanctions screening. Returns entity status, "
            "insolvency flags, officers, LEI/BIC codes, and a 0-100 KYB Trust Score."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Company name, registration ID (SIREN, OrgNr, LEI), or EU VAT number.",
                },
                "country_code": {
                    "type": "string",
                    "description": "Optional 2-letter ISO country code (FR, NO, FI, GB, DE, NL, CH, ES, IT, BG...).",
                },
                "vat_number": {
                    "type": "string",
                    "description": "Optional EU VAT number (e.g. DE129273398).",
                },
                "check_sanctions": {
                    "type": "boolean",
                    "default": True,
                    "description": "Screen resolved entity against official OFAC sanctions lists.",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Verify European Company (KYB & Sanctions)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "validate_eu_vat",
        "description": (
            "Validate an EU VAT number across all 27 EU member states + Northern Ireland (XI) using syntax "
            "rules and the live European Commission VIES REST API. Returns validity, official registered name, "
            "and registered business address."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vat_number": {
                    "type": "string",
                    "description": "EU VAT number including 2-letter country prefix (e.g. DE129273398, IE6388047V).",
                },
            },
            "required": ["vat_number"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Validate EU VAT Number (VIES)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "search_eu_public_tenders",
        "description": (
            "Search live European public procurement tenders across 4 official government APIs: "
            "EU TED v3 (27 EU states), UK Find a Tender (OCDS), France BOAMP, and Switzerland Simap.ch. "
            "Filter by keyword, country, CPV sector code (e.g. '72' IT, '45' Construction), and lookback days."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional search keyword (e.g. 'software', 'cloud', 'solar')."},
                "country_code": {"type": "string", "description": "Optional 2-letter ISO country code (DE, FR, GB, CH, NL, BG...)."},
                "cpv_code": {"type": "string", "description": "Optional CPV sector prefix (e.g. '72' IT, '33' Medical, '45' Construction)."},
                "days_back": {"type": "integer", "default": 14, "minimum": 1, "maximum": 90},
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 25},
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Search European Public Tenders (TED, UK, FR, CH)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
    {
        "name": "get_eu_contract_awards",
        "description": (
            "Retrieve recent European government contract award signals showing which vendors just won "
            "public sector budgets across EU TED, UK Find a Tender, France BOAMP, and Swiss Simap.ch."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional keyword filter (e.g. 'software', 'consulting')."},
                "country_code": {"type": "string", "description": "Optional 2-letter ISO country code (DE, FR, GB, CH...)."},
                "cpv_code": {"type": "string", "description": "Optional CPV sector prefix."},
                "days_back": {"type": "integer", "default": 14, "minimum": 1, "maximum": 90},
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 25},
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Get EU Government Contract Award Signals",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    },
]

VALID_TOOL_NAMES = {t["name"] for t in MCP_TOOLS}


def _is_authenticated(request: Request) -> bool:
    expected_rapidapi_raw = os.getenv("JOTRIX_RAPIDAPI_SECRET", "").strip()
    expected_rapidapi_set = {s.strip() for s in expected_rapidapi_raw.split(",") if s.strip()}
    allowed_keys_raw = os.getenv("JOTRIX_API_KEYS", "").strip()
    allowed_keys = {k.strip() for k in allowed_keys_raw.split(",") if k.strip()}

    auth_header = (request.headers.get("authorization") or "").strip()
    bearer_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    api_key = (request.headers.get("x-api-key") or bearer_token).strip()
    rapidapi_secret = (request.headers.get("x-rapidapi-proxy-secret") or "").strip()

    if expected_rapidapi_set and rapidapi_secret in expected_rapidapi_set:
        return True
    if allowed_keys and api_key in allowed_keys:
        return True
    return False


def _consume_free_quota(client_ip: str) -> tuple[bool, int]:
    now = time.time()
    window = _ip_call_timestamps[client_ip]
    while window and (now - window[0]) > 3600:
        window.popleft()
    if len(window) >= FREE_CALLS_PER_HOUR:
        return False, 0
    window.append(now)
    return True, FREE_CALLS_PER_HOUR - len(window)


def _jsonrpc_ok(req_id: Any, result: Any) -> JSONResponse:
    return JSONResponse(
        content={"jsonrpc": "2.0", "id": req_id, "result": result},
        media_type="application/json",
    )


def _jsonrpc_error(req_id: Any, code: int, message: str, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}},
        media_type="application/json",
    )


@router.get("/mcp/.well-known/glama.json", include_in_schema=False)
async def glama_connector_claim() -> JSONResponse:
    """Glama connector ownership verification endpoint."""
    return JSONResponse(
        content={
            "$schema": "https://glama.ai/mcp/schemas/connector.json",
            "claim": "glama_claim_Ea5fykrfZUJNauD_r0xU-_cRPVcwEU0P",
        },
        media_type="application/json",
    )


@router.get("/mcp", include_in_schema=False)
async def mcp_get(request: Request) -> Response:
    accept = (request.headers.get("accept") or "").lower()
    if "text/event-stream" in accept:
        return Response(status_code=405)
    return JSONResponse(
        {
            "protocol": "MCP Streamable HTTP",
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": SERVER_INFO,
            "endpoint": "POST /mcp",
            "tools": [t["name"] for t in MCP_TOOLS],
            "apify_store": "https://apify.com/jotrix",
        }
    )


@router.post("/mcp", include_in_schema=False)
async def mcp_post(request: Request) -> Response:
    try:
        body = await request.json()
    except Exception:
        return _jsonrpc_error(None, -32700, "Parse error: invalid JSON payload", status_code=400)

    if not isinstance(body, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request", status_code=400)

    req_id = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}

    if method and method.startswith("notifications/"):
        return Response(status_code=202)

    if method == "initialize":
        client_version = params.get("protocolVersion") or PROTOCOL_VERSION
        return _jsonrpc_ok(
            req_id,
            {
                "protocolVersion": client_version
                if client_version in ("2024-11-05", "2025-03-26", "2025-06-18")
                else PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": (
                    "JOTRIX B2B Compliance & EU KYB MCP Server. Audit websites for GDPR/pixels or verify "
                    "European companies via VIES VAT, national registries, GLEIF LEI, and OFAC sanctions. "
                    "For unlimited bulk usage, visit https://apify.com/jotrix or RapidAPI."
                ),
            },
        )

    if method == "ping":
        return _jsonrpc_ok(req_id, {})

    if method == "tools/list":
        return _jsonrpc_ok(req_id, {"tools": MCP_TOOLS})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}

        if tool_name not in VALID_TOOL_NAMES:
            return _jsonrpc_error(req_id, -32602, f"Unknown tool: {tool_name}")

        authed = _is_authenticated(request)
        remaining_free: int | None = None
        if not authed:
            forwarded = request.headers.get("x-forwarded-for", "")
            client_ip = (
                forwarded.split(",")[0].strip()
                if forwarded
                else (request.client.host if request.client else "unknown")
            )
            allowed, remaining_free = _consume_free_quota(client_ip)
            if not allowed:
                return _jsonrpc_ok(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    {
                                        "error": "Free sandbox rate limit reached (3 calls/hour).",
                                        "upgrade": {
                                            "apify_store": "https://apify.com/jotrix",
                                            "rapidapi": "Search 'JOTRIX' on RapidAPI Hub",
                                        },
                                    },
                                    indent=2,
                                ),
                            }
                        ],
                        "isError": True,
                    },
                )

        if tool_name == "audit_website_compliance":
            url = (arguments.get("url") or "").strip()
            if not url:
                return _jsonrpc_error(req_id, -32602, "Missing required argument: url")
            mode = "deep" if arguments.get("mode") == "deep" else "fast"
            verify_links = bool(arguments.get("verify_legal_links", True))
            results = await audit_domains_batch(
                urls=[url], mode=mode, verify_legal_links=verify_links, concurrency=1
            )
            data: Any = results[0].model_dump()
        elif tool_name == "audit_websites_batch":
            raw_urls = arguments.get("urls") or []
            if not isinstance(raw_urls, list) or not raw_urls:
                return _jsonrpc_error(req_id, -32602, "Missing required argument: urls")
            cap = 25 if authed else 3
            urls = [str(u).strip() for u in raw_urls[:cap] if str(u).strip()]
            mode = "deep" if arguments.get("mode") == "deep" else "fast"
            include_issues = bool(arguments.get("include_issues", True))
            results = await audit_domains_batch(
                urls=urls,
                mode=mode,
                verify_legal_links=True,
                concurrency=min(5, len(urls)),
                include_issues=include_issues,
            )
            data = {"count": len(results), "results": [r.model_dump() for r in results]}
        elif tool_name == "verify_eu_company_kyb":
            q = (arguments.get("query") or "").strip() or None
            vat = (arguments.get("vat_number") or "").strip() or None
            cc = (arguments.get("country_code") or "").strip() or None
            if not (q or vat):
                return _jsonrpc_error(req_id, -32602, "Provide at least 'query' or 'vat_number'")
            check_sanc = bool(arguments.get("check_sanctions", True))
            results = await verify_companies_batch(
                companies=[CompanyLookupItem(query=q, vat_number=vat, country_code=cc)],
                check_sanctions=check_sanc,
                check_vies=True,
                concurrency=1,
            )
            data = results[0].model_dump()
        elif tool_name == "validate_eu_vat":
            vat = (arguments.get("vat_number") or "").strip()
            if not vat:
                return _jsonrpc_error(req_id, -32602, "Missing required argument: vat_number")
            async with httpx.AsyncClient(headers={"User-Agent": "JOTRIX-EU-KYB/1.0"}) as client:
                vat_res = await check_eu_vies(vat, client)
            data = vat_res.model_dump()
        else:  # search_eu_public_tenders or get_eu_contract_awards
            q = (arguments.get("query") or "").strip() or None
            cc = (arguments.get("country_code") or "").strip() or None
            cpv = (arguments.get("cpv_code") or "").strip() or None
            days = max(1, min(int(arguments.get("days_back", 14)), 90))
            lim = max(1, min(int(arguments.get("limit", 10)), 25 if authed else 5))
            mode_val = "award_signals" if tool_name == "get_eu_contract_awards" else "open_tenders"
            t_res = await search_european_tenders(
                query=q,
                country_code=cc,
                cpv_prefix=cpv,
                notice_mode=mode_val,
                days_back=days,
                max_results=lim,
            )
            data = t_res.model_dump()

        if not authed and isinstance(data, dict):
            data["_jotrix_tier"] = {
                "tier": "free_sandbox",
                "free_calls_remaining_this_hour": remaining_free,
                "bulk_hosted_url": "https://apify.com/jotrix",
            }
        return _jsonrpc_ok(
            req_id,
            {"content": [{"type": "text", "text": json.dumps(data, indent=2)}], "isError": False},
        )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")
