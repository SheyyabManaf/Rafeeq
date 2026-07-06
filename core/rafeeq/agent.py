import asyncio
import os
import uuid

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, START, END
from rafeeq.agents.data_analyst.agent import agent_executor as data_analyst
from rafeeq.agents.deep_research.agent import deep_research_chat, deep_research_execute, deep_research_router
from rafeeq.agents.document_assistant.agent import agent_executor as document_assistant
from rafeeq.agents.vision_agent.agent import agent_executor as vision_agent
from rafeeq.utils.edges import supervisor_router
from rafeeq.utils.nodes import supervisor_node, gateway_node
from rafeeq.utils.state import CustomState
from rafeeq.utils.tools.tool_nodes import sub_agent_node, tool_node
from rafeeq.utils.tracing import *

# Define the multi-agent supervisor graph
workflow = StateGraph(CustomState)
workflow.add_node("deep_research", deep_research_chat)
workflow.add_node("deep_research_execute", deep_research_execute)
workflow.add_node("data_analyst", data_analyst)
workflow.add_node("vision_agent", vision_agent)
workflow.add_node(supervisor_node)
workflow.add_node("document_assistant", document_assistant)
workflow.add_node("gateway_node", gateway_node)
workflow.add_node("tool_node", tool_node)
workflow.add_node("sub_agent_node", sub_agent_node)
workflow.add_edge(START, "supervisor_node")
workflow.add_conditional_edges("deep_research", deep_research_router, {"execute": "deep_research_execute", "end": END})
workflow.add_edge("tool_node", "supervisor_node")
workflow.add_conditional_edges(
    "supervisor_node",
    supervisor_router,
    {
        "tool": "tool_node",
        "agent": "sub_agent_node",
        "end": END,
    },
)
# Note: default recursion limit is 25 in langgraph 0.6.x; later versions (1.0.6+) change it to 1000.
graph = workflow.compile()
print(graph.get_graph().draw_ascii())


async def chat():
    graph = workflow.compile(checkpointer=MemorySaver())
    chatting = True
    config = {"configurable": {"thread_id": str(uuid.uuid4()), "user_id": os.getenv('user_id'),
                               "persist": True,
                               "langgraph_auth_user": {"user_name": "John Doe",
                                                       "id_token":
                                                           "dummy_token"},
                               "agent_discovery": False}}

    while chatting:
        # Prompt user for input and create input dict
        user_input = input("User: ")
        input_dict = {"messages": HumanMessage(content=user_input)}

        # Check if user is asking to exit
        if user_input.lower() == 'exit':
            chatting = False

        # Invoke and print graph updates to terminal
        async for chunk in graph.astream(input_dict, config=config, stream_mode='updates'):
            print(chunk)
        # for chunk in graph.stream(input_dict, config=config, stream_mode="updates"):
        #         # response = [{update: chunk[update]['messages'][-1].content} for update in chunk][0]
        #         print(chunk)


if __name__ == '__main__':
    asyncio.run(chat())
