"""
Deep Companion graph built on the Deep Agents framework.

"""

import os

from deepagents import create_deep_agent
from langchain.agents.middleware.tool_call_limit import ToolCallLimitMiddleware

from rafeeq.companion.model import llm_base
from rafeeq.companion.prompts import DEEP_COMPANION_SYSTEM_PROMPT
from rafeeq.companion.tools import COMPANION_TOOLS
from rafeeq.companion.middleware import (
    CompanionConversationNamingMiddleware,
    CompanionPreprocessorMiddleware,
    CompanionStreamingMiddleware,
    CompanionTraceConfigMiddleware,
    with_graph_trace_config,
)

MAX_TOTAL_TOOL_CALLS = 25
MAX_GREP_CALLS = 16
MAX_WEB_SEARCH_CALLS = 3


# Assembles the Deep Agent graph with all middleware and tool-call limits.
def _build_deepagents_companion_graph(
    *,
    model=llm_base,
    debug: bool,
    name: str,
):
    graph = create_deep_agent(
        model=model,
        tools=COMPANION_TOOLS,
        system_prompt=DEEP_COMPANION_SYSTEM_PROMPT,
        middleware=[
            CompanionTraceConfigMiddleware(),
            CompanionPreprocessorMiddleware(),
            CompanionStreamingMiddleware(),
            CompanionConversationNamingMiddleware(),
            ToolCallLimitMiddleware(run_limit=MAX_TOTAL_TOOL_CALLS, exit_behavior="continue"),
            ToolCallLimitMiddleware(tool_name="grep", run_limit=MAX_GREP_CALLS, exit_behavior="continue"),
            ToolCallLimitMiddleware(tool_name="web_search", run_limit=MAX_WEB_SEARCH_CALLS, exit_behavior="continue"),
        ],
        debug=debug,
        name=name,
    ).with_config({"recursion_limit": 100})
    return with_graph_trace_config(graph)


# Public entry point — builds the companion graph with optional debug mode.
def build_deep_companion_graph(
    *,
    model=llm_base,
    debug: bool | None = None,
    name: str = "deep_companion",
):
    if debug is None:
        debug = os.environ.get("DEEP_COMPANION_DEBUG", "").lower() in ("1", "true", "yes")

    return _build_deepagents_companion_graph(
        model=model,
        debug=debug,
        name=name,
    )


deep_companion_graph = build_deep_companion_graph()

__all__ = ["build_deep_companion_graph", "deep_companion_graph"]
