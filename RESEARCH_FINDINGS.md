# RESEARCH_FINDINGS.md — Validated Facts & Settled Decisions (researched July 2026)

This document contains verified market and technology findings. Dispatch: treat the DECISIONS below as settled — do not re-research them. Flag disagreement with evidence instead.

## 1. Market Validation (Gulf SMB AI agents)
- The market is real and transacting NOW. Gulf agencies sell bilingual WhatsApp AI chatbots at:
  - UAE SMB benchmark: ~AED 5,000–8,000 (≈$1,400–2,200) one-time setup + AED 1,500–3,000/month (≈$400–800/mo) including WhatsApp API fees; typical go-live in ~14 days. (CrankUp UAE, 2026)
  - Broader range: simple WhatsApp bot $5,000–8,000; multi-system integrations $15,000–25,000. UAE dev-shop builds start ~AED 15,000; mid-tier with CRM+WhatsApp ~AED 50,000; Saudi enterprise from SAR 75,000. (aimakers.co, Hashed System, Competenza, 2026)
- ROI story that sells: payback in 2–4 months; WhatsApp bots often pay for themselves in ~6 weeks. Real case: Dubai real estate chatbot cut response time 18 min → 3 sec, closed deals 9 → 14/month within 60 days.
- Gulf runs on WhatsApp (smartphone penetration >96–99%); customers inquire, get quotes, and close deals on WhatsApp.
- Government tailwinds: Saudi declared 2026 "Year of AI" (SDAIA programs fund SMB adoption); UAE free-zone programs (DMCC, DAFZA, DIFC) can offset 20–40% of implementation costs; Mohammed bin Rashid Innovation Fund offers zero-interest tech-adoption loans. USE THESE IN SALES PITCHES.
- Competitors (proof of demand; mostly enterprise-focused, SMB less served): CrankUp (UAE), Arabot (Aramex, gov clients), Labiba.ai (KSA), Botplus (UAE), Mint Digital (UAE), Competenza (UAE/KSA), plus SaaS platforms (Go4whatsup, Freshchat ~$15/agent/mo, Tidio, Botpress).
- Competitive bar: leading Gulf solutions already market "MSA + Khaleeji dialect natively." MSA is v1 minimum; a dialect-tone pass is a fast follow, not a someday item.
- Hot verticals with proven demand: real estate (RERA-compliant lead capture), clinics/healthcare, hospitality/restaurants, trading/logistics SMEs, e-commerce.

## 2. Arabic AI — SETTLED DECISION
- 2026 benchmarks: frontier models (GPT-5, Gemini 2.5 Pro, Claude) score HIGHEST on Arabic dialogue/cultural benchmarks — beating Arabic-specialized models (Jais-2, ALLaM, Fanar).
- DECISION: build natively on frontier model APIs (Claude primary; keep provider-agnostic via LangGraph). NO translation layer, NO Arabic-specialized model, NO fine-tuning for v1.
- Still build the Arabic eval harness (~30 MSA test conversations) — it's for regression-testing prompts and picking the cheapest model tier that passes, not for choosing an architecture.
- Known Arabic gotchas to test: RTL rendering, Arabic-Indic vs Western numerals, Hijri/Gregorian dates, diacritic/spelling variants in RAG retrieval, token inflation (~1.5–2x English cost per response).

## 3. WhatsApp Business API — SETTLED FACTS (2026 rules)
- Billing is per-message since July 1, 2025 (conversation model retired). Categories: Marketing / Utility / Authentication (paid) and Service (FREE).
- KEY ECONOMIC FACT: all replies within the 24-hour customer-initiated service window are FREE and unlimited. A receptionist bot that responds to inbound customers ≈ $0 Meta fees. Architect everything customer-initiated (Click-to-WhatsApp links/ads open free windows).
- Paid template messages (e.g., appointment reminders sent later): roughly SAR 0.04–0.06 utility / SAR 0.17–0.21 marketing in KSA; similar small AED figures in UAE. Saudi marketing rate increased April 1, 2026. Local SAR/AED billing available since April 1, 2026.
- Access: Meta Cloud API directly (no platform fee) or via a BSP (Twilio, 360dialog, etc. — adds markup, typically $30–500/mo platform fees). DECISION: start with Meta Cloud API direct for the demo; consider a BSP only if a client needs their features.
- Requirements to plan for: Meta Business verification, a dedicated phone number per business, pre-approved message templates for outbound.
- LLM run-cost reality check: a 5,000-conversation/month support bot costs roughly $7–55/month in model tokens depending on tier (2026 Dubai agency data). Tokens are NOT the cost driver; engineering is.

## 4. Stack — SETTLED DECISION
- LangGraph remains a top production choice in 2026 (most production mileage: Klarna, Uber, LinkedIn; durable execution, checkpointing, LangSmith observability). Rafeeq's existing foundation stands — no framework migration.
- Complementary options if useful: Claude Agent SDK (note: from June 15, 2026 SDK usage on subscription plans draws from a separate monthly Agent SDK credit — $20 Pro / $100 Max 5x / $200 Max 20x); LlamaIndex for retrieval inside LangGraph nodes.
- Model routing: cheap tier (e.g., Haiku-class) for simple turns, mid tier (Sonnet-class) for reasoning turns. Route by intent to control cost.

## 5. Hosting & Compliance — DECISION WITH A COMPLIANCE FLAG
- Saudi PDPL (and UAE PDPL) matter: finance, healthcare, and government-adjacent clients have data-residency expectations. Since clinics are a target vertical, design for region-portable deployment from day one.
- In-region options exist: AWS Bahrain (me-south-1) and AWS UAE (me-central-1). Enterprise Gulf buyers increasingly ask for PDPL posture (consent capture, audit logs, data processing agreement).
- DECISION: containerized deployment (Docker) so the same build runs on a cheap VPS (Hetzner/DigitalOcean, ~$10–40/mo) for the demo AND on AWS me-central-1 when a client requires residency. Note: model API calls still leave the region — disclose this honestly; offer in-region model options later only if a deal demands it.
- Budget for full demo environment: ~$30–80/month (VPS + domain + WhatsApp number + tokens).

## 6. Pricing (ours, benchmarked to market)
- Starter: bilingual WhatsApp receptionist (FAQ RAG + appointment booking + human handoff): $2,000–3,500 setup + $450–800/mo. Matches AED market range; undercuts dev-shop builds.
- Pro: receptionist + CRM/calendar integration + outbound reminders (utility templates): $5,000–9,000 setup + $800–1,500/mo.
- Custom agent work (Rafeeq-derived multi-agent): from $12,000, scoped.
- Position against: DIY SaaS ($15–150/mo, generic, poor Arabic UX) below us; enterprise agencies (SAR 75K+) above us. Our lane: "enterprise-grade agent engineering at SMB prices, Arabic-first, US-built."
