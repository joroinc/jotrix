"""Multi-portal European Public Tenders & Contract Award Signals orchestration engine."""

from __future__ import annotations

import asyncio
import time

import httpx

from .models import NoticeFilterMode, PortalSource, TenderNotice, TenderSearchResponse
from .portals import fetch_ch_simap, fetch_eu_ted, fetch_fr_boamp, fetch_uk_fts

ALL_SOURCES: list[PortalSource] = ["EU_TED", "UK_FTS", "FR_BOAMP", "CH_SIMAP"]

DEFAULT_HEADERS = {
    "User-Agent": "JOTRIX-EU-Tenders/1.0 (+https://github.com/joroinc/jotrix)",
    "Accept": "application/json",
}


def _select_sources(
    requested_sources: list[PortalSource] | None,
    country_code: str | None,
) -> list[PortalSource]:
    sources = list(dict.fromkeys(requested_sources or ALL_SOURCES))
    if not country_code:
        return sources

    cc = country_code.strip().upper()
    if cc in ("GB", "UK"):
        return [s for s in sources if s in ("UK_FTS", "EU_TED")] or ["UK_FTS"]
    if cc == "CH":
        return [s for s in sources if s in ("CH_SIMAP", "EU_TED")] or ["CH_SIMAP"]
    if cc == "FR":
        return [s for s in sources if s in ("FR_BOAMP", "EU_TED")] or ["FR_BOAMP", "EU_TED"]
    # For other EU/EEA countries (DE, NL, ES, IT, PL, BG, SE, NO, etc.), EU TED covers them natively
    return ["EU_TED"]


async def search_european_tenders(
    query: str | None = None,
    sources: list[PortalSource] | None = None,
    country_code: str | None = None,
    cpv_prefix: str | None = None,
    notice_mode: NoticeFilterMode = "all",
    days_back: int = 14,
    max_results: int = 30,
) -> TenderSearchResponse:
    started = time.perf_counter()
    active_sources = _select_sources(sources, country_code)
    per_source_limit = max(5, min(50, (max_results // max(1, len(active_sources))) + 5))

    async with httpx.AsyncClient(headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        tasks: list[tuple[PortalSource, asyncio.Task[list[TenderNotice]]]] = []

        for src in active_sources:
            if src == "EU_TED":
                t = asyncio.create_task(
                    fetch_eu_ted(
                        client=client,
                        query=query,
                        country_code=country_code,
                        cpv_prefix=cpv_prefix,
                        notice_mode=notice_mode,
                        days_back=days_back,
                        limit=per_source_limit,
                    )
                )
            elif src == "UK_FTS":
                t = asyncio.create_task(
                    fetch_uk_fts(
                        client=client,
                        query=query,
                        cpv_prefix=cpv_prefix,
                        notice_mode=notice_mode,
                        days_back=days_back,
                        limit=per_source_limit,
                    )
                )
            elif src == "FR_BOAMP":
                t = asyncio.create_task(
                    fetch_fr_boamp(
                        client=client,
                        query=query,
                        notice_mode=notice_mode,
                        days_back=days_back,
                        limit=per_source_limit,
                    )
                )
            else:  # CH_SIMAP
                t = asyncio.create_task(
                    fetch_ch_simap(
                        client=client,
                        query=query,
                        cpv_prefix=cpv_prefix,
                        notice_mode=notice_mode,
                        limit=per_source_limit,
                    )
                )
            tasks.append((src, t))

        all_notices: list[TenderNotice] = []
        source_counts: dict[str, int] = {}

        for src, task in tasks:
            try:
                rows = await task
            except Exception:
                rows = []
            source_counts[src] = len(rows)
            all_notices.extend(rows)

    # Deduplicate by (source, notice_id) and sort newest first
    seen: set[tuple[str, str]] = set()
    deduped: list[TenderNotice] = []
    for n in all_notices:
        key = (n.source, n.notice_id)
        if key not in seen:
            seen.add(key)
            deduped.append(n)

    deduped.sort(key=lambda n: n.publication_date or "", reverse=True)
    final_notices = deduped[: max(1, min(max_results, 200))]

    return TenderSearchResponse(
        query=query,
        notice_mode=notice_mode,
        sources_queried=active_sources,
        total_returned=len(final_notices),
        duration_ms=int((time.perf_counter() - started) * 1000),
        source_counts=source_counts,
        notices=final_notices,
    )
