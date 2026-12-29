# JOTRIX — Automated B2B Compliance & European Data Intelligence Suite

Fast, lightweight, high-accuracy **Apify Actors, REST APIs, and MCP Tools** built for digital agencies, B2B outbound teams (Clay, n8n, Make, HubSpot), compliance/fintech platforms, and AI agents.

---

## Live Products

### 1. Website Compliance, GDPR, Pixel & Security Auditor
Audit **1 to 10,000 websites** for:
- **GDPR Cookie Banners & CMPs** (22+ platforms: OneTrust, Cookiebot, Usercentrics, Sourcepoint, CookieYes, Complianz, Didomi, Iubenda, etc.) + Google Consent Mode v2
- **Pre-Consent Tracking & Pixel Leaks** (Meta Pixel, GA4, Google Ads, TikTok, LinkedIn Insight, Hotjar, Clarity, HubSpot, Klaviyo, Intercom, etc. + `Set-Cookie` headers)
- **Legal Pages & Multi-Language Checks** (Privacy Policy, Terms, Cookie Policy, Imprint/Impressum + live HTTP 200 verification)
- **SSL/TLS Certificates, HTTP Security Headers (Grade A–F), Tech Stack & B2B Outreach Hooks**

**Use Hosted (Zero Setup):**
- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/website-compliance-auditor
- **RapidAPI Hub (Monthly Plans):** Search `Website Compliance, GDPR & Pixel Auditor` on RapidAPI

---

### 2. EU Company Registry, VIES VAT & KYB Sanctions Enricher
Verify and enrich **European businesses in real time** via 100% official open-data APIs:
- **EU VIES REST API** (all 27 EU member states + XI live VAT validation)
- **National Commercial Registries:** France (`INPI / SIRENE`), Norway (`Brreg`), Finland (`PRH / YTJ`), UK (`Companies House`)
- **GLEIF Global LEI Index** (covers all European jurisdictions + BIC/SWIFT codes)
- **Official OFAC SDN & Consolidated Sanctions Screening** + automated **0–100 KYB Trust Score**

**Use Hosted (Zero Setup):**
- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/eu-company-kyb-enricher
- **RapidAPI Hub / Hosted MCP:** `https://jotrix-api.onrender.com/mcp`

---

### 3. EU Public Tenders & Contract Award Signals (TED, UK, FR, CH)
Search live European public procurement RFPs AND B2B contract award winners via 4 official open-data APIs:
- **EU TED Search API v3** (27 EU member states + EEA)
- **UK Find a Tender OCDS API** (UK public tenders & awarded contracts)
- **France BOAMP OpenDataSoft API** (1.7M+ French national & municipal tenders)
- **Switzerland Simap.ch API v2** (Swiss federal, cantonal & municipal procurement)

**Use Hosted (Zero Setup):**
- **Apify Store (Pay-Per-Event + MCP):** https://apify.com/jotrix/eu-public-tenders-awards-api
- **RapidAPI Hub / Hosted MCP:** `https://jotrix-api.onrender.com/mcp`

---

## Connect to AI Agents via MCP (Claude, Cursor, VS Code, Windsurf)

### Option A: Hosted Remote MCP (Recommended — Zero Install)
Add this to your `claude_desktop_config.json`, `.cursor/mcp.json`, or `.mcp.json`:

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

### Option B: Local Python MCP Server (stdio)
```bash
git clone https://github.com/joroinc/jotrix.git
cd jotrix/products/01_website_auditor
pip install -r requirements.txt
python -m src.mcp_server
```

**Available MCP Tools:**
- `audit_website_compliance(url, mode="fast", verify_legal_links=True)` — Audit a single domain for GDPR banners, pre-consent pixels, legal pages, SSL & security headers.
- `audit_websites_batch(urls, mode="fast", concurrency=5)` — Audit up to 25 websites concurrently.
- `verify_eu_company_kyb(query, country_code, vat_number, check_sanctions=True)` — Verify European companies across official registries, VIES VAT, GLEIF LEI, and OFAC sanctions.
- `validate_eu_vat(vat_number)` — Live European Commission VIES VAT verification across all 27 EU states.
- `search_eu_public_tenders(query, country_code, cpv_code, days_back, limit)` — Search live open European public tenders across TED, UK FTS, France BOAMP, and Swiss Simap.
- `get_eu_contract_awards(query, country_code, cpv_code, days_back, limit)` — Retrieve B2B contract award signals showing companies that just won European government budgets.

---

## Roadmap
- [x] **Product #1:** Website Compliance, GDPR, Pixel & Security Auditor *(Live on Apify Store + RapidAPI + MCP)*
- [x] **Product #2:** Unified EU Company Registry, VIES VAT, GLEIF & Sanctions KYB Enricher *(Live on Apify Store + RapidAPI + MCP)*
- [x] **Product #3:** EU Public Tenders & Contract Award Signals *(Apify Store + RapidAPI + MCP)*
