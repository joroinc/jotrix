"""Apify Actor entry point with Pay-Per-Event (PPE) billing and budget guardrails."""

from __future__ import annotations

import asyncio
from typing import Any

from apify import Actor

from .engine import audit_domains_batch
from .models import AuditMode
from .url_utils import normalize_target_url


def _extract_urls(actor_input: dict[str, Any]) -> list[str]:
    urls: list[str] = []

    raw_urls = actor_input.get("urls") or []
    for item in raw_urls:
        if isinstance(item, str) and item.strip():
            urls.append(item.strip())
        elif isinstance(item, dict) and isinstance(item.get("url"), str) and item["url"].strip():
            urls.append(item["url"].strip())

    raw_domains_text = actor_input.get("domainsText") or ""
    if isinstance(raw_domains_text, str) and raw_domains_text.strip():
        for line in raw_domains_text.replace(",", "\n").splitlines():
            cleaned = line.strip()
            if cleaned:
                urls.append(cleaned)

    # Deduplicate by normalized URL so "https://stripe.com" and "stripe.com" never double-charge
    seen: set[str] = set()
    deduped: list[str] = []
    for raw in urls:
        try:
            key, _ = normalize_target_url(raw)
        except ValueError:
            key = raw.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(raw)
    return deduped


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}

        urls = _extract_urls(actor_input)
        if not urls:
            Actor.log.warning("No URLs or domains provided in input. Exiting.")
            return

        mode: AuditMode = actor_input.get("mode", "fast")
        if mode not in ("fast", "deep"):
            mode = "fast"

        verify_legal_links = bool(actor_input.get("verifyLegalLinks", True))
        concurrency = max(1, min(int(actor_input.get("concurrency", 8)), 25))
        timeout_seconds = max(3.0, min(float(actor_input.get("timeoutSeconds", 15.0)), 45.0))
        include_issues = bool(actor_input.get("includeIssues", True))
        max_domains = int(actor_input.get("maxDomains", 500))
        urls = urls[: max(1, min(max_domains, 10000))]

        event_name = "domain-deep-audit" if mode == "deep" else "domain-fast-audit"
        Actor.log.info(
            f"JOTRIX Website Compliance Auditor starting: {len(urls)} domain(s) | mode={mode} | concurrency={concurrency}"
        )

        # Process in chunks so user PPE budget limits stop execution early without wasting compute
        chunk_size = max(concurrency, 10)
        processed = 0
        succeeded = 0

        for idx in range(0, len(urls), chunk_size):
            batch = urls[idx : idx + chunk_size]
            results = await audit_domains_batch(
                urls=batch,
                mode=mode,
                verify_legal_links=verify_legal_links,
                concurrency=concurrency,
                timeout_seconds=timeout_seconds,
                include_issues=include_issues,
            )

            budget_exhausted = False
            for res in results:
                payload = res.model_dump()
                processed += 1
                if res.success:
                    succeeded += 1

                # Charge PPE only for successfully audited domains (fair & high-trust pricing!)
                if res.success:
                    try:
                        charge_res = await Actor.push_data(
                            payload,
                            event_name=event_name,
                        )
                        if charge_res is not None and getattr(
                            charge_res, "event_charge_limit_reached", False
                        ):
                            Actor.log.info(
                                "User Pay-Per-Event spending limit reached. Stopping cleanly."
                            )
                            budget_exhausted = True
                            break
                    except TypeError:
                        # Fallback for older apify SDK signatures or local runs without PPE config
                        await Actor.push_data(payload)
                        try:
                            charge_res = await Actor.charge(event_name=event_name)
                            if getattr(charge_res, "event_charge_limit_reached", False):
                                budget_exhausted = True
                                break
                        except Exception:
                            pass
                else:
                    await Actor.push_data(payload)

            if budget_exhausted:
                break

        Actor.log.info(
            f"JOTRIX audit complete: processed={processed}, succeeded={succeeded}, failed={processed - succeeded}"
        )


if __name__ == "__main__":
    asyncio.run(main())
