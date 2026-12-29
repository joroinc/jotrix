"""Stateless Streamable HTTP MCP (Model Context Protocol) router for JOTRIX API Gateway.

Supports Glama, PulseMCP, Claude, Cursor, VS Code, and LangChain out of the box:
  - `initialize` & `tools/list`: always open (200 OK) so directory health checks stay 100% Healthy.
  - `tools/call`: unlimited with valid Bearer / X-API-Key token, plus a safe free trial
    (3 calls/hour/IP, max 3 URLs per unauthenticated batch) for instant AI-agent & directory testing.
"""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from src.engine import audit_domains_batch
from src.models import AuditMode

router = APIRouter(tags=["MCP"])

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {
    "name": "jotrix-compliance-mcp",
    "version": "1.0.0",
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
            "HTTP security headers (Grade A-F), and tech stack. Returns a 0-100 compliance score, "
            "risk level, structured issues, and a B2B outreach summary."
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
                    "description": "Audit mode: 'fast' (HTTP-first, recommended) or 'deep' (browser if available).",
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
            "tracking pixels, privacy/legal pages, SSL certificates, HTTP security headers, and "
            "tech stack. Ideal for B2B lead enrichment and agency portfolio monitoring."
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
                    "description": "Include detailed issues & recommendations (set false for compact output).",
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
]


def _is_authenticated(request: Request) -> bool:
    expected_rapidapi = os.getenv("JOTRIX_RAPIDAPI_SECRET", "").strip()
    allowed_keys_raw = os.getenv("JOTRIX_API_KEYS", "").strip()
    allowed_keys = {k.strip() for k in allowed_keys_raw.split(",") if k.strip()}

    auth_header = (request.headers.get("authorization") or "").strip()
    bearer_token = ""
    if auth_header.lower().startswith("bearer "):
        bearer_token = auth_header[7:].strip()

    api_key = (request.headers.get("x-api-key") or bearer_token).strip()
    rapidapi_secret = (request.headers.get("x-rapidapi-proxy-secret") or "").strip()

    if expected_rapidapi and rapidapi_secret == expected_rapidapi:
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


@router.get("/mcp")
async def mcp_get(request: Request) -> Response:
    accept = (request.headers.get("accept") or "").lower()
    if "text/event-stream" in accept:
        # Per MCP Streamable HTTP 2025-03-26 spec: stateless servers return 405 for SSE GET streams
        return Response(status_code=405)
    return JSONResponse(
        {
            "protocol": "MCP Streamable HTTP",
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": SERVER_INFO,
            "endpoint": "POST /mcp",
            "tools": [t["name"] for t in MCP_TOOLS],
            "hosted_apify_actor": "https://apify.com/jotrix/website-compliance-auditor",
        }
    )


@router.post("/mcp")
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

    # Notifications have no id and expect 202 Accepted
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
                    "JOTRIX Website Compliance & GDPR Auditor MCP Server. "
                    "Use audit_website_compliance or audit_websites_batch to inspect GDPR banners, "
                    "pre-consent tracking pixels, legal pages, SSL certificates, and HTTP security headers. "
                    "For unlimited bulk usage (1,000+ domains), use https://apify.com/jotrix/website-compliance-auditor "
                    "or subscribe on RapidAPI."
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

        if tool_name not in ("audit_website_compliance", "audit_websites_batch"):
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
                                            "apify_store": "https://apify.com/jotrix/website-compliance-auditor",
                                            "rapidapi": "Search 'Website Compliance, GDPR & Pixel Auditor' on RapidAPI",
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
            mode: AuditMode = "deep" if arguments.get("mode") == "deep" else "fast"
            verify_links = bool(arguments.get("verify_legal_links", True))
            results = await audit_domains_batch(
                urls=[url],
                mode=mode,
                verify_legal_links=verify_links,
                concurrency=1,
            )
            data: Any = results[0].model_dump()
            if not authed:
                data["_jotrix_tier"] = {
                    "tier": "free_sandbox",
                    "free_calls_remaining_this_hour": remaining_free,
                    "bulk_hosted_url": "https://apify.com/jotrix/website-compliance-auditor",
                }
            return _jsonrpc_ok(
                req_id,
                {"content": [{"type": "text", "text": json.dumps(data, indent=2)}], "isError": False},
            )

        # audit_websites_batch
        raw_urls = arguments.get("urls") or []
        if not isinstance(raw_urls, list) or not raw_urls:
            return _jsonrpc_error(req_id, -32602, "Missing required argument: urls (non-empty list)")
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
        payload: dict[str, Any] = {
            "count": len(results),
            "results": [r.model_dump() for r in results],
        }
        if not authed:
            payload["_jotrix_tier"] = {
                "tier": "free_sandbox",
                "max_urls_per_free_batch": 3,
                "free_calls_remaining_this_hour": remaining_free,
                "bulk_hosted_url": "https://apify.com/jotrix/website-compliance-auditor",
            }
        return _jsonrpc_ok(
            req_id,
            {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "isError": False},
        )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")
