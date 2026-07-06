# Rafeeq Observability Data Pack

This folder contains the KQL and data-contract artifacts for Rafeeq
production observability dashboards.

The approach was discovery-first: query production Azure telemetry, confirm
which fields actually exist, then produce a clean data contract and KQL pack
that can support user/admin observability and monitoring dashboards.

## What lives here

- `RAFEEQ_OPS_WORKBOOK_BLUEPRINT.md`
  - the production layout for the first Rafeeq operations workbook
- `RAFEEQ_OPS_WORKBOOK_FIT_MATRIX.md`
  - hard scope line for what belongs in Workbook v1
- `kql/rafeeq_dashboard_queries.kql`
  - primary KQL query library: usage, users, tokens, models, agents, errors,
    backend health, and summary KPIs
- `kql/rafeeq_dashboard_validation_exports.kql`
  - safe aggregate export queries for proving Core + Simple Assistant dashboard
    readiness over 4h, 24h, and 7d windows without exporting raw traces
- `kql/rafeeq_ops_workbook.kql`
  - earlier operational KQL blocks; useful as reference, but not the main
    production dashboard query pack
- `kql/rafeeq_trace_field_discovery.kql`
  - discovery queries for checking which trace/custom dimension fields are
    actually present before finalizing dashboard datasets
- `RAFEEQ_OBSERVABILITY_DATA_CONTRACT.md`
  - dataset contract and freshness model; defines data outputs, not visuals
- `RAFEEQ_OBSERVABILITY_TRACE_FINDINGS.md`
  - validated trace findings: what was proven, how to count Core vs Simple
    Assistant tokens, and enrichment/TODOs
- `RAFEEQ_TELEMETRY_FIELD_INVENTORY.md`
  - working inventory of which dashboard fields are available from telemetry,
    require enrichment, or need instrumentation
- `scripts/validate_workbook_queries.py`
  - CLI helper to run the KQL pack against live App Insights resources
- `scripts/analyze_dashboard_validation_exports.py`
  - optional analyzer for aggregate CSV exports from
    `rafeeq_dashboard_validation_exports.kql`
- `validation/latest_full_validation.json`
  - latest live query validation snapshot for the current workbook query pack
- `validation/dashboard_exports_corrected_20260521_130630/`
  - stored validation snapshot for the current production-ready data-layer
    package, including aggregate CSV exports and analysis report
- `workbook/`
  - deployable workbook scaffolding and import notes

## Scope boundary

This pack is not a dashboard implementation. It documents trace availability,
validated query shapes, aggregate proof data, and remaining enrichment gaps.

For production observability, the important separation is:

- KQL defines how to query Azure App Insights / Log Analytics.
- Dashboard data can be refreshed through scheduled snapshots or permissioned
  on-demand refreshes.
- Visual design is separate from this data-layer package.
- Private/static reports can still be used to understand the validation data,
  but they are separate from the production dashboard.

## Confirmed production telemetry

Core App Insights discovery confirmed these production fields:

- conversation volume
- backend traffic and failures
- user activity by owner ID
- assistant ID
- model/provider usage
- input/output/total token usage
- deep-research flag
- session/thread correlation
- exceptions and error hotspots

Fields that still require enrichment or another source:

- email/CWS and user display name
- organizational unit
- friendly assistant names
- agent create/update lifecycle records
- Azure infrastructure billing/cost management

## Production approach

Recommended production model:

1. Approved KQL queries run on a schedule.
2. Admins get a permission-gated **Refresh now** action.
3. Dashboard pages read the latest cached snapshot by default.
4. Owner IDs are enriched with email/CWS/org data from an approved source.
5. The dashboard always shows data freshness.

## Validation

For manual Azure Portal validation, run the aggregate query blocks in:

```text
kql/rafeeq_dashboard_validation_exports.kql
```

Start with the 4h Core and Simple Assistant summaries, then 24h, then 7d. Export
only the aggregate result grids to CSV. Do not export raw traces, prompt content,
response content, or full dependency rows.

The stored validation snapshot includes an aggregate analysis report generated
from the exported CSV files.

If Azure CLI is already authenticated to the Rafeeq Prod subscription, validate
the older workbook KQL pack with:

```bash
cd monitoring
python3 scripts/validate_workbook_queries.py --all --output validation/latest.json
```

The production dashboard pack should be considered ready when the aggregate CSV
analysis shows Core and Simple Assistant both return metadata, model, token, and
usage rows for the reporting windows the dashboard will support.

## Current status

The cleaned KQL/data package has been shared through Teams and the related
DevOps story has been updated. The 2026-05-21 validation snapshot is the current
evidence set for trace-based reporting readiness.

## Expected next steps

1. Add owner ID to email/CWS/org-unit enrichment outside KQL.
2. Confirm the source for friendly assistant names from the agent registry.
3. Confirm Azure Cost Management as the infrastructure cost source.
4. Use the validated KQL datasets for scheduled/on-demand dashboard snapshots.
5. Continue with trace-health intelligence after the first monitoring layer is
   established.
