"""Unit tests for JOTRIX Website Compliance, GDPR, Pixel & Security Auditor."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

PRODUCT_ROOT = Path(__file__).resolve().parents[1]
if str(PRODUCT_ROOT) not in sys.path:
    sys.path.insert(0, str(PRODUCT_ROOT))

from src.api_server import app  # noqa: E402
from src.detectors import (  # noqa: E402
    analyze_consent,
    analyze_legal_pages,
    analyze_security_headers,
    analyze_tech_stack,
    analyze_trackers,
)
from src.models import SSLInfo  # noqa: E402
from src.scoring import evaluate_compliance  # noqa: E402
from src.url_utils import assert_public_hostname, normalize_target_url  # noqa: E402


def test_normalize_url_and_ssrf_guard() -> None:
    url, host = normalize_target_url("Example.COM")
    assert url == "https://example.com"
    assert host == "example.com"

    with pytest.raises(ValueError):
        normalize_target_url("http://localhost:8000")

    with pytest.raises(ValueError):
        assert_public_hostname("127.0.0.1")

    with pytest.raises(ValueError):
        assert_public_hostname("169.254.169.254")

    with pytest.raises(ValueError):
        assert_public_hostname("10.0.0.5")


def test_security_headers_grading() -> None:
    strong = analyze_security_headers(
        {
            "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "camera=()",
        }
    )
    assert strong.grade == "A"
    assert strong.score == 100
    assert strong.present["x-frame-options"] is True  # satisfied via CSP frame-ancestors

    weak = analyze_security_headers({"Content-Type": "text/html"})
    assert weak.grade == "F"
    assert weak.score == 0


def test_pre_consent_pixel_vs_gated_and_privacy_friendly() -> None:
    # Leaky site: Meta Pixel + GA4 loaded raw, no CMP, _fbp cookie dropped
    leaky_html = """
    <html><head>
      <script src="https://connect.facebook.net/en_US/fbevents.js"></script>
      <script>fbq('init', '123456'); fbq('track', 'PageView');</script>
      <script src="https://www.googletagmanager.com/gtag/js?id=G-ABC123"></script>
    </head><body>
      <footer><a href="/privacy-policy">Privacy Policy</a></footer>
    </body></html>
    """
    soup = BeautifulSoup(leaky_html, "lxml")
    consent = analyze_consent(leaky_html, soup)
    assert consent.has_cookie_banner is False

    trackers = analyze_trackers(leaky_html, soup, ["_fbp", "_ga"], consent)
    names = {t.name for t in trackers}
    assert "Meta Pixel" in names
    assert "Google Analytics 4" in names
    assert all(t.loaded_before_consent for t in trackers)

    ssl_ok = SSLInfo(valid=True, protocol="TLSv1.3", days_until_expiry=60)
    sec = analyze_security_headers({})
    legal = analyze_legal_pages(leaky_html, soup, "https://leaky-shop.com")
    score, risk, issues, flags, hook = evaluate_compliance(
        "leaky-shop.com", ssl_ok, sec, legal, consent, trackers
    )
    assert risk in ("HIGH", "CRITICAL")
    assert score < 55
    assert flags.has_pre_consent_trackers is True
    assert flags.has_pre_consent_cookies is True
    assert "Meta Pixel" in hook

    # Clean privacy-first site: Plausible Analytics + German Impressum + Datenschutz + OneTrust
    clean_html = """
    <html><head>
      <script src="https://cdn.cookielaw.org/scripttemplates/otSDKStub.js"></script>
      <script defer data-domain="clean.de" src="https://plausible.io/js/script.js"></script>
      <script type="text/plain" data-cookieconsent="marketing" src="https://connect.facebook.net/en_US/fbevents.js"></script>
    </head><body>
      <footer>
        <a href="/datenschutz">Datenschutz</a>
        <a href="/impressum">Impressum</a>
        <a href="/agb">AGB</a>
        <a href="/cookies">Cookies</a>
        Contact: dpo@clean.de
      </footer>
    </body></html>
    """
    clean_soup = BeautifulSoup(clean_html, "lxml")
    clean_consent = analyze_consent(clean_html, clean_soup)
    assert clean_consent.has_cookie_banner is True
    assert "OneTrust" in clean_consent.cmp_detected
    assert clean_consent.consent_gated_scripts_found is True

    clean_trackers = analyze_trackers(clean_html, clean_soup, [], clean_consent)
    assert not any(t.loaded_before_consent for t in clean_trackers)

    clean_legal = analyze_legal_pages(clean_html, clean_soup, "https://clean.de")
    assert clean_legal.privacy_policy is True
    assert clean_legal.imprint is True
    assert clean_legal.terms_of_service is True
    assert clean_legal.privacy_email == "dpo@clean.de"

    clean_sec = analyze_security_headers(
        {
            "Strict-Transport-Security": "max-age=31536000",
            "Content-Security-Policy": "default-src 'self'",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "geolocation=()",
        }
    )
    c_score, c_risk, _, c_flags, _ = evaluate_compliance(
        "clean.de", ssl_ok, clean_sec, clean_legal, clean_consent, clean_trackers
    )
    assert c_score == 100
    assert c_risk == "LOW"
    assert c_flags.has_pre_consent_trackers is False


def test_tech_stack_detection() -> None:
    stack = analyze_tech_stack(
        '<script src="https://cdn.shopify.com/s/files/theme.js"></script><script src="https://js.stripe.com/v3/"></script>',
        {"cf-ray": "abc123", "x-shopid": "999"},
    )
    assert "Shopify" in stack
    assert "Cloudflare" in stack
    assert "Stripe" in stack


def test_fastapi_endpoints() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    # SSRF target must return success=False cleanly
    ssrf_resp = client.get("/v1/audit?url=http://127.0.0.1:8000")
    assert ssrf_resp.status_code == 200
    body = ssrf_resp.json()
    assert body["success"] is False
    assert "blocked" in (body["error"] or "").lower()
