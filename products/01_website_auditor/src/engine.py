"""Core async auditing engine for JOTRIX Website Compliance, GDPR, Pixel & Security Auditor."""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from .detectors import (
    analyze_consent,
    analyze_legal_pages,
    analyze_security_headers,
    analyze_tech_stack,
    analyze_trackers,
)
from .models import AuditMode, DomainAuditResult
from .scoring import evaluate_compliance
from .ssl_checker import check_ssl
from .url_utils import assert_public_hostname, normalize_target_url

MAX_HTML_BYTES = 2 * 1024 * 1024  # 2 MB cap for memory safety & speed

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}


def _extract_cookie_names_from_response(response: httpx.Response) -> list[str]:
    """Collect all Set-Cookie names across redirect chain + final response."""
    names: list[str] = []
    responses = list(response.history) + [response]
    for resp in responses:
        for raw_cookie in resp.headers.get_list("set-cookie"):
            cookie_part = raw_cookie.split(";", 1)[0].strip()
            if "=" in cookie_part:
                name = cookie_part.split("=", 1)[0].strip()
                if name:
                    names.append(name)
    return sorted(set(names))


async def _verify_url_alive(client: httpx.AsyncClient, url: str, timeout: float = 6.0) -> bool:
    """Verify a legal page URL does not 404/500 without downloading full body."""
    try:
        resp = await client.head(url, timeout=timeout, follow_redirects=True)
        if resp.status_code < 400:
            return True
        # Some sites reject HEAD (405/403) while serving GET 200
        if resp.status_code in (403, 405):
            async with client.stream("GET", url, timeout=timeout, follow_redirects=True) as get_resp:
                return get_resp.status_code < 400
        return False
    except httpx.HTTPError:
        return False


async def _deep_browser_observe(url: str, timeout_seconds: float) -> tuple[str | None, list[str], list[str]]:
    """Optional Playwright deep pre-consent observer (returns rendered HTML, network URLs, cookie names).

    Requires playwright to be installed (available in deep Docker build or local optional install).
    """
    try:
        from playwright.async_api import async_playwright  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Deep browser mode requires playwright. Install with: pip install playwright && playwright install chromium"
        ) from exc

    network_urls: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=DEFAULT_HEADERS["User-Agent"],
            locale="en-US",
        )
        page = await context.new_page()
        page.on("request", lambda req: network_urls.append(req.url))

        try:
            await page.goto(
                url,
                wait_until="networkidle",
                timeout=int(timeout_seconds * 1000),
            )
        except Exception:
            # Even if networkidle times out on heavy sites, capture what fired so far
            pass

        await page.wait_for_timeout(1500)
        rendered_html = await page.content()
        cookies = await context.cookies()
        cookie_names = sorted({c["name"] for c in cookies if c.get("name")})
        await browser.close()

    return rendered_html, network_urls, cookie_names


async def audit_single_domain(
    raw_url: str,
    client: httpx.AsyncClient,
    mode: AuditMode = "fast",
    verify_legal_links: bool = True,
    timeout_seconds: float = 15.0,
    include_issues: bool = True,
) -> DomainAuditResult:
    started = time.perf_counter()

    try:
        canonical_url, hostname = normalize_target_url(raw_url)
    except ValueError as exc:
        return DomainAuditResult(
            domain=raw_url.strip(),
            input_url=raw_url,
            audit_mode=mode,
            duration_ms=int((time.perf_counter() - started) * 1000),
            success=False,
            error=str(exc),
        )

    # SSRF protection before making any outbound connection
    try:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, assert_public_hostname, hostname)
    except ValueError as exc:
        return DomainAuditResult(
            domain=hostname,
            input_url=raw_url,
            audit_mode=mode,
            duration_ms=int((time.perf_counter() - started) * 1000),
            success=False,
            error=str(exc),
        )

    # Run SSL check concurrently with HTTP fetch
    ssl_task = asyncio.create_task(check_ssl(hostname, timeout=min(6.0, timeout_seconds)))

    response: httpx.Response | None = None
    html = ""
    fetch_error: str | None = None

    try:
        async with client.stream(
            "GET",
            canonical_url,
            timeout=timeout_seconds,
            follow_redirects=True,
        ) as stream_resp:
            chunks: list[bytes] = []
            total = 0
            async for chunk in stream_resp.aiter_bytes():
                chunks.append(chunk)
                total += len(chunk)
                if total >= MAX_HTML_BYTES:
                    break
            raw_bytes = b"".join(chunks)
            encoding = stream_resp.encoding or "utf-8"
            html = raw_bytes.decode(encoding, errors="replace")
            response = stream_resp
    except httpx.HTTPError as exc:
        # Fallback to http:// if https:// handshake/connection failed outright
        if canonical_url.startswith("https://"):
            fallback_url = "http://" + canonical_url[len("https://") :]
            try:
                async with client.stream(
                    "GET",
                    fallback_url,
                    timeout=timeout_seconds,
                    follow_redirects=True,
                ) as stream_resp:
                    chunks = []
                    total = 0
                    async for chunk in stream_resp.aiter_bytes():
                        chunks.append(chunk)
                        total += len(chunk)
                        if total >= MAX_HTML_BYTES:
                            break
                    raw_bytes = b"".join(chunks)
                    html = raw_bytes.decode(stream_resp.encoding or "utf-8", errors="replace")
                    response = stream_resp
            except httpx.HTTPError as exc2:
                fetch_error = f"HTTP request failed: {exc2}"
        else:
            fetch_error = f"HTTP request failed: {exc}"

    ssl_info = await ssl_task

    if response is None:
        return DomainAuditResult(
            domain=hostname,
            input_url=raw_url,
            audit_mode=mode,
            duration_ms=int((time.perf_counter() - started) * 1000),
            success=False,
            error=fetch_error or "Failed to fetch website.",
            ssl=ssl_info,
        )

    final_url = str(response.url)
    final_host = (urlparse(final_url).hostname or hostname).lower()
    headers_dict = dict(response.headers)
    cookie_names = _extract_cookie_names_from_response(response)
    observed_network_urls: list[str] | None = None

    # Optional Deep Browser Mode (real Chromium network + cookie observation)
    effective_mode: AuditMode = mode
    if mode == "deep":
        try:
            rendered_html, observed_network_urls, browser_cookies = await _deep_browser_observe(
                final_url, timeout_seconds=timeout_seconds
            )
            if rendered_html:
                html = rendered_html
            cookie_names = sorted(set(cookie_names + browser_cookies))
        except RuntimeError:
            # Graceful fallback to fast mode if playwright is not available in this runtime
            effective_mode = "fast"

    # Parse HTML with lxml (fast C parser) with fallback to html.parser
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")

    security_headers = analyze_security_headers(headers_dict)
    consent = analyze_consent(html, soup)
    trackers = analyze_trackers(
        html=html,
        soup=soup,
        cookie_names=cookie_names,
        consent_info=consent,
        observed_network_urls=observed_network_urls,
    )
    legal_pages = analyze_legal_pages(html, soup, final_url)
    tech_stack = analyze_tech_stack(html, headers_dict)

    privacy_url_broken = False
    if verify_legal_links and legal_pages.urls.get("privacy_policy"):
        alive = await _verify_url_alive(client, legal_pages.urls["privacy_policy"])
        privacy_url_broken = not alive

    score, risk_level, issues, flags, outreach_hook = evaluate_compliance(
        domain=final_host,
        ssl_info=ssl_info,
        security_headers=security_headers,
        legal_pages=legal_pages,
        consent=consent,
        trackers=trackers,
        privacy_url_broken=privacy_url_broken,
    )

    pre_consent_tracker_names = [t.name for t in trackers if t.loaded_before_consent]
    pre_consent_cookie_names = sorted({c for t in trackers for c in t.pre_consent_cookies})

    return DomainAuditResult(
        domain=final_host,
        input_url=raw_url,
        final_url=final_url,
        http_status=response.status_code,
        audit_mode=effective_mode,
        duration_ms=int((time.perf_counter() - started) * 1000),
        success=True,
        compliance_score=score,
        risk_level=risk_level,
        security_grade=security_headers.grade,
        cmp_detected=consent.cmp_detected,
        trackers_detected=[t.name for t in trackers],
        pre_consent_trackers=pre_consent_tracker_names,
        pre_consent_cookies=pre_consent_cookie_names,
        tech_stack=tech_stack,
        outreach_hook=outreach_hook,
        flags=flags,
        ssl=ssl_info,
        security_headers=security_headers,
        legal_pages=legal_pages,
        consent=consent,
        tracker_details=trackers,
        issues=issues if include_issues else [],
    )


async def audit_domains_batch(
    urls: list[str],
    mode: AuditMode = "fast",
    verify_legal_links: bool = True,
    concurrency: int = 8,
    timeout_seconds: float = 15.0,
    include_issues: bool = True,
) -> list[DomainAuditResult]:
    semaphore = asyncio.Semaphore(max(1, min(concurrency, 25)))
    limits = httpx.Limits(max_connections=concurrency * 2, max_keepalive_connections=concurrency)

    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        limits=limits,
        verify=True,
    ) as client:

        async def _worker(u: str) -> DomainAuditResult:
            async with semaphore:
                return await audit_single_domain(
                    raw_url=u,
                    client=client,
                    mode=mode,
                    verify_legal_links=verify_legal_links,
                    timeout_seconds=timeout_seconds,
                    include_issues=include_issues,
                )

        return await asyncio.gather(*(_worker(u) for u in urls))
