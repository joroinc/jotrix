"""Apify Actor entry point for JOTRIX EU Company & KYB Compliance Enricher."""

from __future__ import annotations

import asyncio
from typing import Any

from apify import Actor

from .engine import verify_companies_batch
from .models import CompanyLookupItem


def _parse_inputs(actor_input: dict[str, Any]) -> list[CompanyLookupItem]:
    items: list[CompanyLookupItem] = []
    default_cc = (actor_input.get("defaultCountryCode") or "").strip() or None

    # 1. Structured companies list
    for raw in actor_input.get("companies") or []:
        if isinstance(raw, str) and raw.strip():
            items.append(CompanyLookupItem(query=raw.strip(), country_code=default_cc))
        elif isinstance(raw, dict):
            q = (raw.get("query") or raw.get("name") or "").strip() or None
            vat = (raw.get("vat_number") or raw.get("vat") or "").strip() or None
            cc = (raw.get("country_code") or raw.get("country") or default_cc or "").strip() or None
            if q or vat:
                items.append(CompanyLookupItem(query=q, vat_number=vat, country_code=cc))

    # 2. Bulk text area (one company name, LEI, or EU VAT number per line; supports "Name | CC" syntax)
    bulk = actor_input.get("companiesText") or ""
    if isinstance(bulk, str) and bulk.strip():
        for line in bulk.splitlines():
            cleaned = line.strip()
            if not cleaned:
                continue
            if "|" in cleaned:
                parts = [p.strip() for p in cleaned.split("|", 1)]
                items.append(
                    CompanyLookupItem(query=parts[0], country_code=parts[1] or default_cc)
                )
            else:
                items.append(CompanyLookupItem(query=cleaned, country_code=default_cc))

    # Deduplicate cleanly
    seen: set[tuple[str, str, str]] = set()
    deduped: list[CompanyLookupItem] = []
    for item in items:
        key = (
            (item.query or "").lower(),
            (item.vat_number or "").upper(),
            (item.country_code or "").upper(),
        )
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        items = _parse_inputs(actor_input)
        if not items:
            Actor.log.warning("No companies or EU VAT numbers provided. Exiting.")
            return

        check_sanctions = bool(actor_input.get("checkSanctions", True))
        check_vies = bool(actor_input.get("checkVies", True))
        concurrency = max(1, min(int(actor_input.get("concurrency", 6)), 15))
        max_companies = max(1, min(int(actor_input.get("maxCompanies", 200)), 5000))
        uk_api_key = (actor_input.get("ukCompaniesHouseApiKey") or "").strip() or None

        items = items[:max_companies]
        event_name = "company-kyb-check"

        Actor.log.info(
            f"JOTRIX EU Company & KYB Enricher starting: {len(items)} company(ies) | "
            f"vies={check_vies} | sanctions={check_sanctions}"
        )

        chunk_size = max(concurrency, 8)
        processed = 0
        succeeded = 0

        for idx in range(0, len(items), chunk_size):
            batch = items[idx : idx + chunk_size]
            results = await verify_companies_batch(
                companies=batch,
                check_sanctions=check_sanctions,
                check_vies=check_vies,
                concurrency=concurrency,
                uk_api_key=uk_api_key,
            )

            budget_exhausted = False
            for res in results:
                payload = res.model_dump()
                processed += 1
                if res.success:
                    succeeded += 1
                    try:
                        charge_res = await Actor.push_data(payload, event_name=event_name)
                        if charge_res is not None and getattr(
                            charge_res, "event_charge_limit_reached", False
                        ):
                            Actor.log.info("User PPE spending limit reached. Stopping cleanly.")
                            budget_exhausted = True
                            break
                    except TypeError:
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
            f"JOTRIX EU KYB complete: processed={processed}, succeeded={succeeded}, failed={processed - succeeded}"
        )


if __name__ == "__main__":
    asyncio.run(main())
