# Assistant Builder

A framework for building and deploying AI assistants using LangGraph and Azure OpenAI services.

## Overview

Assistant Builder provides a streamlined way to create, configure, and interact with AI assistants. It leverages:

- **LangGraph**: For creating graph-based language model workflows
- **Azure OpenAI**: For accessing powerful language models
- **Azure Identity**: For secure authentication with Azure services

The framework allows you to create assistants with customizable system prompts, metadata, and configurations, and then interact with them through a chat interface.

### Project Structure

```
assistant-builder/
├── agents/                                 # Directory containing agent implementations
│   └── simple_assistant/                   # Implementation of a simple AI assistant
│       ├── utils/                          # Utility modules for the simple assistant
│       │   ├── configuration.py            # Defines configurable parameters for the assistant
│       │   └── model.py                    # Sets up the Azure OpenAI language model
│       ├── __init__.py                     # Python package marker
│       ├── __main__.py                     # Entry point for running the assistant directly
│       └── agent.py                        # Defines the assistant's graph structure
├── tests/                                  # Test scripts and examples
│   ├── assistant_chat.py                   # Interactive chat interface for testing assistants
│   ├── assistant_creation.py               # Script for creating and configuring assistants
│   └── e2e.py                              # End-to-end test that creates and chats with an assistant
├── .env                                    # Environment variables with actual credentials (not in repo)
├── .gitignore                              # Specifies files to ignore in version control
├── README.md                               # Project documentation
├── example.env                             # Template for environment variables
├── langgraph.json                          # Configuration for the LangGraph server
└── requirements.txt                        # Python package dependencies
```

## Prerequisites

- Python 3.12
- Azure account with OpenAI services enabled
- Service Principal with appropriate permissions

## Setup

1. Clone the repository
2. Create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy the example environment file and update with your credentials:
   ```bash
   cp example.env .env
   ```
   Update the `.env` file with your Azure credentials and service endpoints.

## Usage

### Start the LangGraph Server

For Quick testing you can use the langgraph dev server which uses local storage.
```bash
langgraph dev --config config.json --port 8124 --allow-blocking
```

For testing using identical setup as cloud you need to build and run a local langgraph server connected to postgres and
redis

```bash
langgraph build -t your-registry.example.com/stratum/app/simple-assistant-server:latest -c config.json --base-image langchain/langgraph-server:0.7.28
```

```bash
docker push your-registry.example.com/stratum/app/simple-assistant-server:latest
```

### Create and Chat with an Assistant

The repository includes test scripts that demonstrate how to create an assistant and interact with it:

```bash
python tests/e2e.py
```

This script:
1. Creates a new assistant with predefined configuration
2. Starts a terminal-based chat session with the assistant

### Memory Behavior

Simple Assistant now uses three memory layers:

- Thread memory: older in-thread chat is summarized once the conversation grows large
- Profile memory: stable user facts such as name and preferences
- Episodic memory: recent conversation memories across threads for the same user and assistant

To keep long-term memory useful without growing forever, episodic memory is bounded and compacted:

- recent episodic memories are capped per user and assistant
- normal episodic memories expire after a retention window
- older episodic memories are compressed into a few summary records instead of storing every old memory forever

Production memory is expected to be backed by the LangGraph runtime store on Postgres.

### Creating Custom Assistants

You can create custom assistants by modifying the configuration in `tests/assistant_creation.py`:

```python
config = {
    "system_prompt": "Your custom system prompt here",
    "model": "your-preferred-model",
    # Additional configuration options
}

metadata = {
    # Assistant metadata
    "bu": "Your Business Unit",
    "manager": {
        "name": "Manager Name",
        "email": "manager@example.com"
    },
    "greetings": "Custom greeting",
    "nicknames": ["nickname1", "nickname2"],
    "simple_assistant": "true",
    "public": "true",
    "cci": "classification-level"
}
```

### Interacting Programmatically

You can also interact with assistants programmatically using the LangGraph SDK:

```python
from langgraph_sdk import get_client
from langchain_core.messages import HumanMessage

# Connect to the LangGraph server
client = get_client(url="http://localhost:8000")

# Create a thread
thread = await client.threads.create()

# Send a message and get a response
response = await client.runs.stream(
    thread['thread_id'],
    assistant_id=your_assistant_id,
    input={"messages": HumanMessage(content="Your message here")},
    stream_mode="updates"
)
```

## Customizing the Assistant

The assistant's behavior is defined in `agents/simple_assistant/agent.py`. You can modify this file to:

- Modify the system prompt
- Select the llm model
- Set the assistant name
- Add tools and capabilities
- Change the default configuration
- Customize the agent's architecture

## Environment Variables

Key environment variables include:

- `AZURE_OPENAI_ENDPOINT`: Your Azure OpenAI endpoint
- `SIMPLE_ASSISTANT_SERVER_URL`: URL for the LangGraph server (default: http://localhost:8000)
- Azure authentication variables (`AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`)
- `CLIENT_ID`: Azure AD app registration client ID (audience for JWT validation)
- `TENANT_ID`: Azure AD tenant ID
- `AUTH_DISABLED`: Set to `true` to bypass auth for local dev (default: `false`)
- `DEFAULT_USER_ID`: User OID used when `AUTH_DISABLED=true`

See `example.env` for a complete list of required environment variables.

## Authentication & Authorization

The server enforces Azure AD (Entra ID) JWT authentication on all API endpoints.

### How It Works

1. **Authentication** — Every request must include a `Bearer` token in the `Authorization` header. The token is validated against the Azure AD JWKS endpoint (signature, audience, issuer, expiry).
2. **Thread authorization** — Threads are stamped with an owner on creation. Only the thread owner (or shared users) can read, update, or create runs on a thread.
3. **Assistant-level authorization** — On run creation the server fetches the target assistant's metadata and checks access. A user can run an assistant if they are:
   - The **owner** (`metadata.owner.id`)
   - In the **shared users** list (`metadata.shared_users`)
   - The assistant is marked **public** (`metadata.public == "true"`)
4. If none of the above apply, the server returns **403 Forbidden**.

### Status Codes

| Code | Meaning |
|------|---------|
| 401  | Missing, malformed, or invalid token |
| 403  | Authenticated but not authorized for this assistant |

### Local Development

Set `AUTH_DISABLED=true` and `DEFAULT_USER_ID=<your-oid>` in `.env` to bypass token validation during local development. All requests will be treated as the default user.
