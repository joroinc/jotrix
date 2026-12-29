"""Official free European public procurement open-data connectors (zero HTML scraping, zero API keys).

Connected Portals:
  1. EU TED Search API v3         (27 EU states + EEA — tenders & contract award notices)
  2. UK Find a Tender OCDS API    (UK public tenders & awarded contracts)
  3. France BOAMP OpenDataSoft    (1.7M+ French national, regional & municipal tenders)
  4. Switzerland Simap.ch API v2  (Swiss federal, cantonal & municipal procurement)
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from .cpv_catalog import cpv_to_sector, iso2_to_iso3, iso3_to_iso2
from .models import NoticeFilterMode, NoticeKind, TenderNotice


def _clean_date_str(raw: Any) -> str | None:
    if not raw:
        return None
    if isinstance(raw, list):
        raw = raw[0] if raw else None
    if not raw:
        return None
    s = str(raw).strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else s[:10]


def _days_until(date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        return (dt - now).days
    except ValueError:
        return None


def _pick_multilang(val: Any) -> str | None:
    if not val:
        return None
    if isinstance(val, str):
        return val.strip() or None
    if isinstance(val, list):
        return _pick_multilang(val[0]) if val else None
    if isinstance(val, dict):
        for lang in ("eng", "en", "deu", "de", "fra", "fr", "spa", "es", "ita", "it", "nld", "bul"):
            if lang in val and val[lang]:
                picked = _pick_multilang(val[lang])
                if picked:
                    return picked
        for v in val.values():
            picked = _pick_multilang(v)
            if picked:
                return picked
    return None


def _extract_all_strings(val: Any) -> list[str]:
    out: list[str] = []
    if not val:
        return out
    if isinstance(val, str):
        if val.strip():
            out.append(val.strip())
    elif isinstance(val, list):
        for item in val:
            out.extend(_extract_all_strings(item))
    elif isinstance(val, dict):
        # For multilingual dicts, pick preferred language only to avoid duplicating same winner 24 times
        preferred = _pick_multilang(val)
        if preferred:
            out.append(preferred)
    return list(dict.fromkeys(out))


def _parse_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, list) and val:
        return _parse_float(val[0])
    try:
        cleaned = re.sub(r"[^\d.]", "", str(val))
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _build_summary(notice: TenderNotice) -> str:
    parts: list[str] = [f"[{notice.source}] {notice.notice_kind.replace('_', ' ')}"]
    if notice.country_code:
        parts.append(notice.country_code)
    if notice.buyer_name:
        parts.append(f"Buyer: {notice.buyer_name[:60]}")
    val = notice.awarded_value or notice.estimated_value
    if val:
        cur = notice.currency or "EUR"
        parts.append(f"Value: {val:,.0f} {cur}")
    if notice.winner_names:
        parts.append(f"Winner: {', '.join(notice.winner_names[:2])}")
    elif notice.deadline_date:
        days_txt = f" ({notice.days_until_deadline}d left)" if notice.days_until_deadline is not None else ""
        parts.append(f"Deadline: {notice.deadline_date}{days_txt}")
    return " | ".join(parts)


# ---------------------------------------------------------------------------
# 1. EU TED Search API v3 (27 EU States + EEA)
# ---------------------------------------------------------------------------

TED_SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"
TED_FIELDS = [
    "publication-number",
    "publication-date",
    "notice-title",
    "buyer-name",
    "buyer-country",
    "deadline-receipt-tender-date-lot",
    "classification-cpv",
    "estimated-value-glo",
    "estimated-value-cur-glo",
    "notice-type",
    "winner-name",
    "tender-value",
    "tender-value-cur",
    "result-value-notice",
]


async def fetch_eu_ted(
    client: httpx.AsyncClient,
    query: str | None = None,
    country_code: str | None = None,
    cpv_prefix: str | None = None,
    notice_mode: NoticeFilterMode = "all",
    days_back: int = 14,
    limit: int = 20,
) -> list[TenderNotice]:
    since = (datetime.now(timezone.utc) - timedelta(days=max(1, days_back))).strftime("%Y%m%d")
    clauses: list[str] = [f"publication-date >= {since}"]

    if notice_mode == "open_tenders":
        clauses.append("notice-type = cn-standard")
    elif notice_mode == "award_signals":
        clauses.append("notice-type = can-standard")

    iso3 = iso2_to_iso3(country_code)
    if iso3:
        clauses.append(f"buyer-country = {iso3}")

    if cpv_prefix:
        digits = "".join(ch for ch in cpv_prefix if ch.isdigit())
        if len(digits) == 8:
            clauses.append(f"classification-cpv = {digits}")
        elif len(digits) >= 2:
            padded = digits.ljust(8, "0")
            upper = str(int(digits) + 1).ljust(8, "0")
            clauses.append(f"(classification-cpv >= {padded} AND classification-cpv < {upper})")

    if query and query.strip():
        safe_q = re.sub(r'["\\]', "", query.strip())
        clauses.append(f'FT ~ "{safe_q}"')

    payload = {
        "query": " AND ".join(clauses),
        "fields": TED_FIELDS,
        "limit": max(1, min(limit, 50)),
        "scope": "ACTIVE" if notice_mode == "open_tenders" else "ALL",
    }

    try:
        resp = await client.post(TED_SEARCH_URL, json=payload, timeout=15.0)
        if resp.status_code != 200:
            return []
        notices_raw = resp.json().get("notices") or []
    except (httpx.HTTPError, ValueError):
        return []

    out: list[TenderNotice] = []
    for n in notices_raw:
        pub_num = str(n.get("publication-number") or "").strip()
        if not pub_num:
            continue
        ntype = str(n.get("notice-type") or "").lower()
        if "can" in ntype or "award" in ntype:
            kind: NoticeKind = "CONTRACT_AWARD"
        elif "pin" in ntype or "pmc" in ntype:
            kind = "PRIOR_INFO"
        else:
            kind = "OPEN_TENDER"

        title = _pick_multilang(n.get("notice-title")) or f"EU TED Notice {pub_num}"
        buyer = _pick_multilang(n.get("buyer-name"))
        raw_cc = n.get("buyer-country")
        cc_iso3 = raw_cc[0] if isinstance(raw_cc, list) and raw_cc else raw_cc
        cc_iso2 = iso3_to_iso2(str(cc_iso3)) if cc_iso3 else None

        cpvs_raw = n.get("classification-cpv") or []
        cpvs = list(dict.fromkeys(str(c) for c in (cpvs_raw if isinstance(cpvs_raw, list) else [cpvs_raw])))[:8]

        pub_date = _clean_date_str(n.get("publication-date"))
        deadline = _clean_date_str(n.get("deadline-receipt-tender-date-lot"))
        est_val = _parse_float(n.get("estimated-value-glo"))
        award_val = _parse_float(n.get("tender-value")) or _parse_float(n.get("result-value-notice"))
        cur_raw = n.get("tender-value-cur") or n.get("estimated-value-cur-glo")
        currency = cur_raw[0] if isinstance(cur_raw, list) and cur_raw else (str(cur_raw) if cur_raw else None)

        winners = _extract_all_strings(n.get("winner-name"))[:5]
        notice = TenderNotice(
            source="EU_TED",
            notice_id=pub_num,
            notice_kind=kind,
            country_code=cc_iso2,
            title=title[:300],
            buyer_name=buyer,
            publication_date=pub_date,
            deadline_date=deadline,
            days_until_deadline=_days_until(deadline),
            estimated_value=est_val,
            awarded_value=award_val,
            currency=currency,
            cpv_codes=cpvs,
            sector=cpv_to_sector(cpvs),
            winner_names=winners,
            has_award_signal=bool(winners) or kind == "CONTRACT_AWARD",
            notice_url=f"https://ted.europa.eu/en/notice/-/detail/{pub_num}",
        )
        notice.summary = _build_summary(notice)
        out.append(notice)
    return out


# ---------------------------------------------------------------------------
# 2. UK Find a Tender Service (Official OCDS API)
# ---------------------------------------------------------------------------

UK_FTS_URL = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"


async def fetch_uk_fts(
    client: httpx.AsyncClient,
    query: str | None = None,
    cpv_prefix: str | None = None,
    notice_mode: NoticeFilterMode = "all",
    days_back: int = 14,
    limit: int = 20,
) -> list[TenderNotice]:
    since = (datetime.now(timezone.utc) - timedelta(days=max(1, days_back))).strftime("%Y-%m-%dT00:00:00")
    params: dict[str, Any] = {
        "updatedFrom": since,
        "limit": min(100, max(limit * 3, 40)),
    }
    if notice_mode == "open_tenders":
        params["stages"] = "tender"
    elif notice_mode == "award_signals":
        params["stages"] = "award"

    try:
        resp = await client.get(UK_FTS_URL, params=params, timeout=15.0)
        if resp.status_code != 200:
            return []
        releases = resp.json().get("releases") or []
    except (httpx.HTTPError, ValueError):
        return []

    q_low = (query or "").strip().lower()
    cpv_digits = "".join(ch for ch in (cpv_prefix or "") if ch.isdigit())

    out: list[TenderNotice] = []
    for rel in releases:
        tags = [str(t).lower() for t in (rel.get("tag") or [])]
        tender = rel.get("tender") or {}
        awards = rel.get("awards") or []

        is_award = "award" in tags or "contract" in tags or bool(awards)
        if notice_mode == "open_tenders" and is_award and "tender" not in tags:
            continue
        if notice_mode == "award_signals" and not is_award:
            continue

        title = (tender.get("title") or "").strip()
        desc = (tender.get("description") or "").strip()
        if not title:
            continue

        # Local keyword filter (UK FTS OCDS API filters by date/stage natively)
        if q_low and q_low not in f"{title} {desc}".lower():
            continue

        cpvs: list[str] = []
        cls = tender.get("classification") or {}
        if cls.get("id"):
            cpvs.append(str(cls["id"]))
        for item in tender.get("items") or []:
            c_id = (item.get("classification") or {}).get("id")
            if c_id:
                cpvs.append(str(c_id))
            for add_c in item.get("additionalClassifications") or []:
                if add_c.get("id"):
                    cpvs.append(str(add_c["id"]))
        cpvs = list(dict.fromkeys(cpvs))[:8]

        if cpv_digits and not any(c.startswith(cpv_digits) for c in cpvs):
            continue

        buyer_name = (rel.get("buyer") or {}).get("name")
        pub_date = _clean_date_str(rel.get("date"))
        deadline = _clean_date_str((tender.get("tenderPeriod") or {}).get("endDate"))

        est_val_obj = tender.get("value") or {}
        est_val = _parse_float(est_val_obj.get("amount"))
        currency = est_val_obj.get("currency") or "GBP"

        winners: list[str] = []
        award_val: float | None = None
        for aw in awards:
            aw_val = _parse_float((aw.get("value") or {}).get("amount"))
            if aw_val is not None:
                award_val = (award_val or 0.0) + aw_val
            if (aw.get("value") or {}).get("currency"):
                currency = aw["value"]["currency"]
            for sup in aw.get("suppliers") or []:
                sname = (sup.get("name") or "").strip()
                if sname:
                    winners.append(sname)
        winners = list(dict.fromkeys(winners))[:5]

        ocid = str(rel.get("ocid") or rel.get("id") or "")
        notice_id = str(rel.get("id") or ocid)
        kind: NoticeKind = "CONTRACT_AWARD" if is_award else ("PRIOR_INFO" if "planning" in tags else "OPEN_TENDER")

        notice = TenderNotice(
            source="UK_FTS",
            notice_id=notice_id,
            notice_kind=kind,
            country_code="GB",
            title=title[:300],
            buyer_name=buyer_name,
            publication_date=pub_date,
            deadline_date=deadline,
            days_until_deadline=_days_until(deadline),
            estimated_value=est_val,
            awarded_value=award_val,
            currency=currency,
            cpv_codes=cpvs,
            sector=cpv_to_sector(cpvs),
            winner_names=winners,
            has_award_signal=bool(winners) or kind == "CONTRACT_AWARD",
            notice_url=f"https://www.find-tender.service.gov.uk/Notice/{notice_id}" if notice_id else None,
        )
        notice.summary = _build_summary(notice)
        out.append(notice)
        if len(out) >= limit:
            break

    return out


# ---------------------------------------------------------------------------
# 3. France BOAMP OpenDataSoft API (National & Municipal French Tenders)
# ---------------------------------------------------------------------------

FR_BOAMP_URL = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"


async def fetch_fr_boamp(
    client: httpx.AsyncClient,
    query: str | None = None,
    notice_mode: NoticeFilterMode = "all",
    days_back: int = 14,
    limit: int = 20,
) -> list[TenderNotice]:
    since = (datetime.now(timezone.utc) - timedelta(days=max(1, days_back))).strftime("%Y-%m-%d")
    where_parts = [f"dateparution >= date'{since}'"]

    if notice_mode == "award_signals":
        where_parts.append("nature = 'ATTRIBUTION'")
    elif notice_mode == "open_tenders":
        where_parts.append("nature = 'APPEL_OFFRE'")

    if query and query.strip():
        safe_q = re.sub(r"['\"\\]", "", query.strip())
        where_parts.append(f"search(objet, '{safe_q}')")

    params = {
        "where": " AND ".join(where_parts),
        "order_by": "dateparution DESC",
        "limit": max(1, min(limit, 50)),
    }

    try:
        resp = await client.get(FR_BOAMP_URL, params=params, timeout=15.0)
        if resp.status_code != 200:
            return []
        rows = resp.json().get("results") or []
    except (httpx.HTTPError, ValueError):
        return []

    out: list[TenderNotice] = []
    for row in rows:
        idweb = str(row.get("idweb") or row.get("id") or "").strip()
        objet = (row.get("objet") or "").strip()
        if not idweb or not objet:
            continue

        nature = str(row.get("nature") or "").upper()
        if "ATTRIBUTION" in nature or "RESULTAT" in nature:
            kind: NoticeKind = "CONTRACT_AWARD"
        elif "PREINFORMATION" in nature:
            kind = "PRIOR_INFO"
        else:
            kind = "OPEN_TENDER"

        titulaire = row.get("titulaire")
        winners: list[str] = []
        if isinstance(titulaire, list):
            winners = [str(w).strip() for w in titulaire if str(w).strip()][:5]
        elif isinstance(titulaire, str) and titulaire.strip():
            winners = [titulaire.strip()]

        pub_date = _clean_date_str(row.get("dateparution"))
        deadline = _clean_date_str(row.get("datelimitereponse"))
        desc_labels = row.get("descripteur_libelle") or []
        sector = desc_labels[0] if isinstance(desc_labels, list) and desc_labels else None

        notice = TenderNotice(
            source="FR_BOAMP",
            notice_id=idweb,
            notice_kind=kind,
            country_code="FR",
            title=objet[:300],
            buyer_name=row.get("nomacheteur"),
            publication_date=pub_date,
            deadline_date=deadline,
            days_until_deadline=_days_until(deadline),
            currency="EUR",
            sector=sector,
            winner_names=winners,
            has_award_signal=bool(winners) or kind == "CONTRACT_AWARD",
            notice_url=row.get("url_avis") or f"https://www.boamp.fr/pages/avis/?q=idweb:{idweb}",
        )
        notice.summary = _build_summary(notice)
        out.append(notice)
    return out


# ---------------------------------------------------------------------------
# 4. Switzerland Simap.ch Official API v2
# ---------------------------------------------------------------------------

CH_SIMAP_URL = "https://www.simap.ch/api/publications/v2/project/project-search"


async def fetch_ch_simap(
    client: httpx.AsyncClient,
    query: str | None = None,
    cpv_prefix: str | None = None,
    notice_mode: NoticeFilterMode = "all",
    limit: int = 20,
) -> list[TenderNotice]:
    params: dict[str, Any] = {}
    if query and query.strip():
        params["search"] = query.strip()
    else:
        # Simap v2 requires at least one filter criterion; default to open procedure filter
        params["processTypes"] = "open"

    if cpv_prefix:
        digits = "".join(ch for ch in cpv_prefix if ch.isdigit())
        if digits:
            params["cpvCodes"] = digits.ljust(8, "0")

    try:
        resp = await client.get(CH_SIMAP_URL, params=params, timeout=15.0)
        if resp.status_code != 200:
            return []
        projects = resp.json().get("projects") or []
    except (httpx.HTTPError, ValueError):
        return []

    out: list[TenderNotice] = []
    for p in projects:
        pub_type = str(p.get("pubType") or "").lower()
        is_award = "award" in pub_type
        if notice_mode == "open_tenders" and is_award:
            continue
        if notice_mode == "award_signals" and not is_award:
            continue

        pid = str(p.get("publicationNumber") or p.get("projectNumber") or p.get("id") or "")
        title = _pick_multilang(p.get("title")) or f"Swiss Simap Tender {pid}"
        buyer = _pick_multilang(p.get("procOfficeName"))
        pub_date = _clean_date_str(p.get("publicationDate"))
        proj_uuid = p.get("id")
        pub_uuid = p.get("publicationId")
        url = (
            f"https://www.simap.ch/en/project-detail/{proj_uuid}"
            if proj_uuid
            else (f"https://www.simap.ch/en/publication-detail/{pub_uuid}" if pub_uuid else "https://www.simap.ch")
        )

        kind: NoticeKind = "CONTRACT_AWARD" if is_award else "OPEN_TENDER"
        notice = TenderNotice(
            source="CH_SIMAP",
            notice_id=pid,
            notice_kind=kind,
            country_code="CH",
            title=title[:300],
            buyer_name=buyer,
            publication_date=pub_date,
            currency="CHF",
            sector=p.get("projectSubType"),
            has_award_signal=is_award,
            notice_url=url,
        )
        notice.summary = _build_summary(notice)
        out.append(notice)
        if len(out) >= limit:
            break

    return out
