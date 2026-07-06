import asyncio
from acp_sdk.client import Client
from acp_sdk.models import Message, MessagePart

async def run_sync():
    async with Client(base_url="https://agent-acp-dev.azurewebsites.net") as client:
        run = await client.run_sync(
            agent="news_agent",
            input=[Message(parts=[MessagePart(content="Hello")])]
        )
        print(run.output)


async def run_async():
    async with Client(base_url="https://agent-acp-dev.azurewebsites.net/") as client:
        run = await client.run_async(
            agent="news_agent",
            input=[Message(parts=[MessagePart(content="Hello")], role="user")]
        )
        print("Run ID:", run.run_id)

        # Later, retrieve results
        result = await client.run_status(run_id=run.run_id)
        print(result)

if __name__ == "__main__":
    asyncio.run(run_sync())
    # asyncio.run(run_async())