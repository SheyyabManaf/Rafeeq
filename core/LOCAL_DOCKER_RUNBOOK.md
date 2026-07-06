# Local Docker Runbook For Core Changes

This document is the source of truth for getting Rafeeq running locally with core changes reflected in the app.

This version is based on the path verified on March 24, 2026, with local auth and thread-permission fixes verified on April 2, 2026.

## What This Runbook Covers

- Building a local core image from either `core/` or a sibling PR worktree such as `core-pr-1198/`
- Reusing the existing backend image if it is already present locally
- Building the local UI image and wiring it to the locally built core
- Keeping local thread ownership and clarification replies writable in the browser
- Working around the Docker `PATH` issue that can happen in restricted shells or coding-agent environments

At the end of the flow, the test URLs are:

- UI: `http://localhost:5173`
- Backend: `http://localhost:8081`
- Core: `http://localhost:8123`

## Default Response Rule

When asked how to run local Docker with core changes reflected in the app, use this flow:

1. Build the changed core tree with `langgraph build`
2. Tag that image as `your-registry.example.com/stratum/app/core:latest`
3. Start the stack with `langgraph-redis`, `langgraph-postgres`, `mysql`, `core`, `backend`, and `ui`
4. Reuse `your-registry.example.com/stratum/app/backend:latest` if it already exists locally
5. Open `http://localhost:5173`

## SlideGen Local Check

For the current SlideGen slice, keep validation simple.

Use this when the change is only inside the core runtime and the goal is to confirm the new internal agent routes without changing the rest of the stack behavior.

Recommended checks:

1. Compile the touched files first.
2. Run the local Docker stack from this runbook.
3. In the UI, send a prompt like: `Create a 5-slide HTML deck on Rafeeq launch readiness for leadership.`
4. Confirm the request routes to `slidegen` and returns an HTML-first draft.
5. Confirm ordinary document, data, vision, and deep research flows still behave the same.

Notes:

- Do not rely on `source .env` for local validation if the file contains shell-incompatible values. Prefer Docker env loading or Python-side dotenv parsing.
- SlideGen currently targets GPT-5.4 first and falls back to GPT-5.2 if needed.

## Important Reality About This Repo

There are multiple Docker stories in this repo. They are not equivalent.

Do not assume these are interchangeable:

- `core/Dockerfile`
- `core/config.json`
- `core/docker-compose.example`

For local UI and backend integration testing, the verified path is the LangGraph image build path driven by `config.json`, then `docker compose` from `docker-compose.example`.

`core/Dockerfile` is not the source of truth for the local full-stack path.

## Verified Working Path

The verified path that worked end to end was:

1. Build the core image from the target source tree using `langgraph build`
2. If building from a sibling worktree, reuse `core/venv` and `core/.env`
3. If UI changes also live in a sibling worktree, override the UI build context to point at that worktree
4. Tag the result as `your-registry.example.com/stratum/app/core:latest`
5. Start the full-stack profile, but only the needed services:
   - `langgraph-redis`
   - `langgraph-postgres`
   - `mysql`
   - `core`
   - `backend`
   - `ui`
6. Reuse the existing compose project name `core` so Docker updates the running local stack in place instead of creating a second stack that collides on host ports
7. Verify backend health and UI reachability

## Local Auth And Permissions Path

If the goal is fast local browser testing, especially for multi-turn deep-research flows that ask clarification questions, do not mix real browser identity in one service with local bypass identity in another.

The reliable local path is:

1. Run both `core` and `backend` with `AUTH_DISABLED=true`
2. Set the same `DEFAULT_USER_ID`, `DEFAULT_USER_EMAIL`, and `DEFAULT_USER_NAME` in both services
3. Make sure the backend container uses a Docker-reachable Postgres host, not `localhost`
4. Create a new thread after changing local auth settings

Why this matters:

- `core` stamps new LangGraph thread ownership metadata
- `backend` checks write access for `/threads/{thread_id}/permissions`
- if those two services disagree about the current user, the UI can show the thread but disable the input box with the permission error
- old threads created under a previous owner ID can remain blocked even after config changes

## Critical Backend Docker Override

`backend/.env` may contain a host-oriented Postgres URI such as `localhost:5433`.

That can work from the host machine, but it is wrong from inside the backend container. From Docker Compose, the backend must reach Postgres via the service name `langgraph-postgres` on port `5432`.

For local Docker testing, create a temporary override file like this:

```yaml
services:
  backend:
    environment:
      AUTH_DISABLED: "true"
      DEFAULT_USER_EMAIL: "<your-email>"
      DEFAULT_USER_NAME: "<your-name>"
      DEFAULT_USER_ID: "<your-oid>"
      POSTGRES_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
      DATABASE_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
```

This avoids editing sensitive backend env values just to make Docker networking work.

## Verified Local Full-Stack Path With Worktrees And Correct Permissions

When testing a core worktree and a UI worktree locally, the verified path is:

1. Link the core worktree to the shared `core/.env`
2. Build the local core image from the target worktree with `langgraph build`
3. Create a UI build-context override that points `ui` at the UI worktree
4. Create a backend auth and DB override so backend uses the same local default user as core and a container-safe Postgres URI
5. Start the stack with project name `core`
6. Create a brand new thread in the browser

Example backend override path:

```bash
cat > /tmp/backend-auth-db.override.yml <<'EOF'
services:
  backend:
    environment:
      AUTH_DISABLED: "true"
      DEFAULT_USER_EMAIL: "<your-email>"
      DEFAULT_USER_NAME: "<your-name>"
      DEFAULT_USER_ID: "<your-oid>"
      POSTGRES_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
      DATABASE_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
EOF
```

Then start the stack with both overrides:

```bash
cd '~/projects/rafeeq/core-feature-deep-research-architecture-routing-integration'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose \
  -p core \
  -f docker-compose.example \
  -f /tmp/worktree-ui.override.yml \
  -f /tmp/backend-auth-db.override.yml \
  --profile full-stack up -d --build --pull never \
  langgraph-redis \
  langgraph-postgres \
  mysql \
  core \
  backend \
  ui
```

If you only changed core auth-related env and need to refresh the running stack, recreating `core` and `backend` is usually enough.

## Why `backend-core` Was Not Used

The current `docker-compose.example` still contains placeholder overrides on `backend-core`:

```yaml
- CLIENT_SECRET=<>
- BLOB_CONNECTION_STRING=<>
```

That service is not the reliable local path until those placeholders are removed or replaced.

The verified working path instead uses:

- `backend`
- image `your-registry.example.com/stratum/app/backend:latest`
- env file `backend/.env`

If `backend:latest` is already present locally, reuse it.

## Files That Matter

- `core/config.json`
- `core/docker-compose.example`
- `core/.env`
- `backend/.env`
- `core/venv/bin/langgraph`

If you are building from a sibling worktree such as `core-pr-1198/`, that worktree may not have its own:

- `venv/`
- `.env`

In that case, reuse the ones from `core/`.

## Preconditions

Before running anything:

1. Docker Desktop must be running
2. `core/venv/bin/langgraph` must exist
3. `core/.env` must exist
4. `backend/.env` must exist if you plan to run the backend container
5. If you are in a restricted shell, be ready to supply an explicit `PATH`

## One-Time Sanity Checks

Run these if you are unsure about the machine state:

```bash
cd '~/projects/rafeeq'

/usr/local/bin/docker --version
/usr/local/bin/docker compose version
./core/venv/bin/python --version
./core/venv/bin/langgraph --version
```

## The Critical PATH Fix

In some shells, especially tool-driven or coding-agent shells, `docker` is installed but not visible to Python subprocesses because `PATH` is broken.

Symptoms include:

```text
Error: Docker not installed
```

or during UI build:

```text
failed to solve: error getting credentials - err: exec: "docker-credential-desktop": executable file not found in $PATH
```

The verified fix is to run both `langgraph build` and `docker compose` with an explicit `PATH`:

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' ...
```

If your normal interactive terminal already resolves `docker` and `docker-credential-desktop`, you may not need this. In agent-driven shells, assume you do.

## Recommended Build Paths

### Option A: Build directly from `core/`

Use this when your changes are in the main `core/` checkout.

```bash
cd '~/projects/rafeeq/core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ./venv/bin/langgraph build \
  -t your-registry.example.com/stratum/app/core:latest \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28
```

### Option B: Build from a sibling PR worktree

Use this when you checked out the PR into a sibling directory such as `core-pr-1198/`.

This path was verified to work.

```bash
cd '~/projects/rafeeq/core-pr-1198'

/bin/ln -sf ../core/.env .env

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ../core/venv/bin/langgraph build \
  -t core:pr-1198 \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28

/usr/local/bin/docker tag \
  core:pr-1198 \
  your-registry.example.com/stratum/app/core:latest
```

Why this works:

- The PR worktree reuses the stable `core/venv`
- The PR worktree reuses `core/.env`
- The built image is then tagged into the exact name `docker-compose.example` expects for `core`

### Option C: Build from a sibling core worktree and run UI from a sibling UI worktree

Use this when both repos have uncommitted local changes in worktrees and you want the running stack to reflect both without committing first.

Example paths:

- Core worktree: `core-feature-deep-research-architecture-routing-integration/`
- UI worktree: `ui-feature-deep-research-ui-routing-integration/`

First, link the shared core env file into the core worktree if it is not already present:

```bash
cd '~/projects/rafeeq/core-feature-deep-research-architecture-routing-integration'

/bin/ln -sf ../core/.env .env
```

Then build the core image from the core worktree:

```bash
cd '~/projects/rafeeq/core-feature-deep-research-architecture-routing-integration'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ../core/venv/bin/langgraph build \
  -t your-registry.example.com/stratum/app/core:latest \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28
```

Create a temporary compose override that repoints `ui` to the UI worktree:

```bash
cat > /tmp/worktree-ui.override.yml <<'EOF'
services:
  ui:
    build:
      context: ~/projects/rafeeq/ui-feature-deep-research-ui-routing-integration
EOF
```

Then start or refresh the local stack from the core worktree, but force the compose project name to stay `core`:

```bash
cd '~/projects/rafeeq/core-feature-deep-research-architecture-routing-integration'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose \
  -p core \
  -f docker-compose.example \
  -f /tmp/worktree-ui.override.yml \
  --profile full-stack up -d --build --pull never \
  langgraph-redis \
  langgraph-postgres \
  mysql \
  core \
  backend \
  ui
```

Why `-p core` matters:

- Without it, Docker Compose derives a new project name from the worktree folder name
- That creates a second stack and usually fails on local host port bindings such as `5433`, `6379`, `3306`, `8081`, `8123`, and `5173`
- With `-p core`, Docker updates the existing local stack in place while still using the worktree source trees for the rebuilt services

## Start The Full Local Stack

This is the verified working command for core + backend + UI with reused backend image and a locally built UI.

```bash
cd '~/projects/rafeeq/core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack up -d --build --pull never \
  langgraph-redis \
  langgraph-postgres \
  mysql \
  core \
  backend \
  ui
```

Why this exact service set was used:

- `core` uses the locally tagged core image
- `backend` reuses the existing local backend image and `backend/.env`
- `ui` is built locally from `../ui`
- `mysql` is included because some backend flows expect it
- `backend-core` is intentionally skipped because of the placeholder overrides described above

Why `--pull never` is used:

- It prevents Docker Compose from trying to replace local assumptions with remote pulls

Why `--build` is used:

- `ui` is built locally
- UI build-time settings are embedded into the produced bundle

## Verify The Stack

### Check running containers

```bash
cd '~/projects/rafeeq/core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
```

Expected services:

- `core-core-1`
- `core-backend-1`
- `core-ui-1`
- `core-langgraph-postgres-1`
- `core-langgraph-redis-1`
- `core-mysql-1`

### Check backend health

```bash
/usr/bin/curl --max-time 15 -sS http://localhost:8081/health
```

Expected result:

```json
{"status":"ok"}
```

### Check UI reachability

```bash
/usr/bin/curl --max-time 15 -sS -o /dev/null -w '%{http_code}\n' http://localhost:5173
```

Expected result:

```text
200
```

## What The UI Is Actually Testing

If the above flow is followed, `http://localhost:5173` reflects your core changes.

That is true because:

- `core` is running the locally built image from the changed source tree
- `backend` calls that local core container
- `ui` calls the local backend and core URLs

This means:

- core changes are reflected
- backend code is reused, not rebuilt
- UI code is rebuilt from the local `ui/` folder, not from the core PR

If the change you are validating is in `core/`, including PDF generation logic, the UI flow is exercising the changed core code.

## Minimal Repeatable Command Set

If you already know the setup and just want the shortest verified flow for a PR worktree:

```bash
cd '~/projects/rafeeq/core-pr-1198'
/bin/ln -sf ../core/.env .env

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ../core/venv/bin/langgraph build \
  -t core:pr-1198 \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28

/usr/local/bin/docker tag core:pr-1198 your-registry.example.com/stratum/app/core:latest

cd '../core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack up -d --build --pull never \
  langgraph-redis \
  langgraph-postgres \
  mysql \
  core \
  backend \
  ui
```

## Refresh After More Core Changes

If only core code changed and you already have the stack running, you usually do not need to rebuild backend or UI.

### Refresh from the main `core/` checkout

```bash
cd '~/projects/rafeeq/core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ./venv/bin/langgraph build \
  -t your-registry.example.com/stratum/app/core:latest \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack up -d --force-recreate core
```

### Refresh from a sibling PR worktree

```bash
cd '~/projects/rafeeq/core-pr-1198'

/bin/ln -sf ../core/.env .env

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  ../core/venv/bin/langgraph build \
  -t core:pr-1198 \
  -c config.json \
  --base-image langchain/langgraph-server:0.7.28

/usr/local/bin/docker tag core:pr-1198 your-registry.example.com/stratum/app/core:latest

cd '../core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack up -d --force-recreate core
```

Use `--force-recreate backend ui` only if backend env or UI build-time values changed.

Use `--force-recreate backend` whenever you change backend auth values or backend Docker-only Postgres settings.

## Clean Restart

If the stack gets into a bad state, do a clean restart:

```bash
cd '~/projects/rafeeq/core'

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack down

/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker compose -f docker-compose.example --profile full-stack up -d --build --pull never \
  langgraph-redis \
  langgraph-postgres \
  mysql \
  core \
  backend \
  ui
```

## Troubleshooting

### Problem: `langgraph build` says Docker is not installed

Symptom:

```text
Error: Docker not installed
```

Cause:

- `langgraph_cli` checks `shutil.which("docker")`
- in some shells, `PATH` is broken even though Docker is installed

Fix:

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' ...
```

Apply that fix to both `langgraph build` and `docker compose` commands.

### Problem: UI build fails with missing Docker credential helper

Symptom:

```text
failed to solve: error getting credentials - err: exec: "docker-credential-desktop": executable file not found in $PATH
```

Cause:

- Docker is installed
- the shell running `docker compose` does not have a usable `PATH`

Fix:

Run `docker compose` with the explicit `PATH` shown in this runbook.

### Problem: `backend-core` starts with bad secrets or blob connection errors

Symptom:

```text
ValueError: Connection string is either blank or malformed.
```

Cause:

- `backend-core` in `docker-compose.example` still overrides good env values with placeholders

Fix:

- Prefer `backend` with `backend/.env`
- or remove/fix the placeholders before using `backend-core`

### Problem: port `8081` is already allocated

Check:

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Ports}}' | /usr/bin/grep '8081->'
```

Fix:

- stop the old container using `8081`
- rerun the compose command

### Problem: UI still appears stale

Possible causes:

1. the wrong core image tag is still being used
2. the browser is serving a cached UI bundle
3. `core` was not recreated after the rebuild

### Problem: Clarification question appears, but the input box becomes disabled

Symptoms:

- the first turn succeeds
- a clarification question is shown
- the reply box becomes disabled
- the UI says you do not have permission to send messages in the thread

Most common causes:

1. `core` and `backend` are using different user identities
2. `backend` cannot read thread metadata because it is pointed at `localhost:5433` instead of `langgraph-postgres:5432`
3. you are reusing an older thread created before the auth settings were aligned

Checks:

```bash
docker inspect core-core-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | grep DEFAULT_USER_
docker inspect core-backend-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | grep DEFAULT_USER_
docker exec core-langgraph-postgres-1 psql -U postgres -d postgres -c "select thread_id, metadata from public.thread order by created_at desc limit 5;"
curl -H 'Authorization: Bearer test' http://localhost:8081/threads/<thread-id>/permissions
```

Expected result for a writable local test thread:

- the `owner` in Postgres matches the `DEFAULT_USER_ID`
- the permissions response shows `write: true`

Fix:

- align `DEFAULT_USER_*` across core and backend
- use the backend Docker override so Postgres points to `langgraph-postgres:5432`
- recreate `core` and `backend`
- start a brand new thread

Checks:

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
```

Fixes:

1. retag the rebuilt image as `your-registry.example.com/stratum/app/core:latest`
2. recreate `core`
3. open `http://localhost:5173` in an incognito or private window

### Problem: backend is up but a MySQL-backed feature fails

Meaning:

- the backend booted, but the feature path needs MySQL and MySQL was not available

Fix:

- include `mysql` in the compose service list

### Problem: you built from a PR worktree and it has no `.env` or `venv`

Fix:

```bash
cd '~/projects/rafeeq/core-pr-1198'
/bin/ln -sf ../core/.env .env
../core/venv/bin/langgraph --version
```

That reuse pattern was verified to work.

## Health And Logs

### Core logs

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker logs --tail 100 core-core-1
```

### Backend logs

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker logs --tail 100 core-backend-1
```

### UI logs

```bash
/usr/bin/env PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
  /usr/local/bin/docker logs --tail 100 core-ui-1
```

## Final Summary

If the goal is "run Docker locally and verify core changes through the UI", the rule is:

1. Build the changed core tree with `langgraph build`
2. Use an explicit `PATH` if Docker or the credential helper is not found
3. Tag the result as `your-registry.example.com/stratum/app/core:latest`
4. Start `core`, `backend`, and `ui` with the required dependencies
5. Test at `http://localhost:5173`

If a future agent follows this document exactly, they should be able to reproduce the working setup without rediscovering the Docker `PATH` issue or the `backend-core` placeholder problem.
