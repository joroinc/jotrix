"""Live telemetry collector pulling Apify Store Actor metrics and Render API Gateway health."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

PRODUCTS: list[dict[str, str]] = [
    {
        "id": "01_website_auditor",
        "code": "01",
        "name": "Website Compliance, GDPR & Pixel Auditor",
        "apify_slug": "website-compliance-auditor",
        "apify_pricing": "$5.00 / 1,000 audits",
        "rapidapi_pricing": "$19 / $59 / $149 mo",
        "gateway_bucket": "01_website_auditor",
    },
    {
        "id": "02_eu_company_kyb",
        "code": "02",
        "name": "EU Company Registry, VIES VAT & KYB Enricher",
        "apify_slug": "eu-company-kyb-enricher",
        "apify_pricing": "$10.00 / 1,000 checks",
        "rapidapi_pricing": "$29 / $79 / $199 mo",
        "gateway_bucket": "02_eu_company_kyb",
    },
    {
        "id": "03_eu_tenders",
        "code": "03",
        "name": "EU Public Tenders & Contract Award Signals",
        "apify_slug": "eu-public-tenders-awards-api",
        "apify_pricing": "$5.00 / 1,000 records",
        "rapidapi_pricing": "$29 / $79 mo",
        "gateway_bucket": "03_eu_tenders",
    },
]


async def _fetch_apify_actor(
    client: httpx.AsyncClient,
    username: str,
    product: dict[str, str],
    apify_token: str,
) -> dict[str, Any]:
    slug = product["apify_slug"]
    actor_id = f"{username}~{slug}"
    url = f"https://api.apify.com/v2/acts/{actor_id}"
    headers = {"Authorization": f"Bearer {apify_token}"} if apify_token else {}

    result: dict[str, Any] = {
        **product,
        "apify_url": f"https://apify.com/{username}/{slug}",
        "apify_live": False,
        "is_public": False,
        "total_users": 0,
        "monthly_active_users": 0,
        "bookmarks": 0,
        "total_runs": 0,
        "runs_last_30d": 0,
        "success_rate": None,
        "last_run_at": None,
        "modified_at": None,
        "error": None,
    }

    try:
        resp = await client.get(url, headers=headers, timeout=12.0)
        if resp.status_code == 200:
            data = resp.json().get("data") or {}
            stats = data.get("stats") or {}
            last_30 = stats.get("publicActorRunStats30Days") or {}
            total_30 = int(last_30.get("TOTAL") or 0)
            succeeded_30 = int(last_30.get("SUCCEEDED") or 0)

            result["apify_live"] = True
            result["is_public"] = bool(data.get("isPublic"))
            result["total_users"] = int(stats.get("totalUsers") or 0)
            result["monthly_active_users"] = int(
                stats.get("totalUsers30Days") or stats.get("totalUsers7Days") or 0
            )
            result["bookmarks"] = int(stats.get("bookmarkCount") or 0)
            result["total_runs"] = int(stats.get("totalRuns") or 0)
            result["runs_last_30d"] = total_30
            result["success_rate"] = (
                round((succeeded_30 / total_30) * 100.0, 1) if total_30 > 0 else None
            )
            result["last_run_at"] = stats.get("lastRunStartedAt")
            result["modified_at"] = data.get("modifiedAt")
        else:
            # Fallback: check public Store page status when no token is provided
            store_resp = await client.get(result["apify_url"], timeout=10.0)
            result["apify_live"] = store_resp.status_code == 200
            result["is_public"] = store_resp.status_code == 200
            if not apify_token:
                result["error"] = "Add Apify API Token in Settings for live user & run metrics"
            else:
                result["error"] = f"Apify API HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        result["error"] = str(exc)

    return result


async def _fetch_gateway_health(client: httpx.AsyncClient, base_url: str) -> dict[str, Any]:
    clean_base = base_url.rstrip("/")
    t0 = time.perf_counter()
    info: dict[str, Any] = {
        "base_url": clean_base,
        "ok": False,
        "latency_ms": 0,
        "version": None,
        "booted_at": None,
        "requests_since_boot": {},
        "errors_since_boot": {},
        "mcp_ok": False,
        "mcp_tools_count": 0,
        "mcp_tools": [],
        "error": None,
    }

    try:
        h_resp = await client.get(f"{clean_base}/health", timeout=35.0)
        info["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        if h_resp.status_code == 200:
            hd = h_resp.json()
            info["ok"] = hd.get("status") == "ok"
            info["version"] = hd.get("version")
            info["booted_at"] = hd.get("booted_at")
            info["requests_since_boot"] = hd.get("requests_since_boot") or {}
            info["errors_since_boot"] = hd.get("errors_since_boot") or {}
        else:
            info["error"] = f"Health HTTP {h_resp.status_code}"
    except httpx.HTTPError as exc:
        info["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        info["error"] = str(exc)

    if info["ok"]:
        try:
            m_resp = await client.post(
                f"{clean_base}/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                timeout=12.0,
            )
            if m_resp.status_code == 200:
                tools = (m_resp.json().get("result") or {}).get("tools") or []
                info["mcp_ok"] = True
                info["mcp_tools_count"] = len(tools)
                info["mcp_tools"] = [t.get("name") for t in tools if t.get("name")]
        except (httpx.HTTPError, ValueError):
            pass

    return info


async def collect_all_metrics(settings: dict[str, str]) -> dict[str, Any]:
    username = (settings.get("apify_username") or "jotrix").strip()
    token = (settings.get("apify_token") or "").strip()
    render_url = (settings.get("render_base_url") or "https://jotrix-api.onrender.com").strip()

    async with httpx.AsyncClient(
        follow_redirects=True,
        headers={"User-Agent": "JOTRIX-Cockpit/1.0"},
    ) as client:
        actor_tasks = [
            _fetch_apify_actor(client, username, prod, token) for prod in PRODUCTS
        ]
        gateway_task = _fetch_gateway_health(client, render_url)

        results = await asyncio.gather(*actor_tasks, gateway_task)

    products_data = list(results[:-1])
    gateway_data = results[-1]

    # Attach gateway request counts per product
    req_map = gateway_data.get("requests_since_boot") or {}
    for p in products_data:
        p["gateway_requests"] = int(req_map.get(p["gateway_bucket"]) or 0)

    totals = {
        "live_actors": sum(1 for p in products_data if p["apify_live"]),
        "total_users": sum(p["total_users"] for p in products_data),
        "monthly_active_users": sum(p["monthly_active_users"] for p in products_data),
        "bookmarks": sum(p["bookmarks"] for p in products_data),
        "total_runs": sum(p["total_runs"] for p in products_data),
        "runs_last_30d": sum(p["runs_last_30d"] for p in products_data),
        "apify_revenue_usd": 0.0,
    }

    return {
        "products": products_data,
        "gateway": gateway_data,
        "totals": totals,
        "has_apify_token": bool(token),
    }
