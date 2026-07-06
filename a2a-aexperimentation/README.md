sou# Business Experimentation Multi-Agent System

A LangGraph-based multi-agent system for automated business experimentation with rigorous causal inference.

## Overview

This project implements a sophisticated multi-agent system using LangGraph to handle the complete lifecycle of business experiments from decision framing through analysis and learning. Designed for non-technical stakeholders in marketing, sales, finance, and other business functions.

## Architecture

The system consists of **7 specialized agents** that collaborate through LangGraph's state management:

1. **Supervisor Agent**: Orchestrates workflow and coordinates between agents
2. **Planner Agent** (3 modules): Ties experiments to business value; maintains governance
   - Decision Framing Module (Stage 0-1)
   - Governance Module (Stage 5)
   - Decision Module (Stage 8)
3. **Causal Agent**: Ensures credible causal identification
4. **DoE Agent**: Designs efficient, unbiased experiments
5. **Inference Agent**: Provides valid estimates and enables decisions
6. **Monitoring Agent**: Real-time guardrails and data quality tracking (NEW)
7. **Knowledge Base Agent**: Institutional learning and experiment registry (NEW)

## Workflow Stages

1. **Stage 0-1**: Intake and decision framing (Planner)
2. **Stage 2**: Causal modeling and identification (Causal)
3. **Stage 3-4**: Experimental design and simulation (DoE)
4. **Stage 5**: Pre-specification and governance (Planner)
5. **Stage 6**: Experiment execution (External/User)
6. **Stage 7**: Analysis and sensitivity (Inference)
7. **Stage 8**: Decision and rollout plan (Planner)
8. **Stage 9**: Learning and knowledge update (All)

## Installation

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration

1. Copy `.env.example` to `.env`
2. Configure your Azure OpenAI credentials:
   ```
   # Azure OpenAI Configuration
   AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
   AZURE_OPENAI_DEPLOYMENT=openaigpt40mini
   OPENAI_API_VERSION=2025-01-01-preview
   
   # Azure Authentication (Service Principal)
   AZURE_TENANT_ID=your-tenant-id
   AZURE_CLIENT_ID=your-client-id
   AZURE_CLIENT_SECRET=your-client-secret
   ```

## Quick Start - Interactive Mode (Recommended)

The easiest way to use the system is through the interactive conversation interface:

```bash
# Start interactive conversation
python run.py

# Or with auto-approve for faster demos
python run.py --auto-approve
```

This will present a welcome message and guide you through designing experiments conversationally:

```
═══════════════════════════════════════════════════════════════════════
  Business Experimentation Multi-Agent System
═══════════════════════════════════════════════════════════════════════

Welcome! I'm your AI assistant for designing rigorous business experiments.

You: We want to test if a new checkout flow increases conversion.
     The new flow reduces steps from 4 to 2.
     Goal: 5% lift in conversion. Timeline: 14 days.

🚀 Running experiment workflow...
   📋 Planner is framing the decision...
   🔍 Causal Agent is building the DAG...
   🎲 DoE Agent is designing the experiment...
   ...
```

### Quick Commands

| Command | Description |
|---------|-------------|
| `help` | Show help and input template |
| `example` | See example experiments |
| `status` | Show current experiment status |
| `summary` | Get experiment summary |
| `questions` | Ask follow-up questions |
| `new` | Start a new experiment |
| `quit` | Exit the system |

## Programmatic Usage

```python
from src.main import ExperimentationSystem

# Initialize the system (uses Azure OpenAI from .env)
system = ExperimentationSystem()

# Run an experiment
result = system.run(
    business_question="Should we launch the new pricing model?",
    business_goals=["Increase ARPU by 10%"],
    constraints={
        "timeline_days": 30,
        "budget": 50000,
        "can_randomize": True,
    }
)

print(result.get('decision_recommendation'))
```

## Running Hypothesis Tests

```python
result = system.run_hypothesis_test(
    research_question="Does factor X influence outcome Y?",
    data_source="path/to/data.csv"
)

print(result.report)
```

## Project Structure

```
app/
├── src/
│   ├── agents/           # Agent implementations
│   ├── graph/            # LangGraph workflow definitions
│   ├── tools/            # Shared tools and utilities
│   ├── api/              # FastAPI application
│   └── main.py           # Main application entry point
├── tests/                # Unit and integration tests
├── examples/             # Example usage and notebooks
├── AGENTS.md             # Agent documentation for Claude Code Opus
├── requirements.txt      # Python dependencies
├── Dockerfile            # Container configuration
├── run.py                # Entry point script
└── README.md            # This file
```

## API Server (FastAPI)

The system provides a REST API for integration with other applications.

### Starting the Server

```bash
# Start the API server (default port 8000)
python run.py

# Or with custom port
python run.py --mode api --port 8080

# Or with uvicorn directly
uvicorn src.api.app:app --reload --port 8000
```

### API Documentation

Once running, access the interactive documentation at:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/experiments` | POST | Create a new experiment |
| `/experiments` | GET | List all experiments |
| `/experiments/{id}` | GET | Get experiment details |
| `/experiments/stream` | POST | Create experiment with streaming progress |
| `/experiments/{id}/approve` | POST | Approve/reject an approval gate |
| `/health` | GET | Health check |
| `/system/info` | GET | System information |

### Example API Usage

```bash
# Create an experiment
curl -X POST "http://localhost:8000/experiments" \
  -H "Content-Type: application/json" \
  -d '{
    "business_question": "Will a new checkout flow increase conversion rate?",
    "business_goals": ["Increase conversion by 5%"],
    "target_kpi": "checkout_conversion_rate",
    "timeline_days": 14,
    "auto_approve": true
  }'

# Check health
curl http://localhost:8000/health
```

### Python Client Example

```python
import requests

# Create experiment
response = requests.post(
    "http://localhost:8000/experiments",
    json={
        "business_question": "Should we test a new pricing model?",
        "business_goals": ["Increase ARPU by 10%"],
        "auto_approve": True
    }
)
result = response.json()
print(f"Experiment ID: {result['experiment_id']}")
print(f"Recommendation: {result['summary']['decision_recommendation']}")
```

### Docker Deployment

```bash
# Build the image
docker build -t experimentation-api .

# Run the container
docker run -p 8000:8000 \
  -e OPENAI_API_KEY=your-key \
  experimentation-api
```

## A2A Protocol Support

The system supports the [A2A (Agent-to-Agent) Protocol](https://github.com/google/A2A), enabling communication between AI agents using a standardized protocol.

### A2A Configuration

Configure A2A via environment variables:

```bash
# Enable/disable A2A (default: true)
A2A_ENABLED=true

# Auto-approve requests from authorized agents (default: false)
A2A_AUTO_APPROVE=false

# Require JWT authentication (default: true)
A2A_REQUIRE_AUTH=true

# Comma-separated list of authorized domains (optional)
A2A_AUTHORIZED_DOMAINS=company.com,partner.com
```

### A2A Endpoints

| Endpoint | Description |
|----------|-------------|
| `/.well-known/agent.json` | Agent card for service discovery |
| `/a2a` | A2A protocol endpoint for task execution |
| `/a2a/info` | A2A configuration and status |

### Agent Card

The agent card at `/.well-known/agent.json` describes the agent's capabilities:

```json
{
  "name": "Business Experimentation Agent",
  "description": "Multi-agent system for automated business experimentation",
  "version": "1.0.0",
  "skills": [
    {
      "id": "create_experiment",
      "name": "Create Experiment",
      "description": "Design and create a new business experiment"
    },
    {
      "id": "get_experiment",
      "name": "Get Experiment",
      "description": "Retrieve experiment details and results"
    },
    {
      "id": "list_experiments",
      "name": "List Experiments",
      "description": "List all experiments"
    },
    {
      "id": "approve_gate",
      "name": "Approve Gate",
      "description": "Approve an experiment approval gate"
    },
    {
      "id": "get_summary",
      "name": "Get Summary",
      "description": "Get an executive summary of an experiment"
    }
  ]
}
```

### A2A Usage Example

```python
from a2a.client import A2AClient

# Initialize A2A client
client = A2AClient("http://localhost:8000/a2a")

# Create an experiment via A2A
result = await client.send_task({
    "operation": "create_experiment",
    "business_question": "Will a new checkout flow increase conversion?",
    "business_goals": ["Increase conversion by 5%"],
    "target_kpi": "checkout_conversion_rate"
})

print(f"Experiment ID: {result['experiment_id']}")
```

## Optional Local Research Sidecar: Dataroom

This project can use [hanxiao/dataroom](https://github.com/hanxiao/dataroom) as a local research sidecar. Dataroom is useful before experiment design: it can gather cited background research, prior experiments, metric definitions, causal risks, and competitive context into a structured `dataroom/` folder that the Planner, Causal, and Knowledge Base agents can use as grounding context.

Recommended local pattern:

1. Run this experimentation API on its normal port, for example `8000`.
2. Run Dataroom separately on another local port, for example `8010`.
3. Set:

```bash
export DATAROOM_BASE_URL=http://localhost:8010
export DATAROOM_ARTIFACT_DIR=data/dataroom_artifacts
```

On this Apple Silicon setup, Dataroom's Mac path is the best fit. Install its prerequisites outside this repository:

```bash
brew install llama.cpp
brew install uv node
npm install -g @earendil-works/pi-coding-agent@0.78.0
```

Then clone and configure Dataroom in a separate folder, set `JINA_API_KEY`, download the GGUF model per Dataroom's README, and start its Mac runner. Keep confidential/internal queries on your self-hosted instance; the public demo endpoint is unauthenticated and shared.

Once Dataroom is running, this API exposes:

| Endpoint | Purpose |
|----------|---------|
| `GET /research/dataroom/health` | Check the local Dataroom sidecar |
| `POST /research/dataroom` | Submit `{ "query": "...", "max_seconds": 900 }` |
| `GET /research/dataroom/{job_id}` | Check job status |
| `GET /research/dataroom/{job_id}/stats` | Get live dashboard stats |
| `POST /research/dataroom/{job_id}/download?snapshot=true` | Download partial or final artifacts |

Artifacts are unzipped under `data/dataroom_artifacts/{job_id}/` and ignored by git.

## Development

```bash
# Run tests
pytest tests/

# Run API tests
pytest tests/test_api.py -v

# Run A2A tests
pytest tests/test_a2a.py -v

# Format code
black src/ tests/

# Type checking
mypy src/
```

## License

MIT License
