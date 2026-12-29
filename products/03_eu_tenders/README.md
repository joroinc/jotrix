# EU Public Tenders & Contract Award Signals (TED, UK, FR, CH) — by JOTRIX

Unified pan-European public procurement intelligence powered **100% by official government open-data APIs** (zero HTML scraping, zero proxy overhead).

Monitor **active bidding opportunities (RFPs)** AND **B2B Contract Award Signals** (companies that just won fresh government budgets) in one clean, normalized JSON schema.

---

## 4 Official Portals Connected

1. **EU TED Search API v3 (`EU_TED`):** All 27 EU member states + EEA (Germany, Netherlands, Spain, Italy, Poland, Sweden, Belgium, Austria, Bulgaria, etc.) — open calls (`cn-standard`) and contract award notices (`can-standard`).
2. **UK Find a Tender OCDS API (`UK_FTS`):** Official UK public procurement notices and awarded contracts with winning vendor names and contract values.
3. **France BOAMP OpenDataSoft API (`FR_BOAMP`):** 1.7M+ French national, regional, and municipal tenders (including sub-threshold MAPA contracts not listed on TED).
4. **Switzerland Simap.ch API v2 (`CH_SIMAP`):** Federal, cantonal, and municipal Swiss tenders & contract awards in DE/FR/IT/EN.

---

## Two High-Value Modes
* **`open_tenders`:** Capture active RFPs filtered by keyword, CPV sector (`72` IT/Software, `45` Construction, `33` Medical, `79` Consulting, `09` Energy), country, and exact days until deadline.
* **`award_signals`:** Identify vendors that **just won public sector contracts** — ideal for B2B outbound teams, subcontractors, SaaS vendors, and Clay/n8n pipelines (pairs directly with **JOTRIX EU Company & KYB Enricher**).

---

## Pay-Per-Event Pricing
* `tender-record` — Charged per normalized tender or award signal returned.
