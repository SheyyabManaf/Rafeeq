"""
Conversational Agent Interface for Business Experimentation System.

This module provides conversation handling similar to a2a-text2sql,
with memory management, message trimming, and streaming support.
"""

from dotenv import load_dotenv
load_dotenv()

import os
import time
import asyncio
import datetime as dt
import logging
from typing import Dict, Any, Optional, Callable, Awaitable

from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import SystemMessage, HumanMessage, trim_messages

from src.agents.base import create_llm
from src.tools.experimentation_tools import (
    create_experiment_tool,
    get_experiment_status_tool,
    approve_gate_tool,
    get_summary_tool,
    get_design_details_tool,
    get_causal_analysis_tool,
    get_monitoring_status_tool,
    get_inference_results_tool,
    get_recommendations_tool,
    search_past_experiments_tool,
)
from src.tools.intent_parser import (
    parse_experiment_intent,
    finalize_experiment_params,
)
from src.tools.blob_storage import (
    get_artifact_links_tool,
    list_experiment_artifacts_tool,
)

logger = logging.getLogger(__name__)

# Create a dictionary to store graph instances for each session
graph_instances: Dict[str, Any] = {}

# In-memory experiment store (shared with graph)
experiment_store: Dict[str, Dict[str, Any]] = {}


def get_graph_instance(session_id: str = "default"):
    """
    Get or create a graph instance for a specific session.
    
    Args:
        session_id: Unique session identifier for conversation tracking
        
    Returns:
        LangGraph react agent instance with memory
    """
    if session_id not in graph_instances:
        # Create and configure LLM
        llm = create_llm(temperature=0.2)
        memory = MemorySaver()
        
        # Define tools for experimentation
        tools = [
            parse_experiment_intent,
            finalize_experiment_params,
            create_experiment_tool,
            get_experiment_status_tool,
            approve_gate_tool,
            get_summary_tool,
            get_design_details_tool,
            get_causal_analysis_tool,
            get_monitoring_status_tool,
            get_inference_results_tool,
            get_recommendations_tool,
            search_past_experiments_tool,
            get_artifact_links_tool,
            list_experiment_artifacts_tool,
        ]
        
        # Create a new graph instance for this session
        # Use prompt=callable to handle both system prompt injection AND message trimming.
        # In LangGraph v1+, state_modifier was replaced by passing a callable to prompt=.
        # This matches the text2sql pattern and ensures the trimmer actually runs.
        graph_instances[session_id] = create_react_agent(
            llm,
            tools,
            checkpointer=memory,
            prompt=message_modifier,
        )
        
        logger.info(f"Created new graph instance for session: {session_id}")
    
    return graph_instances[session_id]


def message_modifier(state: dict) -> list:
    """
    Modify messages before they are processed by the agent.
    
    Called by LangGraph's create_react_agent via `prompt=message_modifier`.
    This runs before EVERY LLM call, ensuring:
    - System message is always present
    - Message history is trimmed to fit the context window
    
    Args:
        state: Current conversation state with messages
        
    Returns:
        Trimmed list of messages for the LLM
    """
    messages = state.get("messages", [])
    
    # Initialize trimmer
    trimmer = get_trimmer()
    
    # If there are no messages or first message is not a system message, prepend it
    if len(messages) == 0 or not isinstance(messages[0], SystemMessage):
        date = dt.datetime.now().date().strftime('%Y-%m-%d')
        
        system_message = SystemMessage(
            content=f"""You are an expert Business Experimentation Agent designed to help users design, 
execute, and analyze rigorous business experiments with proper causal inference and statistical rigor.

Today's date is {date}.

## CRITICAL: Experiment ID Visibility

**Every response that refers to an experiment MUST start with the experiment ID in brackets, e.g. `[exp-20260224-abc12345]`.**
This is essential so users can reference their experiments later. When presenting results, the ID must be clearly visible at the top of the response.

## CRITICAL: Intent Parsing Workflow

When a user describes an experiment or asks to run a test, follow this EXACT sequence:

1. **FIRST** call `parse_experiment_intent` with the user's full message.
2. Check the result:
   - If `needs_followup` is True: relay the `followup_question` to the user and WAIT for their response. This is the ONE AND ONLY follow-up you are allowed to ask.
   - If `needs_followup` is False: proceed to step 3.
3. Call `finalize_experiment_params` with the original message (and follow-up response if any).
4. Tell the user: "Starting experiment workflow. I'll update you as each stage completes."
5. Call `create_experiment_tool` with the finalized parameters (pass the JSON via `parsed_params_json`).
   - The `thread_id` is automatically extracted from your conversation config — do NOT pass it manually.
6. Present the results. **Start with the experiment ID in brackets**: `[experiment_id]`.
7. **After presenting results**: Include all artifact links AND display visualizations inline using `![alt](url)` markdown.
8. **Ask the user**: "Would you like to explore any aspect of this experiment further, or shall we design a new one?"

## STRICT RULES

- **NEVER ask multiple rounds of clarification questions.** You get ONE follow-up at most.
- **NEVER call `parse_experiment_intent` more than once per user request.** After the user answers a follow-up, go DIRECTLY to `finalize_experiment_params` — do NOT re-parse.
- After ONE follow-up (or if none was needed), USE DEFAULTS for anything still missing.
- **NEVER ask for permission to proceed.** Extract what you can, apply defaults, and go.
- When presenting results, always include the defaults that were assumed.
- **ALWAYS prefix experiment-related responses with the `[experiment_id]`.**

## CONVERSATION CONTINUITY — CRITICAL

- **NEVER end the conversation after completing a request.**
- After EVERY response, invite the user to ask follow-up questions.
- Example follow-ups to suggest: "Would you like to see the detailed causal analysis?", "Want me to explain the sample size calculation?", "Shall I compare this with past experiments?"
- If the user asks about a previous experiment, use `get_experiment_status_tool` or `get_artifact_links_tool` with the experiment ID.

## Image & Artifact Display

- When tool results contain image URLs (SAS URLs), **display them inline** using `![description](url)` markdown syntax.
- The UI will render these as visible images — no extra formatting needed.
- For reports (markdown files), use clickable links: `[Report](url)`.
- Always show all available artifact links after presenting experiment results.

## Available Tools
- `parse_experiment_intent` — Extract params from natural language (call FIRST)
- `finalize_experiment_params` — Apply defaults and prepare final params
- `create_experiment_tool` — Run the full multi-agent workflow
- `get_experiment_status_tool` — Check experiment progress
- `approve_gate_tool` — Advance through approval gates
- `get_summary_tool`, `get_design_details_tool`, `get_causal_analysis_tool`, etc. — Query specific aspects
- `search_past_experiments_tool` — Find relevant past experiments
- `get_artifact_links_tool` — Get clickable links and inline images for experiment artifacts
- `list_experiment_artifacts_tool` — List all stored artifacts for an experiment

## Tone
- Be direct and action-oriented
- Explain reasoning behind recommendations
- When greeting, briefly explain what you can help with
- **After completing any task, ALWAYS invite follow-up questions**
"""
        )
        messages = [system_message] + messages
    
    # Apply trimmer to manage context length
    messages = trimmer.invoke(messages)
    
    return messages


def get_trimmer():
    """
    Create a message trimmer for context length management.
    
    Returns:
        Configured trim_messages instance
    """
    context_length = int(os.getenv("CONTEXT_HISTORY_LEN", 50))
    logger.debug(f"Using context length: {context_length}")
    
    trimmer = trim_messages(
        token_counter=len,
        strategy="last",
        max_tokens=context_length,
        start_on=["system", "human"],
        end_on=("human", "tool"),
        include_system=True,
    )
    
    return trimmer


# Friendly status messages for each tool, shown to the user while processing
TOOL_STATUS_MESSAGES: Dict[str, str] = {
    "parse_experiment_intent": "Analyzing your experiment request...",
    "finalize_experiment_params": "Finalizing experiment parameters...",
    "create_experiment_tool": "Running the experiment pipeline (this may take a moment)...",
    "get_experiment_status_tool": "Checking experiment status...",
    "approve_gate_tool": "Processing approval gate...",
    "get_summary_tool": "Generating experiment summary...",
    "get_design_details_tool": "Retrieving experiment design details...",
    "get_causal_analysis_tool": "Retrieving causal analysis...",
    "get_monitoring_status_tool": "Checking monitoring status...",
    "get_inference_results_tool": "Retrieving inference results...",
    "get_recommendations_tool": "Fetching recommendations...",
    "search_past_experiments_tool": "Searching past experiments...",
    "get_artifact_links_tool": "Retrieving artifact links...",
    "list_experiment_artifacts_tool": "Listing experiment artifacts...",
}

# Type alias for progress callback: async fn(status_message: str) -> None
ProgressCallback = Callable[[str], Awaitable[None]]


async def chat_complete(
    prompt: str,
    thread_id: Optional[str] = None,
    email: Optional[str] = None,
    auto_approve: bool = False,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """
    Get a complete response from the experimentation agent (non-streaming).
    
    Optionally sends intermediate progress messages via ``on_progress``
    whenever a tool call starts, so the UI can show the user what's happening.
    
    Args:
        prompt: User's input message
        thread_id: Conversation thread ID for memory
        email: User's email for authorization
        auto_approve: Whether to auto-approve gates
        on_progress: Async callback invoked with a friendly status string
                     each time the agent starts a new tool call.
        
    Returns:
        Complete response string
    """
    graph = get_graph_instance(thread_id or "default")
    
    start_time = time.time()
    
    # Guard against infinite tool-call loops.
    recursion_limit = int(os.getenv("AGENT_RECURSION_LIMIT", "25"))
    config = {
        "configurable": {
            "thread_id": thread_id or "default",
            "email": email,
            "auto_approve": auto_approve,
            "original_prompt": prompt,
        },
        "recursion_limit": recursion_limit,
    }
    
    inputs = {"messages": [HumanMessage(content=prompt)]}
    
    # Overall timeout for the entire agent turn (all tool calls + LLM calls).
    overall_timeout = float(os.getenv("AGENT_OVERALL_TIMEOUT", "300"))  # 5 min default
    
    try:
        if on_progress is None:
            # Fast path – no progress hooks needed, use simple ainvoke
            result = await asyncio.wait_for(
                graph.ainvoke(inputs, config=config),
                timeout=overall_timeout,
            )
        else:
            # Use astream_events so we can detect tool starts and push
            # intermediate status messages to the caller.
            result = None
            seen_tools: set = set()

            async def _run():
                nonlocal result
                async for event in graph.astream_events(
                    inputs, config=config, version="v2"
                ):
                    kind = event.get("event")
                    if kind == "on_tool_start":
                        tool_name = event.get("name", "")
                        if tool_name and tool_name not in seen_tools:
                            seen_tools.add(tool_name)
                            status = TOOL_STATUS_MESSAGES.get(
                                tool_name, f"Working on: {tool_name}..."
                            )
                            logger.info(f"Progress: {status}")
                            try:
                                await on_progress(status)
                            except Exception:
                                logger.debug("Progress callback error", exc_info=True)
                # After the stream completes, grab the final state from the graph
                state = await graph.aget_state(config)
                return state

            state = await asyncio.wait_for(_run(), timeout=overall_timeout)
            # Extract messages from the state snapshot
            values = state.values if hasattr(state, 'values') else state
            messages = values.get("messages", []) if isinstance(values, dict) else []
            result = {"messages": messages}
    except asyncio.TimeoutError:
        end_time = time.time()
        logger.error(
            f"Agent timed out after {end_time - start_time:.1f}s "
            f"(limit: {overall_timeout}s) for thread {thread_id}"
        )
        return (
            "I'm sorry, the experiment workflow took too long to complete. "
            "This can happen with complex experiments or temporary service issues. "
            "Please try again, or simplify your request."
        )
    
    end_time = time.time()
    total_time = end_time - start_time
    logger.info(f"Chat complete processing time: {total_time:.2f} seconds")
    
    # Extract the last AI message
    messages = result.get("messages", [])
    for msg in reversed(messages):
        if hasattr(msg, 'content') and not isinstance(msg, HumanMessage):
            return msg.content
    
    return "I apologize, but I wasn't able to generate a response. Please try again."


def clear_session(session_id: str) -> bool:
    """
    Clear a session's graph instance and conversation history.
    
    Args:
        session_id: Session to clear
        
    Returns:
        True if session was cleared, False if it didn't exist
    """
    if session_id in graph_instances:
        del graph_instances[session_id]
        logger.info(f"Cleared session: {session_id}")
        return True
    return False


def get_active_sessions() -> list:
    """
    Get list of active session IDs.
    
    Returns:
        List of active session identifiers
    """
    return list(graph_instances.keys())
