import asyncio
import json
import subprocess

from langgraph_sdk import get_client


def get_azure_cli_token(scope):
    """Retrieve access token using Azure CLI for the specified scope."""
    result = subprocess.run(
        ["az", "account", "get-access-token", "--scope", "api://111ce561-3ab7-4be6-b2f1-d2b988876673/CLI.read"],
        capture_output=True,
        text=True,
        check=True
    )
    token_data = json.loads(result.stdout)
    return token_data["accessToken"]


# Get token for core API scope
core_api_scope = "https://cognitiveservices.azure.com/.default"
access_token = get_azure_cli_token(core_api_scope)

# If you're using a remote server, initialize the client with `get_client(url=REMOTE_URL)`
client = get_client(url="http://localhost:8124", headers={"Authorization": f"Bearer {access_token}"})


async def main():
    # List all assistants
    assistants = await client.assistants.search()

    # We auto-create an assistant for each graph you register in config.
    agent = assistants[0]

    # Start a new thread
    thread = await client.threads.create()

    # Start a streaming run
    input = {"messages": [{"role": "human", "content": "what's the weather in la.  search the web"}]}
    async for chunk in client.runs.stream(thread['thread_id'], agent['assistant_id'], input=input,
                                          stream_mode='messages'):
        print(chunk)


if __name__ == "__main__":
    asyncio.run(main())
