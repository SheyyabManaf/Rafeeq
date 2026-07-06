# Rafeeq Monitoring Data Lineage

## Purpose

This document defines where the main monitoring signals come from, how they can be turned into meaningful stats, and which gaps still require instrumentation. It is source-first rather than dashboard-first.

## Principles

- Use Azure Monitor and Application Insights for operational truth.
- Use PostgreSQL, MySQL, and registry data for business and adoption truth.
- Use LangSmith only after live access is validated.
- Treat every metric as either `available`, `derivable-with-caveats`, or `missing`.

## Runtime Paths

- Chat request path: UI directly streams to LangGraph core through [ui/src/providers/Stream.tsx](ui/src/providers/Stream.tsx).
- Support API path: UI calls backend APIs for threads, users, registry, uploads, and file flows.
- Core orchestration path: [core/rafeeq/utils/nodes.py](core/rafeeq/utils/nodes.py) drives routing, external agent lookup, and supervisor responses.

## Current Telemetry Sources

### Azure Monitor and Application Insights

- Core tracing setup: [core/rafeeq/utils/tracing.py](core/rafeeq/utils/tracing.py)
- Backend tracing setup: [backend/tracing.py](backend/tracing.py)
- UI telemetry wrapper: [ui/src/lib/appInsights.ts](ui/src/lib/appInsights.ts)
- UI request timing hooks: [ui/src/providers/Stream.tsx](ui/src/providers/Stream.tsx)

### Synthetic Benchmarking

- Supervisor benchmark harness: [core/tests/benchmark_supervisor.py](core/tests/benchmark_supervisor.py)
- Benchmark dashboard generator: [core/tests/render_benchmark_dashboard.py](core/tests/render_benchmark_dashboard.py)
- Benchmark runbook: [core/SUPERVISOR_BENCHMARK.md](core/SUPERVISOR_BENCHMARK.md)

### Database and App Data

- Thread history and message ratings: [backend/services/database_service.py](backend/services/database_service.py)
- Thread APIs: [backend/routes/threads.py](backend/routes/threads.py)
- Users and org metadata: [backend/routes/users.py](backend/routes/users.py)

### Agent and Registry Data

- Agent routing and search: [core/rafeeq/utils/nodes.py](core/rafeeq/utils/nodes.py)
- Simple assistant operational flows: [backend/services/simple_assistant_service.py](backend/services/simple_assistant_service.py)

### LangSmith Readiness Signals

- Core tags and prior intent: [core/rafeeq/agents/deep_research/agent.py](core/rafeeq/agents/deep_research/agent.py)
- Core dependency compatibility: [core/rafeeq/requirements.txt](core/rafeeq/requirements.txt)
- UI key wiring for deployed LangGraph access: [ui/src/lib/api-key.tsx](ui/src/lib/api-key.tsx)

## Metric Lineage

| Metric | Status | Primary Source | Processing Rule | Notes |
| --- | --- | --- | --- | --- |
| Active users | derivable-with-caveats | MySQL users plus thread activity | Count distinct users with thread activity in a time window | Good early reporting signal, but not yet explicit request-level activity |
| Sessions or threads | available | PostgreSQL thread table via [backend/services/database_service.py](backend/services/database_service.py) | Count thread records by created_at or updated_at window | Best current session proxy |
| Number of agents | available | Agent registry and simple assistant metadata | Count internal agent definitions plus registered external assistants | Requires one agreed definition of an agent |
| Types of agents | derivable-with-caveats | Internal agent map plus assistant metadata | Classify as internal, external, simple assistant, A2A, deep research, document, data, or vision | Classification rules should be fixed once and reused |
| Agent usage count | derivable-with-caveats | Core routing spans plus thread history | Prefer trace-based route counts; fallback to parsed thread state where available | Stronger once request summaries exist |
| Model usage count | partially-available | Core response metadata and model config | Use trace attributes for actual model when present; fallback to configured default deployment | Multi-agent model usage remains incomplete |
| Requests per user | missing-clean-source | Not currently stored as a normalized request log | Add request summary dataset keyed by request_id and user_id | Thread history is too coarse for exact request counts |
| Request path taken | partially-available | Core node telemetry in [core/rafeeq/utils/nodes.py](core/rafeeq/utils/nodes.py) | Read route decision plus gateway path and search mode attributes | Good first slice, but not yet a full step tree |
| Time to first token | available-if-ui-telemetry-enabled | UI stream telemetry in [ui/src/providers/Stream.tsx](ui/src/providers/Stream.tsx) | First non-human response after request start | Depends on App Insights being enabled in deployed UI |
| End-to-end latency | available-if-ui-telemetry-enabled | UI stream telemetry in [ui/src/providers/Stream.tsx](ui/src/providers/Stream.tsx) | Request start to stream finish or error | Best user-perceived latency metric |
| Synthetic supervisor benchmark latency | available-after-phase-1-benchmark | [core/tests/benchmark_supervisor.py](core/tests/benchmark_supervisor.py) | Run a fixed prompt set against production with low load and compute mean plus p95 from the summary file | Controlled benchmark metric, not a substitute for real-user telemetry |
| Synthetic first streamed chunk latency | available-after-phase-1-benchmark | [core/tests/benchmark_supervisor.py](core/tests/benchmark_supervisor.py) | Time from request start to first non-metadata stream event | Useful early proxy for responsiveness, but not identical to UI first-token timing |
| Backend API latency | available | FastAPI traces | Query request spans by route | Useful for support APIs, not the main chat stream |
| Search and routing latency | available | Core traces in [core/rafeeq/utils/nodes.py](core/rafeeq/utils/nodes.py) | Query spans for search_assistant, search_agents, and supervisor decisions | Good operational signal today |
| Message feedback | available | Thread values in PostgreSQL | Read `response_metadata.user_rating` from messages | Good quality signal |

## Current Gaps

- No normalized request summary table yet.
- No fully reliable per-request model usage across all sub-agents.
- No guaranteed end-to-end stat lineage unless UI telemetry is enabled in deployed environments.
- No verified live LangSmith workspace access yet.
- No repeated benchmark batch process yet for statistically meaningful before-and-after comparisons.

## Recommended Query Order

1. Validate Azure Monitor and Application Insights first.
2. Validate UI event ingestion for `Chat Request Started`, first response latency, and end-to-end latency.
3. Validate core span attributes for route decisions, selected agents, and model metadata.
4. Validate thread-derived metrics against known users and known threads.
5. Only then add a normalized request summary table for durable business reporting.

## LangSmith Validation Checklist

- Confirm organization or workspace membership.
- Confirm valid API key.
- Confirm trace ingestion from a real runtime.
- Confirm at least one project exists for Rafeeq tracing.
- Confirm the team can view and filter traces by request or agent.

## Next Instrumentation Targets

1. Create a normalized request summary dataset keyed by `request_id`.
2. Extend model capture into sub-agents and tool-heavy flows.
3. Add explicit per-step status and duration for more agents beyond supervisor and gateway.
4. Add validation queries or scripts that prove each headline metric against live data.