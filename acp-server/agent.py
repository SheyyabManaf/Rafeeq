# Copyright 2025 © BeeAI a Series of LF Projects, LLC
# SPDX-License-Identifier: Apache-2.0

import json
import os
from collections.abc import AsyncGenerator
from typing import Literal

from acp_sdk.models import Message
from acp_sdk.models.models import MessagePart, Metadata, Author, Artifact
from acp_sdk.server import RunYield, RunYieldResume, Server
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.ui import push_ui_message
from langgraph.prebuilt import create_react_agent
from pydantic import BaseModel, Field

from utils.model import llm
from utils.state import CustomState
from utils.tools import available_files

agent_name = "dummy_acp_agent"
agent_description = "Test ACP agent that can answer general questions or push a file list ui component."
sys_prompt = "You are an ACP agent. You can answer general questions or show users their files using the available_files tool."


graph = create_react_agent(llm,
                           tools=[available_files],
                           prompt=sys_prompt,
                           name=agent_name,
                           state_schema=CustomState,
                           checkpointer=InMemorySaver()
                            )
async def chat():
    config = {"configurable": {"thread_id": "abc-123"}}

    question = "Who authored the document?"
    response = agent_executor.invoke({"messages": [HumanMessage(content=question)]})

    push_ui_message(name="drop_down")

    command()
    print(response['messages'][-1].content)

server = Server()


class BU(BaseModel):
    business_unit: Literal["IT", "ICS", "Digital"] = Field(..., description="Business Unit must be one of: 'IT', 'ICS', 'Digital'")


metadata = {"bu": BU(**{"business_unit": 'IT'}).business_unit,  # Update business_unit as needed
            "framework": "langgraph",
            "manager": Author(**{'name': 'YOUR_NAME', 'email': 'your.email@example.com'}),
            "greetings": "howdy",
            "system_prompt": sys_prompt,
            "model_name":"openai-4omini",
            "max_tokens": 2000,
            "temperature": 0,
            "qa_list": [{"question": "What are you?", "answer": "Best model ever."}],
            "documents": [],
            "sharepoint_links": ["sharepoint.awesome.com"],
            "nicknames": ["web search", 'news agent'],
            "cci": "non-confidential"
            }


@server.agent(name=agent_name, description=agent_description, metadata=Metadata(**metadata))
async def web_search_agent(messages: list[Message]) -> AsyncGenerator[RunYield, RunYieldResume]:
    config = {"configurable": {"thread_id": "abc-123"}}
    input_dict = {"messages": HumanMessage(content=messages[-1].parts[0].content)}

    response = graph.invoke(input=input_dict,
                            config=config)

    if not response['ui']:
        yield MessagePart(name="messages", content=response.get('messages')[-1].content)
        yield Artifact(name="ui_state", content="[]", content_type="application/json")
    else:
        ui_state = json.dumps({"name": response['ui'][0]['name'], "props": response['ui'][0]['props']})
        yield MessagePart(name="messages", content=response.get('messages')[-1].content)
        yield Artifact(name="ui_state", content=ui_state, content_type="application/json")


env = os.environ.get("ENV")
if os.environ.get("ENV") == "dev":
    server.run(host="0.0.0.0", port=8083)
else:
    server.run(host="0.0.0.0", port=8000)
