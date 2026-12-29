"""Unit tests for JOTRIX Product #3: EU Public Tenders & Contract Award Signals."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api_gateway.app import app  # noqa: E402
from api_gateway.loader import load_product_package  # noqa: E402

load_product_package("jotrix_tenders", "03_eu_tenders")
_cpv = importlib.import_module("jotrix_tenders.cpv_catalog")
_engine = importlib.import_module("jotrix_tenders.engine")


def test_iso_and_cpv_helpers() -> None:
    assert _cpv.iso2_to_iso3("de") == "DEU"
    assert _cpv.iso2_to_iso3("BG") == "BGR"
    assert _cpv.iso2_to_iso3("UK") == "GBR"
    assert _cpv.iso3_to_iso2("DEU") == "DE"
    assert _cpv.iso3_to_iso2("GBR") == "GB"
    assert _cpv.cpv_to_sector(["72200000"]) == "IT, Software Development & Cloud Services"
    assert _cpv.cpv_to_sector(["45210000"]) == "Construction & Civil Engineering"


def test_source_routing_by_country() -> None:
    assert _engine._select_sources(None, "GB") == ["EU_TED", "UK_FTS"]
    assert _engine._select_sources(None, "CH") == ["EU_TED", "CH_SIMAP"]
    assert _engine._select_sources(None, "FR") == ["EU_TED", "FR_BOAMP"]
    assert _engine._select_sources(None, "DE") == ["EU_TED"]
    assert _engine._select_sources(None, None) == ["EU_TED", "UK_FTS", "FR_BOAMP", "CH_SIMAP"]


def test_gateway_exposes_all_3_products_and_6_mcp_tools() -> None:
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["version"] == "1.2.0"

    root_r = client.get("/")
    assert "eu_public_tenders" in root_r.json()["products"]

    mcp_r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert mcp_r.status_code == 200
    tool_names = [t["name"] for t in mcp_r.json()["result"]["tools"]]
    assert set(tool_names) == {
        "audit_website_compliance",
        "audit_websites_batch",
        "verify_eu_company_kyb",
        "validate_eu_vat",
        "search_eu_public_tenders",
        "get_eu_contract_awards",
    }
