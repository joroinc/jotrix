"""EU VAT number normalization, 27-country regex validation & country inference."""

from __future__ import annotations

import re

# Official European Commission VIES VAT number format patterns (all 27 EU states + XI Northern Ireland)
EU_VAT_PATTERNS: dict[str, re.Pattern[str]] = {
    "AT": re.compile(r"^ATU\d{8}$"),
    "BE": re.compile(r"^BE[01]\d{9}$"),
    "BG": re.compile(r"^BG\d{9,10}$"),
    "CY": re.compile(r"^CY\d{8}[A-Z]$"),
    "CZ": re.compile(r"^CZ\d{8,10}$"),
    "DE": re.compile(r"^DE\d{9}$"),
    "DK": re.compile(r"^DK\d{8}$"),
    "EE": re.compile(r"^EE\d{9}$"),
    "EL": re.compile(r"^EL\d{9}$"),  # Greece uses EL in VIES
    "ES": re.compile(r"^ES[A-Z0-9]\d{7}[A-Z0-9]$"),
    "FI": re.compile(r"^FI\d{8}$"),
    "FR": re.compile(r"^FR[A-HJ-NP-Z0-9]{2}\d{9}$"),
    "HR": re.compile(r"^HR\d{11}$"),
    "HU": re.compile(r"^HU\d{8}$"),
    "IE": re.compile(r"^IE(\d{7}[A-W]{1,2}|\d[A-Z+*]\d{5}[A-W])$"),
    "IT": re.compile(r"^IT\d{11}$"),
    "LT": re.compile(r"^LT(\d{9}|\d{12})$"),
    "LU": re.compile(r"^LU\d{8}$"),
    "LV": re.compile(r"^LV\d{11}$"),
    "MT": re.compile(r"^MT\d{8}$"),
    "NL": re.compile(r"^NL\d{9}B\d{2}$"),
    "PL": re.compile(r"^PL\d{10}$"),
    "PT": re.compile(r"^PT\d{9}$"),
    "RO": re.compile(r"^RO\d{2,10}$"),
    "SE": re.compile(r"^SE\d{12}$"),
    "SI": re.compile(r"^SI\d{8}$"),
    "SK": re.compile(r"^SK\d{10}$"),
    "XI": re.compile(r"^XI(\d{9}|\d{12}|GD\d{3}|HA\d{3})$"),
}

LEI_PATTERN = re.compile(r"^[A-Z0-9]{18}\d{2}$")


def normalize_vat(raw_vat: str) -> tuple[str, str, str]:
    """Normalize raw VAT string -> (full_vat, vies_country_code, vat_body).

    Converts GR prefix to EL automatically per VIES convention.
    """
    cleaned = re.sub(r"[^A-Za-z0-9]", "", (raw_vat or "").upper())
    if len(cleaned) < 4:
        return cleaned, "", cleaned

    cc = cleaned[:2]
    if cc == "GR":
        cc = "EL"
        cleaned = f"EL{cleaned[2:]}"

    return cleaned, cc, cleaned[2:]


def is_valid_eu_vat_format(raw_vat: str) -> tuple[bool, str, str, str]:
    """Validate EU VAT syntax -> (is_valid, normalized_full_vat, country_code, vat_body)."""
    full, cc, body = normalize_vat(raw_vat)
    pattern = EU_VAT_PATTERNS.get(cc)
    if not pattern:
        return False, full, cc, body
    return bool(pattern.match(full)), full, cc, body


def looks_like_eu_vat(text: str) -> bool:
    ok, _, _, _ = is_valid_eu_vat_format(text)
    return ok


def looks_like_lei(text: str) -> bool:
    cleaned = re.sub(r"\s+", "", (text or "").upper())
    return bool(LEI_PATTERN.match(cleaned))


def normalize_country_code(raw: str | None) -> str | None:
    if not raw:
        return None
    cc = raw.strip().upper()
    if cc == "UK":
        return "GB"
    if cc == "GR":
        return "EL"
    return cc if len(cc) == 2 and cc.isalpha() else None
