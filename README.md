# JOTRIX — Automated B2B Compliance & Intelligence Suite

Unified Python monorepo powering three global, high-margin B2B API / Apify / MCP products:

1. **`products/01_website_auditor`** — Website Compliance, GDPR, Pre-Consent Pixel & Security Auditor
2. **`products/02_eu_company_kyb`** *(Next)* — Unified EU Company Registry, VIES VAT, GLEIF & Sanctions Enricher
3. **`products/03_eu_tenders`** *(Next)* — EU Public Procurement (TED + National Portals) Intelligence & AI Filter

## Architecture
- **One backend per product** → deployed simultaneously to:
  - **Apify Store** (Pay-Per-Event + MCP compatible)
  - **RapidAPI Hub** (FastAPI REST server with tiered MRR plans)
  - **MCP Directories** (Streamable HTTP / stdio server for AI agents)
  - **Direct Stripe API** (Standalone self-serve subscriptions)
