# Rafeeq Core API
[![Build Status](https://dev.azure.com/Enterprise-Technology-Services-Analytics/Rafeeq%202.0/_apis/build/status%2Fcore%20(Build%20and%20Push%20Server)?branchName=main&stageName=Build%20and%20Push%20Agent%20Server)](https://dev.azure.com/Enterprise-Technology-Services-Analytics/Rafeeq%202.0/_build/latest?definitionId=35&branchName=main)

Rafeeq Core is the agent runtime for the Rafeeq platform. This repo contains the core agent process and
utilities used by the UI and backend services.

---

## Table of Contents

- Overview
- Prerequisites
- Docker Setup (License, Install, JFrog Auth)
  - Test Commands
- Quick Start (Local)
- Configuration (Environment Variables)
- Running
  - Local CLI session
  - Build image with langgraph CLI
  - Run with Docker Compose
- Helper Scripts
- Troubleshooting
- Development Notes
- Links

## Overview

This document explains how to set up a local development environment, configure required secrets, run the core agent
directly, and run the full stack with Docker Compose.

## Prerequisites

- Python (virtual environments supported)
- Docker and Docker Compose (for running the full stack)
- Azure CLI (to retrieve the client secret)
- Optional: langgraph CLI (to build the core image)

### Docker Setup (License, Install, JFrog Auth)

Request Docker license:

- https://cat.service-now.com/nav_to.do?uri=%2Fkb_view.do%3Fsys_kb_id%3Db7d019a7db23e9109c7cc4ad13961937

Install Docker Desktop:

- After your Docker license is approved, wait for the verification email from Docker confirming your account.
- Download and install Docker Desktop for your OS.

Accessing Rafeeq Image Repository:

To pull images from the private rafeeq image repository you must be added to the `stratum-container-users` CWS group.
You can check in the [CWS Admin Website](https://imap.cat.com/groupadmin/). If you are not added to this site, please
contact Edgar.

Authenticate to JFrog Artifactory from Docker:

```bash
# Log in to the private Artifactory Docker registry
docker login your-registry.example.com
```

#### Test Commands

Use the following commands to validate pull from Artifactory registry.

```bash
# Pull a public test image from the internal registry
docker pull your-registry.example.com/nginx:latest
```

## Quick Start (Local)

1) Create a virtual environment at the repository root:
```bash
python -m venv .venv
```

2) Activate the virtual environment (platform-specific):

- macOS/Linux: `source .venv/bin/activate`
- Windows (PowerShell): `.venv\Scripts\Activate.ps1`

3) Install Python dependencies (run from the core directory if requirements.txt is there, otherwise from repo root as
   needed):
```bash
pip install -r requirements.txt
```

4) Set up your environment variables:

You can use the `pull_secrets.py` script to automatically create your `.env` file from the template and pull secrets
from Azure Key Vault:

```bash
python scripts/pull_secrets.py
```

Alternatively, you can manually copy the template and set the values:
```bash
cp example.env .env
```

## Configuration (Environment Variables)

The application requires several secrets from Azure Key Vault. The `pull_secrets.py` script (located in `scripts/`) is
the recommended way to manage these.

### Using pull_secrets.py

This script automates the retrieval of secrets and updates (or creates) your `.env` file.

**Prerequisites:**

- Azure CLI installed.
- Logged into Azure (`az login`).
- Access to the relevant Key Vaults (`<keyvault-dev>`, `<core-api-keyvault>`).

**Usage:**
```bash
# Create .env from example.env and pull all mapped secrets
python scripts/pull_secrets.py

# Update an existing .env file
python scripts/pull_secrets.py --env-file .env

# Pull from specific vaults (fallback for unmapped secrets)
python scripts/pull_secrets.py --vault vault1 vault2
```

When running this command you may be asked to select a subscription. If so, select 'Rafeeq NonProd'. The command
returns JSON; find the `value` field and add that string to `.env` as AZURE_CLIENT_SECRET.

## Running

### Individual Agents

For local testing of individua agents you can run them as modules in the terminal.

```bash
python -m agents.AGENT_FOLDER_NAME
```

### Core

For quick, local testing and debugging of rafeeq core you can run it directly in the terminal. This launches an
interactive terminal session and does not start other Rafeeq components (UI, backend, etc.):
```bash
python agent.py
```

### Rafeeq

For more comprehensive testing, build the core image so you can run it with the rest of the stack. You need the
langgraph CLI installed (see: https://langchain-ai.github.io/langgraph/cloud/reference/cli/):
```bash
langgraph build -t your-registry.example.com/stratum/app/core:latest -c config.json
```

Then use Docker Compose to run the entire application:

### Docker Compose Profiles

The `docker-compose.example` file uses Docker Compose profiles to control which services are started. This allows you to
run
different configurations based on your development needs.

#### Available Profiles

- **`core`**: Minimal profile for core development. Runs only the essential services needed for core development.
- **`full-stack`**: Complete stack including all services (core, backend, UI, simple assistant, databases).

#### Profile Usage

To start services with a specific profile:

```bash
# Run with the core profile. Recommended for core development.
docker compose --profile core up

# Run with the full-stack profile (all services)
docker compose --profile full-stack up
```

#### Services by Profile

**Core Profile (`core`)**:

- `langgraph-redis` - Redis instance for LangGraph
- `langgraph-postgres` - PostgreSQL instance for LangGraph
- `core` - Core agent service
- `backend-core` - Backend service (uses core's .env)
- `ui` - UI service

**Full-Stack Profile (`full-stack`)**:

- All services from the `core` profile
- `sa-langgraph-redis` - Redis instance for Simple Assistant
- `sa-langgraph-postgres` - PostgreSQL instance for Simple Assistant
- `mysql` - MySQL database
- `sa` - Simple Assistant service
- `backend` - Full backend service (uses backend/.env)

#### Environment File Requirements by Profile

The profile you choose affects which `.env` files are required:

**For `core` profile:**

- Requires: `core/.env`
- The `core` and `backend-core` services both use the `.env` file in the `core` directory
- The `backend-core` service includes additional environment overrides for CLIENT_ID, CLIENT_SECRET,
  BLOB_CONNECTION_STRING, APPLICATION_INSIGHTS_CONNECTION_STRING, and MYSQL_URI

> **Note:** The core profile requires CLIENT_SECRET and BLOB_CONNECTION_STRING to be set in the backend-core service
> of the docker-compose.example file.
> For CLIENT_SECRET, use the Azure CLI command
`az keyvault secret show --vault-name <keyvault-dev> --name backend-client-secret`.  
> For BLOB_CONNECTION_STRING, use the Azure CLI command
`az keyvault secret show --vault-name <keyvault-dev> --name blobconnstring`

**For `full-stack` profile:**

- Requires: `core/.env`, `backend/.env`, and `assistant-builder/.env`
- `core` uses `core/.env`
- `backend` uses `backend/.env`
- `sa` uses `assistant-builder/.env`

## Helper Scripts

A small helper script exists to rebuild images and run Docker Compose services.

- Rebuild/run UI:
```bash
./rb.sh ui
```

- Rebuild/run Backend:
```bash
./rb.sh be
```

- Rebuild/run Core:
```bash
./rb.sh core
```

## Troubleshooting

- Missing AZURE_CLIENT_SECRET: Ensure `.env` exists and contains a valid secret value from Azure Key Vault.
- Build errors with langgraph CLI: Verify the CLI is installed and you have access to the target container registry.
- Compose services failing: Check Docker is running, ports are free, and try `docker compose down -v` before rerunning.

## Development Notes

- When developing, run Core through the terminal.
- After developing is completed, and you're ready to push your code, make sure to rebuild core and run comprehensive
  tests using the Docker Compose flow.
- Once validated, create a PR to dev branch.
- Keep your virtual environment isolated and refreshed after large dependency changes.

## Links

- LangGraph CLI: https://langchain-ai.github.io/langgraph/cloud/reference/cli/
- Azure CLI install: https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-windows?pivots=winget