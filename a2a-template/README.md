# A2A Protocol LangGraph Agent Template

A template for building **Agent-to-Agent (A2A) protocol** compliant agents using **LangGraph** that can connect to Rafeeq.

## Overview

This project demonstrates how to create an A2A-compliant weather agent that:
- Exposes a standardized agent card for discovery
- Handles message requests via the A2A protocol
- Uses LangGraph for agent orchestration with tool calling
- Integrates with Azure OpenAI for LLM capabilities
- Supports session-based conversation history

## Architecture

```
┌─────────────────┐     A2A Protocol     ┌─────────────────────┐
│    Rafeeq     │◄───────────────────► │   Weather Agent     │
│   (A2A Client)  │                      │   (A2A Server)      │
└─────────────────┘                      └─────────┬───────────┘
                                                   │
                                         ┌─────────▼───────────┐
                                         │   LangGraph Agent   │
                                         │   ┌───────────────┐ │
                                         │   │  LLM Node     │ │
                                         │   └───────┬───────┘ │
                                         │           │         │
                                         │   ┌───────▼───────┐ │
                                         │   │  Tool Node    │ │
                                         │   └───────────────┘ │
                                         └─────────────────────┘
```

## Project Structure

```
a2a-template/
├── main.py                    # A2A server entry point
├── client.py                  # Test client for the agent
├── requirements.txt           # Python dependencies
├── deployment.yml             # Azure DevOps pipeline
├── .env                       # Environment variables
└── agent_utils/
    ├── agent.py               # LangGraph agent definition
    ├── agent_executor.py      # A2A executor implementation
    ├── state.py               # Agent state schema
    └── tools.py               # Agent tools (weather forecast)
```

## Prerequisites

- Python 3.12+
- Azure OpenAI resource with a deployed model

## Getting Started

### 1. Clone and Install Dependencies

```bash
git clone <repository-url>
cd a2a-template
python -m venv .venv
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the project root:

```env
AZURE_CLIENT_ID=<your-client-id>
AZURE_TENANT_ID=<your-tenant-id>
AZURE_CLIENT_SECRET=<your-client-secret>
AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
OPENAI_API_VERSION=<your-api-version>
AZURE_OPENAI_DEPLOYMENT=<your-deployment-name>
```

### 3. Run the Agent Server

```bash
python main.py --host localhost --port 8000
```

The agent will be available at `http://localhost:8000` with its agent card at `http://localhost:8000/.well-known/agent.json`.

### 4. Test with the Client

In a separate terminal:

```bash
python client.py
```

Example interaction:
```
You: What's the weather in New York today?
🤖 Agent: Here's the forecast for New York today:

| Date       | Condition     | High (°C) | Low (°C) | Precip. % |
|------------|---------------|-----------|----------|-----------|
| 2026-01-07 | Partly cloudy | 8         | 2        | 15        |

```

## Key Components

### Agent Card (`main.py`)

The agent card defines your agent's capabilities and metadata for A2A discovery:

```python
agent_card = AgentCard(
    name='Weather Agent',
    description='Agent to provide weather information.',
    url=f'http://{host}:{port}/',
    version='1.0.0',
    default_input_modes=['text/plain'],
    default_output_modes=['text/plain'],
    capabilities=AgentCapabilities(streaming=False, push_notifications=False),
    skills=[AgentSkill(
        id='Weather_Agent',
        name='Weather Agent',
        description='Agent to provide weather information.',
        tags=['Weather', 'Forecast', 'Temperature'],
        examples=['What is the weather today in New York?']
    )]
)
```

## Deployment

### Azure App Service

1. Update `deployment.yml` with your Azure subscription and app service details:

```yaml
azureSubscription: '<your-azure-service-connection>'
WebAppName: '<your-web-app-name>'
```

2. Configure environment variables in your App Service settings.

3. Run the Azure DevOps pipeline.

### Startup Command

For Azure App Service, set the startup command:

```bash
python main.py --host 0.0.0.0 --port 8000
```

## Connecting to Rafeeq

Once deployed, register your agent with Rafeeq using your agent's URL:

```
https://<your-web-app-name>.azurewebsites.net/
```

![A2A Agent Registration](agent_utils/image.png)

Rafeeq will discover your agent's capabilities via the agent card at `/.well-known/agent.json`.


## Additional Resources

- [A2A Protocol](https://a2a-protocol.org/latest/)
- [LangGraph Documentation](https://docs.langchain.com/oss/python/langgraph/overview)
- [Azure OpenAI Documentation](https://learn.microsoft.com/azure/ai-services/openai/)
