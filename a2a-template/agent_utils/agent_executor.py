import logging
import time
from uuid import uuid4
from typing import Dict
from langchain_core.messages import HumanMessage, AIMessage

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    InvalidParamsError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import (
    new_agent_text_message,
    new_task,
)
from a2a.utils.errors import ServerError

from agent_utils.agent import graph
from agent_utils.state import AgentState


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

session_states: Dict[str, AgentState] = {}

class Weather_AgentExecutor(AgentExecutor):
    SUPPORTED_CONTENT_TYPES = ['text/plain']

    def __init__(self):
        self.agent = graph

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        
        start_time = time.time()

        session_id = context.context_id

        user_text = context.get_user_input()
        if not user_text:
            raise ServerError(error=InvalidParamsError())

        task = context.current_task
        if not task:
            task = new_task(context.message)
            await event_queue.enqueue_event(task)
        
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        try:
            # Retrieve or initialize state for this session
            state: AgentState = session_states.get(session_id, {
                "messages": []            
                })

            # Add user message to session history
            state["messages"].append(HumanMessage(content=user_text))
            
            # Update status to working
            await updater.update_status(
                TaskState.working,
                new_agent_text_message(
                    "Processing your request...",
                    task.context_id,
                    task.id,
                ),
            )

            # Run LangGraph agent
            result_state = await self.agent.ainvoke(state)

            # Save updated state for this session
            session_states[session_id] = result_state

            # Get the bot response
            bot_response = result_state["messages"][-1].content

            end_time = time.time()
            logger.info(f"Response time: {end_time - start_time} seconds")

            await updater.update_status(
                TaskState.working,
                new_agent_text_message(
                    bot_response,
                    task.context_id,
                    task.id,
                ),
            )
            await updater.complete()

        except Exception as e:
            logger.error(f'An error occurred while processing your request: {e}')
            raise ServerError(error=InternalError()) from e


    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        """Cancel the current task execution"""
        raise ServerError(error=UnsupportedOperationError())