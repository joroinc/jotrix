# Website Compliance, GDPR, Pixel & Security Auditor — by JOTRIX

Audit **1 to 10,000 websites** in minutes for **GDPR cookie consent banners (CMPs)**, **pre-consent tracking pixels**, **privacy & legal pages**, **SSL certificates**, **HTTP security headers**, and **tech stack**.

Built for **digital & GDPR agencies**, **B2B outbound teams (Clay, n8n, Make, HubSpot)**, **legaltech**, and **AI agents (MCP)**.

---

## What It Checks on Every Domain

1. **Pre-Consent Tracking & Pixel Leaks (20+ Trackers):**
   Detects whether **Meta Pixel, Google Analytics 4, Google Ads, TikTok Pixel, LinkedIn Insight, Hotjar, Microsoft Clarity, HubSpot, Klaviyo, Intercom, Segment, Mixpanel, Pinterest, Snap, X/Twitter, Criteo, Microsoft Ads** load without consent gating or drop tracking cookies (`_fbp`, `_ga`, `_ttp`, `_clck`, etc.) before consent.
   *Smart accuracy:* Recognizes **Google Consent Mode v2** default-denied configurations and does **not** penalize privacy-friendly cookieless analytics (**Plausible**, **Fathom**).
2. **Cookie Banner & CMP Detection (22+ Platforms):**
   OneTrust, Cookiebot, CookieYes, Usercentrics, Complianz, Quantcast, Didomi, Iubenda, Borlabs Cookie, Termly, Osano, TrustArc, Axeptio, CookieScript, Consentmanager, CookieFirst, Klaro, Real Cookie Banner, Sourcepoint, Pandectes, Shopify Privacy, Ketch, plus generic banners.
3. **Legal Pages & Multi-Language Verification (EN / DE / FR / ES / IT / BG):**
   Detects Privacy Policy, Terms of Service, Cookie Policy, **Imprint / Impressum** (crucial for DACH/EU), extracts `privacy@`/`dpo@` emails, and verifies the Privacy Policy URL does not return a 404/500 error.
4. **SSL/TLS & HTTP Security Headers:**
   Real TLS certificate validation (issuer, protocol, exact days to expiry) + Security Header Grade (`A`–`F`) across `HSTS`, `CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy`.
5. **Tech Stack & Ready-to-Use B2B `outreach_hook`:**
   Identifies Shopify, WooCommerce, WordPress, Webflow, Magento, Next.js, Cloudflare, Stripe, etc., and generates a crisp 1-sentence factual summary ready for CRM enrichment or outreach.

---

## Example Output (Compact, LLM & CRM Friendly)

```json
{
  "domain": "example-store.com",
  "compliance_score": 42,
  "risk_level": "CRITICAL",
  "security_grade": "D",
  "cmp_detected": [],
  "pre_consent_trackers": ["Meta Pixel", "Google Analytics 4", "TikTok Pixel"],
  "pre_consent_cookies": ["_fbp", "_ga"],
  "tech_stack": ["Cloudflare", "Shopify", "Stripe"],
  "outreach_hook": "example-store.com scored 42/100 (CRITICAL risk): fires Meta Pixel, Google Analytics 4, TikTok Pixel before user consent; has no detected cookie banner/CMP; scores Grade D on HTTP security headers."
}
```

---

## Pay-Per-Event Pricing (Fair & Transparent)
You are **only charged for successfully audited domains** (unreachable/invalid domains are free):
* `domain-fast-audit` — Lightweight HTTP-first audit (recommended for bulk lists of 100–10,000 domains).
* `domain-deep-audit` — Full browser pre-consent network & cookie capture.

## Use Cases
* **Agencies & Consultants:** Enrich 1,000 Shopify/B2B prospects in Clay/n8n and filter for `risk_level == "CRITICAL"` or `flags.has_pre_consent_trackers == true`.
* **Compliance & Legal Teams:** Monitor client portfolios weekly for expired SSL certs, broken Privacy Policy links, or accidental pixel leaks.
* **AI Agents (MCP):** Plug directly into Claude, Cursor, or LangChain via Apify MCP to evaluate any company's website risk in real time.
