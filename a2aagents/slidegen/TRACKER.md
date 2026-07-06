# Slidegen A2A Tracker

Last updated: 2026-05-04

## Purpose

This tracker describes the current A2A slidegen implementation under `a2aagents/slidegen/`. It reflects the latest sync from core for the slide generation logic and records the A2A-specific differences that must be preserved.

## Current Status

## Current V1 Direction Override

This section overrides older notes below when they conflict.

- The active product direction is now **HTML-first**.
- The default model target is now **`gpt-5.4`**.
- Prompt-only generation is the cleanest fit for the current A2A transport.
- Uploaded `.txt`, markdown-style, `.pdf`, and `.docx` files are now part of the intended source-material flow.
- Uploaded `.pptx` files are treated as source material for HTML decks in phase 1, not as output targets.
- Native PPTX generation/editing is intentionally out of scope for phase 1 even though helper code still exists in the repo.
- Generated files are still returned as blob-backed SAS links through the text artifact returned by the A2A executor.
- HTML deck saves now persist a `.deck.json` sidecar so future edit flows have a stable deck id and structured payload to inspect.
- A first file-handoff bridge now exists: core can append signed Rafeeq source-file URLs for relevant `.txt` / `.pdf` / `.docx` / `.pptx` uploads, and SlideGen can import them with `import_source_file_from_url`.
- The main remaining platform gap is still full native attachment handoff from Rafeeq into external A2A agents.

The A2A slidegen app is now aligned with the latest core slidegen logic for:

- deterministic HTML rendering
- deterministic PPTX generation
- prompt rules for structured slide plans
- HTML tool enforcement that rejects raw HTML payloads
- EO Proposal PPTX template availability

The A2A copy should now behave like core for slide generation, while still keeping A2A-specific auth, blob storage, and agent wrapper behavior.

## Source Of Truth

Functional slidegen behavior originates in core and is mirrored into A2A.

Primary source files in core:

- `core/agents/slidegen/html_engine.py`
- `core/agents/slidegen/pptx_engine.py`
- `core/agents/slidegen/utils/prompts.py`
- `core/agents/slidegen/utils/tools.py`
- `core/agents/slidegen/utils/pptx_templates/EOproposal.pptx`

Mirrored A2A destinations:

- `a2aagents/slidegen/app/html_engine.py`
- `a2aagents/slidegen/app/pptx_engine.py`
- `a2aagents/slidegen/app/utils/prompts.py`
- `a2aagents/slidegen/app/utils/tools.py`
- `a2aagents/slidegen/app/utils/pptx_templates/EOproposal.pptx`

## A2A-Specific Architecture

### Wrapper and serving layer

- `app/agent.py`
  - A2A-compatible wrapper around the LangGraph slidegen agent.
  - Uses the mirrored slidegen tools under `app/utils/tools.py`.

- `app/agent_executor.py`
  - Handles A2A task execution and request lifecycle.
  - Extracts user identity and coordinates agent streaming.

- `app/__main__.py`
  - Server entrypoint.
  - Exposes the agent through the A2A service runtime.

### Storage and auth differences from core

- `app/utils/blob_utils.py`
  - A2A replacement for the core blob helper path.
  - Reads `user_id` from `config.configurable` instead of the supervisor metadata pattern used in core.
  - Owns container client creation and SAS URL generation for this app.

### Mirrored generation logic

- `app/html_engine.py`
  - Same deterministic renderer behavior as core.

- `app/pptx_engine.py`
  - Same deterministic template renderer behavior as core.

- `app/utils/prompts.py`
  - Same structured HTML and PPTX prompt contract as core.

- `app/utils/tools.py`
  - A2A tool layer.
  - Uses A2A blob utils and mirrored engine modules.
  - Must retain A2A import paths, not core import paths.

## Important A2A Import Rule

When syncing `utils/tools.py` from core, the imports must be adjusted back to A2A namespaced imports.

Correct A2A imports:

- `from app.html_engine import ...`
- `from app.pptx_engine import ...`
- `from app.utils.blob_utils import ...`

Incorrect imports that may reappear during future syncs:

- `from agents.slidegen...`
- `from utils.tools...`

This was the one A2A-specific fix required immediately after the latest mirror copy.

## Current HTML Behavior In A2A

The A2A HTML path now matches core behavior:

- accepts structured JSON presentation plans only
- routes HTML generation through the deterministic renderer
- supports expanded semantic layout families
- supports generic diversity variants like `mosaic_split`, `stacked_signal`, `metric_focus`, and `metric_columns`
- supports EO benchmark-inspired variants:
  - `eo_workshop_flow`
  - `eo_results_board`
  - `eo_demo_questions`
  - `eo_next_columns`
- rebalances repetitive plans before render
- validates deck content density before render

## Current PPTX Behavior In A2A

The A2A PPTX path now matches core behavior:

- deterministic template-driven rendering
- structured slot-based content contract
- EO Proposal template support included

Available templates:

- `bcp`
- `earthmoving`
- `company_it`
- `ees`
- `psld`
- `eo_proposal`

## Why The Latest Sync Matters

Before the sync, A2A was behind core in the following important ways:

- raw HTML bypass still existed in the A2A HTML save path
- prompt rules were behind and less strict on layout variety
- A2A lacked the current HTML engine improvements and EO-inspired variants
- A2A was missing `EOproposal.pptx`

Those gaps are now closed.

## Deployment Notes

This tracker is about the application state, not only infrastructure setup. Operational deployment still remains a separate concern.

Before deploying, verify:

- environment variables are correct for Azure OpenAI and blob access
- App Service configuration matches the current runtime
- agent registration metadata points to the correct deployed URL

## Recommended Verification Checklist

- Confirm `save_presentation` rejects raw HTML and accepts structured JSON only.
- Confirm `list_html_layouts` is exposed through the A2A agent tools.
- Generate one EO Proposal HTML deck and verify EO-inspired layouts render.
- Generate one PPTX deck with `eo_proposal` and confirm the template asset resolves.
- Confirm blob upload and SAS URL generation still work with the A2A auth/storage path.

## Recommended Next Improvements

### Functional

- Add automated parity checks between core and A2A mirrored files.
- Add a small sync script that copies known source files and rewrites A2A import paths safely.
- Add regression tests that validate A2A still rejects raw HTML after future syncs.
- Verify Rafeeq can hand uploaded source files to external A2A agents, or add a file handoff bridge if not.
- Persist a deck-spec sidecar for HTML outputs so future edit flows can mutate structured state instead of patching raw HTML.

### Operational

- Document exact local run and deployment commands in the A2A README if they are not already current.
- Add a smoke-test endpoint or scripted integration check for generated deck creation after deployment.

## Sync Procedure For Future Work

1. Update the core slidegen implementation first.
2. Mirror the generation files and EO template into A2A.
3. Reconcile A2A-specific imports in `app/utils/tools.py`.
4. Run error checks on the mirrored A2A files.
5. Update this tracker if the mirrored behavior changed.
  `config['configurable']['user_id']` (set by executor) NOT `config['metadata']['user_id']`
  (supervisor pattern)
- `AUTH_DISABLED=true` env var bypasses JWT and uses `DEFAULT_USER_ID` for local dev

---

### `app/utils/model.py` — LLM Configuration

- Uses `gpt-5.2-chat` deployment
- **Important:** `gpt-5.2-chat` only supports the default temperature (1). Do NOT pass
  a custom `temperature` parameter — it will error.
- Uses `AZURE_OPENAI_ENDPOINT` env var (NOT `AZURE_OPENAI_ENDPOINT_2` used in core)
- Uses `DefaultAzureCredential` (Managed Identity in production, local Az CLI in dev)

---

### `app/pptx_engine.py` — PPTX Engine

- Copied verbatim from `core/agents/slidegen/pptx_engine.py`
- Computes template path relative to itself: `_TEMPLATE_DIR = os.path.join(_HERE, "utils", "pptx_templates")`
- Works correctly because `pptx_engine.py` is at `app/` and templates at `app/utils/pptx_templates/`
- **Do not modify** unless changing template layouts — this is the deterministic engine
  that handles all placeholder indices and font sizing

---

### `app/utils/tools.py` — LangChain Tools

Adapted from `core/agents/slidegen/utils/tools.py`. Only the import paths changed:

| Original (core) | A2A version |
|----------------|-------------|
| `from utils.tools import get_user_id, ...` | `from app.utils.blob_utils import get_user_id, ...` |
| `from agents.slidegen.pptx_engine import ...` | `from app.pptx_engine import ...` |

Everything else (tool logic, signatures, error handling) is identical.

---

### `app/utils/prompts.py` — System Prompt

- Copied verbatim from `core/agents/slidegen/utils/prompts.py`
- Contains `SLIDEGEN_PROMPT` — the full system prompt with:
  - Presentation workflow instructions (3 paths: create new, edit uploaded, use as template)
  - PPTX slot reference for all 5 templates
  - 15 HTML theme descriptions
  - Embedded CSS for all themes
  - JavaScript for slide navigation
  - Base64 company logo PNG
- **Do not modify** unless the agent's behavior needs to change

---

### `pipeline/variables/dev.yml` — TODO Items

The following placeholders need real values before the pipeline will work:

```yaml
appServicePlanName: a2aagentplandcc     # Reuse existing shared plan or provision new
openAIname: slidegen-cognitiveservice-dev  # Your Azure OpenAI resource name
workspaceName: slidegen-loganalytics-dev
appInsightsName: slidegen-appinsights-dev
vaultName: slidegena2akvdev
blobConnectionString: TODO_SET_IN_KEYVAULT
appInsightsConnectionString: TODO_SET_IN_KEYVAULT
```

The blob and App Insights connection strings come from Key Vault secrets. After
provisioning the infrastructure with `deploy-services.yml`, update these variables to
reference the actual Key Vault secret names.

---

## 5. Key Technical Decisions

### Decision 1: Async generator for `stream()`

The `stream()` method in `agent.py` is an `async def` with `yield` statements (async
generator). This matches the pattern in `a2a-pipeline/app/agent.py` (Currency Agent).

LangGraph's `graph.stream()` is synchronous, so technically it blocks the event loop
briefly during the sync iteration. This is the accepted pattern in all Rafeeq A2A agents —
do not change it unless you want to introduce `run_in_executor` wrapping.

### Decision 2: user_id source

- **Internal agent**: supervisor injects `user_id` into `CustomState` → accessible via
  `config['metadata']['user_id']`
- **A2A agent**: executor extracts email from JWT → injects into
  `config['configurable']['user_id']` → read by `blob_utils.get_user_id()`

This means the blob tools work the same way in both environments — the only difference
is where `user_id` comes from.

### Decision 3: Simplified state schema

The internal agent used `CustomState(TypedDict)` with 4 fields:
```python
messages, ui, remaining_steps, user_id
```

The A2A agent drops `ui` (Rafeeq frontend streaming protocol — not needed in A2A)
and `remaining_steps` (supervisor step tracking — not needed standalone). It uses the
default LangGraph messages state. `user_id` is conveyed through `RunnableConfig` instead
of state.

### Decision 4: MemorySaver (in-memory)

Uses `MemorySaver` for conversation continuity, keyed by `context_id` (= A2A thread ID).
This means conversation history resets when the container restarts. This is the same
approach as the Currency Agent.

If persistent memory across restarts is needed in the future, swap `MemorySaver` for
`PostgresSaver` or `RedisSaver` from `langgraph-checkpoint-postgres/redis`.

### Decision 5: AZURE_OPENAI_ENDPOINT (not ENDPOINT_2)

The internal agent used `AZURE_OPENAI_ENDPOINT_2` to point to the `gpt-5.2-chat`
deployment on a specific endpoint. In the A2A agent, we use the standard
`AZURE_OPENAI_ENDPOINT` env var since each App Service has its own dedicated Azure
OpenAI resource (provisioned by `deploy-services.yml`). Make sure to provision an
Azure OpenAI resource with a `gpt-5.2-chat` model deployment.

### Decision 6: Per-Agent App Service (not shared infrastructure)

**Initial assumption:** There might be a shared A2A App Service that all agents use —
meaning no new Azure resources would be needed.

**Confirmed reality:** Each A2A agent gets its own dedicated App Service instance with
its own URL and container. This is what `deploy-services.yml` provisions and what
`appServiceName: slidegen-a2a-dev` in the variables files refers to.

The **App Service Plan** (compute reservation) may be shared — `appServicePlanName`
in the variables files references an existing plan like `a2aagentplandcc` used by
other Rafeeq A2A agents. But the **App Service itself** (the web app resource and its URL)
is created fresh for this agent.

This is consistent with Matus's statement: *"You deploy your agent to a server when
you run the pipeline."* Each agent has its own server (App Service).

**What this means for deployment:**
1. `deploy-services.yml` must run first (creates the App Service among other resources)
2. `build-deploy.yml` then deploys the Docker image into that App Service
3. The App Service URL (e.g. `https://slidegen-a2a-dev.azurewebsites.net/`) is unique
   to this agent and must be updated in `app/__main__.py`

---

## 6. What Is Left — To-Do Checklist

### Infrastructure Setup

- [ ] Create a new Azure DevOps git repository for `a2aagents/slidegen/`
      (separate repo like `a2a-pipeline`, `a2a-aexperimentation`)
- [ ] Push the code from `a2aagents/slidegen/` to that new repo
- [ ] Set up Git LFS on the new repo (`git lfs install` then `git lfs push`)
- [ ] Create Azure DevOps pipeline pointing to `pipeline/build-deploy.yml`
- [ ] Create Azure DevOps pipeline pointing to `pipeline/deploy-services.yml`
- [ ] Confirm the `<service-connection-nonprod>` service connection covers your target subscription for dev

### Pipeline Variables

- [ ] Fill in `pipeline/variables/dev.yml` — real Azure resource names
- [ ] Fill in `pipeline/variables/qa.yml` — real Azure resource names
- [ ] Fill in `pipeline/variables/prod.yml` — real Azure resource names
- [ ] Replace `TODO_SET_IN_KEYVAULT` with actual Key Vault secret references
      (format: `@Microsoft.KeyVault(VaultName=<vaultname>;SecretName=<secretname>)`)

### Infrastructure Provisioning

- [ ] Run `deploy-services.yml` pipeline (manual trigger) for the dev environment
- [ ] Verify Azure OpenAI resource has `gpt-5.2-chat` model deployed
      (Note: `gpt-5.2-chat` may need specific quota/capacity — check with Matus)
- [ ] Verify App Service is created and running (health check: GET /health or just /)
- [ ] Get the App Service URL (e.g. `https://slidegen-a2a-dev.azurewebsites.net/`)

### Code Updates After Provisioning

- [ ] Update `app/__main__.py` line ~67: `url='https://slidegen-a2a-dev.azurewebsites.net/'`
      → replace with the real App Service URL
- [ ] Push the URL update, let `build-deploy.yml` redeploy

### Testing

- [ ] Local test: set up `.env` from `.env.example`, run `uv run app`, verify agent card
      at `http://localhost:8085/.well-known/agent.json`
- [ ] Local test: send a test message via A2A client
- [ ] Post-deploy test: verify agent card accessible at the App Service URL
- [ ] Post-deploy test: full end-to-end test — PPTX generation with a division template
- [ ] Post-deploy test: HTML generation
- [ ] Post-deploy test: PPTX edit (inspect + edit)
- [ ] Post-deploy test: multi-turn conversation (send a follow-up edit request)

### Rafeeq Registration

- [ ] Register the deployed A2A agent URL in Rafeeq
      (ask Matus how to add an external A2A agent to Rafeeq's routing — likely via the
      agent registry / gateway node in the supervisor config)
- [ ] Test from the Rafeeq UI: ask for a presentation and verify it routes to this agent
- [ ] Remove the internal `slidegen` node from the old supervisor graph in `core/` once
      the A2A version is confirmed working (optional — can run both in parallel first)

---

## 7. Next Steps (Ordered)

Follow these steps in order:

### Step 1 — Create Azure DevOps Repo and Push Code ← **START HERE**

1. In Azure DevOps, create a new repository (e.g., `slidegen-a2a`)
2. Clone it locally
3. Copy everything from `a2aagents/slidegen/` into the repo root
4. Run:
   ```bash
   git lfs install
   git add .
   git commit -m "Initial commit: Slidegen A2A agent"
   git push
   ```

### Step 2 — Fill in the Last Pipeline Variable ← **one item remaining**

`pipeline/variables/dev.yml` is fully resolved except for one value that requires the
infra pipeline to run first:

```yaml
appInsightsConnectionString: TODO_SET_IN_KEYVAULT
```

After `deploy-services.yml` runs:
1. Go to Azure Portal → resource group `<resource-group-devcc>` → find `slidegen-appinsights-dev`
2. Open the resource → copy the **Connection String** from the Overview page
3. Update `dev.yml`:
   ```yaml
   appInsightsConnectionString: "InstrumentationKey=...;IngestionEndpoint=..."
   ```
   Or add it as a secret to `<keyvault-dev>` and use:
   ```yaml
   appInsightsConnectionString: "@Microsoft.KeyVault(VaultName=<keyvault-dev>;SecretName=slidegen-appinsights-connstr)"
   ```

### Step 3 — Create Pipelines in Azure DevOps

In the Azure DevOps project, create two pipelines:
- Pipeline A → points to `pipeline/deploy-services.yml` (set trigger to manual)
- Pipeline B → points to `pipeline/build-deploy.yml` (auto-triggers on branch push)

### Step 4 — Run the Infrastructure Pipeline

In Azure DevOps, manually trigger `deploy-services.yml` on the `dev` branch.
This provisions the App Service, Azure OpenAI resource, Log Analytics, and App Insights.

**If the pipeline fails**, read the error — it will tell you exactly what's missing.
Common issues:
- Missing service connection permissions → ask Matus to grant ARM deploy rights
- Resource group doesn't exist → ask Matus for the correct name
- Subscription ID missing → add `subscriptionId` to `dev.yml`

### Step 5 — Update AgentCard URL

After infra pipeline succeeds, find the new App Service URL in Azure Portal.
In `app/__main__.py`, update `url=` to the real URL, then commit and push to `dev`.

### Step 6 — First Build & Deploy

Pushing to `dev` auto-triggers `build-deploy.yml`:
1. Builds the Docker image and pushes to JFrog Artifactory
2. Deploys to the App Service with all environment variables set

Common first-run issues:
- JFrog credentials: ask Matus for the `jfrogrepokey` secret in the shared Key Vault
- `blobConnectionString` / `appInsightsConnectionString` still `TODO_SET_IN_KEYVAULT` —
  replace with real Key Vault secret references after infra is provisioned

### Step 7 — Verify Deployment

```bash
curl https://slidegen-a2a-dev.azurewebsites.net/.well-known/agent.json
```

You should see a JSON response with the agent's name, skills, and capabilities.

### Step 8 — End-to-End Test

Use the test prompts in Section 12 to verify PPTX and HTML generation works end-to-end.

### Step 9 — Register with Rafeeq

Ask Matus how to register the A2A agent with Rafeeq. Likely involves:
1. Adding the agent URL to Rafeeq's agent registry / gateway config
2. Rafeeq fetches `/.well-known/agent.json` to discover capabilities
3. The supervisor routes "create presentation" requests to this agent

---

## 8. Environment Variables Reference

### Required in Production (App Service config)

| Variable | Value | Source |
|----------|-------|--------|
| `AZURE_OPENAI_ENDPOINT` | `https://<your-resource>.openai.azure.com/` | From provisioned Azure OpenAI |
| `AZURE_OPENAI_DEPLOYMENT` | `gpt-5.2-chat` | Fixed — don't change |
| `OPENAI_API_VERSION` | `2024-12-01-preview` | Set in build-deploy.yml |
| `BLOB_CONNECTION_STRING` | `DefaultEndpointsProtocol=https;...` | From shared Rafeeq blob storage |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | `InstrumentationKey=...` | From App Insights resource |
| `PORT` | `8000` | Set in build-deploy.yml |
| `DOCKER_REGISTRY_SERVER_URL` | `https://your-registry.example.com` | Set in build-deploy.yml |
| `DOCKER_REGISTRY_SERVER_USERNAME` | `<registry-username>` | Set in build-deploy.yml |
| `DOCKER_REGISTRY_SERVER_PASSWORD` | Key Vault ref | Set in build-deploy.yml |

### For Local Development Only

| Variable | Value | Notes |
|----------|-------|-------|
| `AUTH_DISABLED` | `true` | Skips JWT auth |
| `DEFAULT_USER_ID` | `your-name-dev` | Used as blob container name |

### Notes

- **BLOB_CONNECTION_STRING** — This is likely the shared Rafeeq storage account, not a
  per-agent one. Look at how other Rafeeq agents (like the internal ones) get this. It may
  already be in the Key Vault as `blobConnectionString`. Ask Matus.
- **gpt-5.2-chat model** — Cannot use custom temperature. The LLM is initialized in
  `app/utils/model.py` without a temperature parameter for this reason.

---

## 9. How to Run Locally

```bash
# 1. Navigate to the slidegen A2A agent directory
cd "/path/to/Rafeeq/a2aagents/slidegen"

# 2. Create .env file
cp .env.example .env
# Edit .env with real Azure values

# 3. Install uv (if not installed)
pip install uv

# 4. Install dependencies
uv sync

# 5. Run the server
uv run app --host localhost --port 8085

# 6. Verify agent card
curl http://localhost:8085/.well-known/agent.json
```

**Local Auth bypass**: Set `AUTH_DISABLED=true` and `DEFAULT_USER_ID=yourname` in `.env`
so the agent doesn't try to decode a JWT for every request.

---

## 10. How to Deploy to Azure

### First time (infrastructure + app)

```
1. Create Azure DevOps repo + push code
2. Create two pipelines in Azure DevOps:
   Pipeline A → pipeline/deploy-services.yml  (manual trigger)
   Pipeline B → pipeline/build-deploy.yml     (auto trigger on branch push)
3. Run Pipeline A manually (selects dev/qa/prod based on branch) → provisions Azure resources
4. Push to 'dev' branch → Pipeline B auto-triggers → builds Docker + deploys
```

### Subsequent deploys (code changes only)

```
Push to 'dev' branch → Pipeline B auto-triggers → new Docker image built + deployed
```

### Production deploy

```
Merge to 'main' branch → Pipeline B deploys to staging slot → swaps to production
```

---

## 11. How to Register with Rafeeq

This step is still TBD — Matus needs to advise on the exact registration mechanism.

**What we know:**
- The A2A agent exposes its capabilities at `/.well-known/agent.json`
- Rafeeq discovers agents via this endpoint
- The supervisor's `gateway_node` / agent registry handles routing to external A2A agents
- Look at how `a2a-aexperimentation` is registered for reference

**What to ask Matus:**
> "My slidegen A2A agent is deployed at `https://slidegen-a2a-dev.azurewebsites.net/`.
> How do I register it with Rafeeq so the supervisor routes presentation requests to it?"

---

## 12. Testing Checklist

Use these tests from `core/agents/slidegen/AGENT_STATUS.md` once deployed:

### PPTX Generation Tests

**BCP Template**
```
Create a 7-slide PowerPoint presentations on Q3 safety performance using the BCP template.
Use: title, section, agenda (5 items), content (6 bullets), two-column, key takeaways, closing.
```

**<Company> IT Template**
```
Create a 6-slide PowerPoint presentation about cybersecurity best practices
using the <Company> IT template. Include a title slide, agenda, content slide,
three-column layout for security pillars, and a closing slide.
```

**EES Template**
```
Make a 5-slide PowerPoint presentation about energy transition strategy
using the EES template.
```

### HTML Generation Tests

```
Create a 7-slide HTML presentation about AI in manufacturing.
Choose the most appropriate theme automatically.
```

```
Create an HTML presentation about the company's Q3 financial results using the
C-Suite Prestige theme. Include 6 slides.
```

### PPTX Edit Tests

```
Inspect my uploaded PPTX file called "My_Deck.pptx"
```

```
Edit slide 1 of My_Deck.pptx — change the title to "Updated Q3 Review"
```

### After Each PPTX Test, Verify

- [ ] File downloads as `.pptx`
- [ ] Opens in PowerPoint without errors
- [ ] Branded background visible on every slide (not blank)
- [ ] Text is readable (not hidden behind shapes)
- [ ] Correct template colors/style

### After Each HTML Test, Verify

- [ ] Link opens in browser
- [ ] Arrow key navigation works
- [ ] Correct theme CSS applied
- [ ] Company logo visible (where applicable)

---

## 13. Known Issues & Gotchas

### Issue 1: JWT Header Path May Need Adjustment

`agent_executor.py:_extract_token()` tries to find the `X-ID-Token` JWT in two places:
`context.metadata.headers` and `context.http_request.headers`. The exact location depends
on the a2a-sdk version. If auth is failing in production:

1. Add a debug log: `logger.debug(f"Context attributes: {dir(context)}")`
2. Compare with how Matus's `a2a-aexperimentation/src/api/a2a_executor.py` accesses headers
3. The fallback (using `context_id` as `user_id`) is safe for debugging

### Issue 2: `gpt-5.2-chat` Model Availability

`gpt-5.2-chat` is a custom/preview deployment used by Rafeeq. It may not be available in all
Azure OpenAI resources or regions. If the model is unavailable from the App Service's
dedicated OpenAI resource:
- Option A: Point `AZURE_OPENAI_ENDPOINT` to the shared Rafeeq endpoint that has this model
- Option B: Ask Matus which endpoint/resource to use for this model
- Option C: Change to `gpt-4o` temporarily for testing (update `AZURE_OPENAI_DEPLOYMENT`)

### Issue 3: PPTX Templates and Git LFS

The `.pptx` files are tracked by Git LFS. After cloning the repo:
```bash
git lfs install  # one-time per machine
git lfs pull     # to download actual binaries (replaces pointer files)
```

If built without LFS objects, the Docker image will contain pointer files instead of real
templates, causing `FileNotFoundError` when generating presentations.

### Issue 4: <BusinessUnit> Template Not in the 5 Official Templates

The `app/utils/pptx_templates/` directory contains 6 files including
`2024 <BusinessUnit> Template_Basic - Copy.pptx`, but this template is NOT registered in
`pptx_engine.py`'s `LAYOUT_REGISTRY` because it has a Mac PowerPoint rendering bug
(layout-level picture shapes cover content). It was excluded by design. Do not add it
unless the Mac rendering bug is fixed (requires editing the template's Slide Master in
PowerPoint to move graphics to background).

### Issue 5: MemorySaver is In-Memory Only

Conversation context (`MemorySaver`) is lost when the container restarts (deployment,
scale-in, crash). This matches the behavior of all other Rafeeq A2A agents. If long-running
conversation continuity becomes important, swap for `PostgresSaver`.

### Issue 6: SAS URLs Expire After 1 Hour

The download links returned by the tools expire 1 hour after generation. This is
hard-coded in `blob_utils.py:generate_blob_url()`. If Rafeeq users report expired links,
increase the `timedelta(hours=1)` value.

---

## 14. Reference People & Repos

| Person | Role | For questions about |
|--------|------|---------------------|
| Matus | Rafeeq Platform Team | Pipeline setup, Rafeeq registration, Azure resources, shared infra |

| Repo | Path | Purpose |
|------|------|---------|
| Rafeeq Core | `Rafeeq/core/` | Original internal slidegen agent (still active until A2A is verified) |
| A2A Pipeline | `Rafeeq/a2a-pipeline/` | Currency Agent — the template for this project |
| A2A Experimentation | `Rafeeq/a2a-aexperimentation/` | JWT extraction pattern, FastAPI A2A example |
| A2A Template | `Rafeeq/a2a-template/` | Skeleton README only — not useful |

### Key files in `core/` to keep in sync

If the slidegen agent's **prompt** or **tools** are updated in the future, the changes
should be made in `a2aagents/slidegen/` first (source of truth). If you also need to
update the still-active internal agent in `core/`, update both manually.

| Internal (core) | A2A (a2aagents) | Sync needed? |
|----------------|-----------------|--------------|
| `core/agents/slidegen/utils/prompts.py` | `app/utils/prompts.py` | Yes — copy changes |
| `core/agents/slidegen/pptx_engine.py` | `app/pptx_engine.py` | Yes — copy changes |
| `core/agents/slidegen/utils/tools.py` | `app/utils/tools.py` | Yes — copy + fix imports |
| `core/agents/slidegen/utils/model.py` | `app/utils/model.py` | No — A2A version uses different env var |

---

*End of tracker document.*
