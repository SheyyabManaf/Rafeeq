# Slidegen A2A Agent

Standalone A2A (Agent-to-Agent) agent that generates production-ready
HTML presentations from prompts and source material, while retaining
PowerPoint inspection and edit support for source-deck workflows.

Part of the `a2aagents/` collection in the Rafeeq project.

Current status and next-step handoff are tracked in `REPO_STATUS.md`.

## Overview

Slidegen wraps the same LangGraph ReAct agent used internally in Rafeeq,
but exposes it as a self-contained A2A service that can be deployed
independently to Azure App Service and registered with any Rafeeq instance.

**Capabilities**

- Generate HTML presentations with 18 themes using a deterministic layout engine
    that separates theme styling from slide composition
- Read uploaded text, PDF, and DOCX source documents and turn them into HTML decks
- Inspect uploaded PPTX files and use them as source material for HTML decks
- Persist a deck id plus structured sidecar metadata for generated HTML decks so
    follow-up edits can reuse the stored deck spec
- Import Rafeeq-signed source-file URLs into SlideGen storage for external-agent
    flows where Rafeeq still sends text-first A2A requests
- Files saved to Azure Blob Storage and returned as SAS download URLs

## Current V1 Direction

- HTML is the default output format.
- `gpt-5.4` is the default model target for the standalone agent.
- Prompt-only generation is fully aligned with the current A2A transport.
- Uploaded `.txt`, markdown-style, `.pdf`, and `.docx` files are part of the intended source-material flow.
- Uploaded `.pptx` files are treated as source material for new HTML decks in phase 1, not as output targets.
- Native PPTX generation/editing is intentionally out of scope for phase 1.

## Current Integration Gap

The current Rafeeq external A2A client path is still text-first. That means prompt-only requests fit today,
but full file-handoff from Rafeeq into external A2A agents still needs to be finalized for the uploaded-source
experience to work end to end in Rafeeq. A first bridge now exists: the external-agent gateway can append
signed Rafeeq source-file URLs for relevant `.txt`, `.pdf`, `.docx`, and `.pptx` files, and the standalone agent can import
those into its own storage with `import_source_file_from_url`. Full native attachment handoff is still not in place.

## Repository Structure

```
a2aagents/slidegen/
├── app/
│   ├── __init__.py
│   ├── __main__.py          # A2A server entry point — AgentCard + uvicorn
│   ├── agent.py             # SlidegenAgent: LangGraph agent + stream() wrapper
│   ├── agent_executor.py    # A2A AgentExecutor: JWT extraction, task state mgmt
│   ├── html_engine.py       # Deterministic HTML generation engine
│   ├── pptx_engine.py       # Deterministic PPTX generation engine
│   └── utils/
│       ├── blob_utils.py    # Azure Blob Storage helpers (standalone)
│       ├── model.py         # Azure OpenAI LLM config (defaults to gpt-5.4)
│       ├── prompts.py       # SLIDEGEN_PROMPT (large system prompt)
│       ├── tools.py         # LangChain tools for HTML output and source inspection
│       └── pptx_templates/  # Branded .pptx template files (Git LFS)
│           ├── BCP Template.pptx
│           ├── Earthmoving Template.pptx
│           ├── 2025 <Company> IT Official Template 1.pptx
│           ├── EES Template.pptx
│           └── PSLD Template.pptx
├── azure-services.yml       # Unified A2A pipeline service contract
├── pipeline/
│   ├── azure-pipelines.yml  # Unified CI/CD + infra + deploy pipeline
│   ├── build-deploy.yml     # Legacy deployment pipeline retained during migration
│   ├── deploy-services.yml  # Legacy infra pipeline retained during migration
│   └── variables/
│       ├── global.yml       # Unified pipeline variables
│       ├── dev.yml          # Legacy dev variables retained during migration
│       ├── qa.yml           # Legacy QA variables retained during migration
│       └── prod.yml         # Legacy prod variables retained during migration
├── Dockerfile               # UBI8 Python 3.12 container with uv
├── pyproject.toml           # Project dependencies
├── .gitattributes           # Git LFS tracking for *.pptx files
└── .gitignore
```

## Prerequisites

- Python 3.12
- [`uv`](https://docs.astral.sh/uv/) (recommended) or `pip`
- Git LFS (`git lfs install`) — for the .pptx template files

## Getting Started

### 1. Install dependencies

```bash
uv sync
```

### 2. Set environment variables

Create a `.env` file (copy from `.env.example`):

```dotenv
# Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://<your-openai-resource>.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-5.4
OPENAI_API_VERSION=2025-04-01-preview

# Azure Blob Storage (dedicated SlideGen storage account)
BLOB_CONNECTION_STRING=DefaultEndpointsProtocol=https;...

# Local dev — skip JWT and use a fixed user ID
AUTH_DISABLED=true
DEFAULT_USER_ID=your-name-dev
```

### 3. Run locally

```bash
uv run app --host localhost --port 8085
```

The agent will be available at `http://localhost:8085`.
Agent card: `http://localhost:8085/.well-known/agent.json`

### 4. Test with the A2A test client

```bash
# From a2a-pipeline, or install a2a-sdk and use:
python -c "
import asyncio, httpx
from a2a.client import A2ACardResolver, ClientFactory, ClientConfig
from a2a.types import Message, Part, Role, TextPart
from uuid import uuid4

async def main():
    async with httpx.AsyncClient() as c:
        resolver = A2ACardResolver(httpx_client=c, base_url='http://localhost:8085')
        card = await resolver.get_agent_card()
        client = ClientFactory(config=ClientConfig(httpx_client=c)).create(card=card)
        msg = Message(role=Role.user, message_id=str(uuid4()),
                      parts=[Part(root=TextPart(text='Create a 5-slide HTML presentation about AI strategy'))])
        async for chunk in client.send_message(msg):
            print(chunk)

asyncio.run(main())
"
```

## Architecture

```
Rafeeq Client
    │
    │  A2A JSON-RPC over HTTP
    ▼
A2AStarletteApplication (port 8000)
    │
    ▼
SlidegenAgentExecutor
    ├─ Extracts user email from X-ID-Token JWT header
    ├─ Creates/retrieves task via TaskUpdater
    └─ Calls SlidegenAgent.stream(query, context_id, user_id)
           │
           ▼
        LangGraph create_react_agent
        (Azure OpenAI deployment from env + source inspection + deck tools + MemorySaver)
           │
           ├─ save_presentation       → Azure Blob → SAS URL (HTML)
            ├─ inspect_uploaded_text   → Blob text source → source extraction
                ├─ inspect_saved_deck      → Blob sidecar → prior deck spec recovery
               ├─ import_source_file_from_url → Rafeeq SAS URL → SlideGen blob storage
           ├─ save_presentation_pptx  → pptx_engine → Azure Blob → SAS URL
           ├─ list_template_layouts   → LAYOUT_REGISTRY lookup
           ├─ inspect_uploaded_pptx   → Download + parse user's PPTX
           └─ edit_uploaded_pptx      → Download → edit → re-upload
```

### Key differences from the internal Rafeeq agent

| Aspect | Internal (core/) | A2A (a2aagents/) |
|--------|-----------------|------------------|
| State schema | `CustomState` (messages + ui + remaining_steps + user_id) | Standard messages state |
| user_id source | Supervisor passes via state | Extracted from JWT X-ID-Token |
| UI messages | `push_ui_message()` for Rafeeq frontend | Plain text responses |
| Memory | Shared supervisor graph checkpointer | Own `MemorySaver` per context_id |
| Deployment | Part of Rafeeq monorepo container | Standalone Docker container |

## CI/CD Pipeline

### Unified Pipeline

Preferred path: use `pipeline/azure-pipelines.yml` together with
`azure-services.yml`.

That pipeline now handles:

1. Infra detection and provisioning
2. Dedicated SlideGen storage provisioning
3. Runtime variable resolution
4. Container build/push
5. App Service deployment and EasyAuth configuration

For `dev`, the pipeline is now configured to reuse the existing shared Azure
OpenAI resource `<azure-openai-resource-2>` instead of trying to
provision a new one. It will still create the SlideGen-specific App Service,
plan, storage, App Insights, and Log Analytics resources.

### Legacy Pipelines

The following files are still present during migration, but should not be the
target deployment path going forward:

- `pipeline/build-deploy.yml`
- `pipeline/deploy-services.yml`

### Legacy Build & Deploy (automatic on push)

Triggered on commits to `main`, `qa`, or `dev` branches.

1. **Build**: Docker image built with `--platform=linux/amd64`, pushed to JFrog Artifactory
2. **Deploy**: Azure App Service container deployment
   - `dev`/`qa`: Direct deployment
   - `main`: Blue-green slot deployment + swap to production

### Infrastructure Provisioning (manual trigger)

Run `deploy-services.yml` manually to provision/update Azure resources if you
are still using the legacy path:
- Azure App Service Plan + App Service
- Azure OpenAI (Cognitive Service)
- Log Analytics Workspace + Application Insights
- (Optional) Storage Account if `enable_blob=true`

### Before running the pipeline

For the unified pipeline path, keep `azure-services.yml` and
`pipeline/variables/global.yml` as the primary configuration sources.

If you are still using the legacy path, update `pipeline/variables/dev.yml`
(and qa/prod) with your actual Azure resource names. The
`TODO_SET_IN_KEYVAULT` placeholders must be replaced with references to actual
Key Vault secrets before deployment.

The pipeline now also configures App Service EasyAuth v1 when
`EnableAuthV1='true'` in `pipeline/variables/global.yml`.

## Environment Variables (App Service)

| Variable | Description |
|----------|-------------|
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI resource endpoint |
| `AZURE_OPENAI_DEPLOYMENT` | Deployment name (currently `gpt-5.4` in the HTML-first path) |
| `OPENAI_API_VERSION` | API version (e.g. `2025-04-01-preview`) |
| `BLOB_CONNECTION_STRING` | Dedicated SlideGen storage account connection string for file uploads |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | App Insights for telemetry |
| `HOST_OVERRIDE` | Public hostname to publish in the AgentCard, such as `slidegen-a2a-dev.azurewebsites.net` |
| `AGENT_CARD_URL` | Optional full AgentCard base URL override when hostname alone is not enough |

## Auth And Identity Headers

The deployed agent accepts both Rafeeq gateway and App Service auth headers for
user identity:

- `X-ID-Token`
- `X-MS-TOKEN-AAD-ID-TOKEN`
- `X-MS-CLIENT-PRINCIPAL-NAME`
- `X-MS-CLIENT-PRINCIPAL`

That keeps blob container isolation tied to the authenticated user whether the
request arrives through the Rafeeq gateway or directly through EasyAuth.

## Registering with Rafeeq

Once deployed, register the agent URL in Rafeeq so the supervisor can route
presentation requests to it:

1. Deploy the agent (get the App Service URL, e.g. `https://slidegen-a2a-dev.azurewebsites.net/`)
2. Confirm `HOST_OVERRIDE` or `AGENT_CARD_URL` resolves to the public URL you want Rafeeq to consume
3. In Rafeeq admin/config, add the A2A agent URL
4. Rafeeq will fetch the AgentCard from `/.well-known/agent.json` to discover capabilities

## Git LFS Setup

The `.pptx` template files are stored via Git LFS:

```bash
# One-time setup per machine
git lfs install

# After cloning, pull LFS objects
git lfs pull
```

## Adding a New PPTX Template

1. Add the `.pptx` file to `app/utils/pptx_templates/`
2. Inspect its layout names and placeholder indices using python-pptx
3. Add an entry to `LAYOUT_REGISTRY` in `app/pptx_engine.py`
4. Add to `_TEMPLATE_FILES` dict in `app/pptx_engine.py`
5. Add display name to `_TEMPLATE_DISPLAY_NAMES` in `app/utils/tools.py`
6. Update `SLIDEGEN_PROMPT` in `app/utils/prompts.py` with new template reference
7. Commit (Git LFS tracks `.pptx` automatically via `.gitattributes`)
