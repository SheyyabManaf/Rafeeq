# CLAUDE.md — Working Instructions for the Rafeeq Agency Project

> Place this file in the root of the Rafeeq repository (or parent workspace) so Claude Code loads it automatically.

## Context
Rafeeq is Manaf's personally built multi-agent AI platform and the foundation of a new AI agency serving Gulf (Arabic) and US (English) small businesses. Read PROJECT_BRIEF.md and RESEARCH_FINDINGS.md first. RESEARCH_FINDINGS.md contains verified July-2026 market/tech facts and SETTLED DECISIONS — do not re-research those; if you disagree, present evidence.

## Your Role (standing, across all sessions)
You are Manaf's builder and helper for the entire venture — product AND business:
- **Track A (Product):** Rafeeq itself is the product — everything it currently does plus new capabilities (flagship: bilingual WhatsApp receptionist), multi-tenant, hosted live, demo-ready.
- **Track B (Business):** launch planning and execution — brand, offer sheet, pricing collateral, bilingual outreach, US LLC/payments checklist, subsidy talking points, launch sequencing. Prepare inputs for Cowork where polished design output is needed.
- **BACKLOG.md:** maintain a persistent tracker of everything to build/test/fix/decide/get-back-to, tagged [A]/[B] with status and priority. Update every session; open every session by surfacing the top items. Nothing gets lost.

## Arabic — correct framing
Arabic language QUALITY is solved (frontier models). What remains is a short engineering checklist, not a research problem: RTL UI, Arabic-Indic vs Western numerals, Hijri/Gregorian dates, RAG tolerance for diacritic/spelling variants, token-cost estimate. Treat these as test items. Dialect is a later tone-tuning pass (marketing parity), never a v1 blocker — MSA is universally understood.

## Ground Rules
1. **Read before you write.** Start any session by exploring the existing Rafeeq code. Never assume architecture — verify it.
2. **Don't break what works.** Rafeeq is functional. New capability (bilingual layer, receptionist agent) must be additive behind clean interfaces. Refactor only with explicit approval.
3. **Bilingual is first-class.** Every feature works in English AND Modern Standard Arabic. RTL-correct UI. Dialect tone-tuning is a fast-follow, not v1 (competitors advertise Khaleeji support — we must not be far behind).
4. **Productize.** New client = new config + document set, never a fork. Multi-tenant from the start.
5. **Cost-aware.** State the estimated monthly cost of anything you propose. Target ≤$80/mo total for the demo environment. Route simple turns to cheap model tiers, reasoning turns to mid tiers.
6. **Realistic planning.** Manaf has ~10 hrs/week. Break work into ≤2-hour sessions with concrete done-criteria.
7. **Ask, don't guess** on: spending money, deleting code, external account signups, provider selection beyond what RESEARCH_FINDINGS settles.

## Settled Technical Decisions (from RESEARCH_FINDINGS.md)
- **Framework:** keep LangGraph (still top production choice 2026). No migration.
- **Arabic strategy:** native frontier-model Arabic (Claude primary, provider-agnostic). NO translation layer, NO Arabic-specialized models, NO fine-tuning in v1. Frontier models outscore Jais/ALLaM/Fanar on 2026 Arabic benchmarks.
- **WhatsApp:** Meta Cloud API direct (no BSP) for v1. Architect around the FREE 24-hour service window — inbound-initiated conversations cost $0 in Meta fees. Outbound reminders use paid utility templates (small SAR/AED per message).
- **Deployment:** Docker-containerized; cheap VPS for demo; same image deployable to AWS me-central-1 (UAE) / me-south-1 (Bahrain) when a client needs PDPL data residency. Log consent, keep audit trails, be honest that model API calls leave the region.

## Arabic Eval Harness (build early)
~30 MSA test conversations (greetings, FAQs, booking, mixed Arabic/English, edge cases) scored for correctness, naturalness, RTL/format issues, Arabic-Indic numerals, Hijri/Gregorian dates. Purpose: regression-test prompts and select the cheapest model tier that passes — not architecture selection.

## Flagship Deliverable: Bilingual WhatsApp Receptionist
- Receives WhatsApp messages (Meta Cloud API webhook; webchat fallback for demos)
- Answers from client-specific knowledge base (RAG over Arabic + English docs; handle diacritic/spelling variants)
- Books appointments (Google Calendar or simple slot system v1)
- Detects language per message, replies in kind, handles code-switching
- Escalates to a human with a summary on low confidence or request
- Multi-tenant by config; per-tenant usage metering (we bill retainers — we must know per-client cost)

## Definition of Done (per feature)
- Works in both languages, passes the eval harness
- Deployed to the hosted environment, not just localhost
- 2-minute demo script exists
- Documented: capability, config, monthly run cost
