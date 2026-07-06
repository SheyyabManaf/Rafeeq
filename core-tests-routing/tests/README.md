# Test Suite

The tests are organized so the folder names say what behavior they protect. If you are adding or running tests, start with `tests/QUICK_START.md`.

For a visual map of the reusable classes, scenario catalogs, and runner helpers, see [tests/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md).

## Core Contributor Path

If you know Rafeeq core but not this suite, use this path:

| Goal | Start Here | Success Signal |
| --- | --- | --- |
| Pick the right test type | `tests/QUICK_START.md` | You know whether the case belongs in deterministic routing, live e2e, or harness tests. |
| Add behavior coverage | A `scenarios/` file | The new behavior is described as scenario data with `user_input`, setup, `expected`, and `measures`. |
| Add pytest discovery | A `run_tests/*_tests/test_*.py` file | Only needed when no existing runner already collects that scenario catalog. |
| Run locally | `scripts/run_routing_tests.sh --deterministic` or `--e2e --llm-runs 1` | Pytest output and graph artifacts are written under `test-results/routing/<timestamp>/`. |
| Evaluate a run | `summary.md` first, then `graph/*.txt` or `graph/*.json` | You can compare each scenario's purpose, input, selected route or response, and final state. |

Most changes should touch one scenario catalog and then reuse an existing runner.

## How This Suite Works

Use this section when you understand core Rafeeq concepts but have not seen the test suite before.

### 1. Start With The Map

The suite has three main areas:

- `tests/routing_behavior/`: deterministic supervisor router tests.
- `tests/end_to_end/`: live graph tests that hit real model or registry paths.
- `tests/test_harness/`: shared testing infrastructure.

The most important layout rule is: `run_tests/` contains pytest entry files. Everything else is support code.

For example, `tests/routing_behavior/run_tests/routing_tests/test_quick_actions.py` is a file pytest runs.

`tests/routing_behavior/scenarios/quick_actions.py` is reusable scenario data used by that pytest file.

### 2. Understand The Basic Flow

Most tests follow this shape:

```text
scenario catalog -> pytest runner -> shared runner -> real rafeeq graph -> assertions
```

For quick actions, that means:

```text
scenarios/quick_actions.py
  defines QUICK_ACTIONS

run_tests/routing_tests/test_quick_actions.py
  parametrizes QUICK_ACTIONS

router_runner
  runs the real rafeeq.agent graph

expect_tool / expect_response
  assert what happened
```

The runner file is intentionally tiny:

```python
@pytest.mark.parametrize("case", QUICK_ACTIONS.pytest_params())
async def test_quick_action_routing(router_runner, case):
    await case.run(router_runner)
```

That means: for every quick-action scenario, run it through the real router.

### 3. Learn The Scenario Object

A single-turn router scenario is a `RouterCase`, which is a router-flavored `GraphCase`.

It contains:

- `name`: readable scenario name.
- `user_input`: what the user typed.
- `given_state`: starting graph state.
- `config_overrides`: runtime config changes.
- `expected`: expected tool call, response, and state.
- `measures`: why this scenario exists.

Example shape:

```python
self.add(
    name="document summary quick action",
    user_input="Get a summary of the file: warranty.pdf",
    expected=expect_tool(
        "transfer_to_document_assistant",
        state={"current_agent": "document_assistant"},
    ),
    measures="Document summary quick actions route before any LLM decision.",
)
```

The key idea: the test case explains the behavior it protects.

### 4. Know Deterministic Vs Live Tests

Deterministic router tests live in `tests/routing_behavior/`.

They use the real compiled `rafeeq.agent.graph`, but interrupt before downstream agents or tools run. That lets us test routing decisions without running the data analyst, document assistant, gateway, and similar downstream work.

Use deterministic tests for quick actions, direct invoke, config behavior, persistence, state reset, safety filter handling, supervisor-owned tools, and deterministic multi-turn recovery.

Live tests live in `tests/end_to_end/`.

Use live tests when the behavior depends on the real LLM or live registry path: natural-language prompt routing, anti-routing prompts, live multi-turn routing recovery, direct supervisor responses, external-agent registry selection, and gateway behavior with mocked downstream clients.

If a test mixes deterministic setup with LLM judgment, put it in `tests/end_to_end/`. The deterministic part should be explicit in `given_state`, `config_overrides`, or earlier conversation turns; the live LLM decision determines the test category.

### 5. Know Where To Add A Test

For a new deterministic router rule:

1. Add a scenario under `tests/routing_behavior/scenarios/`.
2. Use `self.add(...)`, `expect_tool(...)`, or `expect_response(...)`.
3. If there is already a matching runner under `tests/routing_behavior/run_tests/`, do not add a new `test_*.py` file.

For a live prompt routing test:

1. Add the prompt under `tests/end_to_end/scenarios/`.
2. Use `AgentPromptScenarioSuite` for expected internal-agent routes.
3. Use `AntiRoutingPromptScenarioSuite` for prompts that should stay with the supervisor.
4. Run with `--llm-runs 1` while developing.

### 6. Know How To Run It

Fast deterministic run:

```bash
scripts/run_routing_tests.sh --deterministic
```

Live e2e smoke run:

```bash
scripts/run_routing_tests.sh --e2e --llm-runs 1
```

Full run:

```bash
scripts/run_routing_tests.sh
```

Very narrow prompt run:

```bash
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_llm_routing.py --llm-runs 1 -q
```

### 7. Know How To Debug

If a scenario fails, rerun with verbose graph output:

```bash
.venv/bin/python -m pytest tests/routing_behavior -k direct_invoke --graph-verbose -q
```

Verbose mode shows input, given state, config, expected output, actual output, graph state, and whether execution interrupted before downstream work.

Script runs write artifacts under `test-results/routing/<timestamp>/`. Start with `summary.md`, then inspect individual graph artifacts if needed.

### 8. Keep The Mental Model Small

The suite is built so contributors mostly write scenarios, not custom test mechanics.

When adding behavior coverage, ask:

1. Is this deterministic routing behavior? Put it in `tests/routing_behavior/scenarios/`.
2. Does it require live LLM or live registry behavior? Put it in `tests/end_to_end/scenarios/`.
3. Does it need new shared machinery? Put that in `tests/test_harness/`.
4. Does pytest need a new file to discover it? Only then add a `test_*.py` under a `run_tests/*_tests/` folder.

Most of the time, you add a scenario and reuse an existing runner.

## Layout

- `tests/test_harness/` contains reusable graph and router test infrastructure. It is not a behavior test suite.
- `tests/test_harness/graph/` contains reusable contracts, execution, reporting, conversations, and the base runner for real Rafeeq graph tests.
- `tests/test_harness/routing/` contains router runtime, scenario builders, agent fixtures, and registry doubles.
- `tests/test_harness/run_tests/` contains pytest entry scripts that validate harness behavior.
- `tests/routing_behavior/` contains the routing behavior test suite. These tests use the real `rafeeq.agent` graph and interrupt before downstream tools or agents run.
- `tests/routing_behavior/run_tests/` contains pytest entry scripts for deterministic router behavior.
- `tests/end_to_end/` contains full-execution tests that intentionally hit live APIs.
- `tests/end_to_end/run_tests/` contains pytest entry scripts for live routing, gateway, and response behavior.

## Test Harness

- `GraphCase` and `GraphExpectation` describe the scenario input, setup, expected output, and measured behavior.
- `GraphScenarioRunner` is the concrete base runner for real-graph scenarios. It builds config/context, invokes the graph, asserts expectations, and owns verbose reporting.
- `GraphConversation` reuses a runner and carries selected state between turns.
- `RouterScenarioRunner` specializes the base runner with router interrupt points. Router tests should use the `router_runner` fixture.

## How To Add Tests

For the shortest path, use `tests/QUICK_START.md`.

For router behavior, add scenarios in `tests/routing_behavior/`. Start with the local README there.

For non-router graph behavior, add a focused test folder for the behavior and reuse `GraphCase`, `GraphConversation`, and `GraphScenarioRunner` from `tests/test_harness/graph/`.

A good test should show:

- input: the user message or graph input
- given: prior state and config
- expected output: tool call, response text, and state update
- measures: the behavior the test protects

Router tests should use `router_case(...)` plus `expect_tool(...)` or `expect_response(...)`. This keeps the input, setup, expected output, and measurement visible in one block.

## Running

Use the logged helper for normal local runs:

```bash
scripts/run_routing_tests.sh --deterministic
scripts/run_routing_tests.sh --e2e --llm-runs 1
scripts/run_routing_tests.sh
```

Each helper run writes `pytest.log`, `summary.md`, and graph artifacts under `test-results/routing/<timestamp>/`.

Use direct pytest commands for very narrow checks:

```bash
.venv/bin/python -m pytest tests/routing_behavior -q
```

Run e2e tests live (default):

```bash
.venv/bin/python -m pytest tests/end_to_end -m e2e -q
```

Run non-deterministic LLM routing tests with a custom trial count:

```bash
.venv/bin/python -m pytest tests/end_to_end -m llm_routing --llm-runs 3 -q
```

`--llm-runs` defaults to `5`. Every run hits the live APIs.

Use markers to run slices:

```bash
.venv/bin/python -m pytest -m "router and deterministic" -q
.venv/bin/python -m pytest -m quick_action -q
.venv/bin/python -m pytest -m config_based -q
.venv/bin/python -m pytest -m discovery -q
```

Use verbose graph reports when a scenario needs inspection:

```bash
.venv/bin/python -m pytest tests/routing_behavior -m discovery --graph-verbose -q
```

`--graph-verbose` prints each scenario's measured behavior, input, given state, config overrides, effective config, runtime context, expected output, actual graph output, and whether execution interrupted before downstream work.

Save graph run artifacts when you want files to inspect or attach to a bug report:

```bash
.venv/bin/python -m pytest tests/routing_behavior -m discovery --graph-output-dir .test-artifacts/graph-runs -q
```

`--graph-output-dir` writes a redacted text report and JSON record for each graph run under a per-test subdirectory.
