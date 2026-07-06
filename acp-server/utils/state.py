from langgraph.graph import add_messages
from langchain_core.messages import BaseMessage
from langgraph.graph.ui import AnyUIMessage, ui_message_reducer
from typing import TypedDict, Annotated, Sequence


class CustomState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    ui: Annotated[Sequence[AnyUIMessage], ui_message_reducer]
    remaining_steps: list