# Rafeeq Telemetry Field Inventory

This inventory tracks what production telemetry can support today. Update it
after running `kql/rafeeq_trace_field_discovery.kql` against production.

## Discovery results (June 2025)

Discovery queries were run against `<core-appinsights>` covering 7 days / 150,021 dependency rows.
Simple Assistant validation was then run against `<assistant-appinsights>` over 24 hours / 66,554 dependency rows.

| Area | Evidence | Current status |
|---|---|---|
| Backend traffic, failures, latency | `requests` queries returned rows from `<backend-appinsights>` | ✅ Available |
| Core conversation volume | Core `dependencies` where `name == "agent"` returned rows | ✅ Available |
| Core capability mix | Core dependency-name grouping returned rows | ✅ Available |
| Core exceptions | Core `exceptions` returned rows | ✅ Available |
| Core dependency latency | Core dependency breakdown and span histogram returned rows | ✅ Available |
| Active users by owner OID | Core `customDimensions.metadata.owner` — 97.67% of spans populated | ✅ Available |
| Top users by chat count | Core owner OID query returned rows — 2,259 distinct owners in 7 days | ✅ Available |
| Token totals | **Confirmed via `llm.token_count.prompt/completion/total`** — 15,430 LLM spans with token data | ✅ CONFIRMED |
| Daily token trend | Same fields, bin by day — fully queryable | ✅ CONFIRMED |
| Model/deployment | **Confirmed via `llm.model_name`** — gpt41-mini, gpt41, gpt-5.2, gpt5-mini, gemini variants | ✅ CONFIRMED |
| Provider | **Confirmed via `llm.provider`** — `azure`, `google` | ✅ CONFIRMED |
| Assistant ID | **Confirmed via `metadata.assistant_id`** — in 97.67% of spans | ✅ CONFIRMED |
| Deep research flag | **Confirmed via `metadata.deep_research_mode`** boolean in metadata JSON | ✅ CONFIRMED |
| Current agent | **Confirmed via `metadata.current_agent`** — agent UUID in metadata JSON | ✅ CONFIRMED |
| Thread / session ID | `session.id` — 146,592 rows, 100% populated | ✅ CONFIRMED |
| Simple Assistant telemetry | `<assistant-appinsights>` returned 66,554 dependency rows in 24h | ✅ CONFIRMED |
| SA metadata coverage | `customDimensions.metadata` present on 18,540 SA spans in 24h | ✅ Available |
| SA model coverage | `llm.model_name` present on 2,351 SA spans in 24h | ✅ Available |
| SA token coverage | `llm.token_count.total` present on 1,404 SA spans in 24h | ✅ Available |

### Why the old token queries returned no_data

The old queries used `customDimensions['app.response.input_tokens']` — that custom field never existed in Core traces. The real token fields follow the OpenInference/OpenTelemetry standard:
- `llm.token_count.prompt` → input tokens
- `llm.token_count.completion` → output tokens
- `llm.token_count.total` → total tokens

These are direct flat keys under `customDimensions`, not nested JSON. 15,430 of the 150,021 spans are LLM-type spans and carry these values. The other spans (CHAIN, AGENT, TOOL) are orchestration spans and do not carry token counts — which is correct behavior.

## Known production resources

| Resource | App Insights app ID | Current status |
|---|---|---|
| `<core-appinsights>` | `0d748929-ea88-419b-b137-4a1d99f7dcb1` | Known |
| `<backend-appinsights>` | `20255769-df33-4810-9ebf-682d436c9240` | Known |
| `<ui-appinsights>` | `6234cf67-e988-4ace-8c9d-40f13b9b8532` | Known |
| `<assistant-appinsights>` | `8f120481-6f60-4a8e-84de-a2ba0ab14c40` | Known |

## Field inventory matrix

| Dashboard field | Candidate telemetry location | Discovery query | Status | Notes |
|---|---|---:|---|---|
| Conversation timestamp | Core `dependencies.timestamp` | D1, D2 | ✅ Available | Used for hourly/daily/monthly buckets |
| Full conversation count | Core `dependencies.name == "agent"` | D1, D16 | ✅ Available | Top-level LangGraph run spans |
| Conversation success/failure | Core `dependencies.success` | D12 | ✅ Available | Check against exceptions for accuracy |
| Conversation latency | Core `dependencies.duration` | D13 | ✅ Available | P50/P95/P99 supported |
| User owner ID | Core `customDimensions.metadata` → `owner` | D3, D14 | ✅ Available | Azure AD OID; 97.67% populated |
| Email/CWS | Not in raw traces | N/A | 🔶 Requires enrichment | Join owner OID to backend/Graph/HR source |
| Organizational unit | Not in raw traces | N/A | 🔶 Requires enrichment | Join owner OID/email to org lookup |
| Built-in agent/capability | Core dependency `name` | D4, D11 | ✅ Available | gateway, supervisor, data_analyst, etc. |
| Simple assistant ID | Core `customDimensions.metadata` → `assistant_id` | D9 | ✅ Available | UUID; 97.67% populated; backend needs name lookup |
| Model/deployment | Core `customDimensions['llm.model_name']` | D5, D8 | ✅ CONFIRMED | gpt41-mini, gpt41, gpt-5.2, gpt5-mini, gemini variants |
| LLM provider | Core `customDimensions['llm.provider']` | D5, D8 | ✅ CONFIRMED | `azure` or `google` |
| Input tokens | Core `customDimensions['llm.token_count.prompt']` | D6, D7 | ✅ CONFIRMED | 15,430 LLM spans; 0 on non-LLM spans (correct) |
| Output tokens | Core `customDimensions['llm.token_count.completion']` | D6, D7 | ✅ CONFIRMED | Same spans as input tokens |
| Total tokens | Core `customDimensions['llm.token_count.total']` | D6, D16 | ✅ CONFIRMED | Same spans as input/output |
| Cache-read tokens | Core `customDimensions['llm.token_count.prompt_details.cache_read']` | N/A | ✅ Available | 8,508 rows; useful for cost estimation |
| Thread / session ID | Core `customDimensions['session.id']` | D1 | ✅ Available | 100% populated on all spans |
| Deep research flag | Core `customDimensions.metadata` → `deep_research_mode` | D15 | ✅ Available | Boolean; present in metadata JSON |
| Current agent UUID | Core `customDimensions.metadata` → `current_agent` | D4 | ✅ Available | UUID; backend needs name lookup from registry |
| Span kind | Core `customDimensions['openinference.span.kind']` | D4 | ✅ Available | CHAIN, AGENT, LLM, TOOL |
| Backend endpoint health | Backend `requests` | D13 | ✅ Available | Run against backend App Insights resource |
| Backend per-user ID | Backend request custom dimensions | N/A | ❌ Broken | `user_id` is `unknown` in most backend requests |
| Exceptions/problem IDs | Core `exceptions` | D12 | ✅ Available | `type`, `problemId`, `outerMessage` |
| Agent create/update date | Backend registry data | N/A | 🔶 Registry only | No lifecycle telemetry events emitted today |
| Infrastructure cost | Azure Cost Management exports | N/A | 🔶 Separate source | Not in App Insights traces |

## Discovery result template

Use this table after each production run.

| Resource | Query | Result | Decision |
|---|---:|---|---|
| `<core-appinsights>` | 7 | Complete | Promote owner, assistant_id, and coverage findings into dashboard datasets |
| `<core-appinsights>` | 8 | Complete | Promote `llm.model_name` and `llm.provider` |
| `<core-appinsights>` | 9 | Complete | Promote `llm.token_count.prompt/completion/total` |
| `<core-appinsights>` | 10 | Complete | Promote assistant ID; use registry for friendly names |
| `<backend-appinsights>` | 11 | Pending live run | Decide whether backend user enrichment is fixed |
| `<backend-appinsights>` | 15 | Pending live run | Decide whether agent lifecycle is telemetry-backed |
| `<assistant-appinsights>` | 13 | Complete | SA telemetry is active; metadata present on 18,540 spans in 24h |
| `<assistant-appinsights>` | 14 | Complete | Include SA in production scope; model coverage on 2,351 spans and token coverage on 1,404 spans in 24h |
| `<ui-appinsights>` | 4 | Pending live run | Decide whether UI telemetry adds useful user-facing dashboard metrics |

## Promotion rule

A field should only be promoted into the dashboard data contract when:

1. it appears in production telemetry,
2. the coverage is high enough for the dashboard question,
3. the meaning is clear,
4. the field is stable across Core and Simple Assistant if the dashboard combines
   those sources,
5. any missing enrichment requirement is explicitly documented.

If a field fails this rule, keep it in the telemetry backlog instead of building
uncertain dashboard visuals around it.
