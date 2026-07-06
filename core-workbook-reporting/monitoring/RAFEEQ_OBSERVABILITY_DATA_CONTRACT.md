# Rafeeq Observability Data Contract

This document defines the data outputs that the Rafeeq trace/telemetry layer
can support for observability and monitoring dashboards. It covers confirmed KQL
fields, expected dataset shapes, enrichment requirements, and data availability
status. It does not prescribe visual design.

## Dashboard freshness model

Recommended approach for a dashboard that stays current:

- Default dashboard load reads the latest cached or recently queried summary.
- Admins have a **Refresh now** action that reruns approved KQL on demand.
- User-facing views should use cached data unless live query cost, latency, and
  permissions are validated as acceptable.
- Every dataset should include `generated_at`, `window_start`, `window_end`,
  `time_grain`, and `query_version`.

## Data source classes

| Class | Meaning | Examples |
|---|---|---|
| Raw telemetry | Data available directly from App Insights / Log Analytics with KQL | requests, dependencies, exceptions, traces, customEvents |
| Enriched telemetry | Telemetry joined to another trusted dimension | owner OID joined to email/CWS/org unit |
| Derived estimate | Calculated from telemetry plus assumptions | estimated token cost, proportional infrastructure allocation |
| Non-telemetry source | Data that should not be expected from traces | Azure Cost Management, agent registry inventory |

## Standard parameters

Every dashboard dataset should accept these parameters.

| Parameter | Type | Notes |
|---|---|---|
| `startTime` | datetime | Inclusive start of reporting window |
| `endTime` | datetime | Exclusive end of reporting window |
| `timeGrain` | string | Recommended values: `hour`, `day`, `month`, `quarter` |
| `environment` | string | Usually `prod`; keep available for dev/qa later |
| `refreshMode` | string | `cached`, `live`, or `scheduled_snapshot` |

## Dataset catalog

### `service_pulse`

Purpose: top-level health and demand summary.

Primary source: Core and Backend App Insights.

Status: available now for traffic, latency, errors, active users, and tokens.

Expected columns:

| Column | Meaning |
|---|---|
| `generated_at` | When the dataset was produced |
| `window_start` | Start of query window |
| `window_end` | End of query window |
| `conversation_count` | Core dependency rows where `name == "agent"` |
| `conversation_failed_count` | Failed full chat runs |
| `conversation_p95_ms` | P95 full chat duration |
| `backend_request_count` | Backend request total |
| `backend_failed_count` | Failed backend requests |
| `backend_p95_ms` | Backend request p95 |
| `active_owner_count` | Distinct telemetry owner IDs |
| `total_tokens` | Sum of `llm.token_count.total` on LLM spans |

Caveats:

- `active_owner_count` is telemetry-derived, not a full user directory count.
- Token counts exist on LLM spans only; non-LLM orchestration spans correctly do
  not carry token counts.

### `usage_trend`

Purpose: usage trend over time.

Primary source: Core App Insights dependencies.

Status: **CONFIRMED** — token fields `llm.token_count.prompt/completion/total` exist on LLM spans.

Expected columns:

| Column | Meaning |
|---|---|
| `bucket_start` | Start of hour/day/month/quarter bucket |
| `conversation_count` | Count of full chat runs (name == "agent" spans) |
| `failed_conversation_count` | Failed full chat runs |
| `active_owner_count` | Distinct owner IDs in bucket |
| `total_input_tokens` | Sum of `llm.token_count.prompt` on LLM spans |
| `total_output_tokens` | Sum of `llm.token_count.completion` on LLM spans |
| `total_tokens` | Sum of `llm.token_count.total` on LLM spans |

KQL query: **D6** in `kql/rafeeq_dashboard_queries.kql`

### `usage_by_user`

Purpose: usage grouped by person/account.

Primary source: Core App Insights dependencies.

Status: **CONFIRMED** — available now by owner OID; email/CWS/org requires enrichment.

Expected columns:

| Column | Meaning |
|---|---|
| `owner_id` | Azure AD object ID from `customDimensions.metadata.owner` |
| `conversation_count` | Full chat runs (name == "agent" spans) |
| `total_input_tokens` | Sum input tokens for this user |
| `total_output_tokens` | Sum output tokens for this user |
| `total_tokens` | Sum total tokens for this user |
| `email` | Enriched field — not raw KQL |
| `cws_id` | Enriched field — not raw KQL |
| `org_unit` | Enriched field — not raw KQL |

KQL query: **D3** and **D7** in `kql/rafeeq_dashboard_queries.kql`

Caveats:

- KQL returns `owner_id` (Azure AD object ID). Email, CWS ID, and org unit require enrichment via Microsoft Graph API (`/users/{owner_id}`) — not raw KQL.
- Backend App Insights user IDs are known to be unreliable; use Core metadata `owner` field as the authoritative user identity from traces.

### `usage_by_org_unit`

Purpose: usage grouped by organization such as <business-unit-1> or <business-unit-2>.

Primary source: enriched telemetry.

Status: not raw telemetry unless org unit is added to traces.

Expected columns:

| Column | Meaning |
|---|---|
| `org_unit` | Business organization label |
| `owner_count` | Distinct users in org unit |
| `conversation_count` | Conversations attributed to org unit |
| `total_tokens` | Tokens attributed to org unit if available |
| `estimated_token_cost_usd` | Optional derived estimate |

Caveats:

- Requires an approved owner/user-to-org mapping source.
- Do not hard-code org mappings inside dashboard KQL.

### `usage_by_agent`

Purpose: usage grouped by Rafeeq capability or agent.

Primary source: Core and Simple Assistant App Insights dependencies.

Status: available for built-in capabilities by dependency name. Assistant IDs
are confirmed in Core metadata, and Simple Assistant App Insights is confirmed
active in production. Friendly assistant names still require an agent registry
lookup.

Expected columns:

| Column | Meaning |
|---|---|
| `agent_key` | Stable agent/capability identifier |
| `agent_label` | Friendly dashboard label |
| `agent_type` | Built-in, simple assistant, A2A, custom, unknown |
| `call_count` | Agent/capability calls |
| `failed_count` | Failed calls |
| `p50_ms` | Median duration |
| `p95_ms` | P95 duration |
| `total_tokens` | Tokens attributed to agent/assistant from LLM spans |

Caveats:

- Current built-in labels can be mapped from dependency `name`.
- Simple/custom assistant IDs are present as UUIDs; friendly names require a lookup from the agent registry by `assistant_id` — this is outside KQL.
- Simple Assistant App Insights returned 66,554 dependency rows over 24h; model and token fields are present on a subset of spans (LLM spans only), so validate SA-specific query shapes before finalizing.

### `usage_by_model`

Purpose: model/deployment usage and cost input.

Primary source: Core and Simple Assistant dependencies/custom dimensions.

Status: **CONFIRMED** — `llm.model_name` and `llm.provider` are direct custom dimension keys on LLM spans. All token fields confirmed. Old `no_data` queries used wrong field names. Simple Assistant App Insights also shows model/token coverage in production and should be included.

Expected columns:

| Column | Meaning |
|---|---|
| `model` | Model name from `customDimensions['llm.model_name']` |
| `provider` | `azure` or `google` from `customDimensions['llm.provider']` |
| `llm_call_count` | Count of LLM spans for this model |
| `total_input_tokens` | Sum `llm.token_count.prompt` |
| `total_output_tokens` | Sum `llm.token_count.completion` |
| `total_tokens` | Sum `llm.token_count.total` |
| `avg_input_per_call` | Average input tokens per call |
| `avg_output_per_call` | Average output tokens per call |

Known production models (as of June 2025): `gpt41-mini`, `gpt41`, `gpt-5.2`, `gpt5-mini`, `gemini-2.5-flash-image`, `gemini-3.1-flash-image-preview`

KQL query: **D5** and **D8** in `kql/rafeeq_dashboard_queries.kql`

### `estimated_token_cost`

Purpose: estimated token cost by period/model/org/user/agent.

Primary source: `usage_by_model` plus a pricing table.

Status: derived estimate.

Expected columns:

| Column | Meaning |
|---|---|
| `bucket_start` | Time bucket |
| `model` | Model/deployment |
| `input_tokens` | Input token count |
| `output_tokens` | Output token count |
| `input_cost_usd` | Estimated input cost |
| `output_cost_usd` | Estimated output cost |
| `total_cost_usd` | Estimated total |
| `pricing_version` | Pricing table version |

Caveats:

- Label as estimated unless reconciled to approved billing.
- Pricing changes over time; keep pricing versioned.

### `backend_health`

Purpose: backend API demand, latency, and failures.

Primary source: Backend App Insights requests/exceptions.

Status: available now for endpoint health.

Expected columns:

| Column | Meaning |
|---|---|
| `endpoint_name` | Request route/name |
| `request_count` | Request total |
| `failed_count` | Failed requests |
| `p50_ms` | Median duration |
| `p95_ms` | P95 duration |
| `status_code_group` | Optional status grouping |

### `error_hotspots`

Purpose: top errors and failure clusters.

Primary source: Core, Simple Assistant, and Backend exceptions/traces.

Status: available now for basic counts; clustering is future work.

Expected columns:

| Column | Meaning |
|---|---|
| `source_resource` | Core, SA, Backend, UI |
| `problem_id` | App Insights problem identifier |
| `exception_type` | Exception type when available |
| `message_sample` | Redacted/sample message if safe |
| `count` | Occurrence count |
| `affected_operation_count` | Distinct operation IDs affected |
| `first_seen` | First occurrence in window |
| `last_seen` | Last occurrence in window |

### `agent_lifecycle`

Purpose: created/updated agent inventory by owner/org/date.

Primary source: agent registry/admin data or explicit lifecycle telemetry.

Status: requires discovery; do not assume traces contain this.

Expected columns:

| Column | Meaning |
|---|---|
| `agent_id` | Agent/assistant ID |
| `agent_name` | Display name |
| `agent_type` | Simple assistant, database assistant, A2A, etc. |
| `owner_id` | Owner user ID |
| `created_at` | Creation timestamp |
| `updated_at` | Last update timestamp |
| `visibility` | Public/private/group/etc. |
| `org_unit` | Enriched field |

Caveats:

- If lifecycle events are not in telemetry, this data comes from the agent registry, not App Insights traces.

### `infrastructure_cost`

Purpose: hosting/infrastructure cost allocation.

Primary source: Azure Cost Management export or billing data.

Status: non-telemetry source.

Expected columns:

| Column | Meaning |
|---|---|
| `billing_period_start` | Billing period |
| `resource_group` | Azure resource group |
| `resource_id` | Azure resource ID |
| `service_name` | Azure service |
| `cost_usd` | Cost |
| `allocation_key` | Direct tag, resource mapping, or usage-weighted allocation |

Caveats:

- App Insights traces can help allocate shared costs, but billing data is the
  source of truth for infrastructure spend.

## Refresh and caching recommendation

Use a hybrid model unless live KQL is proven fast enough for every dashboard load.

1. Scheduled refresh produces a dashboard snapshot every day or hour.
2. Admin **Refresh now** triggers the same query pack on demand.
3. User-facing dashboard pages read the latest snapshot by default.
4. The dashboard shows data freshness clearly: `Last refreshed <timestamp>`.
5. On-demand refresh should be rate-limited and permission-gated.

This keeps the dashboard up to date without running expensive cross-resource KQL
on every page view.

## Discovery checklist

- Core discovery is complete for tokens, model, provider, owner ID, assistant ID,
  session ID, and deep-research flag.
- Simple Assistant App Insights (app ID `8f120481-6f60-4a8e-84de-a2ba0ab14c40`)
  is confirmed in production and validated for token/model/user fields.
- Email/CWS/org-unit enrichment requires Microsoft Graph; keep it outside KQL.
- Backend App Insights user IDs are unreliable; use Core/SA metadata `owner`.
- Agent lifecycle telemetry is not confirmed in traces; use agent registry source.
