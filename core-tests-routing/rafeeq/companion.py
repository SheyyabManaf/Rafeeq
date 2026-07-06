"""
The journey: Message arrives → supervisor classifies it → router sends it to the right handler → handler responds.

This file builds the graph structure. Every message that enters the companion graph follows the flow defined here.
"""

import asyncio
import os
import uuid
from typing import TypedDict

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, START, END  # START/END are special built-in node names for the entry and exit points of the graph

from rafeeq.agents.deep_research.agent import deep_research_chat, deep_research_execute, deep_research_router
from rafeeq.companion.edges import companion_router
from rafeeq.companion.nodes import companion_supervisor_node, page_analysis_node, image_analysis_node, web_search_node, action_chips_node, simple_assistant_node
from rafeeq.companion.state import CompanionState
from rafeeq.utils.tracing import *


# ---------------------------------------------------------------------------
# Config schema — declares configurable keys the extension can pass per-run
# ---------------------------------------------------------------------------

class CompanionConfig(TypedDict, total=False):
    """Custom configurable keys accepted by the companion graph."""
    thinking_enabled: bool  # True → use extended thinking LLM variant


# ---------------------------------------------------------------------------
# Companion graph — dedicated graph for the Rafeeq browser extension
# ---------------------------------------------------------------------------

# A StateGraph is the container for the whole workflow — you register nodes and edges on it, then compile it into a runnable graph.
workflow = StateGraph(CompanionState, config_schema=CompanionConfig)

# Register each node. A node is a Python function that processes state.
workflow.add_node("companion_supervisor", companion_supervisor_node)
workflow.add_node("page_analysis", page_analysis_node)
workflow.add_node("image_analysis", image_analysis_node)
workflow.add_node("web_search", web_search_node)
workflow.add_node("action_chips", action_chips_node)
workflow.add_node("research", deep_research_chat)
workflow.add_node("research_execute", deep_research_execute)
workflow.add_node("simple_assistant", simple_assistant_node)

# All messages start at the supervisor.
workflow.add_edge(START, "companion_supervisor")

# After supervisor runs, its route decision determines which node runs next.
# Conditional edge: call companion_router() which reads state["route"] and returns a node name.
workflow.add_conditional_edges(
    "companion_supervisor",
    companion_router,
    {
        "page_analysis": "page_analysis",
        "image_analysis": "image_analysis",
        "web_search": "web_search",
        "action_chips": "action_chips",
        "research": "research",
        "simple_assistant": "simple_assistant",
        "end": END,
    },
)

# After each handler completes, we're done.
workflow.add_edge("page_analysis", END)
workflow.add_edge("image_analysis", END)
workflow.add_edge("web_search", END)
workflow.add_edge("action_chips", END)
workflow.add_edge("simple_assistant", END)

# Research has its own conditional: does it need to execute a report or are we done?
workflow.add_conditional_edges(
    "research",
    deep_research_router,
    {"execute": "research_execute", "end": END},
)
workflow.add_edge("research_execute", END)

# compile() locks the graph definition and returns the object that actually runs when a message comes in.
graph = workflow.compile()
print(graph.get_graph().draw_ascii())


# Local dev chat loop (runs only when you execute companion.py directly).
async def chat():
    # MemorySaver: keeps conversation history in memory. Each thread_id is a separate chat session.
    graph_instance = workflow.compile(checkpointer=MemorySaver())
    chatting = True

    # thread_id groups messages together. New ID = new conversation. These are test credentials.
    config = {"configurable": {"thread_id": str(uuid.uuid4()), "user_id": os.getenv('user_id'),
                               "persist": True,
                               "langgraph_auth_user": {"user_name": "John Doe",
                                                       "id_token": "dummy_token"},
                               "agent_discovery": False}}

    while chatting:
        user_input = input("User: ")
        input_dict = {"messages": HumanMessage(content=user_input)}

        if user_input.lower() == 'exit':
            chatting = False

        # astream: yields updates as each node completes instead of waiting for the whole run to finish.
        async for chunk in graph_instance.astream(input_dict, config=config, stream_mode='updates'):
            print(chunk)


if __name__ == '__main__':
    asyncio.run(chat())
