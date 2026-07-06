# Rafeeq Ops Workbook Blueprint

This document defines the first production workbook for Rafeeq operations.

The workbook should be the primary live monitoring surface for Rafeeq admins
and platform owners. It is not trying to be a full executive report and it is
not trying to replace synthetic benchmark reporting.

## Design Intent

The workbook should feel like a control tower:

- crisp status at the top
- fast drill-down into demand, latency, and failure patterns
- business labels where possible
- no dependency on local HTML generation

## Audience

- Rafeeq admins
- platform owners
- on-call engineers
- product owners who need operational visibility

## Workbook v1 Tabs

### 1. Service Pulse

Purpose: answer whether Rafeeq looks healthy right now.

Cards:
- conversations in selected window
- backend request success rate
- chat success rate
- p95 end-to-end conversation latency
- active users from CORE metadata owner workaround
- total token volume when token telemetry is present

Visuals:
- daily conversation trend
- daily backend traffic trend

Notes:
- this tab should open first
- keep wording operational and direct

### 2. Demand And Reliability

Purpose: show whether traffic or failures are rising.

Visuals:
- daily backend request totals
- daily backend failed requests
- daily chat totals
- daily failed chat totals
- top backend endpoints table
- top exceptions table

Questions it answers:
- are we taking more load?
- are failures clustered?
- is failure rate drifting with traffic?

### 3. Capability Mix

Purpose: show where usage is going in product terms instead of raw trace names.

Visuals:
- bar chart of capability calls
- table with calls, failed calls, p50, and p95

Business label mapping:
- `deep_research` -> `Deep research`
- `rag_assistant` -> `Knowledge search`
- `document_assistant` -> `Document analysis`
- `data_analyst` -> `Data analysis`
- `vision_agent` -> `Image understanding`
- `tools` -> `Tool workflows`
- `execute_code` -> `Code execution`
- `AzureChatOpenAI` -> `Model calls`

Questions it answers:
- which capabilities drive demand?
- are slow paths concentrated in a few capabilities?

### 4. Path And Latency Anatomy

Purpose: show where the time goes.

Visuals:
- top dependency/span table with calls, p50, p95, p99
- selected-span histogram for latency distribution
- optional split by node type where useful

Questions it answers:
- is slowness in the full run or a specific step?
- is the issue broad or concentrated in the long tail?

### 5. AI Usage

Purpose: show token demand and model call load.

Visuals:
- total tokens card
- model calls card
- median tokens per call card
- daily token trend

Questions it answers:
- are model costs and usage rising?
- did a usage spike align with traffic or a route change?

### 6. User Signals

Purpose: show user activity without pretending the identity model is fully fixed.

Visuals:
- distinct users in 1d, 7d, 30d, 90d from CORE metadata owner
- top user OIDs by chat count

Notes:
- keep this clearly labeled as telemetry-derived activity
- do not attempt person-name enrichment in workbook v1

Questions it answers:
- how many users are active in the telemetry layer?
- is usage concentrated or broad?

## Out Of Scope For Workbook v1

These should stay out unless they are later pushed into a stable monitor-native
data source:

- lifetime users from Postgres
- one-time vs returning user cohorts from Postgres
- average conversations per active person from Postgres
- display-name or email enrichment from Graph or backend user lookup
- registry-based inventory counts

## Required Access Model

Minimum viewing role:
- `Monitoring Reader`

Needed to save a shared workbook:
- `Monitoring Contributor` or equivalent workbook write access

## Production Standard

The workbook should be treated as code:

- query blocks stored in repo
- workbook definition exported back into repo
- changes reviewed like any other production artifact
- portal edits should be temporary unless exported and committed

## Relationship To Other Reporting Surfaces

- Workbook: live operational truth
- Local HTML report: current exploratory and manager-format prototype
- Benchmark reporting: separate synthetic testing surface
- Assistant or A2A agent: future explanation layer, not the primary host