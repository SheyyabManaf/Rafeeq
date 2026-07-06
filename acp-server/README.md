# ACP Server

The ACP (Agent Communication Protocol) Server is a component of the Rafeeq system that provides a standardized way to create, register, and communicate with AI agents. It uses the ACP SDK to expose agents via a consistent API.

## Features

- **LangGraph Integration**: Built using LangGraph for agent orchestration
- **Azure OpenAI Integration**: Connects to Azure OpenAI for language model capabilities
- **Agent Registry**: Agents can be registered in a central registry for discovery
- **Vector Search**: Uses Azure AI Search for semantic agent discovery
- **Containerized Deployment**: Packaged as a Docker container for easy deployment

## Project Structure

```
acp-server/
├── agent.py                # Main server implementation with agent definition
├── requirements.txt        # Python dependencies
├── Dockerfile              # Container configuration
├── .env                    # Environment variables (gitignored)
├── example.env             # Example environment configuration
├── agent-cards/            # Agent definitions and registration
│   ├── news_agent.json     # News agent definition
│   ├── weather_agent.json  # Weather agent definition
│   ├── register-agents.py  # Script to register agents
│   └── .env                # Environment variables for registration
├── utils/                  # Supporting utilities
│   ├── model.py            # LLM configuration
│   ├── state.py            # State management
│   └── tools.py            # Agent tools
├── tests/                  # Test cases
│   └── request-cloud.py    # Cloud request test
└── pipeline/               # CI/CD pipeline configurations
    ├── build-deploy.yml    # Build and deployment pipeline
    ├── deploy-services.yml # Service deployment configuration
    ├── template-parameters/# Deployment templates
    └── variables/          # Pipeline variables
```

- **agent.py**: Main server implementation with agent definition
- **agent-cards/**: Contains JSON configurations for agents and registration script
- **utils/**: Supporting utilities for the agent (models, state management, tools)
- **tests/**: Test cases for the server
- **pipeline/**: CI/CD pipeline configurations

## Prerequisites

- Azure Service Principal credentials
- Azure OpenAI access
- Azure Blob Storage
- Azure AI Search

## Configuration

Create a `.env` file based on the provided `example.env`:

```
# SPs and secrets
CLIENT_ID=<your-client-id>
TENANT_ID=<your-tenant-id>
AZURE_CLIENT_SECRET=<your-client-secret>

# AI services
AZURE_OPENAI_ENDPOINT=<your-openai-endpoint>
OPENAI_API_VERSION=2025-01-01-preview
AZURE_OPENAI_DEPLOYMENT=<your-deployment-name>
AZURE_SEARCH_ENDPOINT=<your-search-endpoint>
AZURE_DOC_ENDPOINT=<your-doc-endpoint>
```

## Agent Registration

Agents are defined in JSON files in the `agent-cards` directory. To register agents in [<ai-search-service>](https://portal.azure.com/#@<tenant>.onmicrosoft.com/resource/subscriptions/<subscription-id>/resourceGroups/<resource-group-dev>/providers/Microsoft.Search/searchServices/<ai-search-service>/overview):
> **note**: to register in a different ai-search service you can change the endpoints in the .env file
```bash
cd agent-cards
python register-agents.py
```

## Docker Commands

### Build ACP Agent Server Image
```bash
docker build --platform=linux/amd64 -t your-registry.example.com/stratum/app/acp-server:latest .
```

### Run ACP Container
```bash
docker run --name acp-server -p 8083:8000 --env-file .env your-registry.example.com/stratum/app/acp-server:latest
```

### Push ACP Image to JFROG
```bash
docker push your-registry.example.com/stratum/app/acp-server:latest
```

## Development

The server is built on Python 3.12.7 and uses the following key dependencies:
- acp_sdk: For agent communication protocol
- langgraph: For agent orchestration
- Azure SDK: For Azure service integration

## API

The server exposes agents via the ACP protocol. Each agent has:
- A name and description
- A system prompt defining its capabilities
- Metadata for discovery and configuration
- Input/output content type specifications
