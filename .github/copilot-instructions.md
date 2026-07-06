# Rafeeq — Copilot Instructions

## Project Overview
Rafeeq is a **multi-agent AI platform** built on LangGraph. It provides a chat interface where users interact with a supervisor agent that orchestrates 6+ specialized sub-agents for research, RAG, document analysis, data analysis, vision, and custom assistants.

## Architecture

```
UI (React/Vite/TS :5173)
  ↓
Backend API (FastAPI :8081)
  ↓
Core Agent Runtime (LangGraph :8123)
  ├── gateway_node → supervisor_node → sub_agent_node
  │     ├── deep_research (Azure Foundry)
  │     ├── rag_assistant (Azure AI Search)
  │     ├── document_assistant (Azure Doc Intelligence)
  │     ├── data_analyst (Azure Dynamic Sessions)
  │     ├── vision_agent
  │     └── simple_assistants (custom RAG bots)
  ↓
Databases: PostgreSQL (checkpoints), MySQL (app data), Redis (cache)
Storage: Azure Blob, Azure AI Search
```

## Key Directories

| Directory | Purpose |
|-----------|---------|
| `core/` | LangGraph agent runtime — main orchestration, all sub-agents |
| `core/agent.py` | Entry point — defines the LangGraph graph |
| `core/agents/` | Sub-agent implementations (deep_research, rag_agent, document_assistant, data_analyst, vision_agent) |
| `core/utils/` | State, nodes, edges, tools for the LangGraph graph |
| `core/pipeline/` | Azure DevOps CI/CD pipelines |
| `core/security/` | Auth middleware |
| `core/frontdoor/` | API gateway routing |
| `backend/` | FastAPI REST API — threads, collections, users, registry, uploads |
| `backend/routes/` | API route handlers |
| `backend/services/` | Business logic services (database, RAG, blob, MySQL, auth, SharePoint) |
| `backend/models/` | Pydantic request/response models |
| `ui/` | React 19 + Vite + TypeScript frontend |
| `ui/src/providers/` | Auth, Stream, Thread context providers |
| `ui/src/components/` | Chat, markdown, PDF export components |
| `acp-server/` | ACP SDK server for agent card registration & discovery |
| `assistant-builder/` | Framework for building custom simple assistants |
| `a2a-aexperimentation/` | Business experimentation multi-agent system (7 agents) |
| `a2a-pipeline/` | Agent-to-Agent integration pipeline |
| `legacy-migration/` | Migration scripts from the legacy platform |
| `agent-eval/` | LLM-judge evaluation pipeline |

## Tech Stack

**Backend/Core:**
- Python 3.12
- LangGraph 0.6.11, LangChain Core 0.3.72
- FastAPI + Uvicorn
- Azure OpenAI, Azure AI Search, Azure Doc Intelligence, Azure Foundry
- PostgreSQL (psycopg), MySQL (aiomysql/sqlalchemy), Redis
- Azure Blob Storage, Azure Identity (MSAL)
- Pydantic 2.x, Pandas, WeasyPrint
- SendGrid (email), python-pptx (PowerPoint)

**Frontend:**
- React 19.1.0, TypeScript, Vite
- Tailwind CSS v4, Radix UI
- MDX Editor, Recharts, Plotly, KaTeX
- Azure MSAL browser auth
- jsPDF + html2canvas-pro (PDF export)

## Development Setup

### Local Docker (recommended)
```bash
cd core && cp example.env .env  # Fill in secrets
./dev.sh                        # Docker compose: core(:8123), SA(:8124), postgres, mysql, redis
cd backend && cp example.env .env && ./dev.sh  # uvicorn :8081
cd ui && pnpm dev              # Vite :5173
```

### Key Env Vars
- `AZURE_OPENAI_ENDPOINT` — Azure OpenAI
- `AZURE_SEARCH_ENDPOINT` — Azure AI Search
- `POSTGRES_URI` — LangGraph checkpoint DB
- `MYSQL_URI` — Application DB
- `REDIS_URI` — Cache
- `TENANT_ID`, `CLIENT_ID` — Azure AD
- `AUTH_DISABLED=true` — For local dev
- `SIMPLE_ASSISTANT_ENDPOINT` — SA backend
- `ACP_SERVER_URL` — ACP server

### Docker Compose Services (core/compose-local.yaml)
- `langgraph-redis:6379`, `langgraph-postgres:5432`
- `sa-langgraph-postgres:5434`, `sa-langgraph-redis:6380`
- `mysql:3306`
- `core:8123`, `sa:8124`

## Code Conventions

- **Agent state**: `CustomState(TypedDict)` in `core/utils/state.py` — messages, ui, current_agent, persist, report_ids, etc.
- **Routing**: supervisor_router in `core/utils/edges.py` — "end", "agent", or "tool" based on tool_calls
- **Agent discovery**: `search_agents()` and `search_assistant()` in `core/utils/nodes.py`
- **Backend auth**: JWT from Azure AD; `AUTH_DISABLED=true` for local dev creates a default user
- **Config**: LangGraph server config in `core/config.json` — defines `graphs.agent = ./agent.py:graph`

## CI/CD
- Azure Pipelines (`core/pipeline/azure-ml.yml`)
- Environments: `dev`, `qa`, `main` (prod)
- Git branches map to environments

## Migration Context
The `legacy-migration/` directory contains tooling for migrating agents from the legacy platform:
- Phase 1: Data extraction from legacy databases
- Phase 2: Agent classification and migration candidates
- Phase 3: Automated registration of simple_rag and just_instructions agents into Rafeeq
- Uses `../core/venv/bin/python` as the Python interpreter

## Python Environment
- For scripts in `legacy-migration/`, always use `../core/venv/bin/python`
- Core and backend each have their own virtualenvs
- Requirements managed via `requirements.txt` files (no poetry/pipenv)

## Copilot Operating Mode
- Default behavior: inspect the codebase before answering, and prefer making the change over only describing it unless the user explicitly asks for analysis-only work.
- For new chats, rehydrate context from this file first, then read any relevant subsystem `AGENTS.md` file and any active handoff document at the repo root.
- Treat repo files as the source of truth over prior chat history. If chat context and repo state disagree, trust the repo and call out the mismatch.
- When the user asks for investigation, gather evidence from code, logs, errors, tests, git diff, and cloud/runtime config before concluding.
- When the user asks for a review, prioritize findings, regressions, risk, and missing validation over summary.

## User Working Style
- Explain errors in plain English before giving the fix; include why it broke, not just what changed.
- Avoid unexplained jargon. When a technical term matters, add a brief one-line explanation.
- Keep answers short first, then expand only when the task requires details or the user asks.
- For new projects, files, tools, or agents, suggest useful boilerplate when it saves setup time: imports, folder structure, config, `.env` examples, and dependencies.
- Proactively flag practical improvements that reduce latency, cost, or operational risk, especially async opportunities, redundant API calls, prompt caching, and repeated context loading.
- For tools, agents, API wrappers, and LLM calls, consider observability early: input/output logging, error tracking, latency measurement, and token or cost tracking where applicable.
- Call out newer or better approaches when working with LangGraph, Azure AI Foundry, Azure AI Search, LLM APIs, or Python libraries, but avoid distracting from the immediate task.

## Workspace Guidance Files
- `COPILOT_WORKFLOW.md` — how to prompt and use Copilot effectively in this repo.
- `DEBUGGING_RUNBOOK.md` — standard workflow for reproducing, logging, validating, and documenting fixes.
- `HANDOFF_TEMPLATE.md` — template for carrying active investigations across chats.
- `core/AGENTS.md` — runtime, agents, pipelines, and local/docker guidance.
- `backend/AGENTS.md` — API/auth/registry guidance and backend debugging entry points.
- `ui/AGENTS.md` — frontend commands, structure, and validation guidance.

## Preferred Investigation Workflow
1. Read this file and the closest relevant `AGENTS.md`.
2. Search the relevant code and configuration instead of assuming architecture.
3. Reproduce with the smallest useful command, test, or log query.
4. Fix root cause, not only the immediate symptom, when the root cause is reachable.
5. Validate with the closest available test, task, or manual check.
6. Record durable findings in repo docs when the issue is likely to recur.

## Git And Branch Workflow
- Do not revert unrelated local changes.
- Prefer non-interactive git commands.
- If asked to implement work, it is acceptable to create a branch, commit, and push only when the user explicitly requests those steps.
- Before branch or push operations, inspect `git status` and preserve user work.

## Logs, Errors, And Validation
- For backend/core issues, prefer: route inspection, service inspection, local run scripts, `get_errors`, targeted tests, and container/app logs.
- For UI issues, prefer: local build, lint, and focused component/provider inspection.
- For Azure-related issues, compare checked-in pipeline/config values with live cloud values because drift is common in this repo.
- When a fix cannot be fully validated locally, state what was checked and what remains unverified.

## Durable Context Rules
- If an investigation is ongoing, keep the current state in a root-level handoff file using `HANDOFF_TEMPLATE.md`.
- If a workflow becomes repeated, document it in `DEBUGGING_RUNBOOK.md` or the nearest subsystem `AGENTS.md`.
- Keep instructions concise and operational; avoid long narrative notes that will go stale.
