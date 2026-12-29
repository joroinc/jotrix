"""Model Context Protocol (MCP) server for AI Agents (Claude, Cursor, LangChain, Smithery, Glama)."""

from __future__ import annotations

import os
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer  # mcp >= 2.x
except ImportError:
    from mcp.server.fastmcp import FastMCP as _MCPServer  # type: ignore[no-redef]

from .engine import audit_domains_batch
from .models import AuditMode

mcp = _MCPServer(
    "JOTRIX Website Compliance Auditor",
    instructions=(
        "Audit any public website or list of domains for GDPR cookie consent banners/CMPs, "
        "pre-consent tracking pixels (Meta, GA4, TikTok, LinkedIn, Hotjar, Clarity), privacy & "
        "imprint legal pages, SSL certificates, HTTP security headers, and tech stack."
    ),
)


@mcp.tool()
async def audit_website_compliance(
    url: str,
    mode: AuditMode = "fast",
    verify_legal_links: bool = True,
) -> dict[str, Any]:
    """Audit a single website for GDPR compliance, pre-consent tracking pixels, legal pages, SSL & security headers.

    Args:
        url: Domain or full URL to audit (e.g. "example.com" or "https://example.com").
        mode: "fast" (lightweight HTTP-first, recommended) or "deep" (Playwright browser if available).
        verify_legal_links: Whether to verify that the Privacy Policy link returns HTTP 200.
    """
    results = await audit_domains_batch(
        urls=[url],
        mode=mode,
        verify_legal_links=verify_legal_links,
        concurrency=1,
    )
    return results[0].model_dump()


@mcp.tool()
async def audit_websites_batch(
    urls: list[str],
    mode: AuditMode = "fast",
    concurrency: int = 5,
    include_issues: bool = True,
) -> list[dict[str, Any]]:
    """Audit up to 50 websites concurrently for GDPR/privacy compliance, pre-consent pixels, and security headers.

    Args:
        urls: List of domains or URLs (max 50 per MCP tool call).
        mode: "fast" or "deep".
        concurrency: Parallel requests (1-15).
        include_issues: Include detailed issue list (set False for ultra-compact token output).
    """
    capped = urls[:50]
    results = await audit_domains_batch(
        urls=capped,
        mode=mode,
        verify_legal_links=True,
        concurrency=max(1, min(concurrency, 15)),
        include_issues=include_issues,
    )
    return [r.model_dump() for r in results]


if __name__ == "__main__":
    transport = os.getenv("JOTRIX_MCP_TRANSPORT", "stdio").strip().lower()
    if transport in ("streamable-http", "http"):
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
