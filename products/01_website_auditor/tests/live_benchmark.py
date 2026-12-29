"""Live benchmark of JOTRIX Website Compliance Auditor across 12 diverse real websites."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

PRODUCT_ROOT = Path(__file__).resolve().parents[1]
if str(PRODUCT_ROOT) not in sys.path:
    sys.path.insert(0, str(PRODUCT_ROOT))

from src.engine import audit_domains_batch  # noqa: E402

TEST_DOMAINS = [
    "stripe.com",
    "shopify.com",
    "plausible.io",
    "hubspot.com",
    "webflow.com",
    "heise.de",
    "spiegel.de",
    "bbc.co.uk",
    "wordpress.org",
    "apify.com",
    "n8n.io",
    "example.com",
]


async def run() -> None:
    t0 = time.perf_counter()
    results = await audit_domains_batch(
        urls=TEST_DOMAINS,
        mode="fast",
        verify_legal_links=True,
        concurrency=8,
        timeout_seconds=15.0,
    )
    total_ms = int((time.perf_counter() - t0) * 1000)

    print(f"\n=== JOTRIX Live Benchmark ({len(results)} domains in {total_ms} ms total) ===\n")
    header = (
        f"{'DOMAIN':<18} {'OK':<4} {'SCORE':<6} {'RISK':<9} {'SEC':<4} "
        f"{'CMP':<20} {'PRE-CONSENT TRACKERS':<30} {'MS':<6}"
    )
    print(header)
    print("-" * len(header))

    for r in results:
        cmp_str = ", ".join(r.cmp_detected)[:18] if r.cmp_detected else ("Generic" if r.flags.has_cookie_banner else "-")
        pre_str = ", ".join(r.pre_consent_trackers)[:28] if r.pre_consent_trackers else "-"
        ok_str = "YES" if r.success else "ERR"
        print(
            f"{r.domain[:17]:<18} {ok_str:<4} {r.compliance_score:<6} {r.risk_level:<9} "
            f"{r.security_grade:<4} {cmp_str:<20} {pre_str:<30} {r.duration_ms:<6}"
        )

    # Save full sample JSON output for inspection & documentation
    out_file = PRODUCT_ROOT / "tests" / "sample_benchmark_output.json"
    out_file.write_text(
        json.dumps([r.model_dump() for r in results], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nSaved full JSON output to: {out_file}")
    print("\nSample B2B outreach hooks:")
    for r in results[:5]:
        print(f"  - {r.outreach_hook}")


if __name__ == "__main__":
    asyncio.run(run())
