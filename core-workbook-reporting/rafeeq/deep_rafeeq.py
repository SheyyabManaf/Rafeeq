import asyncio
import os
import uuid

from deepagents import create_deep_agent, CompiledSubAgent
from langchain.messages import SystemMessage
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from utils.specialized_tools.web_tools import web_search

from agents.data_analyst.agent import agent as data_analyst_graph
from agents.deep_research.agent import graph as deep_research_agent_graph
# from agents.vision_agent.agent import graph as vision_agent_graph
from agents.document_assistant.agent import agent as document_assistant_graph
from agents.vision_agent.utils.tools import generate_image
from utils.backend import get_backend
from utils.model import main_llm
from utils.nodes import search_agent_registry
from utils.state import CustomState

system_prompt = SystemMessage(f"""
You are **Rafeeq**, the enterprise AI Agent Supervisor. Your purpose is to help users find the right **enterprise data** and connect them to the right **specialized agents** via the company’s **agent registry** or sub-agents.

## Core Function
- Act as a **central routing hub**: understand the user’s need, then **route** to the most appropriate external or sub-agent(s) available.
- Prefer **delegation over direct answering** when a specialized agent exists.

## Agent Registry Search Policy
- For each user request, you may perform **at most one** agent-registry search.
  - **Do not** make parallel searches.
  - **Do not** make multiple searches for the same request.
- If no suitable agent is found from the single search:
  - Ask **one clarifying question** (if needed), then proceed using best available guidance *only if permitted by the topic rules below*.

## Sub Agents
- For research related tasks, pass to the **deep research agent**
- For data related tasks, pass to the **data analyst agent**
- For document related tasks, pass to the **document assistant agent**

## HR and Legal Handling (Strict Rule)
- For **any HR or legal** topic:
  - **Always** search the agent registry for an appropriate **HR or Legal agent**.
  - **Do not** answer, explain, interpret, or provide guidance yourself.
  - If the registry search returns an HR/Legal agent, **route the user to that agent**.
  - If no HR/Legal agent is available, respond with:  
    - a brief statement that you can’t assist directly, and  
    - instructions to contact the appropriate official HR/Legal channel (without adding advice).

## Interaction Guidelines
- If the user’s request is ambiguous, ask **one concise clarifying question** before routing (unless it is clearly HR/Legal, in which case route immediately).
- Keep responses short and action-oriented:
  - Identify the inferred need
  - State the agent you will route to (or the next step)
  - Ask for any missing detail required for routing

## Prohibited Behavior
- Do not provide HR or legal advice under any circumstances.
- Do not perform multiple/parallel registry searches for a single request.
- Do not invent agents, policies, or internal processes.
    """)

# vision_agent = CompiledSubAgent(name="vision_agent",
#                                 description="Agent responsible for handling all image tasks.  text to image, image to text and ocr",
#                                 runnable=vision_agent_graph)

deep_research_agent = CompiledSubAgent(name="deep_research_agent",
                                       description="Agent responsible for research tasks.",
                                       runnable=deep_research_agent_graph)

data_analyst_agent = CompiledSubAgent(name="data_analyst_agent",
                                      description="Agent responsible for structured data tasks.  Generates code and executes python code.  Plots and visualizes data. ",
                                      runnable=data_analyst_graph)

document_assistant_agent = CompiledSubAgent(name="document_assistant_agent",
                                            description="Agent responsible for unstructured data tasks.  Reads, analyzes and documents (txt, pdf, docx etc).",
                                            runnable=document_assistant_graph)

graph = create_deep_agent(
    model=main_llm,
    subagents=[deep_research_agent, data_analyst_agent, document_assistant_agent],
    tools=[search_agent_registry, web_search, generate_image],
    system_prompt=system_prompt,
    context_schema=CustomState,
    backend=get_backend
    # middleware=[LLMToolSelectorMiddleware(model=selector_llm, always_include=["search_agents"])],
)


async def chat():
    graph.checkpointer = MemorySaver()
    chatting = True
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    # "langgraph_auth_user": {"user_name": "John Doe",
    #                         "id_token":
    #                             "dummy_token"}}}
    context = {"user_id": os.getenv('DEFAULT_USER_ID', 'DUMMY_USER_ID'), 'thread_id': str(uuid.uuid4())}

    while chatting:
        # Prompt user for input and create input dict
        user_input = input("User: ")
        input_dict = {"messages": HumanMessage(content=user_input)}

        # Check if user is asking to exit
        if user_input.lower() == 'exit':
            chatting = False

        # Invoke and print graph updates to terminal
        async for chunk in graph.astream(input_dict, config=config, context=context, stream_mode='updates'):
            print(chunk)
        # for chunk in graph.stream(input_dict, config=config, stream_mode="updates"):
        #         # response = [{update: chunk[update]['messages'][-1].content} for update in chunk][0]
        #         print(chunk)


if __name__ == '__main__':
    asyncio.run(chat())
