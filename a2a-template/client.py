import logging

from time import time
from typing import Any
from uuid import uuid4

import httpx

from a2a.client import A2ACardResolver, A2AClient, ClientFactory
from a2a.types import (
    AgentCard,
    MessageSendParams,
    SendMessageRequest,
    SendStreamingMessageRequest,
)
from a2a.utils.constants import (
    AGENT_CARD_WELL_KNOWN_PATH,
    EXTENDED_AGENT_CARD_PATH,
)

async def main() -> None:
    # Configure logging to show INFO level messages
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)  # Get a logger instance

    base_url = 'http://localhost:8000'
    
    timeout = httpx.Timeout(
        timeout=300.0,  # 5 minutes total timeout
        connect=300.0,   # 5 minutes to establish connection
        read=300.0,     # 5 minutes to read response (important for Azure AI Search operations)
        write=300.0      # 5 minutes to send request
    )
    async with httpx.AsyncClient(timeout=timeout) as httpx_client:
        # Initialize A2ACardResolver
        resolver = A2ACardResolver(
            httpx_client=httpx_client,
            base_url=base_url,
        )

        # Fetch Public Agent Card and Initialize Client
        final_agent_card_to_use: AgentCard | None = None

        logger.info(
                f'Attempting to fetch public agent card from: {base_url}{AGENT_CARD_WELL_KNOWN_PATH}'
            )
        _public_card = (
                await resolver.get_agent_card()
            )  # Fetches from default public path
        logger.info('Successfully fetched public agent card:')
        logger.info(
                _public_card.model_dump_json(indent=2, exclude_none=True)
            )
        final_agent_card_to_use = _public_card
        logger.info(
                '\nUsing PUBLIC agent card for client initialization (default).'
            )
        
        client = A2AClient(
            httpx_client=httpx_client, agent_card=final_agent_card_to_use
        )
        context_id = str(uuid4())

        logger.info('A2AClient initialized.')
        logger.info(f'Context ID: {context_id}')

        while True:
            logger.info('------------------------------------------------------------')
            user_input = input("You: ")

            if user_input.lower() == 'exit':
                logger.info('Exiting chat client.')
                break
            else:
                send_message_payload: dict[str, Any] = {
                    'message': {
                    'role': 'user',
                    'parts': [
                        {'kind': 'text', 
                        'text': user_input},
                    ],
                    'message_id': uuid4().hex,
                    'context_id': context_id
                }}
                request = SendMessageRequest(
                    id=str(uuid4()), params=MessageSendParams(**send_message_payload)
                )

                response = await client.send_message(request)

                response = response.model_dump(mode='json', exclude_none=True)
                response = response['result']['history'][-1]['parts'][0]['text']
                logger.info('🤖 Agent:')
                logger.info(response)
                logger.info('------------------------------------------------------------')


if __name__ == '__main__':
    import asyncio

    asyncio.run(main())