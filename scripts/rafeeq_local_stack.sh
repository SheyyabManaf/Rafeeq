#!/usr/bin/env bash
set -euo pipefail

TOOL_PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
IMAGE_TAG="${RAFEEQ_CORE_IMAGE_TAG:-your-registry.example.com/stratum/app/core:latest}"
PROJECT_NAME="${RAFEEQ_DOCKER_PROJECT:-core}"
OVERRIDE_PATH="${RAFEEQ_BACKEND_OVERRIDE:-/tmp/backend-auth-db.override.yml}"

usage() {
  cat <<'EOF'
Usage:
  rafeeq_local_stack.sh up [--core-path PATH]
  rafeeq_local_stack.sh status [--core-path PATH]
  rafeeq_local_stack.sh down [--core-path PATH]
  rafeeq_local_stack.sh smoke-deep-research [--core-path PATH]

Commands:
  up                    Build the target core checkout and start the local Docker stack.
  status                Show compose status and endpoint hints.
  down                  Stop the compose project.
  smoke-deep-research   Run a deep research smoke inside the running core container.

Options:
  --core-path PATH      Target core checkout. Defaults to ./core from repo root, or the
                       current directory if it looks like a core checkout.
EOF
}

log() {
  printf '[rafeeq-local-stack] %s\n' "$*"
}

fail() {
  printf '[rafeeq-local-stack] ERROR: %s\n' "$*" >&2
  exit 1
}

resolve_path() {
  python3 - "$1" <<'PY'
import os
import sys

print(os.path.abspath(os.path.expanduser(sys.argv[1])))
PY
}

docker_cmd() {
  /usr/bin/env PATH="$TOOL_PATH" docker "$@"
}

looks_like_core_checkout() {
  local candidate="$1"
  [[ -f "$candidate/config.json" && -f "$candidate/docker-compose.example" && -d "$candidate/rafeeq" ]]
}

find_repo_root() {
  local start="$1"
  local current
  current="$(resolve_path "$start")"

  while [[ "$current" != "/" ]]; do
    if [[ -f "$current/COPILOT_WORKFLOW.md" && -d "$current/backend" && -d "$current/ui" ]]; then
      printf '%s\n' "$current"
      return 0
    fi
    current="$(dirname "$current")"
  done

  return 1
}

read_env_value() {
  local env_file="$1"
  local key="$2"
  local value

  value="$(awk -F= -v key="$key" '$1 == key {print substr($0, index($0, $2))}' "$env_file" | tail -n 1)"
  value="${value%$'\r'}"
  value="$(printf '%s\n' "$value" | sed -E 's/[[:space:]]+#.*$//')"
  value="${value#\"}"
  value="${value%\"}"
  value="${value#\'}"
  value="${value%\'}"
  printf '%s\n' "$value"
}

ensure_docker_running() {
  docker_cmd info >/dev/null 2>&1 || fail "Docker daemon is not running. Start Docker Desktop first."
}

ensure_tmp_links() {
  mkdir -p "$REPO_ROOT/.tmp"

  if [[ ! -e "$REPO_ROOT/.tmp/backend" ]]; then
    ln -s ../backend "$REPO_ROOT/.tmp/backend"
  fi

  if [[ ! -e "$REPO_ROOT/.tmp/ui" ]]; then
    ln -s ../ui "$REPO_ROOT/.tmp/ui"
  fi
}

ensure_shared_core_env() {
  if [[ "$CORE_PATH" == "$REPO_ROOT/core" ]]; then
    return 0
  fi

  if [[ ! -e "$CORE_PATH/.env" && -e "$REPO_ROOT/core/.env" ]]; then
    ln -s "$REPO_ROOT/core/.env" "$CORE_PATH/.env"
  fi

  if [[ ! -e "$CORE_PATH/venv" && -e "$REPO_ROOT/core/venv" ]]; then
    ln -s "$REPO_ROOT/core/venv" "$CORE_PATH/venv"
  fi
}

ensure_cached_images() {
  docker_cmd image inspect your-registry.example.com/stratum/app/backend:latest >/dev/null 2>&1 || \
    fail "Missing local backend image your-registry.example.com/stratum/app/backend:latest"

  if ! docker_cmd image inspect core-ui >/dev/null 2>&1; then
    if ! docker_cmd image inspect your-registry.example.com/stratum/app/ui:latest >/dev/null 2>&1; then
      fail "Missing local UI image. This script intentionally reuses existing UI images because local UI rebuilds currently fail on pnpm/Node mismatch."
    fi
  fi
}

write_backend_override() {
  local env_file="$REPO_ROOT/core/.env"
  local default_user_email default_user_name default_user_id auth_disabled

  [[ -f "$env_file" ]] || fail "Expected $env_file so the local default user can be reused."

  default_user_email="$(read_env_value "$env_file" DEFAULT_USER_EMAIL)"
  default_user_name="$(read_env_value "$env_file" DEFAULT_USER_NAME)"
  default_user_id="$(read_env_value "$env_file" DEFAULT_USER_ID)"
  auth_disabled="$(read_env_value "$env_file" AUTH_DISABLED)"

  : "${default_user_email:?Missing DEFAULT_USER_EMAIL in $env_file}"
  : "${default_user_name:?Missing DEFAULT_USER_NAME in $env_file}"
  : "${default_user_id:?Missing DEFAULT_USER_ID in $env_file}"
  auth_disabled="${auth_disabled:-true}"

  cat > "$OVERRIDE_PATH" <<EOF
services:
  backend:
    environment:
      AUTH_DISABLED: "$auth_disabled"
      DEFAULT_USER_EMAIL: "$default_user_email"
      DEFAULT_USER_NAME: "$default_user_name"
      DEFAULT_USER_ID: "$default_user_id"
      BENCHMARK_CORE_REPO_PATH: "/workspace/core"
      POSTGRES_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
      DATABASE_URI: "postgres://postgres:postgres@langgraph-postgres:5432/postgres?sslmode=disable"
    volumes:
      - $CORE_PATH:/workspace/core
EOF
}

build_core_image() {
  [[ -x "$CORE_PATH/venv/bin/langgraph" ]] || fail "Expected langgraph at $CORE_PATH/venv/bin/langgraph"
  log "Building core image from $CORE_PATH"
  (
    cd "$CORE_PATH"
    /usr/bin/env PATH="$TOOL_PATH" ./venv/bin/langgraph build -c config.json -t "$IMAGE_TAG" --no-pull
  )
}

compose_args() {
  printf -- '-p\n%s\n-f\n%s\n-f\n%s\n--profile\nfull-stack\n' "$PROJECT_NAME" "$CORE_PATH/docker-compose.example" "$OVERRIDE_PATH"
}

run_compose() {
  docker_cmd compose \
    -p "$PROJECT_NAME" \
    -f "$CORE_PATH/docker-compose.example" \
    -f "$OVERRIDE_PATH" \
    --profile full-stack \
    "$@"
}

compose_up() {
  log "Starting local stack"
  run_compose up -d --pull never langgraph-redis langgraph-postgres mysql core backend ui
}

compose_down() {
  log "Stopping local stack"
  run_compose down
}

compose_status() {
  run_compose ps
  cat <<EOF

Expected endpoints:
  UI:      http://localhost:5173
  Backend: http://localhost:8081
  Core:    http://localhost:8123
EOF
}

wait_for_http() {
  local url="$1"
  local label="$2"
  local attempts="${3:-30}"
  local i

  for ((i = 1; i <= attempts; i += 1)); do
    if curl -fsS -m 5 "$url" >/dev/null 2>&1; then
      log "$label is responding at $url"
      return 0
    fi
    sleep 2
  done

  fail "$label did not respond at $url"
}

core_container_id() {
  run_compose ps -q core
}

smoke_deep_research() {
  local container_id
  container_id="$(core_container_id)"
  [[ -n "$container_id" ]] || fail "core is not running"

  docker_cmd exec "$container_id" sh -lc 'python - <<"PY"
import asyncio
from langchain_core.messages import HumanMessage
from rafeeq.agents.deep_research.deep_researcher import deep_researcher

state = {
    "messages": [HumanMessage(content="Give me a short grounded summary of what LangChain is.")],
    "report_versions": {},
    "report_ids": [],
}
config = {
    "configurable": {
        "thread_id": "local-docker-deep-research-smoke",
        "user_id": "99771b1c-32c9-4d27-a41a-b9fc602e7af2",
    }
}

async def main():
    result = await deep_researcher.ainvoke(state, config=config)
    print({
        "keys": sorted(result.keys()),
        "latest_report_id": result.get("latest_report_id"),
        "final_report_preview": (result.get("final_report") or "")[:400],
    })

asyncio.run(main())
PY'
}

COMMAND="${1:-}"
if [[ -z "$COMMAND" ]]; then
  usage
  exit 1
fi
shift || true

CORE_PATH=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --core-path)
      [[ $# -ge 2 ]] || fail "--core-path requires a value"
      CORE_PATH="$(resolve_path "$2")"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      fail "Unknown argument: $1"
      ;;
  esac
done

if [[ -z "$CORE_PATH" ]]; then
  if looks_like_core_checkout "$PWD"; then
    CORE_PATH="$(resolve_path "$PWD")"
  else
    REPO_GUESS="$(find_repo_root "$PWD" || true)"
    [[ -n "$REPO_GUESS" ]] || fail "Run this from the Rafeeq repo or pass --core-path"
    CORE_PATH="$REPO_GUESS/core"
  fi
fi

looks_like_core_checkout "$CORE_PATH" || fail "$CORE_PATH does not look like a Rafeeq core checkout"
REPO_ROOT="$(find_repo_root "$CORE_PATH" || true)"

if [[ -z "$REPO_ROOT" && "$(basename "$(dirname "$CORE_PATH")")" == ".tmp" ]]; then
  REPO_ROOT="$(dirname "$(dirname "$CORE_PATH")")"
fi

[[ -n "$REPO_ROOT" ]] || fail "Unable to determine the Rafeeq repo root from $CORE_PATH"
[[ -d "$REPO_ROOT/backend" && -d "$REPO_ROOT/ui" ]] || fail "Repo root $REPO_ROOT is missing backend or ui"

case "$COMMAND" in
  up)
    ensure_docker_running
    ensure_tmp_links
    ensure_shared_core_env
    ensure_cached_images
    write_backend_override
    build_core_image
    compose_up
    wait_for_http "http://localhost:8123/ok" "Core"
    wait_for_http "http://localhost:8081/health" "Backend"
    wait_for_http "http://localhost:5173" "UI"
    compose_status
    ;;
  status)
    compose_status
    ;;
  down)
    compose_down
    ;;
  smoke-deep-research)
    smoke_deep_research
    ;;
  *)
    usage
    exit 1
    ;;
esac