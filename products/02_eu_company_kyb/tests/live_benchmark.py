"""Live European registry + VIES + GLEIF + OFAC Sanctions benchmark for JOTRIX Product #2."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

PRODUCT_ROOT = Path(__file__).resolve().parents[1]
if str(PRODUCT_ROOT) not in sys.path:
    sys.path.insert(0, str(PRODUCT_ROOT))

from src.engine import verify_companies_batch  # noqa: E402
from src.models import CompanyLookupItem  # noqa: E402

TEST_COMPANIES = [
    CompanyLookupItem(query="Equinor", country_code="NO"),
    CompanyLookupItem(query="Nokia Oyj", country_code="FI"),
    CompanyLookupItem(query="Renault", country_code="FR"),
    CompanyLookupItem(query="Siemens AG", country_code="DE"),
    CompanyLookupItem(query="ASML Holding", country_code="NL"),
    CompanyLookupItem(query="Aerocaribbean Airlines"),  # Known OFAC SDN entity to prove live sanctions catch!
]


async def run() -> None:
    t0 = time.perf_counter()
    results = await verify_companies_batch(
        companies=TEST_COMPANIES,
        check_sanctions=True,
        check_vies=True,
        concurrency=6,
    )
    total_ms = int((time.perf_counter() - t0) * 1000)

    print(f"\n=== JOTRIX EU KYB Live Benchmark ({len(results)} companies in {total_ms} ms total) ===\n")
    header = (
        f"{'LEGAL NAME':<28} {'CC':<4} {'STATUS':<10} {'SCORE':<6} {'RISK':<9} "
        f"{'VIES':<17} {'SANC':<5} {'SOURCES':<26} {'MS':<5}"
    )
    print(header)
    print("-" * len(header))

    for r in results:
        name = (r.legal_name or r.query)[:27]
        cc = r.country_code or "-"
        srcs = ",".join(r.sources_used)[:25] or "-"
        sanc = "HIT!" if r.sanctions_hit else "OK"
        print(
            f"{name:<28} {cc:<4} {r.entity_status:<10} {r.kyb_trust_score:<6} "
            f"{r.risk_level:<9} {r.vies_status:<17} {sanc:<5} {srcs:<26} {r.duration_ms:<5}"
        )

    out_file = PRODUCT_ROOT / "tests" / "sample_kyb_benchmark.json"
    out_file.write_text(
        json.dumps([r.model_dump() for r in results], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nSaved full JSON to: {out_file}")
    print("\nKYB Summaries:")
    for r in results:
        print(f"  - {r.kyb_summary}")


if __name__ == "__main__":
    asyncio.run(run())
