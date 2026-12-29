# JOTRIX Product #1 — Publishing Guide (Apify Store + RapidAPI + MCP)

## 1. Apify Store (Pay-Per-Event + MCP)
Recommended pricing events to configure in **Apify Console → Actor → Monetization → Pay per event**:
- `domain-fast-audit`: **$0.005 / domain** ($5 per 1,000 domains — ~92% net profit margin on lightweight HTTP runs!)
- `domain-deep-audit`: **$0.025 / domain** ($25 per 1,000 domains)

**Deployment options:**
1. **Easiest (No local Node/CLI needed):** Push `D:\Projects\Jotrix` to a GitHub repo, then in Apify Console choose **Create Actor → Import from GitHub** and point to subdirectory `products/01_website_auditor`. Every `git push` auto-builds the Actor!
2. **Or via Apify CLI:** `apify login` → `cd D:\Projects\Jotrix\products\01_website_auditor` → `apify push`.

**Store Listing SEO Settings:**
- **Title:** `Website Compliance, GDPR, Pixel & Security Auditor`
- **Categories:** `SEO & Marketing`, `Developer Tools`, `Business`, `AI`
- **Enable MCP:** Turn on Apify MCP Store compatibility so AI agents can discover & invoke the Actor automatically.

---

## 2. RapidAPI Hub (Tiered Monthly Subscriptions — MRR)
1. Deploy `products/01_website_auditor/Dockerfile.api` to **Railway**, **Render**, or **Fly.io** ($5/mo tier).
2. Set env var `JOTRIX_RAPIDAPI_SECRET=<your_secret_from_rapidapi>`.
3. In **RapidAPI Studio**, create API **`JOTRIX Website Compliance & Pixel Auditor`**:
   - `GET /v1/audit?url={domain}&mode=fast`
   - `POST /v1/audit/batch`
4. Suggested Monthly Plans:
   - **Basic (Free):** 50 audits/month (lead magnet + testing)
   - **Pro ($19/mo):** 2,500 audits/month
   - **Ultra ($59/mo):** 12,000 audits/month
   - **Mega ($149/mo):** 50,000 audits/month

---

## 3. MCP Directories & n8n Template (Zero-Cost Organic B2B Distribution)
- Submit the GitHub repo / Apify MCP URL to: **Smithery.ai**, **Glama.ai**, **PulseMCP**, **mcp.so**.
- Upload `templates/n8n_gdpr_lead_auditor.json` to **n8n Creator Templates** so agencies discover JOTRIX organically.
