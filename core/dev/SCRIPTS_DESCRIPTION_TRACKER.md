# Core Scripts Description Tracker

**Last Updated:** March 24, 2026
**Purpose:** Quick reference for runnable scripts and developer helpers inside `core/`. This is the `core` equivalent of the migration tracker in `legacy-migration/01-planning/`. It focuses on scripts people actually execute directly, not every internal library module under `agents/` and `utils/`.

---

## Current source-of-truth dev utilities

- `dev/scripts/tag_large_blobs.py`
  - Persistent home for the large-blob Azure metadata helper.
  - Scans the DEV `simple-assistant-files` container using `BLOB_CONNECTION_STRING` from `core/.env`.
  - Dry run reports active blobs over the threshold that do not yet have `AzureSearch_Skip=true` metadata.
  - Commit mode writes `AzureSearch_Skip=true` into blob metadata so the blob indexer skips oversized files.
  - Current canonical commands:
    - `./venv/bin/python dev/scripts/tag_large_blobs.py`
    - `./venv/bin/python dev/scripts/tag_large_blobs.py --commit`

---

## Top-level runnable scripts

- `agent.py`
  - Local multi-agent supervisor chat entrypoint for the `core` application.
  - Wires together the main `deep_research`, `data_analyst`, `vision_agent`, `rag_assistant`, and `document_assistant` agents with the supervisor graph.
  - Useful for terminal-side graph debugging and local orchestration experiments.

---

## Local dev shell helpers

- `dev.sh`
  - Starts the local Docker compose development stack for `core`, `mysql`, and `sa` using `compose-local.yaml`.
  - Best quick-start shell helper when you want the local core + simple assistant environment up without custom rebuild selection.

- `rb.sh`
  - Rebuild-and-run helper for local Docker development.
  - Supports targeted rebuilds for `ui`, `be`, `core`, `sa`, `a2a`, or `all`.
  - Uses `docker compose`, `langgraph build`, and related service-specific build steps depending on the selected argument.

---

## Agent CLI entrypoints

- `agents/data_analyst/__main__.py`
  - Terminal chat entrypoint for the data analyst agent.
  - Uses the data analyst workflow with local memory preserved between turns.

- `agents/deep_research/__main__.py`
  - Terminal chat entrypoint for the deep research agent graph.
  - Uses the shared `agents.test_agent.chat()` harness.

- `agents/document_assistant/__main__.py`
  - Terminal chat entrypoint for the document assistant agent.

- `agents/integration_agent/__main__.py`
  - Current terminal entrypoint file for the integration agent folder.
  - Note: it currently imports `agents.document_assistant.agent.chat`, so it behaves like a document assistant launcher rather than a distinct integration-agent launcher.

- `agents/plotting_agent/__main__.py`
  - Current terminal entrypoint file for the plotting agent folder.
  - Note: it currently imports `agents.document_assistant.agent.chat`, so it behaves like a document assistant launcher rather than a plotting-specific launcher.

- `agents/stock_analyst/__main__.py`
  - Terminal chat entrypoint for the stock analyst agent.

- `agents/vision_agent/__main__.py`
  - Terminal chat entrypoint for the vision agent graph.
  - Uses the shared `agents.test_agent.chat()` harness.

---

## Shared chat harnesses used by entrypoints

- `agents/test_agent.py`
  - Minimal reusable terminal chat loop used by several agent `__main__.py` launchers.
  - Good reference when creating additional lightweight CLI agent wrappers.

---

## Notes on scope

- The `core/agents/**/agent.py`, `core/agents/**/utils/*.py`, and `core/utils/*.py` files are application modules rather than standalone operational scripts.
- If a future helper is meant to be kept long-term and run manually, prefer placing it under `core/dev/scripts/` and documenting it here.