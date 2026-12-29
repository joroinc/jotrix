"""Official OFAC SDN & Consolidated Sanctions open-data screener with 24h local cache."""

from __future__ import annotations

import asyncio
import csv
import io
import re
import tempfile
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import httpx

from .models import SanctionsMatch, SanctionsScreening

OFAC_SDN_URL = "https://www.treasury.gov/ofac/downloads/sdn.csv"
OFAC_CONS_URL = "https://www.treasury.gov/ofac/downloads/consolidated/cons_prim.csv"

CACHE_TTL_SECONDS = 24 * 3600
CACHE_DIR = Path(tempfile.gettempdir()) / "jotrix_kyb_cache"

LEGAL_SUFFIXES = {
    "ltd",
    "limited",
    "llc",
    "inc",
    "incorporated",
    "corp",
    "corporation",
    "gmbh",
    "ag",
    "se",
    "sa",
    "sas",
    "sarl",
    "bv",
    "nv",
    "oy",
    "oyj",
    "ab",
    "as",
    "asa",
    "plc",
    "srl",
    "spa",
    "sl",
    "sp",
    "zoo",
    "eood",
    "ood",
    "ad",
    "jsc",
    "pjsc",
    "ao",
    "ooo",
    "co",
    "company",
    "group",
    "holdings",
    "holding",
    "international",
}


def normalize_entity_name(name: str) -> str:
    """Lowercase, strip punctuation and common legal entity suffixes for high-precision matching."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (name or "").lower())
    tokens = [t for t in cleaned.split() if t and t not in LEGAL_SUFFIXES]
    return " ".join(tokens)


@dataclass(frozen=True)
class _SanctionRecord:
    source: str
    ref_id: str
    raw_name: str
    norm_name: str
    entity_type: str
    program: str


class SanctionsIndex:
    """In-memory indexed sanctions list backed by official Treasury CSV feeds + 24h file cache."""

    def __init__(self) -> None:
        self._records: list[_SanctionRecord] = []
        self._by_first_token: dict[str, list[_SanctionRecord]] = {}
        self._loaded_at: float = 0.0
        self._sources_loaded: list[str] = []
        self._lock = asyncio.Lock()

    def _parse_ofac_csv(self, text: str, source_name: str) -> list[_SanctionRecord]:
        records: list[_SanctionRecord] = []
        reader = csv.reader(io.StringIO(text))
        for row in reader:
            if len(row) < 4:
                continue
            ref_id = row[0].strip()
            raw_name = row[1].strip()
            ent_type = row[2].strip()
            program = row[3].strip()
            if not raw_name or raw_name == "-0-":
                continue
            # Focus on entities (or all entries if type is blank/entity)
            if ent_type.lower() == "individual":
                continue
            norm = normalize_entity_name(raw_name)
            if len(norm) < 3:
                continue
            records.append(
                _SanctionRecord(
                    source=source_name,
                    ref_id=ref_id,
                    raw_name=raw_name,
                    norm_name=norm,
                    entity_type="entity" if ent_type in ("-0-", "") else ent_type,
                    program="" if program == "-0-" else program,
                )
            )
        return records

    async def _fetch_or_cached(
        self, client: httpx.AsyncClient, url: str, cache_filename: str
    ) -> str | None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path = CACHE_DIR / cache_filename

        if cache_path.exists():
            age = time.time() - cache_path.stat().st_mtime
            if age < CACHE_TTL_SECONDS:
                return cache_path.read_text(encoding="utf-8", errors="replace")

        try:
            resp = await client.get(url, timeout=20.0, follow_redirects=True)
            if resp.status_code == 200 and len(resp.content) > 1000:
                text = resp.text
                try:
                    cache_path.write_text(text, encoding="utf-8")
                except OSError:
                    pass
                return text
        except httpx.HTTPError:
            if cache_path.exists():
                return cache_path.read_text(encoding="utf-8", errors="replace")
        return None

    async def ensure_loaded(self, client: httpx.AsyncClient) -> None:
        if self._records and (time.time() - self._loaded_at) < CACHE_TTL_SECONDS:
            return

        async with self._lock:
            if self._records and (time.time() - self._loaded_at) < CACHE_TTL_SECONDS:
                return

            sdn_text, cons_text = await asyncio.gather(
                self._fetch_or_cached(client, OFAC_SDN_URL, "ofac_sdn.csv"),
                self._fetch_or_cached(client, OFAC_CONS_URL, "ofac_cons.csv"),
            )

            records: list[_SanctionRecord] = []
            sources: list[str] = []
            if sdn_text:
                records.extend(self._parse_ofac_csv(sdn_text, "US_OFAC_SDN"))
                sources.append("US_OFAC_SDN")
            if cons_text:
                records.extend(self._parse_ofac_csv(cons_text, "US_OFAC_CONSOLIDATED"))
                sources.append("US_OFAC_CONSOLIDATED")

            index: dict[str, list[_SanctionRecord]] = {}
            for rec in records:
                for tok in rec.norm_name.split()[:3]:
                    if len(tok) >= 3:
                        index.setdefault(tok, []).append(rec)

            self._records = records
            self._by_first_token = index
            self._sources_loaded = sources
            self._loaded_at = time.time()

    async def screen(self, entity_name: str, client: httpx.AsyncClient) -> SanctionsScreening:
        await self.ensure_loaded(client)
        if not self._records:
            return SanctionsScreening(checked=False, hit=False, sources_checked=[])

        norm_query = normalize_entity_name(entity_name)
        if len(norm_query) < 3:
            return SanctionsScreening(
                checked=True,
                hit=False,
                sources_checked=list(self._sources_loaded),
            )

        query_tokens = [t for t in norm_query.split() if len(t) >= 3]
        candidates: dict[tuple[str, str], _SanctionRecord] = {}
        for tok in query_tokens[:4]:
            for rec in self._by_first_token.get(tok, ()):
                candidates[(rec.source, rec.ref_id)] = rec

        matches: list[SanctionsMatch] = []
        for rec in candidates.values():
            if rec.norm_name == norm_query:
                ratio = 1.0
            else:
                # Require substantial overlap to prevent false positives on generic single words
                ratio = SequenceMatcher(None, norm_query, rec.norm_name).ratio()
                if ratio < 0.88:
                    continue

            matches.append(
                SanctionsMatch(
                    source=rec.source,
                    matched_name=rec.raw_name,
                    program=rec.program or None,
                    entity_type=rec.entity_type,
                    match_score=round(ratio, 3),
                    reference_id=rec.ref_id,
                )
            )

        matches.sort(key=lambda m: m.match_score, reverse=True)
        top_matches = matches[:5]
        return SanctionsScreening(
            checked=True,
            hit=bool(top_matches),
            sources_checked=list(self._sources_loaded),
            matches=top_matches,
        )


SANCTIONS_INDEX = SanctionsIndex()
