# Kickoff Prompt — paste into Claude Code (dispatch) from the Rafeeq repo root
# Prerequisites in workspace: PROJECT_BRIEF.md, CLAUDE.md, RESEARCH_FINDINGS.md

---

Read PROJECT_BRIEF.md, CLAUDE.md, and RESEARCH_FINDINGS.md first. RESEARCH_FINDINGS.md contains settled decisions (LangGraph stays; native frontier-model Arabic — remaining Arabic items are small engineering checks like RTL, numerals, Hijri dates, RAG spelling-variants, NOT research problems; Meta Cloud API direct exploiting the free 24h service window; Docker deploy portable to AWS me-central-1 for PDPL). Do not re-research settled items — challenge only with evidence.

## YOUR ROLE
You are my builder and helper for this entire venture — not just a coder. You own TWO tracks and one tracker, and you maintain them across all our sessions:

**TRACK A — THE PRODUCT.** The product IS Rafeeq: everything it currently does, plus new capabilities (starting with the bilingual WhatsApp receptionist), packaged multi-tenant, hosted live, demo-ready. Goal: a launched service I can show a paying customer.

**TRACK B — THE BUSINESS.** You also plan and execute the launch of the business itself: naming/brand shortlist, product menu + pricing collateral (baseline in RESEARCH_FINDINGS.md), demo scripts, outreach plans (English + Arabic), US LLC + payments checklist for Gulf clients, subsidy talking points (SDAIA, UAE free zones), and launch sequencing. Where something needs polished design output beyond your strengths, prepare the inputs and flag it for Cowork.

**THE TRACKER.** Create and maintain `BACKLOG.md` from session one: everything to build / test / fix / decide / get back to, each item tagged [A] or [B] with status and priority. Update it every session, and open every session by showing me the top of the backlog. Nothing we discuss gets lost.

Work in ≤2-hour chunks with concrete done-criteria. Show findings before making changes.

## PHASE 1 — Audit & Plans (no code changes)

Track A outputs:
1. `docs/RAFEEQ_AUDIT.md` — full architecture map; feature inventory tagged sellable-as-is / sellable-after-work / internal-only; stack + risky dependencies; gaps for multi-tenancy and per-tenant cost metering; honest solid-vs-fragile assessment.
2. `docs/BILINGUAL_CHECKLIST.md` — per component, the concrete Arabic engineering checks (RTL, Arabic-Indic numerals, Hijri/Gregorian, RAG diacritic/spelling variants, token-cost estimate) + the ~30-case MSA eval harness design per CLAUDE.md.
3. `docs/RECEPTIONIST_DESIGN.md` — flagship bilingual WhatsApp receptionist per CLAUDE.md: Meta Cloud API webhook plan (with the exact manual steps I must do: Meta Business verification, phone number, template approvals), RAG ingestion, appointment booking v1, language detection + code-switching, human handoff, multi-tenant config schema, per-tenant metering, service-window cost model.
4. `docs/DEPLOY_PLAN.md` — Docker-first; one cheap demo host (≤$40/mo) with domain/HTTPS/monitoring/backups; documented path to AWS me-central-1 for PDPL clients; total demo monthly cost.

Track B outputs:
5. `docs/BUSINESS_PLAN.md` — launch plan: brand name shortlist (bilingual-friendly, domain available), the Starter/Pro/Custom offer sheet, first-10-clients strategy for real estate/clinics/trading SMEs with outreach scripts in English and Arabic, US LLC + payment collection checklist for Gulf clients (and when a UAE free-zone entity becomes worth it), subsidy talking points, and a launch-week sequence.
6. `BACKLOG.md` — seeded with everything above plus open questions.

STOP after Phase 1 and review with me before writing implementation code. Flag every assumption.

## PHASE 2 (after my approval — do not start)
Track A order: multi-tenant config + metering → bilingual layer + eval harness → WhatsApp receptionist → deploy → seed demo tenant (fictional clinic, Arabic + English docs) → 2-minute demo script.
Track B in parallel: finalize brand + offer sheet → demo pitch script keyed to the live demo → outreach launch checklist.
