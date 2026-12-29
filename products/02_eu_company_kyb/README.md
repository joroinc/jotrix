# EU Company Registry, VIES VAT & KYB Sanctions Enricher — by JOTRIX

Verify and enrich **European businesses in real time** through a **single unified schema** backed 100% by **official government & open-data APIs** (zero fragile HTML scraping, zero proxy failures).

Built for **fintech KYC/KYB onboarding**, **B2B sales & outbound enrichment (Clay, n8n, Make, HubSpot)**, **accounting & ERP VAT automation**, and **AI agents (MCP)**.

---

## Official Data Sources Connected

1. **EU VIES REST API (All 27 EU Member States + XI):** Live European Commission VAT validation + official registered company name & address, with automatic retry handling for national tax office rate limits.
2. **France Official Registry (`INPI / SIRENE` via `api.gouv.fr`):** SIREN, active/ceased status, incorporation date, NAF/NACE code, employee band, directors/officers, and automatic French VAT derivation.
3. **Norway Official Registry (`Brønnøysundregistrene / Brreg`):** OrgNr, bankruptcy (`konkurs`) and liquidation flags, exact employee count, NACE industry, website, and registered address.
4. **Finland Official Registry (`PRH / YTJ v3`):** Business ID (`Y-tunnus`), insolvency/liquidation flags, main business line, website, and automatic Finnish VAT derivation.
5. **GLEIF Global LEI Index (All of Europe — DE, NL, CH, ES, IT, PL, AT, BE, SE, IE, BG, UK & Global):** Official 20-char LEI code, national registration number, legal status, BIC/SWIFT codes, and headquarters address.
6. **UK Companies House Official API (Optional Key):** Full UK company status, insolvency history, SIC codes, and active directors.
7. **Official Sanctions Screening (`US OFAC SDN` + `OFAC Consolidated`):** Automatic 24h-cached screening against official Treasury sanctions lists with normalized legal-suffix matching.

---

## Example Output (Clean, LLM & CRM Ready)

```json
{
  "query": "Equinor",
  "country_code": "NO",
  "legal_name": "EQUINOR ASA",
  "entity_status": "ACTIVE",
  "registration_number": "923609016",
  "lei_code": "OW6OFBNCKXC4US5C7523",
  "sanctions_hit": false,
  "kyb_trust_score": 90,
  "risk_level": "LOW",
  "sources_used": ["NO_BRREG", "GLEIF_LEI"],
  "kyb_summary": "EQUINOR ASA: ACTIVE | LEI verified | Sanctions clear — KYB Trust Score 90/100 (LOW risk)."
}
```

---

## Pay-Per-Event Pricing (Transparent & High-Value)
You are **only charged for completed checks**:
* `company-kyb-check` — Unified official registry + VIES VAT + GLEIF LEI + Sanctions verification per company.
