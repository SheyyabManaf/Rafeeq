import argparse
import asyncio
import logging
from typing import Optional
from uuid import uuid4

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import AgentCard, Message, Part, Role, TextPart


async def main(base_url: str) -> None:
    # Configure logging to show INFO level messages
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)  # Get a logger instance

    logger.info(f"Connecting to A2A server at: {base_url}")

    async with httpx.AsyncClient() as httpx_client:
        resolver = A2ACardResolver(
            httpx_client=httpx_client,
            base_url=base_url
        )

        final_agent_card_to_use: Optional[AgentCard] = None

        try:
            public_card = await resolver.get_agent_card()
            logger.info("Fetched agent public card:")
            logger.info(public_card.model_dump_json(indent=2))

            final_agent_card_to_use = public_card
        except Exception as e:
            raise RuntimeError(f"Failed to fetch agent public card: {e}")

        # Use ClientFactory to create a client with JSON-RPC transport
        config = ClientConfig(httpx_client=httpx_client)
        factory = ClientFactory(config=config)
        client = factory.create(card=final_agent_card_to_use)

        # Enter a loop to allow multiple messages
        try:
            while True:
                # Get user input
                user_input = input("\nEnter your message (or 'exit' to quit): ")

                if user_input.lower() in ['exit', 'quit', 'q']:
                    break

                message_payload = Message(
                    role=Role.user,
                    message_id=str(uuid4()),
                    parts=[Part(root=TextPart(text=user_input))]
                )
                logger.info("Message payload:")
                logger.info(message_payload.model_dump_json(indent=2, exclude_none=True))

                # The client API uses send_message which returns an async iterator
                # supporting streaming by default
                logger.info("STREAMING MESSAGE RESPONSE:")
                full_response = ""
                async for chunk in client.send_message(message_payload):
                    logger.info(chunk)
                    # If you want to show just the message content:
                    if hasattr(chunk, 'parts') and chunk.parts:
                        for part in chunk.parts:
                            if hasattr(part, 'root') and hasattr(part.root, 'text'):
                                print(part.root.text, end='', flush=True)
                                full_response += part.root.text

                print("\n\nFull response:", full_response)

        except KeyboardInterrupt:
            print("\nExiting the chat...")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='A2A Client Test Script')
    parser.add_argument('--url', '-u', type=str, default='http://localhost:8083',
                        help='URL of the A2A server (default: http://localhost:8083)')

    args = parser.parse_args()

    asyncio.run(main(args.url))
