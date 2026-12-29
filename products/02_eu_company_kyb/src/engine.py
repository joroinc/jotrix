"""Core async KYB orchestration & trust-scoring engine for JOTRIX Product #2."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from .models import (
    AddressInfo,
    CompanyKYBResult,
    CompanyLookupItem,
    EntityStatus,
    KYBFlagSummary,
    KYBRiskFinding,
    KYBRiskLevel,
    OfficerInfo,
    SanctionsScreening,
    VATVerification,
)
from .registries import (
    check_eu_vies,
    lookup_finland_registry,
    lookup_france_registry,
    lookup_gleif_registry,
    lookup_norway_registry,
    lookup_uk_companies_house,
)
from .sanctions import SANCTIONS_INDEX
from .vat_utils import looks_like_eu_vat, normalize_country_code

DEFAULT_HEADERS = {
    "User-Agent": "JOTRIX-EU-KYB/1.0 (+https://github.com/joroinc/jotrix)",
    "Accept": "application/json",
}


def _score_kyb(
    legal_name: str | None,
    entity_status: EntityStatus,
    has_insolvency: bool,
    vat: VATVerification,
    has_lei: bool,
    sanctions: SanctionsScreening,
    sources_used: list[str],
    officers_count: int,
) -> tuple[int, KYBRiskLevel, list[KYBRiskFinding], str]:
    score = 50
    findings: list[KYBRiskFinding] = []
    entity_found = bool(legal_name and sources_used)

    if entity_found:
        score += 20
    else:
        score -= 25
        findings.append(
            KYBRiskFinding(
                code="ENTITY_NOT_FOUND",
                severity="high",
                title="Company not matched in connected official registries",
                detail="No active record was located across queried European national registries, VIES, or GLEIF.",
            )
        )

    if entity_status == "ACTIVE":
        score += 12
    elif entity_status == "INSOLVENCY" or has_insolvency:
        score -= 40
        findings.append(
            KYBRiskFinding(
                code="INSOLVENCY_OR_LIQUIDATION",
                severity="critical",
                title="Insolvency, bankruptcy, or liquidation flag detected",
                detail="Official registry indicates active bankruptcy, insolvency, or winding-up proceedings.",
            )
        )
    elif entity_status in ("DISSOLVED", "INACTIVE"):
        score -= 35
        findings.append(
            KYBRiskFinding(
                code="ENTITY_INACTIVE_OR_DISSOLVED",
                severity="critical",
                title=f"Company status is {entity_status}",
                detail="Entity is no longer active in the official commercial register.",
            )
        )

    if vat.vies_status == "VALID":
        score += 12
    elif vat.vies_status == "INVALID":
        score -= 20
        findings.append(
            KYBRiskFinding(
                code="INVALID_EU_VAT",
                severity="high",
                title="EU VAT number failed VIES verification",
                detail=vat.note or f"VAT {vat.vat_number} is not valid in the European Commission VIES database.",
            )
        )
    elif vat.vies_status == "FORMAT_INVALID":
        score -= 15
        findings.append(
            KYBRiskFinding(
                code="MALFORMED_EU_VAT",
                severity="medium",
                title="Invalid EU VAT syntax",
                detail=vat.note or f"VAT {vat.vat_number} does not conform to EU country format rules.",
            )
        )
    elif vat.vies_status == "MEMBER_STATE_BUSY":
        findings.append(
            KYBRiskFinding(
                code="VIES_TEMP_UNAVAILABLE",
                severity="info",
                title="National VIES tax service temporarily busy",
                detail=vat.note or "VAT syntax is valid, but the national VIES member state returned a transient throttle.",
            )
        )

    if has_lei:
        score += 8

    if officers_count > 0:
        score += 4

    if sanctions.hit:
        score = min(score, 10)
        matched = ", ".join(m.matched_name for m in sanctions.matches[:2])
        findings.append(
            KYBRiskFinding(
                code="SANCTIONS_MATCH",
                severity="critical",
                title="Potential sanctions list hit detected",
                detail=f"Matched official sanctions screening ({matched}). Manual compliance review required.",
            )
        )

    score = max(0, min(100, score))

    if sanctions.hit or entity_status in ("INSOLVENCY", "DISSOLVED") or score < 35:
        risk: KYBRiskLevel = "CRITICAL"
    elif score < 60 or vat.vies_status == "INVALID":
        risk = "HIGH"
    elif score < 80:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    display = legal_name or "Entity"
    parts: list[str] = [f"{display}: {entity_status}"]
    if vat.vies_status != "NOT_CHECKED":
        parts.append(f"VAT {vat.vies_status}")
    if has_lei:
        parts.append("LEI verified")
    if sanctions.checked:
        parts.append("SANCTIONS HIT" if sanctions.hit else "Sanctions clear")
    summary = f"{' | '.join(parts)} — KYB Trust Score {score}/100 ({risk} risk)."

    return score, risk, findings, summary


async def verify_single_company(
    item: CompanyLookupItem,
    client: httpx.AsyncClient,
    check_sanctions: bool = True,
    check_vies: bool = True,
    uk_api_key: str | None = None,
) -> CompanyKYBResult:
    started = time.perf_counter()

    raw_query = (item.query or "").strip()
    raw_vat = (item.vat_number or "").strip()
    cc = normalize_country_code(item.country_code)

    # Smart auto-detection: if user placed an EU VAT number directly into `query`
    if not raw_vat and raw_query and looks_like_eu_vat(raw_query):
        raw_vat = raw_query

    display_query = raw_query or raw_vat
    if not display_query:
        return CompanyKYBResult(
            query="",
            duration_ms=int((time.perf_counter() - started) * 1000),
            success=False,
            error="Provide at least a company name/registration number (`query`) or `vat_number`.",
        )

    vat_result = VATVerification()
    sources_used: list[str] = []

    # Step 1: If VAT provided, run VIES first (gives official name + country for registry enrichment!)
    if raw_vat and check_vies:
        vat_result = await check_eu_vies(raw_vat, client)
        if vat_result.country_code and not cc:
            cc = vat_result.country_code
        if vat_result.vies_status == "VALID":
            sources_used.append("EU_VIES")

    # Determine the best text query for national/GLEIF registries
    search_term = raw_query
    if (not search_term or looks_like_eu_vat(search_term)) and vat_result.registered_name:
        search_term = vat_result.registered_name
    elif looks_like_eu_vat(search_term):
        # Extract national registration portion for FR/FI/NO if VIES didn't return a name
        digits = "".join(ch for ch in raw_vat[2:] if ch.isdigit())
        if cc == "FR" and len(digits) >= 9:
            search_term = digits[-9:]
        elif cc == "FI" and len(digits) == 8:
            search_term = f"{digits[:7]}-{digits[7]}"

    # Step 2: Query official registries in parallel based on country
    registry_tasks: list[asyncio.Task[dict[str, Any] | None]] = []

    if search_term and not looks_like_eu_vat(search_term):
        if cc == "FR":
            registry_tasks.append(asyncio.create_task(lookup_france_registry(search_term, client)))
        elif cc == "NO":
            registry_tasks.append(asyncio.create_task(lookup_norway_registry(search_term, client)))
        elif cc == "FI":
            registry_tasks.append(asyncio.create_task(lookup_finland_registry(search_term, client)))
        elif cc == "GB":
            registry_tasks.append(
                asyncio.create_task(lookup_uk_companies_house(search_term, client, api_key=uk_api_key))
            )

        # Always check GLEIF (covers ALL of Europe: DE, NL, CH, ES, IT, PL, AT, BE, SE, BG, UK, etc.)
        registry_tasks.append(asyncio.create_task(lookup_gleif_registry(search_term, client, country_code=cc)))

    registry_hits = [r for r in (await asyncio.gather(*registry_tasks)) if r] if registry_tasks else []

    # Merge hits: National registry takes priority for local firmographics/officers; GLEIF fills LEI/BIC/cross-border
    primary: dict[str, Any] = {}
    gleif_hit: dict[str, Any] = {}
    for hit in registry_hits:
        src = hit["source"]
        sources_used.append(src)
        if src == "GLEIF_LEI":
            gleif_hit = hit
        elif not primary:
            primary = hit

    merged = primary or gleif_hit

    legal_name = (
        merged.get("legal_name")
        or gleif_hit.get("legal_name")
        or vat_result.registered_name
        or None
    )
    resolved_cc = (
        merged.get("country_code")
        or gleif_hit.get("country_code")
        or vat_result.country_code
        or cc
    )
    reg_number = merged.get("registration_number") or gleif_hit.get("registration_number")
    lei_code = gleif_hit.get("lei_code") or merged.get("lei_code")
    entity_status: EntityStatus = merged.get("entity_status") or gleif_hit.get("entity_status") or "UNKNOWN"
    if entity_status == "UNKNOWN" and vat_result.vies_status == "VALID":
        entity_status = "ACTIVE"

    has_insolvency = bool(merged.get("has_insolvency"))
    address: AddressInfo = merged.get("address") or gleif_hit.get("address") or AddressInfo()
    if not address.full_address and vat_result.registered_address:
        address = AddressInfo(full_address=vat_result.registered_address, country_code=resolved_cc)

    officers: list[OfficerInfo] = merged.get("officers") or []
    bic_codes: list[str] = gleif_hit.get("bic_codes") or []

    # Step 3: If national registry derived a VAT number (FR / FI) and we haven't checked VIES yet, check it!
    derived_vat = merged.get("vat_number")
    if not raw_vat and derived_vat and check_vies:
        vat_result = await check_eu_vies(derived_vat, client)
        if vat_result.vies_status == "VALID":
            sources_used.append("EU_VIES")

    # Step 4: Sanctions Screening (fast local 24h-cached official OFAC SDN + Consolidated index)
    sanctions_result = SanctionsScreening(checked=False, hit=False)
    if check_sanctions and (legal_name or (search_term and not looks_like_eu_vat(search_term))):
        sanctions_result = await SANCTIONS_INDEX.screen(legal_name or search_term, client)

    sources_unique = list(dict.fromkeys(sources_used))

    score, risk, findings, summary = _score_kyb(
        legal_name=legal_name,
        entity_status=entity_status,
        has_insolvency=has_insolvency,
        vat=vat_result,
        has_lei=bool(lei_code),
        sanctions=sanctions_result,
        sources_used=sources_unique,
        officers_count=len(officers),
    )

    flags = KYBFlagSummary(
        entity_found=bool(legal_name and sources_unique),
        is_active=entity_status == "ACTIVE",
        has_insolvency_or_liquidation=has_insolvency or entity_status == "INSOLVENCY",
        vat_valid=vat_result.vies_valid,
        has_lei=bool(lei_code),
        sanctions_hit=sanctions_result.hit,
        officers_found=len(officers),
        sources_matched_count=len(sources_unique),
    )

    return CompanyKYBResult(
        query=display_query,
        country_code=resolved_cc,
        duration_ms=int((time.perf_counter() - started) * 1000),
        success=True,
        legal_name=legal_name,
        entity_status=entity_status,
        registration_number=reg_number,
        lei_code=lei_code,
        vat_number=vat_result.vat_number or derived_vat or (raw_vat or None),
        vies_status=vat_result.vies_status,
        sanctions_hit=sanctions_result.hit,
        kyb_trust_score=score,
        risk_level=risk,
        sources_used=sources_unique,
        kyb_summary=summary,
        legal_form=merged.get("legal_form") or gleif_hit.get("legal_form"),
        incorporation_date=merged.get("incorporation_date") or gleif_hit.get("incorporation_date"),
        industry_code=merged.get("industry_code"),
        industry_description=merged.get("industry_description"),
        employee_count=merged.get("employee_count"),
        website=merged.get("website"),
        bic_codes=bic_codes,
        address=address,
        officers=officers,
        flags=flags,
        vat=vat_result,
        sanctions=sanctions_result,
        findings=findings,
    )


async def verify_companies_batch(
    companies: list[CompanyLookupItem],
    check_sanctions: bool = True,
    check_vies: bool = True,
    concurrency: int = 6,
    uk_api_key: str | None = None,
) -> list[CompanyKYBResult]:
    semaphore = asyncio.Semaphore(max(1, min(concurrency, 15)))
    limits = httpx.Limits(max_connections=concurrency * 3, max_keepalive_connections=concurrency)

    async with httpx.AsyncClient(headers=DEFAULT_HEADERS, limits=limits, verify=True) as client:
        # Warm up sanctions cache once before concurrent workers start
        if check_sanctions:
            await SANCTIONS_INDEX.ensure_loaded(client)

        async def _worker(item: CompanyLookupItem) -> CompanyKYBResult:
            async with semaphore:
                return await verify_single_company(
                    item=item,
                    client=client,
                    check_sanctions=check_sanctions,
                    check_vies=check_vies,
                    uk_api_key=uk_api_key,
                )

        return await asyncio.gather(*(_worker(c) for c in companies))
