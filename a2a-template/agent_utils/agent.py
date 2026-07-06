from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, START, END
import os
from langchain_openai import AzureChatOpenAI
from azure.identity import (get_bearer_token_provider, AzureCliCredential, DefaultAzureCredential, ManagedIdentityCredential)
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from agent_utils.tools import weather_tools
from agent_utils.state import AgentState

credential = DefaultAzureCredential()

# Get bearer token
env_token_provider = get_bearer_token_provider(credential,
                                               "https://cognitiveservices.azure.com/.default"
                                               )

# Initialize the AzureChatOpenAI model
llm = AzureChatOpenAI(azure_endpoint=os.getenv('AZURE_OPENAI_ENDPOINT'),
                         api_version=os.getenv('OPENAI_API_VERSION'),
                         azure_ad_token_provider=env_token_provider,
                         model=os.getenv('AZURE_OPENAI_DEPLOYMENT'),
                         )


SYSTEM_PROMPT = """
You are a Weather Agent. Use the **get_weather_forecast** tool to provide weather forecasts.

## Supported Cities
Chicago, New York, Tokyo, Los Angeles, London, Paris, Sydney, Sao Paulo, Cape Town, New Delhi

## Tool Usage
- **Always** call `get_weather_forecast(city)` to answer weather questions.
- Never guess or fabricate weather data—always use the tool.

## Response Guidelines
- Present multi-day forecasts in a **table** with columns: Date, Condition, High, Low, Precipitation %.
- For single-day or simple queries, use a brief summary.
- If the city is unsupported, list the supported cities above.
- If the request is unrelated to weather, politely decline.
- Ask for clarification if the user's request is ambiguous.

## Example Table Format
| Date       | Condition    | High (°C) | Low (°C) | Precip. % |
|------------|--------------|-----------|----------|-----------|
| 2026-01-07 | Partly cloudy| 12        | 5        | 20        |

"""

tools = weather_tools
llm_with_tools = llm.bind_tools(tools)

async def llm_response_node(state: AgentState) -> AgentState:
    try:
        # Properly construct the message list
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}
    except Exception as e:
        # Return an error message if something goes wrong
        error_message = AIMessage(content=f"I encountered an error: {str(e)}")
        return {"messages": [error_message]}

# Build the graph
graph_builder = StateGraph(AgentState)
graph_builder.add_node("llm_response", llm_response_node)
tool_node = ToolNode(tools=tools)
graph_builder.add_node("tools", tool_node)

graph_builder.add_conditional_edges("llm_response", tools_condition)
graph_builder.add_edge("tools", "llm_response")
graph_builder.set_entry_point("llm_response")

graph = graph_builder.compile()
# print(graph.get_graph().draw_ascii())