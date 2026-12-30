<p align="center">
  <img src="jotrix.jpg" alt="JOTRIX" width="92" />
</p>

<h1 align="center">JOTRIX — Automated B2B Compliance &amp; European Data Intelligence</h1>

<p align="center">
  <a href="https://apify.com/jotrix"><img src="https://img.shields.io/badge/Apify%20Store-3%20Live%20Actors-00C853?style=flat-square" alt="Apify Store" /></a>
  <a href="https://jotrix-api.onrender.com/mcp"><img src="https://img.shields.io/badge/MCP-6%20Live%20Tools-1388EF?style=flat-square" alt="MCP Server" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square" alt="Python 3.12" />
</p>

Fast, lightweight, high-accuracy **Apify Actors, REST APIs, n8n Templates, and MCP Tools** built for digital agencies, B2B outbound teams (Clay, n8n, Make, HubSpot), fintech/compliance platforms, and AI agents. Backed 100% by official government open-data APIs and fast HTTP-first analysis (zero fragile browser scraping).

---

## Live Products

### 1. Website Compliance, GDPR, Pixel &amp; Security Auditor
Audit **1 to 10,000 websites** in seconds (~400ms/domain) for:
- **GDPR Cookie Banners &amp; CMPs** (22+ platforms: OneTrust, Cookiebot, Usercentrics, Sourcepoint, CookieYes, Complianz, Didomi, Iubenda, etc.) + Google Consent Mode v2
- **Pre-Consent Tracking &amp; Pixel Leaks** (Meta Pixel, GA4, Google Ads, TikTok, LinkedIn Insight, Hotjar, Clarity, HubSpot, Klaviyo, Intercom, etc. + `Set-Cookie` headers)
- **Legal Pages &amp; Multi-Language Checks** (Privacy Policy, Terms, Cookie Policy, Imprint/Impressum + live HTTP 200 verification)
- **SSL/TLS Certificates, HTTP Security Headers (Grade A–F), Tech Stack &amp; B2B `outreach_hook`**

- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/website-compliance-auditor
- **RapidAPI Hub:** Search `Website Compliance, GDPR & Pixel Auditor`
- **Free n8n Template:** [`templates/01_n8n_gdpr_pixel_lead_auditor.json`](templates/01_n8n_gdpr_pixel_lead_auditor.json)

---

### 2. EU Company Registry, VIES VAT &amp; KYB Sanctions Enricher
Verify and enrich **European businesses in real time** via official open-data APIs:
- **EU VIES REST API** (all 27 EU member states + XI live VAT validation)
- **National Commercial Registries:** France (`INPI / SIRENE`), Norway (`Brreg`), Finland (`PRH / YTJ`), UK (`Companies House`)
- **GLEIF Global LEI Index** (all European jurisdictions + BIC/SWIFT codes)
- **Official OFAC SDN &amp; Consolidated Sanctions Screening** + automated **0–100 KYB Trust Score**

- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/eu-company-kyb-enricher
- **RapidAPI Hub:** Search `EU Company Registry, VIES VAT & KYB Sanctions API`
- **Free n8n Template:** [`templates/02_n8n_eu_kyb_vat_onboarding.json`](templates/02_n8n_eu_kyb_vat_onboarding.json)

---

### 3. EU Public Tenders &amp; Contract Award Signals (TED, UK, FR, CH)
Search live European public procurement RFPs AND **B2B Contract Award Winners** across 4 official government APIs (~1s total):
- **EU TED Search API v3** (27 EU member states + EEA)
- **UK Find a Tender OCDS API** (UK public tenders &amp; awarded contracts)
- **France BOAMP OpenDataSoft API** (1.7M+ French national &amp; municipal tenders)
- **Switzerland Simap.ch API v2** (Swiss federal, cantonal &amp; municipal procurement)

- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/eu-public-tenders-awards-api
- **RapidAPI Hub:** Search `EU Public Tenders & Contract Award Signals API`
- **Free n8n Template:** [`templates/03_n8n_eu_tender_award_radar.json`](templates/03_n8n_eu_tender_award_radar.json)

---

## Connect to AI Agents via MCP (Claude, Cursor, VS Code, Windsurf)

Add our hosted **Streamable HTTP MCP server** (includes a free sandbox tier of 3 calls/hour) to `claude_desktop_config.json`, `.cursor/mcp.json`, or `.mcp.json`:

```json
{
  "mcpServers": {
    "jotrix-compliance": {
      "type": "http",
      "url": "https://jotrix-api.onrender.com/mcp"
    }
  }
}
```

**6 Live MCP Tools:**
- `audit_website_compliance(url, mode, verify_legal_links)`
- `audit_websites_batch(urls, mode, include_issues)`
- `verify_eu_company_kyb(query, country_code, vat_number, check_sanctions)`
- `validate_eu_vat(vat_number)`
- `search_eu_public_tenders(query, country_code, cpv_code, days_back, limit)`
- `get_eu_contract_awards(query, country_code, cpv_code, days_back, limit)`

---

## Ready-to-Import n8n Templates

Import any JSON file from [`templates/`](templates/) directly into **n8n**:
1. [`01_n8n_gdpr_pixel_lead_auditor.json`](templates/01_n8n_gdpr_pixel_lead_auditor.json) — Audit prospect domains &amp; filter `HIGH`/`CRITICAL` GDPR/pixel leaks
2. [`02_n8n_eu_kyb_vat_onboarding.json`](templates/02_n8n_eu_kyb_vat_onboarding.json) — Verify new EU B2B customers against VIES VAT, national registries &amp; OFAC sanctions
3. [`03_n8n_eu_tender_award_radar.json`](templates/03_n8n_eu_tender_award_radar.json) — Daily radar of European companies winning government contracts
