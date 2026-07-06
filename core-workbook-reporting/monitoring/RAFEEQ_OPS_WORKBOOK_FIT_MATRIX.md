# Rafeeq Ops Workbook Fit Matrix

This file is the hard scope line for Workbook v1.

It answers a simple question for each metric or view:

- can the workbook do this now?
- can it do it after telemetry cleanup?
- or does it need a custom layer or external data feed?

## Decision Rules

### Workbook Now

Use this class when the metric already lives in App Insights or another monitor-
native source and the team can query it directly with KQL.

### Workbook After Telemetry Fix

Use this class when the metric belongs in the workbook but the current telemetry
shape is incomplete or misleading.

### Custom Layer Only

Use this class when the metric depends on non-monitor-native data or when the
workbook would have to do unnatural enrichment or business stitching to render it
well.

## Current Ops Report Metrics

| Metric / View | Current Source | Classification | Reason |
|---|---|---|---|
| Daily chat volume | Core App Insights dependencies `name == agent` | Workbook Now | Clean KQL fit |
| Chat failure count | Core App Insights dependencies `name == agent` | Workbook Now | Clean KQL fit |
| Chat p50 / p95 | Core App Insights dependencies `name == agent` | Workbook Now | Clean KQL fit |
| Daily backend traffic | Backend App Insights requests | Workbook Now | Clean KQL fit |
| Backend failure count | Backend App Insights requests | Workbook Now | Clean KQL fit |
| Backend p50 / p95 | Backend App Insights requests | Workbook Now | Clean KQL fit |
| Top backend endpoints | Backend App Insights requests | Workbook Now | Clean KQL fit |
| Per-capability usage | Core App Insights dependencies | Workbook Now | Business label mapping can be done in KQL or workbook text |
| Top exceptions | Core App Insights exceptions | Workbook Now | Clean KQL fit |
| Raw dependency breakdown | Core App Insights dependencies | Workbook Now | Strong operations drill-down fit |
| Latency histogram by span | Core App Insights dependencies | Workbook Now | Natural chart/table combination |
| Token totals | Core App Insights dependency custom dimensions | Workbook Now | Good fit if token metadata is present consistently |
| Daily token trend | Core App Insights dependency custom dimensions | Workbook Now | Good fit |
| Distinct active users from owner metadata | Core App Insights metadata owner workaround | Workbook Now | Acceptable interim telemetry metric |
| Top user OIDs by chat count | Core App Insights metadata owner workaround | Workbook Now | Good technically, but OID-only in v1 |
| Backend per-user usage | Backend App Insights | Workbook After Telemetry Fix | Current `user_id` is broken |
| Supervisor decision latency | Core telemetry | Workbook After Telemetry Fix | No dedicated span yet |
| Simple Assistant route latency | Core telemetry | Workbook After Telemetry Fix | No dedicated gateway span yet |
| A2A route latency | Core telemetry | Workbook After Telemetry Fix | No dedicated gateway span yet |
| Named subagent timing consistency | Core telemetry | Workbook After Telemetry Fix | Some traffic still collapses into generic nodes |
| Lifetime users | Prod Postgres | Custom Layer Only | Outside Azure Monitor today |
| Active users based on thread table | Prod Postgres | Custom Layer Only | Outside Azure Monitor today |
| One-time vs returning users | Prod Postgres | Custom Layer Only | Outside Azure Monitor today |
| Average conversations per active person | Prod Postgres | Custom Layer Only | Outside Azure Monitor today |
| Person display names and emails | Graph or backend user endpoint | Custom Layer Only | Workbook should not do runtime identity enrichment |
| Registry agent inventory counts | Azure AI Search or backend admin aggregation | Custom Layer Only | Not monitor-native |
| Manager narrative takeaways | Derived summary | Custom Layer Only | Better as curated layer than workbook logic |

## Recommended Workbook v1 Scope

Workbook v1 should ship only these classes:

- Workbook Now
- a clearly labeled placeholder or note for Workbook After Telemetry Fix items

Workbook v1 should not include Custom Layer Only items.

## Recommended Follow-Up Work

1. Build the workbook only from the Workbook Now metrics.
2. Log telemetry fixes needed for the Workbook After Telemetry Fix metrics.
3. Reassess whether Custom Layer Only items are important enough to justify a
   separate manager-facing web surface.