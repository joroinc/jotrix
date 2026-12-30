# JOTRIX — Zero-Budget Organic Distribution & Traction Pack

The first 20–50 real testers unlock Apify Store & RapidAPI internal search rankings. Run these 4 one-time seeding actions (takes ~20 minutes total) — zero cold calling, zero daily posting.

---

## Action 1: Publish 2 Bonus SEO Task Pages on Apify Store (5 minutes)
Just like the Task page you published for Product #1, create 1 SEO Example Task page for Product #2 and Product #3 in Apify Console (`Save as a new task` → `Publish task`):

- **Product #2 Task Title:** `Bulk EU VAT (VIES) & OFAC Sanctions Check for B2B Onboarding`
  - **SEO Description:** `Verify European companies and EU-27 VAT numbers via VIES, France SIRENE, Norway Brreg, Finland PRH, GLEIF LEI, and OFAC sanctions in one run.`
- **Product #3 Task Title:** `Daily EU & UK Government Contract Award Signals (B2B Leads)`
  - **SEO Description:** `Track companies that just won public sector contracts across EU TED, UK Find a Tender, France BOAMP, and Switzerland Simap.ch.`

---

## Action 2: Submit the 3 Free Templates to n8n Creator Hub (`creators.n8n.io`)
Files ready to import in `D:\Projects\Jotrix\templates\`:
1. `01_n8n_gdpr_pixel_lead_auditor.json`
2. `02_n8n_eu_kyb_vat_onboarding.json`
3. `03_n8n_eu_tender_award_radar.json`

Every n8n user who installs a template sees your Apify Actor ID (`jotrix~...`) pre-wired inside the HTTP Request node.

---

## Action 3: Ready-to-Post Value Share for `r/n8n` (Copy-Paste)

**Title:** `I built 3 free n8n templates for EU B2B compliance & lead signals (GDPR pixel leaks, VIES/KYB sanctions, and EU government contract winners)`

**Body:**
```markdown
Hey r/n8n — I put together 3 lightweight n8n workflow templates that solve boring European B2B compliance & outbound tasks using 100% official open-data APIs (no fragile browser scraping or proxies):

1. **Website GDPR & Pre-Consent Pixel Leak Auditor:** Scans a list of domains for 22+ CMP cookie banners, pre-consent pixels (Meta, GA4, TikTok, LinkedIn, Hotjar, Clarity), broken privacy policy links, SSL, and HTTP security headers — then filters HIGH/CRITICAL sites with a 1-line summary.
2. **EU Company KYB, VIES VAT & OFAC Sanctions Check:** Takes a new B2B lead/company and checks official European registries (EU-27 VIES VAT, France INPI/SIRENE, Norway Brreg, Finland PRH, GLEIF LEI) + OFAC SDN sanctions in one unified JSON.
3. **Daily EU Government Contract Award Radar:** Pulls companies that *just won* public contracts across EU TED v3, UK Find a Tender, France BOAMP, and Switzerland Simap.ch (great B2B buying signal for subcontractors/SaaS).

All 3 n8n JSON templates + open-source Python code (MIT) are in the repo here:
https://github.com/joroinc/jotrix

If you don't want to self-host, they're also live as Pay-Per-Event Apify Actors (`https://apify.com/jotrix`) and as a single hosted MCP server (`https://jotrix-api.onrender.com/mcp`) with a free sandbox tier.

Happy to add more European national registries (thinking Poland KRS / Czechia ARES / Swiss Zefix next) if anyone needs a specific country!
```

---

## Action 4: Ready-to-Post Technical Share for `r/webscraping` or `r/SaaS` (Copy-Paste)

**Title:** `Wrapping ugly European government Open-Data APIs into unified JSON + MCP tools (TED v3, UK OCDS, France SIRENE/BOAMP, Norway Brreg, Finland PRH, VIES, GLEIF)`

**Body:**
```markdown
Instead of fighting Cloudflare/antibot on social media scrapers, I spent the last two days building a small suite of 100% official Open-Data API wrappers + a lightweight HTTP-first GDPR/pixel auditor in Python (FastAPI + Apify + Streamable HTTP MCP):

- **EU Company KYB:** Combines EU-27 VIES REST, France `recherche-entreprises.api.gouv.fr`, Norway `data.brreg.no`, Finland `avoindata.prh.fi`, GLEIF LEI, and cached OFAC SDN CSVs into one normalized 0-100 Trust Score (~300ms/company).
- **EU Public Tenders & Award Signals:** Queries EU TED v3, UK Find a Tender OCDS, France BOAMP, and Swiss Simap v2 in parallel (~1s total) to extract both active RFPs and fresh contract winners.
- **Website GDPR & Pixel Auditor:** Pure `httpx` + `lxml` + `certifi` TLS checks (~400ms/domain, ~$0.0001 compute cost).

Repo (MIT, includes FastAPI gateway + stateless Streamable HTTP MCP router):
https://github.com/joroinc/jotrix

Live Apify Store profile: https://apify.com/jotrix

Sharing in case the official EU open-data endpoints list or the stateless FastAPI MCP router saves someone a weekend of digging through government docs!
```
