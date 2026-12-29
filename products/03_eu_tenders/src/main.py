"""Apify Actor entry point for JOTRIX EU Public Tenders & Contract Award Signals."""

from __future__ import annotations

import asyncio

from apify import Actor

from .engine import ALL_SOURCES, search_european_tenders
from .models import NoticeFilterMode, PortalSource


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}

        query = (actor_input.get("query") or "").strip() or None
        country_code = (actor_input.get("countryCode") or "").strip() or None
        cpv_prefix = (actor_input.get("cpvCode") or "").strip() or None

        raw_mode = str(actor_input.get("noticeMode") or "all").strip().lower()
        notice_mode: NoticeFilterMode = (
            raw_mode if raw_mode in ("all", "open_tenders", "award_signals") else "all"  # type: ignore[assignment]
        )

        raw_sources = actor_input.get("sources") or ALL_SOURCES
        valid_sources: list[PortalSource] = [
            s for s in raw_sources if s in ("EU_TED", "UK_FTS", "FR_BOAMP", "CH_SIMAP")
        ] or list(ALL_SOURCES)

        days_back = max(1, min(int(actor_input.get("daysBack", 14)), 90))
        max_results = max(1, min(int(actor_input.get("maxResults", 30)), 200))

        Actor.log.info(
            f"JOTRIX EU Public Tenders starting: query={query!r} | mode={notice_mode} | "
            f"country={country_code} | sources={valid_sources} | days_back={days_back}"
        )

        resp = await search_european_tenders(
            query=query,
            sources=valid_sources,
            country_code=country_code,
            cpv_prefix=cpv_prefix,
            notice_mode=notice_mode,
            days_back=days_back,
            max_results=max_results,
        )

        event_name = "tender-record"
        pushed = 0
        for notice in resp.notices:
            await Actor.push_data(notice.model_dump(exclude_none=True))
            pushed += 1
            try:
                charge_res = await Actor.charge(event_name=event_name)
                if getattr(charge_res, "event_charge_limit_reached", False):
                    Actor.log.info("User PPE spending limit reached. Stopping cleanly.")
                    break
            except Exception as exc:
                Actor.log.warning(f"Charge skipped/error: {exc}")

        Actor.log.info(
            f"JOTRIX EU Tenders complete: pushed={pushed} | source_counts={resp.source_counts} | {resp.duration_ms} ms"
        )


if __name__ == "__main__":
    asyncio.run(main())
