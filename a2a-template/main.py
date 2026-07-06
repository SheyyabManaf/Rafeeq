import logging
import os
import sys
from uuid import uuid4

import click
import httpx
import uvicorn

from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import (
    BasePushNotificationSender,
    InMemoryPushNotificationConfigStore,
    InMemoryTaskStore,
)
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
)

from agent_utils.agent_executor import Weather_AgentExecutor 

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@click.command()
@click.option('--host', 'host', default='localhost')
@click.option('--port', 'port', default=8000)
def main(host, port):
    """Starts the Weather Agent server."""
    try:
        # Define Agent Card
        capabilities = AgentCapabilities(streaming=False, push_notifications=False)
        skill = AgentSkill(
            id='Weather_Agent',
            name='Weather Agent',
            description='Agent to provide weather information.',
            tags=['Weather', 'Forecast', 'Temperature'],
            examples=['What is the weather today in New York?', 'Will it rain tomorrow?']
        )
        agent_card = AgentCard(
            name='Weather Agent',
            description='Agent to provide weather information.',
            # url=f'https://weather-agent-app-service.azurewebsites.net/',
            url=f'http://{host}:{port}/',
            version='1.0.0',
            default_input_modes=Weather_AgentExecutor.SUPPORTED_CONTENT_TYPES,
            default_output_modes=Weather_AgentExecutor.SUPPORTED_CONTENT_TYPES,
            capabilities=capabilities,
            skills=[skill],
            security=[]
            )

        httpx_client = httpx.AsyncClient()
        push_config_store = InMemoryPushNotificationConfigStore()
        push_sender = BasePushNotificationSender(
            httpx_client=httpx_client,
            config_store=push_config_store
        )
        # Initialize Request Handler
        request_handler = DefaultRequestHandler(
            agent_executor=Weather_AgentExecutor(),
            task_store=InMemoryTaskStore(),
            push_config_store=push_config_store,
            push_sender=push_sender
        )
        # Build and run the A2A server
        server = A2AStarletteApplication(
            agent_card=agent_card, 
            http_handler=request_handler
        )
        uvicorn.run(server.build(), host=host, port=port)

    except Exception as e:
        logger.error(f'An error occurred during server startup: {e}')
        sys.exit(1)


if __name__ == '__main__':
    main()