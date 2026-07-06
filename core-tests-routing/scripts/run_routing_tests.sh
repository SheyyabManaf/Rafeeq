#!/bin/bash
# Run the routing test suite with verbose pytest output, graph artifacts, and a Markdown summary.
#
# Examples:
#   scripts/run_routing_tests.sh
#   scripts/run_routing_tests.sh --deterministic
#   scripts/run_routing_tests.sh --llm-runs 1 -- -k multi_turn

set -u
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$REPO_ROOT/.venv/bin/python}"
OUTPUT_ROOT="${ROUTING_TEST_OUTPUT_DIR:-$REPO_ROOT/test-results/routing}"
LLM_RUNS="${LLM_RUNS:-5}"
MODE="all"
EXTRA_PYTEST_ARGS=()

usage() {
  cat <<'EOF'
Usage: scripts/run_routing_tests.sh [options] [-- extra pytest args]

Options:
  --all              Run harness, deterministic router tests, and live e2e tests. Default.
  --deterministic    Run only tests/test_harness and tests/routing_behavior.
  --e2e              Run only tests/end_to_end.
  --llm-runs N       Repeat live LLM routing scenarios N times. Default: 5.
  --output-root DIR  Directory for timestamped logs/artifacts. Default: test-results/routing.
  -h, --help         Show this help.

Each run writes pytest.log, summary.md, and per-scenario graph artifacts.

Environment:
  PYTHON_BIN                  Python executable to use.
  LLM_RUNS                    Default value for --llm-runs.
  ROUTING_TEST_OUTPUT_DIR     Default value for --output-root.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --all)
      MODE="all"
      shift
      ;;
    --deterministic)
      MODE="deterministic"
      shift
      ;;
    --e2e)
      MODE="e2e"
      shift
      ;;
    --llm-runs)
      if [[ $# -lt 2 ]]; then
        echo "Missing value for --llm-runs" >&2
        exit 2
      fi
      LLM_RUNS="$2"
      shift 2
      ;;
    --output-root)
      if [[ $# -lt 2 ]]; then
        echo "Missing value for --output-root" >&2
        exit 2
      fi
      OUTPUT_ROOT="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      EXTRA_PYTEST_ARGS+=("$@")
      break
      ;;
    *)
      EXTRA_PYTEST_ARGS+=("$1")
      shift
      ;;
  esac
done

case "$MODE" in
  all)
    TEST_PATHS=("tests/test_harness" "tests/routing_behavior" "tests/end_to_end")
    ;;
  deterministic)
    TEST_PATHS=("tests/test_harness" "tests/routing_behavior")
    ;;
  e2e)
    TEST_PATHS=("tests/end_to_end")
    ;;
esac

RUN_ID="$(date +%Y%m%d-%H%M%S)"
OUTPUT_DIR="$OUTPUT_ROOT/$RUN_ID"
GRAPH_DIR="$OUTPUT_DIR/graph"
LOG_FILE="$OUTPUT_DIR/pytest.log"
SUMMARY_FILE="$OUTPUT_DIR/summary.md"
mkdir -p "$GRAPH_DIR"
cd "$REPO_ROOT" || exit 1

PYTEST_CMD=(
  "$PYTHON_BIN" -m pytest
  "${TEST_PATHS[@]}"
  -vv
  --tb=short
  --graph-verbose
  --graph-output-dir "$GRAPH_DIR"
  --llm-runs "$LLM_RUNS"
)

if [[ ${#EXTRA_PYTEST_ARGS[@]} -gt 0 ]]; then
  PYTEST_CMD+=("${EXTRA_PYTEST_ARGS[@]}")
fi

{
  echo "Run started: $(date)"
  echo "Repository: $REPO_ROOT"
  echo "Mode: $MODE"
  echo "LLM runs: $LLM_RUNS"
  echo "Graph artifacts: $GRAPH_DIR"
  printf "Command:"
  printf " %q" "${PYTEST_CMD[@]}"
  echo
  echo
  "${PYTEST_CMD[@]}"
  STATUS=$?
  echo
  echo "Run finished: $(date)"
  echo "Exit code: $STATUS"
  exit "$STATUS"
} 2>&1 | tee "$LOG_FILE"
STATUS=${PIPESTATUS[0]}

echo "Verbose pytest log: $LOG_FILE"
echo "Graph artifacts: $GRAPH_DIR"
if "$PYTHON_BIN" "$REPO_ROOT/scripts/summarize_routing_results.py" "$OUTPUT_DIR" --output "$SUMMARY_FILE" 2>&1 | tee -a "$LOG_FILE"; then
  :
elif [[ "$STATUS" -eq 0 ]]; then
  STATUS=1
fi

REPORT_FILE="$OUTPUT_DIR/report.html"
if "$PYTHON_BIN" "$REPO_ROOT/scripts/generate_routing_report.py" "$OUTPUT_DIR" --output "$REPORT_FILE" 2>&1 | tee -a "$LOG_FILE"; then
  echo "HTML report:   $REPORT_FILE"
  if command -v open &>/dev/null; then
    open "$REPORT_FILE"
  fi
fi

echo "Exit code: $STATUS"
exit "$STATUS"
