# Test Quick Start

Use this guide when you want to add or run a routing test without reading the full harness first.

## Choose The Test Type

| What you need to prove | Put it here | Uses live LLM? | Runs downstream agents? |
| --- | --- | --- | --- |
| A deterministic router rule, config branch, quick action, direct invoke, or state reset | `tests/routing_behavior/` | No | No, interrupted |
| A prompt should route to an internal agent, or should not route despite keywords | `tests/end_to_end/scenarios/` plus `tests/end_to_end/run_tests/routing_tests/test_llm_routing.py` | Yes | No, interrupted |
| A long prompt conversation should recover from sticky state | `tests/end_to_end/scenarios/multi_turn.py` plus `tests/end_to_end/run_tests/routing_tests/test_multi_turn_routing.py` | Yes | No, interrupted |
| A full graph response or gateway integration with mocked downstream clients | `tests/end_to_end/` | Yes | Yes, except mocked external clients |
| Reusable helpers, runners, fixtures, or artifact formatting | `tests/test_harness/` | No | No |

The router tests always use the real compiled `rafeeq.agent.graph`. Deterministic tests stop before downstream nodes so they can assert the supervisor routing decision without executing agents.

## Run Tests

Use `.venv/bin/python` or activate the local virtual environment first:

```bash
source .venv/bin/activate
```

Deterministic tests do not need live LLM access. E2E and `llm_routing` tests do need the normal API/network configuration because they ask the real supervisor model to decide where a prompt should go.

Fast deterministic routing suite:

```bash
scripts/run_routing_tests.sh --deterministic
```

Live e2e routing smoke test with one stochastic trial:

```bash
scripts/run_routing_tests.sh --e2e --llm-runs 1
```

Full routing suite with the default five LLM trials:

```bash
scripts/run_routing_tests.sh
```

Narrow non-deterministic prompt checks:

```bash
.venv/bin/python -m pytest tests/end_to_end -m llm_routing --llm-runs 1 -q
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_llm_routing.py --llm-runs 5 -q
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_multi_turn_routing.py --llm-runs 2 -q
```

Use `--llm-runs 1` while designing a prompt. Use the default `5` when you want a better signal that the route is stable across repeated model calls.

Each script run writes under `test-results/routing/<timestamp>/`:

- `pytest.log`: full pytest output
- `summary.md`: readable input -> output summary
- `graph/`: per-scenario text and JSON artifacts

Pass extra pytest arguments after `--`:

```bash
scripts/run_routing_tests.sh --deterministic -- -k state_recovery -q
scripts/run_routing_tests.sh --e2e --llm-runs 1 -- -k multi_turn
```

## Understand Non-Deterministic Tests

Non-deterministic tests are live model checks. They are not snapshot tests, and they should not assert exact prose unless the behavior under test is a direct response. Most of them assert the routing action the supervisor chose.

There are three common live routing shapes:

| Test shape | What is live | What is mocked or interrupted | Assertion style |
| --- | --- | --- | --- |
| Internal-agent prompt routing | Supervisor LLM | Downstream internal agents are interrupted | Expected transfer tool, such as `transfer_to_data_analyst` |
| Anti-routing prompts | Supervisor LLM | No downstream work should start | `expect_no_tool()` |
| External-agent routing | Supervisor LLM and live registry search | Simple-assistant/A2A invocation is mocked after route selection | Expected gateway route to one acceptable live agent |

Repeated trials are controlled by `--llm-runs`. A case with `--llm-runs 5` runs the same prompt five times and fails on the first trial that violates the expected routing behavior. This is useful because a single lucky pass can hide a flaky prompt.

When a prompt has more than one acceptable outcome, encode that explicitly:

- For internal routing, use `acceptable_tools` in the prompt scenario so related transfer tools can pass.
- For external routing, set `alternate_agent_names` on the external prompt case.
- For anti-routing, keep the expectation strict: no tool call means the supervisor should answer directly.

Good non-deterministic prompts are short, natural, and single-intent. Prefer several small prompts over one elaborate prompt. If a prompt fails intermittently, first ask whether the user intent is genuinely ambiguous; if it is, either tighten the prompt or add the realistic alternate route.

## Add A Deterministic Single-Turn Router Test

Use this path for behavior that should be true without asking the LLM.

1. Add or extend a scenario suite in `tests/routing_behavior/scenarios/`.
2. Put the user input, setup, expected route or response, and purpose in one `self.add(...)` call.
3. Run the suite through `router_runner` from a small `test_*.py` file.

Example:

```python
self.add(
    name="document summary quick action",
    user_input="Get a summary of the file: warranty.pdf",
    expected=expect_tool(
        "transfer_to_document_assistant",
        call_id="call_quick_summary",
        state={"current_agent": "document_assistant"},
    ),
    measures="Document summary quick actions route before any LLM decision.",
    marks=(pytest.mark.quick_action, pytest.mark.internal),
)
```

Most single-turn test files are only this shape:

```python
@pytest.mark.parametrize("case", QUICK_ACTIONS.pytest_params())
async def test_quick_action_routing(router_runner, case):
    await case.run(router_runner)
```

If a case already exists and a second catalog needs to expose it under a more specific purpose, use `include(...)` instead of copying the expectation:

```python
class SupervisorToolScenarios(RouterScenarioSuite):
    def build(self):
        self.include(
            QUICK_ACTIONS.case("download quick action"),
            name="download quick action calls blob url tool",
            measures="Download quick actions use the supervisor-owned blob URL tool.",
            marks=(pytest.mark.supervisor_tool, pytest.mark.quick_action),
        )
```

## Add A Deterministic Multi-Turn Router Test

Use `RouterConversationScenarioSuite` for reusable multi-turn catalogs, then execute each collected scenario with `scenario.run(router_runner)`.

You can reuse single-turn scenarios inside multi-turn scenarios:

- `SOME_SUITE.case("scenario name")` reuses the exact deterministic case.
- `SOME_SUITE.derive("scenario name", ...)` starts from that case and overrides only the fields that need to change for this turn.

Use `derive(...)` when a later turn needs the same expected route but different input, config, state, or `measures` text. This keeps the original deterministic scenario as the source of truth instead of copying its expected tool call by hand.

```python
class RecoveryScenarios(RouterConversationScenarioSuite):
    def build(self):
        self.add(
            name="exit returns conversation to base routing",
            turns=(
                DIRECT_INVOKES.case("internal direct invoke"),
                self.turn(
                    name="turn 2 exit internal agent",
                    user_input="exit",
                    config_overrides={"persist": True},
                    expected=expect_response("exited", state={"current_agent": None}),
                    measures="Exit clears the carried agent even when persistence is enabled.",
                ),
            ),
            marks=(pytest.mark.internal, pytest.mark.direct_invoke),
        )

        self.add(
            name="quick action overrides persistence",
            initial_state={"current_agent": "data_analyst"},
            turns=(
                self.turn(
                    name="turn 1 persisted data analyst follow-up",
                    user_input="continue the analysis",
                    config_overrides={"persist": True},
                    expected=expect_tool("transfer_to_data_analyst"),
                    measures="Persistence keeps ordinary follow-ups on the current agent.",
                ),
                QUICK_ACTIONS.derive(
                    "document summary quick action",
                    name="turn 2 document quick action overrides persist",
                    config_overrides={"persist": True},
                    measures="The existing quick-action scenario can be reused inside a conversation.",
                ),
            ),
            marks=(pytest.mark.internal, pytest.mark.quick_action),
        )


RECOVERY_SCENARIOS = RecoveryScenarios()


@pytest.mark.parametrize("scenario", RECOVERY_SCENARIOS.pytest_params())
async def test_recovery(router_runner, scenario):
    await scenario.run(router_runner)
```

Good multi-turn tests prove that the router can get back to base state and route correctly again.

## Add A Live Prompt Routing Test

Use this path when the supervisor LLM must interpret natural language intent.

Positive internal-agent prompts live in `tests/end_to_end/scenarios/internal_agents.py`.

Anti-routing prompts live in `tests/end_to_end/scenarios/anti_routing.py`.

Multi-turn live prompt checks live in `tests/end_to_end/scenarios/multi_turn.py` and subclass `RouterConversationScenarioSuite`.

Keep prompts short and single-intent. If a test is stochastic, add several qualitatively different prompts instead of one giant prompt.

Use the prompt-suite base classes from `tests.test_harness.routing` instead of local helper methods:

- `AgentPromptScenarioSuite` for prompts that should route to one internal agent.
- `AntiRoutingPromptScenarioSuite` for prompts that should stay with the supervisor.

Those base classes use `live_router_case`, so they do not inherit deterministic interrupt defaults by accident.

Internal-agent examples should extend the relevant prompt suite:

```python
class DataAnalystPromptScenarios(AgentPromptScenarioSuite):
    agent_name = "data_analyst"
    tool_name = "transfer_to_data_analyst"

    def build(self):
        self.prompt(
            "csv aggregation",
            "Group sales.csv by region and calculate total revenue.",
        )
```

Use `acceptable_tools` only when both routes are genuinely acceptable for the same user intent:

```python
self.prompt(
    "mixed document and table request",
    "Summarize the report and chart the CSV attached to it.",
    acceptable_tools=("transfer_to_document_assistant",),
)
```

Anti-routing examples should protect keyword traps and agent-availability questions:

```python
class AntiRoutingPromptScenarios(AntiRoutingPromptScenarioSuite):
    def build(self):
        self.prompt(
            "agent availability question",
            "Do we have an agent for HR policy questions, or should I ask you first?",
        )
```

For live multi-turn checks, derive turns from the prompt catalogs instead of repeating prompts and expected tool calls:

```python
DATA_ANALYST_PROMPTS.derive(
    "data_analyst: chart csv",
    name="turn 1 route to data analyst",
    measures="A concrete data prompt starts an internal-agent route.",
)
```

Live prompt test files use inherited trial runners:

```python
@pytest.mark.parametrize("case", INTERNAL_AGENT_PROMPTS.pytest_params())
async def test_internal_agent_prompt_routing(router_runner, llm_runs, case):
    await case.run_trials(router_runner, llm_runs)
```

Run new prompt cases with one trial first:

```bash
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_llm_routing.py --llm-runs 1 -q
```

Then raise the trial count before committing:

```bash
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_llm_routing.py --llm-runs 5 -q
```

## Add An External-Agent Test

For deterministic router tests, use `tests.test_harness.routing.agent_catalog` and `AgentRegistrySearchStub`. That keeps the real `search_agents` logic but avoids Azure Search.

For live e2e external-agent routing, keep the real registry path and mock only downstream simple-assistant or A2A clients. Patch clients where the graph consumes them: `rafeeq.utils.nodes`.

External-agent prompt cases live in `tests/end_to_end/scenarios/external_agents.py`. Pick agents with clear, qualitatively different names and descriptions so the expected route is meaningful.

```python
ExternalAgentPromptCase(
    id="powerbi_dax_dashboard",
    agent_name="PowerBI Expert",
    prompt="Help me write a DAX measure for a Power BI dashboard.",
    mock_response="Mock PowerBI response: DAX measure and dashboard visual guidance.",
    alternate_agent_names=("Microsoft 365 Expert",),
)
```

This still uses the live registry. The mocked response only replaces the selected agent's server call after the supervisor has routed to it.

Run these narrowly when changing external prompts:

```bash
.venv/bin/python -m pytest tests/end_to_end/run_tests/routing_tests/test_external_agent_routing.py --llm-runs 1 -q
```

## Debug A Scenario

Print graph details while running:

```bash
.venv/bin/python -m pytest tests/routing_behavior -k direct_invoke --graph-verbose -q
```

Save artifacts without using the helper script:

```bash
.venv/bin/python -m pytest tests/routing_behavior --graph-output-dir test-results/manual/graph -q
```

Generate a Markdown summary from an existing run:

```bash
scripts/summarize_routing_results.py test-results/routing/<timestamp>
```

## Evaluate A Run

Start with `summary.md` when you use `scripts/run_routing_tests.sh`. It shows each scenario's `measures` text, user input, selected tool or response, and final state in a compact table.

If a deterministic scenario fails, rerun that one case with `--graph-verbose` and compare the expected tool, response, state, and interrupt status against the actual graph update.

If a live prompt route fails, rerun with `--llm-runs 1` while debugging the prompt. Raise the trial count again before committing. Only add alternate tools or alternate external agents when the user intent is genuinely ambiguous.

## Vocabulary

- Scenario: one input, setup, expectation, and purpose.
- Suite: a named catalog of reusable scenarios.
- Include: registering an existing case in another suite, optionally with small overrides.
- Run method: an inherited scenario method that executes a case or conversation.
- Runner: the object that builds config/context, runs the real graph, and asserts expectations.
- Conversation: a stateful runner wrapper for multi-turn tests.
- Interrupt: a LangGraph stop point before downstream agents/tools execute.
- Artifact: saved text or JSON output for one graph run.
