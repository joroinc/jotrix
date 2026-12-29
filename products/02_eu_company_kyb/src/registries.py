"""Official free European & Global open-data registry connectors.

Zero HTML scraping, zero proxy overhead:
  1. EU VIES REST API (European Commission — all 27 EU member states)
  2. France Annuaire des Entreprises / INPI / SIRENE (recherche-entreprises.api.gouv.fr)
  3. Norway Brønnøysund Register Centre (data.brreg.no)
  4. Finland PRH / YTJ Open Data v3 (avoindata.prh.fi)
  5. UK Companies House Official REST API (when UK_COMPANIES_HOUSE_API_KEY is configured)
  6. GLEIF Global LEI Index API (api.gleif.org — covers all of Europe + corporate ownership)
"""

from __future__ import annotations

import asyncio
import base64
import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from .models import AddressInfo, EntityStatus, OfficerInfo, VATVerification
from .vat_utils import is_valid_eu_vat_format, looks_like_lei

# ---------------------------------------------------------------------------
# 1. EU VIES REST API (All 27 EU countries)
# ---------------------------------------------------------------------------

VIES_REST_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{body}"


async def check_eu_vies(raw_vat: str, client: httpx.AsyncClient, retries: int = 2) -> VATVerification:
    format_ok, full_vat, cc, body = is_valid_eu_vat_format(raw_vat)
    checked_at = datetime.now(timezone.utc).isoformat()

    if not format_ok:
        return VATVerification(
            vat_number=full_vat or raw_vat,
            country_code=cc or None,
            format_valid=False,
            vies_status="FORMAT_INVALID",
            vies_valid=False,
            checked_at=checked_at,
            note="VAT number does not match official EU country syntax.",
        )

    url = VIES_REST_URL.format(cc=cc, body=body)
    last_error = ""

    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, timeout=12.0)
            if resp.status_code == 200:
                data = resp.json()
                user_err = (data.get("userError") or "").strip().upper()

                if user_err in ("MS_MAX_CONCURRENT_REQ", "MS_UNAVAILABLE", "SERVICE_UNAVAILABLE", "TIMEOUT"):
                    last_error = user_err
                    if attempt < retries:
                        await asyncio.sleep(0.8 * (attempt + 1))
                        continue
                    return VATVerification(
                        vat_number=full_vat,
                        country_code=cc,
                        format_valid=True,
                        vies_status="MEMBER_STATE_BUSY",
                        vies_valid=None,
                        checked_at=checked_at,
                        note=f"National tax authority temporarily busy ({user_err}). Format is valid.",
                    )

                is_valid = bool(data.get("isValid"))
                reg_name = (data.get("name") or "").strip()
                reg_addr = (data.get("address") or "").strip()
                if reg_name == "---":
                    reg_name = ""
                if reg_addr == "---":
                    reg_addr = ""

                return VATVerification(
                    vat_number=full_vat,
                    country_code=cc,
                    format_valid=True,
                    vies_status="VALID" if is_valid else "INVALID",
                    vies_valid=is_valid,
                    registered_name=reg_name or None,
                    registered_address=re.sub(r"\s+", " ", reg_addr) or None,
                    checked_at=checked_at,
                    note=None if is_valid else (user_err or "VAT number not active in VIES."),
                )
        except (httpx.HTTPError, ValueError) as exc:
            last_error = str(exc)
            if attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))

    return VATVerification(
        vat_number=full_vat,
        country_code=cc,
        format_valid=True,
        vies_status="MEMBER_STATE_BUSY",
        vies_valid=None,
        checked_at=checked_at,
        note=f"VIES lookup temporarily unavailable: {last_error}",
    )


# ---------------------------------------------------------------------------
# 2. France Official Registry (recherche-entreprises.api.gouv.fr)
# ---------------------------------------------------------------------------

FR_EMPLOYEE_BANDS: dict[str, str] = {
    "00": "0",
    "01": "1-2",
    "02": "3-5",
    "03": "6-9",
    "11": "10-19",
    "12": "20-49",
    "21": "50-99",
    "22": "100-199",
    "31": "200-249",
    "32": "250-499",
    "41": "500-999",
    "42": "1,000-1,999",
    "51": "2,000-4,999",
    "52": "5,000-9,999",
    "53": "10,000+",
}


async def lookup_france_registry(query: str, client: httpx.AsyncClient) -> dict[str, Any] | None:
    try:
        resp = await client.get(
            "https://recherche-entreprises.api.gouv.fr/search",
            params={"q": query, "per_page": 3},
            timeout=10.0,
        )
        if resp.status_code != 200:
            return None
        results = resp.json().get("results") or []
        if not results:
            return None

        # Prefer active companies if multiple match
        best = next((r for r in results if r.get("etat_administratif") == "A"), results[0])
        siege = best.get("siege") or {}
        etat = (best.get("etat_administratif") or "").upper()
        status: EntityStatus = "ACTIVE" if etat == "A" else ("DISSOLVED" if etat == "C" else "UNKNOWN")

        officers: list[OfficerInfo] = []
        for d in (best.get("dirigeants") or [])[:8]:
            if d.get("type_dirigeant") == "personne morale":
                name = (d.get("denomination") or "").strip()
            else:
                name = f"{(d.get('prenoms') or '').strip()} {(d.get('nom') or '').strip()}".strip()
            if name:
                officers.append(
                    OfficerInfo(
                        name=name,
                        role=d.get("qualite"),
                        nationality=d.get("nationalite"),
                        birth_year=d.get("annee_de_naissance"),
                    )
                )

        # Compute French VAT from SIREN when not returned directly
        siren = str(best.get("siren") or "").strip()
        vat_num = None
        if isinstance(best.get("tva"), dict):
            vat_num = best["tva"].get("numero_tva")
        if not vat_num and siren.isdigit() and len(siren) == 9:
            key = (12 + 3 * (int(siren) % 97)) % 97
            vat_num = f"FR{key:02d}{siren}"

        band = str(best.get("tranche_effectif_salarie") or "")
        return {
            "source": "FR_INPI_SIRENE",
            "legal_name": best.get("nom_complet") or best.get("nom_raison_sociale"),
            "country_code": "FR",
            "registration_number": siren or None,
            "vat_number": vat_num,
            "entity_status": status,
            "has_insolvency": False,
            "legal_form": best.get("nature_juridique"),
            "incorporation_date": best.get("date_creation"),
            "industry_code": best.get("activite_principale"),
            "industry_description": None,
            "employee_count": FR_EMPLOYEE_BANDS.get(band),
            "address": AddressInfo(
                full_address=siege.get("adresse"),
                postal_code=siege.get("code_postal"),
                city=siege.get("libelle_commune"),
                country_code="FR",
            ),
            "officers": officers,
        }
    except (httpx.HTTPError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 3. Norway Official Registry (Brønnøysundregistrene — data.brreg.no)
# ---------------------------------------------------------------------------

async def lookup_norway_registry(query: str, client: httpx.AsyncClient) -> dict[str, Any] | None:
    digits = re.sub(r"\D", "", query)
    try:
        if len(digits) == 9:
            resp = await client.get(
                f"https://data.brreg.no/enhetsregisteret/api/enheter/{digits}",
                timeout=10.0,
            )
            item = resp.json() if resp.status_code == 200 else None
        else:
            resp = await client.get(
                "https://data.brreg.no/enhetsregisteret/api/enheter",
                params={"navn": query, "size": 3},
                timeout=10.0,
            )
            if resp.status_code != 200:
                return None
            enheter = (resp.json().get("_embedded") or {}).get("enheter") or []
            item = enheter[0] if enheter else None

        if not item:
            return None

        konkurs = bool(item.get("konkurs"))
        avvikling = bool(item.get("underAvvikling")) or bool(
            item.get("underTvangsavviklingEllerTvangsopplosning")
        )
        status: EntityStatus = "INSOLVENCY" if (konkurs or avvikling) else "ACTIVE"

        addr = item.get("forretningsadresse") or item.get("postadresse") or {}
        streets = addr.get("adresse") or []
        street_str = ", ".join(s for s in streets if s) if isinstance(streets, list) else str(streets)
        full_addr = ", ".join(
            p for p in [street_str, addr.get("postnummer"), addr.get("poststed"), addr.get("land")] if p
        )
        nace = item.get("naeringskode1") or {}
        org_form = item.get("organisasjonsform") or {}
        emp = item.get("antallAnsatte")

        return {
            "source": "NO_BRREG",
            "legal_name": item.get("navn"),
            "country_code": "NO",
            "registration_number": item.get("organisasjonsnummer"),
            "entity_status": status,
            "has_insolvency": konkurs or avvikling,
            "legal_form": org_form.get("beskrivelse") or org_form.get("kode"),
            "incorporation_date": item.get("stiftelsesdato"),
            "industry_code": nace.get("kode"),
            "industry_description": nace.get("beskrivelse"),
            "employee_count": str(emp) if emp is not None else None,
            "website": item.get("hjemmeside"),
            "address": AddressInfo(
                full_address=full_addr or None,
                street=street_str or None,
                postal_code=addr.get("postnummer"),
                city=addr.get("poststed"),
                country_code="NO",
            ),
            "officers": [],
        }
    except (httpx.HTTPError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 4. Finland Official Registry (PRH / YTJ Open Data v3)
# ---------------------------------------------------------------------------

async def lookup_finland_registry(query: str, client: httpx.AsyncClient) -> dict[str, Any] | None:
    bid_match = re.fullmatch(r"\d{7}-\d", query.strip())
    params = {"businessId": query.strip()} if bid_match else {"name": query.strip()}
    try:
        resp = await client.get(
            "https://avoindata.prh.fi/opendata-ytj-api/v3/companies",
            params=params,
            timeout=10.0,
        )
        if resp.status_code != 200:
            return None
        companies = resp.json().get("companies") or []
        if not companies:
            return None

        # Pick best name match (prefer active / exact prefix)
        q_low = query.strip().lower()
        item = companies[0]
        for c in companies[:10]:
            names = c.get("names") or []
            primary = next((n.get("name", "") for n in names if not n.get("endDate")), "")
            if primary.lower() == q_low or primary.lower().startswith(q_low):
                item = c
                break

        names = item.get("names") or []
        legal_name = next((n.get("name") for n in names if not n.get("endDate") and n.get("name")), None)
        if not legal_name and names:
            legal_name = names[0].get("name")

        bid = (item.get("businessId") or {}).get("value")
        vat_num = f"FI{bid.replace('-', '')}" if bid and "-" in bid else None

        situations = item.get("companySituations") or []
        has_insolvency = any(
            str(s.get("type", "")).upper() in ("KONK", "SANE", "SELV")
            for s in situations
        )
        end_date = item.get("endDate")
        if has_insolvency:
            status: EntityStatus = "INSOLVENCY"
        elif end_date:
            status = "DISSOLVED"
        else:
            status = "ACTIVE"

        addr_list = item.get("addresses") or []
        addr = addr_list[0] if addr_list else {}
        post_offices = addr.get("postOffices") or []
        city = post_offices[0].get("city") if post_offices else None
        street = addr.get("street")
        full_addr = ", ".join(p for p in [street, addr.get("postCode"), city, "Finland"] if p)

        mbl = item.get("mainBusinessLine") or {}
        mbl_desc = None
        for d in mbl.get("descriptions") or []:
            if d.get("languageCode") == "3":  # English
                mbl_desc = d.get("description")
                break
        if not mbl_desc and (mbl.get("descriptions") or []):
            mbl_desc = mbl["descriptions"][0].get("description")

        website_obj = item.get("website") or {}
        website = website_obj.get("url") if isinstance(website_obj, dict) else None

        return {
            "source": "FI_PRH_YTJ",
            "legal_name": legal_name,
            "country_code": "FI",
            "registration_number": bid,
            "vat_number": vat_num,
            "entity_status": status,
            "has_insolvency": has_insolvency,
            "incorporation_date": item.get("registrationDate")
            or (item.get("businessId") or {}).get("registrationDate"),
            "industry_code": mbl.get("type"),
            "industry_description": mbl_desc,
            "website": website,
            "address": AddressInfo(
                full_address=full_addr or None,
                street=street,
                postal_code=addr.get("postCode"),
                city=city,
                country_code="FI",
            ),
            "officers": [],
        }
    except (httpx.HTTPError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 5. UK Companies House Official REST API (Active when UK_COMPANIES_HOUSE_API_KEY is set)
# ---------------------------------------------------------------------------

async def lookup_uk_companies_house(
    query: str, client: httpx.AsyncClient, api_key: str | None = None
) -> dict[str, Any] | None:
    key = (api_key or os.getenv("UK_COMPANIES_HOUSE_API_KEY", "")).strip()
    if not key:
        return None

    token = base64.b64encode(f"{key}:".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}"}
    base = "https://api.company-information.service.gov.uk"

    try:
        clean = query.strip().upper()
        company_number: str | None = None
        if re.fullmatch(r"[A-Z0-9]{8}", clean) and any(ch.isdigit() for ch in clean):
            company_number = clean
        else:
            s_resp = await client.get(
                f"{base}/search/companies",
                params={"q": query, "items_per_page": 3},
                headers=headers,
                timeout=10.0,
            )
            if s_resp.status_code != 200:
                return None
            items = s_resp.json().get("items") or []
            if not items:
                return None
            best = next((i for i in items if i.get("company_status") == "active"), items[0])
            company_number = best.get("company_number")

        if not company_number:
            return None

        prof_resp, off_resp = await asyncio.gather(
            client.get(f"{base}/company/{company_number}", headers=headers, timeout=10.0),
            client.get(
                f"{base}/company/{company_number}/officers",
                params={"items_per_page": 8},
                headers=headers,
                timeout=10.0,
            ),
        )
        if prof_resp.status_code != 200:
            return None

        prof = prof_resp.json()
        raw_status = (prof.get("company_status") or "").lower()
        has_insolvency = bool(prof.get("has_insolvency_history")) or raw_status in (
            "liquidation",
            "insolvency-proceedings",
            "administration",
            "receivership",
        )
        if has_insolvency:
            status: EntityStatus = "INSOLVENCY"
        elif raw_status == "active":
            status = "ACTIVE"
        elif raw_status == "dissolved":
            status = "DISSOLVED"
        else:
            status = "INACTIVE" if raw_status else "UNKNOWN"

        officers: list[OfficerInfo] = []
        if off_resp.status_code == 200:
            for o in (off_resp.json().get("items") or [])[:8]:
                if o.get("resigned_on"):
                    continue
                dob = o.get("date_of_birth") or {}
                officers.append(
                    OfficerInfo(
                        name=o.get("name") or "",
                        role=o.get("officer_role"),
                        nationality=o.get("nationality"),
                        birth_year=str(dob.get("year")) if dob.get("year") else None,
                    )
                )

        addr = prof.get("registered_office_address") or {}
        street = ", ".join(p for p in [addr.get("address_line_1"), addr.get("address_line_2")] if p)
        full_addr = ", ".join(
            p for p in [street, addr.get("locality"), addr.get("postal_code"), addr.get("country")] if p
        )
        sic = (prof.get("sic_codes") or [None])[0]

        return {
            "source": "UK_COMPANIES_HOUSE",
            "legal_name": prof.get("company_name"),
            "country_code": "GB",
            "registration_number": company_number,
            "entity_status": status,
            "has_insolvency": has_insolvency,
            "legal_form": prof.get("type"),
            "incorporation_date": prof.get("date_of_creation"),
            "industry_code": sic,
            "address": AddressInfo(
                full_address=full_addr or None,
                street=street or None,
                postal_code=addr.get("postal_code"),
                city=addr.get("locality"),
                country_code="GB",
            ),
            "officers": officers,
        }
    except (httpx.HTTPError, ValueError):
        return None


# ---------------------------------------------------------------------------
# 6. GLEIF Global LEI Index API (Covers ALL of Europe + Corporate Hierarchy)
# ---------------------------------------------------------------------------

async def lookup_gleif_registry(
    query: str,
    client: httpx.AsyncClient,
    country_code: str | None = None,
) -> dict[str, Any] | None:
    try:
        if looks_like_lei(query):
            lei_clean = re.sub(r"\s+", "", query.upper())
            resp = await client.get(
                f"https://api.gleif.org/api/v1/lei-records/{lei_clean}",
                timeout=10.0,
            )
            if resp.status_code != 200:
                return None
            record = resp.json().get("data")
        else:
            params: dict[str, Any] = {
                "filter[entity.legalName]": query.strip(),
                "page[size]": 5,
            }
            if country_code:
                # GLEIF uses ISO-3166-1 alpha-2 (GR for Greece, GB for UK)
                gleif_cc = "GR" if country_code == "EL" else country_code
                params["filter[entity.legalAddress.country]"] = gleif_cc

            resp = await client.get(
                "https://api.gleif.org/api/v1/lei-records",
                params=params,
                timeout=10.0,
            )
            if resp.status_code != 200:
                return None
            records = resp.json().get("data") or []
            if not records:
                # Broaden to fulltext search if exact legalName filter had no hit
                params.pop("filter[entity.legalName]", None)
                params["filter[fulltext]"] = query.strip()
                resp = await client.get(
                    "https://api.gleif.org/api/v1/lei-records",
                    params=params,
                    timeout=10.0,
                )
                records = (resp.json().get("data") or []) if resp.status_code == 200 else []
            if not records:
                return None

            # Prefer ACTIVE entities
            record = next(
                (r for r in records if (r.get("attributes", {}).get("entity", {}).get("status") == "ACTIVE")),
                records[0],
            )

        if not record:
            return None

        attrs = record.get("attributes") or {}
        entity = attrs.get("entity") or {}
        raw_status = (entity.get("status") or "").upper()
        status: EntityStatus = "ACTIVE" if raw_status == "ACTIVE" else ("INACTIVE" if raw_status == "INACTIVE" else "UNKNOWN")

        legal_addr = entity.get("legalAddress") or {}
        addr_lines = legal_addr.get("addressLines") or []
        street = ", ".join(addr_lines) if isinstance(addr_lines, list) else str(addr_lines)
        full_addr = ", ".join(
            p
            for p in [
                street,
                legal_addr.get("postalCode"),
                legal_addr.get("city"),
                legal_addr.get("country"),
            ]
            if p
        )
        legal_name_obj = entity.get("legalName") or {}
        legal_form_obj = entity.get("legalForm") or {}
        bic_raw = attrs.get("bic") or []
        bic_codes = bic_raw if isinstance(bic_raw, list) else [str(bic_raw)]

        return {
            "source": "GLEIF_LEI",
            "legal_name": legal_name_obj.get("name"),
            "country_code": legal_addr.get("country") or entity.get("jurisdiction"),
            "registration_number": entity.get("registeredAs"),
            "lei_code": attrs.get("lei") or record.get("id"),
            "entity_status": status,
            "has_insolvency": False,
            "legal_form": legal_form_obj.get("other") or legal_form_obj.get("id"),
            "incorporation_date": entity.get("creationDate"),
            "bic_codes": [b for b in bic_codes if b],
            "address": AddressInfo(
                full_address=full_addr or None,
                street=street or None,
                postal_code=legal_addr.get("postalCode"),
                city=legal_addr.get("city"),
                country_code=legal_addr.get("country"),
            ),
            "officers": [],
        }
    except (httpx.HTTPError, ValueError):
        return None
