# Test Dependency Graph

This map shows how the reusable test objects relate to each other, starting from the base graph harness types. Arrows generally mean "builds on", "creates", "runs through", or "is consumed by".

## Base Graph Harness

```mermaid
flowchart TD
    ExpectedToolCall --> GraphExpectation
    GraphExpectation --> GraphCase
    trial_name --> GraphCase
    GraphCase --> GraphRun
    GraphCase --> GraphScenarioRunner
    GraphScenarioRunner --> GraphRun
    GraphScenarioRunner --> graph_config
    GraphScenarioRunner --> context_for
    GraphScenarioRunner --> collect_graph_chunks
    collect_graph_chunks --> RealRafeeqGraph["real rafeeq.agent graph"]
    RealRafeeqGraph --> GraphRun
    GraphRun --> assert_graph_run
    GraphRun --> node_update
    GraphRun --> format_graph_run
    GraphRun --> graph_run_record
    GraphRun --> safe_json
    GraphRun --> slug
    GraphScenarioRunner --> GraphConversation
    GraphConversation --> GraphCase
    GraphConversation --> GraphRun
```

Core idea: `GraphCase` is the scenario input and setup, `GraphExpectation` is what should happen, `GraphScenarioRunner` executes it against the real graph, and `GraphRun` is the captured result used for assertions and artifacts.

## Router Harness Layer

```mermaid
flowchart TD
    GraphCase --> RouterCase["RouterCase alias"]
    GraphExpectation --> RouterExpectation["RouterExpectation alias"]
    GraphRun --> RouterRun["RouterRun alias"]

    ExpectedToolCall --> expect_tool
    ExpectedToolCall --> expect_any_tool
    RouterExpectation --> expect_response
    RouterExpectation --> expect_no_tool

    RouterCase --> router_case
    RouterCase --> live_router_case
    RoutingConstants["routing/constants.py"] --> ROUTER_INTERRUPT_BEFORE
    ROUTER_INTERRUPT_BEFORE --> router_case
    ROUTER_INTERRUPT_BEFORE --> RouterScenarioRunner

    GraphScenarioRunner --> RouterScenarioRunner
    GraphConversation --> RouterConversation
    ROUTER_STATE_KEYS --> RouterConversation
    TRANSFER_TOOL_STATE --> RouterConversation

    router_case --> RouterScenarioSuite
    live_router_case --> AgentPromptScenarioSuite
    live_router_case --> AntiRoutingPromptScenarioSuite
    RouterScenarioSuite --> RouterScenarioSuiteGroup
    RouterScenarioSuite --> AgentPromptScenarioSuite
    RouterScenarioSuite --> AntiRoutingPromptScenarioSuite

    RouterCase --> RouterConversationScenario
    RouterConversation --> RouterConversationScenario
    RouterConversationScenario --> RouterConversationScenarioSuite
    router_case --> RouterConversationScenarioSuite
```

Core idea: router tests do not define separate data contracts. They reuse `GraphCase`, `GraphExpectation`, and `GraphRun` through router aliases, then add router-specific factories, interrupt boundaries, and scenario-suite builders.

## Deterministic Routing Catalogs

```mermaid
flowchart TD
    RouterScenarioSuite --> QuickActionScenarios
    RouterScenarioSuite --> DirectInvokeScenarios
    RouterScenarioSuite --> ConfigBasedScenarios
    RouterScenarioSuite --> SafetyFilterScenarios
    RouterScenarioSuite --> SupervisorToolScenarios

    RouterConversationScenarioSuite --> MultiTurnScenarios
    RouterConversationScenarioSuite --> StateRecoveryScenarios

    QuickActionScenarios --> QUICK_ACTIONS
    DirectInvokeScenarios --> DIRECT_INVOKES
    ConfigBasedScenarios --> CONFIG_BASED
    SafetyFilterScenarios --> SAFETY_FILTER
    SupervisorToolScenarios --> SUPERVISOR_TOOLS
    MultiTurnScenarios --> MULTI_TURN
    StateRecoveryScenarios --> STATE_RECOVERY

    QUICK_ACTIONS --> routing_pytest["run_tests/routing_tests/*"]
    DIRECT_INVOKES --> routing_pytest
    CONFIG_BASED --> routing_pytest
    SAFETY_FILTER --> safety_pytest["run_tests/safety_tests/*"]
    SUPERVISOR_TOOLS --> routing_pytest
    MULTI_TURN --> conversation_pytest["run_tests/conversation_tests/*"]
    STATE_RECOVERY --> conversation_pytest

    routing_pytest --> router_runner
    safety_pytest --> router_runner
    conversation_pytest --> router_runner
    router_runner --> RouterScenarioRunner
```

Core idea: deterministic behavior mostly enters as scenario catalog data. Pytest runner files stay small and call inherited `case.run(router_runner)` or `scenario.run(router_runner)`.

## Live E2E Catalogs

```mermaid
flowchart TD
    AgentPromptScenarioSuite --> DataAnalystPromptScenarios
    AgentPromptScenarioSuite --> DocumentAssistantPromptScenarios
    AgentPromptScenarioSuite --> VisionAgentPromptScenarios
    AntiRoutingPromptScenarioSuite --> AntiRoutingPromptScenarios
    RouterScenarioSuiteGroup --> INTERNAL_AGENT_PROMPTS

    DataAnalystPromptScenarios --> DATA_ANALYST_PROMPTS
    DocumentAssistantPromptScenarios --> DOCUMENT_ASSISTANT_PROMPTS
    VisionAgentPromptScenarios --> VISION_AGENT_PROMPTS
    AntiRoutingPromptScenarios --> ANTI_ROUTING_PROMPTS

    DATA_ANALYST_PROMPTS --> INTERNAL_AGENT_PROMPTS
    DOCUMENT_ASSISTANT_PROMPTS --> INTERNAL_AGENT_PROMPTS
    VISION_AGENT_PROMPTS --> INTERNAL_AGENT_PROMPTS

    RouterConversationScenarioSuite --> LiveMultiTurnScenarios
    LiveMultiTurnScenarios --> LIVE_MULTI_TURN_PROMPTS

    ExternalAgentPromptCase --> EXTERNAL_AGENT_PROMPTS
    SupervisorUsernameConversation --> SUPERVISOR_USERNAME_CONVERSATIONS

    INTERNAL_AGENT_PROMPTS --> llm_routing_pytest["run_tests/routing_tests/test_llm_routing.py"]
    ANTI_ROUTING_PROMPTS --> llm_routing_pytest
    LIVE_MULTI_TURN_PROMPTS --> live_multi_turn_pytest["run_tests/routing_tests/test_multi_turn_routing.py"]
    EXTERNAL_AGENT_PROMPTS --> external_pytest["run_tests/routing_tests/test_external_agent_routing.py"]
    SUPERVISOR_USERNAME_CONVERSATIONS --> names_pytest["run_tests/responses_tests/test_supervisor_user_names.py"]

    llm_routing_pytest --> RouterScenarioRunner
    live_multi_turn_pytest --> RouterScenarioRunner
    external_pytest --> run_graph
    names_pytest --> E2EConversation
```

Core idea: live prompt tests still reuse router scenario-suite objects when the assertion is a route. Full response or gateway behavior uses `E2EResult` and `E2EConversation` instead.

## Full Graph E2E Helpers

```mermaid
flowchart TD
    graph_config --> run_graph
    context_for --> run_graph
    collect_graph_chunks --> run_graph
    run_graph --> E2EResult

    graph_config --> E2EConversation
    context_for --> E2EConversation
    collect_graph_chunks --> E2EConversation
    E2EConversation --> E2EResult

    E2EResult --> gateway_call_for
    E2EResult --> assert_gateway_route_and_response
    gateway_call_for --> assert_gateway_route_and_response

    GatewayClientStub --> SimpleAssistantStub
    GatewayClientStub --> A2AClientStub
    SimpleAssistantStub --> gateway_client_call_count
    A2AClientStub --> gateway_client_call_count
    gateway_client_call_count --> assert_one_gateway_client_call

    SimpleAssistantStub --> gateway_pytest["run_tests/gateway_tests/test_simple_assistant.py"]
    A2AClientStub --> gateway_pytest
    SimpleAssistantStub --> external_pytest["run_tests/routing_tests/test_external_agent_routing.py"]
    A2AClientStub --> external_pytest
```

Core idea: `run_graph` is a one-turn convenience fixture. `E2EConversation` carries message history across turns. Gateway tests keep live registry selection but patch the downstream client calls with stubs.

## Registry And Test Defaults

```mermaid
flowchart TD
    TEST_USER_ID --> graph_config
    TEST_USER_ID --> TEST_ENV_VARS
    TEST_USER_ID --> ROUTING_TEST_OWNER
    default_auth_user --> graph_config
    default_auth_user --> SupervisorUsernameConversation

    AgentRecord --> mock_agent
    mock_agent --> SAMPLED_AGENT_REGISTRY
    SAMPLED_AGENT_REGISTRY --> MOCK_AGENT_REGISTRY
    MOCK_AGENT_REGISTRY --> AgentRegistrySearchStub
    MOCK_AGENT_REGISTRY --> test_mock_agent_registry_has_routing_variety

    agent_named --> agents_named
    agent_named --> routing_agent_named
    routing_agent_named --> EXTERNAL_AGENT
    EXTERNAL_AGENT --> FOCUSED_ASSISTANT

    AgentRegistrySearchStub --> search_agents["real rafeeq.utils.nodes.search_agents"]
    AgentRegistrySearchStub --> discovery_tests["discovery routing tests"]
    AssistantSearchStub --> focused_tests["focused assistant routing tests"]
    _AsyncSearchResults --> AgentRegistrySearchStub
```

Core idea: registry tests use sanitized in-memory records and patch only the search client boundary. That keeps production filtering and mapping logic under test while avoiding real Azure Search calls.

## Object Inventory

| Layer | Reusable classes or objects |
| --- | --- |
| Graph contracts | `ExpectedToolCall`, `GraphExpectation`, `GraphCase`, `GraphRun`, `trial_name` |
| Graph execution | `GraphScenarioRunner`, `GraphConversation`, `graph_config`, `context_for`, `collect_graph_chunks`, `TEST_USER_ID`, `default_auth_user` |
| Graph reporting | `format_graph_run`, `graph_run_record`, `safe_json`, `redact`, `slug` |
| Router aliases and expectations | `RouterCase`, `RouterExpectation`, `RouterRun`, `expect_tool`, `expect_any_tool`, `expect_response`, `expect_no_tool` |
| Router execution | `RouterScenarioRunner`, `RouterConversation`, `ROUTER_INTERRUPT_BEFORE`, `ROUTER_STATE_KEYS`, `TRANSFER_TOOL_STATE` |
| Router suite builders | `RouterScenarioSuite`, `RouterScenarioSuiteGroup`, `AgentPromptScenarioSuite`, `AntiRoutingPromptScenarioSuite`, `RouterConversationScenario`, `RouterConversationScenarioSuite` |
| Deterministic catalogs | `QuickActionScenarios`, `DirectInvokeScenarios`, `ConfigBasedScenarios`, `SafetyFilterScenarios`, `SupervisorToolScenarios`, `MultiTurnScenarios`, `StateRecoveryScenarios` |
| Deterministic catalog instances | `QUICK_ACTIONS`, `DIRECT_INVOKES`, `CONFIG_BASED`, `SAFETY_FILTER`, `SUPERVISOR_TOOLS`, `MULTI_TURN`, `STATE_RECOVERY` |
| Live catalog classes | `DataAnalystPromptScenarios`, `DocumentAssistantPromptScenarios`, `VisionAgentPromptScenarios`, `AntiRoutingPromptScenarios`, `LiveMultiTurnScenarios`, `ExternalAgentPromptCase`, `SupervisorUsernameConversation` |
| Live catalog instances | `DATA_ANALYST_PROMPTS`, `DOCUMENT_ASSISTANT_PROMPTS`, `VISION_AGENT_PROMPTS`, `ANTI_ROUTING_PROMPTS`, `INTERNAL_AGENT_PROMPTS`, `LIVE_MULTI_TURN_PROMPTS`, `EXTERNAL_AGENT_PROMPTS`, `SUPERVISOR_USERNAME_CONVERSATIONS` |
| E2E wrappers | `E2EResult`, `E2EConversation` |
| Gateway helpers | `GatewayClientStub`, `SimpleAssistantStub`, `A2AClientStub`, `gateway_call_for`, `assert_gateway_route_and_response`, `gateway_client_call_count`, `assert_one_gateway_client_call` |
| Registry helpers | `AgentRecord`, `mock_agent`, `SAMPLED_AGENT_REGISTRY`, `MOCK_AGENT_REGISTRY`, `agent_named`, `agents_named`, `routing_agent_named`, `EXTERNAL_AGENT`, `FOCUSED_ASSISTANT`, `AgentRegistrySearchStub`, `_AsyncSearchResults`, `AssistantSearchStub` |
| Local harness-test helpers | `ExampleScenarios`, `ExampleConversationScenarios`, `FakeMessage`, `FakeBadRequestError`, `FailingLLM`, `FallbackShouldNotRun` |

Local helper classes are intentionally omitted from the main dependency graph. They validate the harness itself or model one failure path and are not extension points for new behavior coverage.
