"""ISO-2 <-> ISO-3 country code mapping (for EU TED v3) and CPV sector classification."""

from __future__ import annotations

ISO2_TO_ISO3: dict[str, str] = {
    "AT": "AUT",
    "BE": "BEL",
    "BG": "BGR",
    "CH": "CHE",
    "CY": "CYP",
    "CZ": "CZE",
    "DE": "DEU",
    "DK": "DNK",
    "EE": "EST",
    "EL": "GRC",
    "GR": "GRC",
    "ES": "ESP",
    "FI": "FIN",
    "FR": "FRA",
    "GB": "GBR",
    "UK": "GBR",
    "HR": "HRV",
    "HU": "HUN",
    "IE": "IRL",
    "IS": "ISL",
    "IT": "ITA",
    "LT": "LTU",
    "LU": "LUX",
    "LV": "LVA",
    "MT": "MLT",
    "NL": "NLD",
    "NO": "NOR",
    "PL": "POL",
    "PT": "PRT",
    "RO": "ROU",
    "SE": "SWE",
    "SI": "SVN",
    "SK": "SVK",
}

ISO3_TO_ISO2: dict[str, str] = {v: k for k, v in ISO2_TO_ISO3.items() if k not in ("UK", "EL")}

# Top-level 2-digit CPV division human-readable sectors
CPV_DIVISIONS: dict[str, str] = {
    "03": "Agriculture & Forestry",
    "09": "Energy, Fuels & Electricity",
    "14": "Mining & Basic Metals",
    "15": "Food & Beverages",
    "18": "Clothing & Textiles",
    "22": "Printing & Publishing",
    "24": "Chemicals",
    "30": "Office & Computing Machinery",
    "31": "Electrical Machinery & Equipment",
    "32": "Telecom, Audio & Video Equipment",
    "33": "Medical Equipment & Pharmaceuticals",
    "34": "Transport Equipment & Vehicles",
    "35": "Security, Defence & Fire Equipment",
    "38": "Laboratory & Optical Instruments",
    "39": "Furniture & Furnishings",
    "42": "Industrial Machinery",
    "44": "Construction Materials",
    "45": "Construction & Civil Engineering",
    "48": "Software Packages & Information Systems",
    "50": "Repair & Maintenance Services",
    "55": "Hotel, Restaurant & Catering",
    "60": "Transport & Logistics Services",
    "64": "Postal & Telecommunications Services",
    "65": "Public Utilities",
    "66": "Financial & Insurance Services",
    "70": "Real Estate Services",
    "71": "Architecture, Engineering & Inspection",
    "72": "IT, Software Development & Cloud Services",
    "73": "Research & Development (R&D)",
    "75": "Public Administration & Defence",
    "77": "Agricultural & Environmental Services",
    "79": "Business, Legal, Consulting & Marketing Services",
    "80": "Education & Training Services",
    "85": "Health & Social Work Services",
    "90": "Waste Management & Environmental Services",
    "92": "Culture, Media & Sport Services",
}


def iso2_to_iso3(cc: str | None) -> str | None:
    if not cc:
        return None
    up = cc.strip().upper()
    if len(up) == 3 and up in ISO3_TO_ISO2:
        return up
    return ISO2_TO_ISO3.get(up)


def iso3_to_iso2(cc: str | None) -> str | None:
    if not cc:
        return None
    up = cc.strip().upper()
    if len(up) == 2:
        return "GB" if up == "UK" else up
    return ISO3_TO_ISO2.get(up, up)


def cpv_to_sector(cpv_codes: list[str]) -> str | None:
    for code in cpv_codes:
        digits = "".join(ch for ch in str(code) if ch.isdigit())
        if len(digits) >= 2:
            sector = CPV_DIVISIONS.get(digits[:2])
            if sector:
                return sector
    return None
