# Rafeeq Observability — Trace Data Findings

This document reports on what production Rafeeq traces contain, how they can
be queried, and what monitoring and observability scenarios they can support for
both users and admins.

## Telemetry sources

Three production App Insights resources are available for observability:

| Source | App Insights resource | App ID |
|---|---|---|
| Core | `<core-appinsights>` | `0d748929-ea88-419b-b137-4a1d99f7dcb1` |
| Simple Assistant | `<assistant-appinsights>` | `8f120481-6f60-4a8e-84de-a2ba0ab14c40` |
| Backend API | `<backend-appinsights>` | `20255769-df33-4810-9ebf-682d436c9240` |

## Validated production data (May 2026)

Both Core and Simple Assistant traces were queried live against production using
aggregate KQL. All queries returned data across 4h, 24h, and 7d windows:

| Source | Window | Dependency rows | Distinct users | Distinct models | Total tokens |
|---|---:|---:|---:|---:|---:|
| Core | 24h | 29,736 | 711 | 7 | 34,810,435 |
| Core | 7d | 150,210 | 2,265 | 8 | 141,990,826 |
| Simple Assistant | 24h | 67,854 | 359 | 13 | 41,747,569 |
| Simple Assistant | 7d | 309,922 | 1,104 | 14 | 143,572,827 |

## Confirmed trace fields

The following custom dimension fields are confirmed present in production traces:

| Field | KQL key | Scope | Confirmed |
|---|---|---|---|
| User identity | `customDimensions.metadata` → `.owner` | Core, SA | ✓ |
| Assistant ID | `customDimensions.metadata` → `.assistant_id` | Core, SA | ✓ |
| Current agent | `customDimensions.metadata` → `.current_agent` | Core | ✓ |
| Thread / session | `customDimensions.metadata` → `.thread_id` | Core, SA | ✓ |
| Span kind | `customDimensions['openinference.span.kind']` | Core, SA | ✓ |
| Model name | `customDimensions['llm.model_name']` | Core, SA | ✓ |
| Provider | `customDimensions['llm.provider']` | Core, SA | ✓ |
| Input tokens | `customDimensions['llm.token_count.prompt']` | Core, SA | ✓ |
| Output tokens | `customDimensions['llm.token_count.completion']` | Core, SA | ✓ |
| Total tokens | `customDimensions['llm.token_count.total']` | Core (all), SA (Azure) | ✓ |

## Token counting — Core vs Simple Assistant

Core and Simple Assistant are **separate telemetry sources**. Their tokens are
not duplicated or combined in either resource.

- Core tokens = LLM calls made within the Core runtime (supervisor, routing,
  built-in agents).
- Simple Assistant tokens = LLM calls made within the Simple Assistant runtime.

For a platform-wide total, both sources must be included:

```text
platform_total_tokens = core_total_tokens + simple_assistant_total_tokens
```

**Important correction discovered during validation:** some Simple Assistant
Anthropic spans have `input_tokens` and `output_tokens` fields but no
`llm.token_count.total`. The KQL derives total tokens as:

```kql
coalesce(
  toint(customDimensions['llm.token_count.total']),
  toint(customDimensions['llm.token_count.prompt'])
    + toint(customDimensions['llm.token_count.completion'])
)
```

Without this derivation, Anthropic-backed Simple Assistant tokens are
undercounted. Over 7d this difference was approximately 117M tokens (26M vs
143M).

## What the traces support for monitoring and observability

Based on confirmed fields, the following monitoring/observability scenarios are
supported by existing telemetry:

**Available now from raw traces:**

- Conversation volume trend (hourly / daily / weekly)
- Active users by time window (distinct owner IDs)
- Usage by user (by owner ID — see enrichment note below)
- Usage by agent / capability (by span name and `current_agent`)
- Usage by model and provider
- Input / output / total token usage trend
- Token usage by user
- Token usage by model
- Token usage by Simple Assistant
- Estimated token cost by model (requires a versioned pricing table)
- Deep research usage vs standard chat
- Error / exception hotspots with first/last seen and error count
- Backend API health (request count, failure rate, p95 latency)
- Simple Assistant usage by assistant ID

**Requires enrichment outside of KQL:**

- User email / CWS ID / display name — `owner_id` is an Azure AD object ID;
  Microsoft Graph API (`/users/{owner_id}`) can resolve it to email,
  `displayName`, and `userPrincipalName`. This lookup should be cached, not
  run live per page load.
- Organizational unit — requires an approved owner-to-org mapping source.
- Friendly assistant name — `assistant_id` UUIDs in traces can be resolved to
  assistant names via the Rafeeq agent registry.

**Requires a separate data source (not in traces):**

- Azure infrastructure hosting cost — must come from Azure Cost Management or
  an approved billing export. Trace token usage can help with proportional
  allocation, but is not a billing source.
- Agent lifecycle events (created/updated dates) — unless explicitly instrumented
  into traces, this comes from the agent registry.

## Query and analysis guidance

The KQL queries use `summarize`, `project`, and bounded `take` limits.

Full raw trace export over 7d should be avoided. The production 7d window has
150K+ Core rows and 310K+ Simple Assistant rows. Aggregate KQL returns a small
summary result set. Raw trace export may also include sensitive context.

Safe approaches for aggregate analysis and monitoring:

- Aggregate readiness summaries (E1–E6 in the validation query pack)
- Hourly/daily token and usage bins
- Top-N users, assistants, models by aggregate usage
- Top-N exceptions by count
- Latency percentiles per agent/endpoint
- Small samples (10–50 rows) for specific error class investigation only

## Query files

| File | Purpose |
|---|---|
| `kql/rafeeq_dashboard_queries.kql` | Production query library — D1–D16 datasets |
| `kql/rafeeq_dashboard_validation_exports.kql` | Safe aggregate validation/export queries — E1–E12 |
| `kql/rafeeq_trace_field_discovery.kql` | Discovery queries used to confirm field names |

The validation query pack was run against production on 2026-05-21. Results are
stored in `validation/` as aggregate CSV exports and a generated analysis report.

## Recommended dashboard datasets

Based on trace findings, the following datasets are suggested for a user and
admin observability dashboard:

**User-facing:**

- My token usage this month/quarter
- My conversations by agent
- My most-used models

**Admin-facing (in addition to the above for all users):**

- Platform-wide conversation volume trend
- Total token usage by source (Core vs Simple Assistant)
- Usage by user (top consumers by tokens and conversations)
- Usage by agent/capability
- Usage by model and provider
- Estimated token cost by model
- Simple Assistant usage by assistant
- Error hotspots and top exceptions
- Backend API health

## Phase 2 — trace intelligence

After the reporting/monitoring layer is established, traces can support a second
phase: active health intelligence.

Potential approaches:

1. Cluster repeated exceptions by type, normalized message, and operation to
   surface recurring issues.
2. Detect rising p95 latency by agent, model, or tool.
3. Generate a weekly Rafeeq health brief — new error clusters, high-cost
   models, slow agents.
4. Sample representative traces per cluster for debugging without exposing raw
   content broadly.

This is separate from the monitoring dashboard and should be planned after the
first reporting layer is validated in production.
