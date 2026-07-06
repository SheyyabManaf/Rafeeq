import uuid

from langchain_core.messages import ToolMessage, AIMessage
from langchain_core.tools import InjectedToolCallId
from langchain_core.tools import tool
from langgraph.graph.ui import push_ui_message
from langgraph.types import Command
from typing_extensions import Annotated


@tool
def suggest_questions(
        tool_call_id: Annotated[str, InjectedToolCallId]
):
    """
    This tool generates a list of recommended questions Rafeeq is able to answer.
    It then pushes the questions to the frontend.

    :param tool_call_id
    :return: Command
    """
    message = AIMessage(
        id=str(uuid.uuid4()),
        content="Here is a list of suggested questions for Rafeeq.",
    )

    questions = [
        "What information can you provide about this document?",
        "Can you analyze the data in these files?",
        "What are the key findings from these documents?"
    ]
    ui_props = {"questions": questions}

    push_ui_message("rec_questions", ui_props, message=message)

    return Command(
        update={
            "messages": [
                ToolMessage(
                    "Successfully pushed the questions.",
                    tool_call_id=tool_call_id,
                    id=message.id,
                )
            ],
        }
    )


def available_files(
        tool_call_id: Annotated[str, InjectedToolCallId]
):
    """
    This tool returns a list of available files uploaded by user and pushes it to UI
    :param tool_call_id:
    :return: Command
    """

    blobs = [
        {"file_name": "document1.pdf", "file_type": "user"},
        {"file_name": "spreadsheet.xlsx", "file_type": "user"},
        {"file_name": "presentation.pptx", "file_type": "user"},
        {"file_name": "report.docx", "file_type": "user"},
        {"file_name": "data.csv", "file_type": "user"}
    ]

    ui_props = {"files": blobs}
    message = AIMessage(
        id=str(uuid.uuid4()), content=f"Here is a list of currently available files: {ui_props}"
    )

    push_ui_message(name="file_table", props=ui_props, message=message)

    return Command(
        update={
            "messages": [
                ToolMessage(
                    "Successfully pushed UI", tool_call_id=tool_call_id, id=message.id
                )
            ],
        }
    )
