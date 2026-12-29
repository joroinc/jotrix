"""Live 4-portal pan-European procurement benchmark (EU TED, UK FTS, FR BOAMP, CH Simap)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

PRODUCT_ROOT = Path(__file__).resolve().parents[1]
if str(PRODUCT_ROOT) not in sys.path:
    sys.path.insert(0, str(PRODUCT_ROOT))

from src.engine import search_european_tenders  # noqa: E402


async def run() -> None:
    resp = await search_european_tenders(
        query="software",
        notice_mode="all",
        days_back=21,
        max_results=16,
    )
    print(
        f"\n=== JOTRIX EU Tenders Live Benchmark (all 4 portals in {resp.duration_ms} ms) ===\n"
        f"Source counts: {resp.source_counts} | Returned: {resp.total_returned}\n"
    )
    header = f"{'PORTAL':<10} {'KIND':<15} {'CC':<4} {'DATE':<11} {'BUYER':<26} {'TITLE':<42}"
    print(header)
    print("-" * len(header))
    for n in resp.notices:
        print(
            f"{n.source:<10} {n.notice_kind:<15} {(n.country_code or '-'):<4} "
            f"{(n.publication_date or '-'):<11} {(n.buyer_name or '-')[:25]:<26} {n.title[:41]:<42}"
        )

    # Also test Award Signals mode specifically!
    awards = await search_european_tenders(
        query=None,
        notice_mode="award_signals",
        days_back=14,
        max_results=8,
    )
    print(
        f"\n=== Award Signals Mode ({awards.duration_ms} ms) | Source counts: {awards.source_counts} ==="
    )
    for n in awards.notices[:5]:
        print(f"  - {n.summary}")

    out_file = PRODUCT_ROOT / "tests" / "sample_tenders_benchmark.json"
    out_file.write_text(
        json.dumps(resp.model_dump(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nSaved full JSON to: {out_file}")


if __name__ == "__main__":
    asyncio.run(run())
