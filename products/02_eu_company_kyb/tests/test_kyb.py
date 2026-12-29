"""Unit tests for JOTRIX Product #2: EU Company Registry, VIES VAT & KYB Sanctions Enricher."""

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

load_product_package("jotrix_kyb", "02_eu_company_kyb")
_score_kyb = importlib.import_module("jotrix_kyb.engine")._score_kyb
_kyb_models = importlib.import_module("jotrix_kyb.models")
SanctionsMatch = _kyb_models.SanctionsMatch
SanctionsScreening = _kyb_models.SanctionsScreening
VATVerification = _kyb_models.VATVerification
normalize_entity_name = importlib.import_module("jotrix_kyb.sanctions").normalize_entity_name
_vat_utils = importlib.import_module("jotrix_kyb.vat_utils")
is_valid_eu_vat_format = _vat_utils.is_valid_eu_vat_format
looks_like_lei = _vat_utils.looks_like_lei
normalize_country_code = _vat_utils.normalize_country_code


def test_eu_vat_validation_and_normalization() -> None:
    ok, full, cc, body = is_valid_eu_vat_format("DE 129-273-398")
    assert ok is True
    assert full == "DE129273398"
    assert cc == "DE"
    assert body == "129273398"

    # Greece GR -> EL VIES normalization
    ok_gr, full_gr, cc_gr, _ = is_valid_eu_vat_format("GR123456789")
    assert ok_gr is True
    assert cc_gr == "EL"
    assert full_gr == "EL123456789"

    # Bulgaria valid 9 or 10 digits
    ok_bg, _, cc_bg, _ = is_valid_eu_vat_format("BG201234567")
    assert ok_bg is True
    assert cc_bg == "BG"

    # Invalid format
    ok_bad, _, _, _ = is_valid_eu_vat_format("DE1234")
    assert ok_bad is False

    assert looks_like_lei("OW6OFBNCKXC4US5C7523") is True
    assert looks_like_lei("NOTALEI") is False
    assert normalize_country_code("uk") == "GB"


def test_entity_name_normalization() -> None:
    assert normalize_entity_name("Siemens AG") == "siemens"
    assert normalize_entity_name("Nokia Oyj") == "nokia"
    assert normalize_entity_name("Acme Holdings Ltd.") == "acme"


def test_kyb_scoring_tiers() -> None:
    vat_ok = VATVerification(vat_number="DE129273398", format_valid=True, vies_status="VALID", vies_valid=True)
    sanc_clear = SanctionsScreening(checked=True, hit=False, sources_checked=["US_OFAC_SDN"])

    score, risk, findings, summary = _score_kyb(
        legal_name="SIEMENS AG",
        entity_status="ACTIVE",
        has_insolvency=False,
        vat=vat_ok,
        has_lei=True,
        sanctions=sanc_clear,
        sources_used=["EU_VIES", "GLEIF_LEI"],
        officers_count=2,
    )
    assert score >= 90
    assert risk == "LOW"
    assert "LOW risk" in summary

    # Sanctions hit must immediately force CRITICAL & <= 10 score
    sanc_hit = SanctionsScreening(
        checked=True,
        hit=True,
        sources_checked=["US_OFAC_SDN"],
        matches=[SanctionsMatch(source="US_OFAC_SDN", matched_name="BAD CORP", match_score=1.0)],
    )
    s_score, s_risk, s_findings, _ = _score_kyb(
        legal_name="BAD CORP",
        entity_status="ACTIVE",
        has_insolvency=False,
        vat=VATVerification(),
        has_lei=False,
        sanctions=sanc_hit,
        sources_used=["GLEIF_LEI"],
        officers_count=0,
    )
    assert s_score <= 10
    assert s_risk == "CRITICAL"
    assert any(f.code == "SANCTIONS_MATCH" for f in s_findings)


def test_gateway_exposes_both_products_and_4_mcp_tools() -> None:
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    mcp_r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert mcp_r.status_code == 200
    tool_names = set(t["name"] for t in mcp_r.json()["result"]["tools"])
    assert {
        "audit_website_compliance",
        "audit_websites_batch",
        "verify_eu_company_kyb",
        "validate_eu_vat",
    }.issubset(tool_names)

    # Invalid VAT syntax rejected fast without network hit
    vat_r = client.get("/v1/vat/validate?vat_number=DE123")
    assert vat_r.status_code == 200
    assert vat_r.json()["vies_status"] == "FORMAT_INVALID"
