# Interrupt 2026 Workshop Notes

## 1. Deep Agents workshop

Repo cloned to:

- `dev-workshops/interrupt26-deepagents`

What is already prepared:

- Repo cloned successfully.
- Local `.venv` created with workshop dependencies.
- Azure support installed with `uv sync --extra azure`.
- Model wiring updated to reuse Rafeeq's shared Azure OpenAI setup from `core/.env`.
- Main model is set to `gpt-5.4`.
- Sub-agent model is set to `openaigpt40mini`.
- Agent import was validated successfully.

Files adjusted for local prep:

- `dev-workshops/interrupt26-deepagents/.env`
- `dev-workshops/interrupt26-deepagents/utils/models.py`

What you still need before the workshop:

- Add a real `TAVILY_API_KEY` in `dev-workshops/interrupt26-deepagents/.env`
- Optionally add `LANGSMITH_API_KEY` if you want traces in LangSmith Studio

How to run it:

```bash
cd dev-workshops/interrupt26-deepagents
source .venv/bin/activate
uv run jupyter lab
```

Or for the LangSmith Studio / LangGraph view:

```bash
cd dev-workshops/interrupt26-deepagents
source .venv/bin/activate
uv run langgraph dev
```

What this workshop is teaching:

- How to build a long-running agent with planning and tool use
- How to separate work into subagents
- How to persist working memory across threads
- How to use AGENTS.md and skills as reusable agent behavior
- How to inspect agent execution in LangSmith Studio

## 2. LangSmith docs summary

There was no repo to clone for the LangSmith workshops. The email links point to docs and product guidance.

### Observability / tracing

Plain meaning:

- LangSmith records what your app did during each request.
- That includes inputs, outputs, model calls, tool calls, and intermediate steps.
- You can inspect one run end to end instead of guessing where behavior came from.

Why it matters for Rafeeq:

- Rafeeq is multi-step and multi-agent, so tracing is one of the main ways to debug it.
- A Rafeeq trace could show supervisor routing, which sub-agent was chosen, which tools ran, what retrieval happened, and where latency or failure came from.
- This is especially useful for Deep Research, document workflows, data analysis flows, and any path with several chained model calls.

### Insights

Plain meaning:

- Insights looks across many traces and groups them into patterns automatically.
- Instead of reading hundreds of runs manually, it clusters common behaviors, issues, and failure types.
- It gives an executive summary, categories, subcategories, and links back to example traces.

Why it matters for Rafeeq:

- You could use it to find repeated failure patterns like bad tool selection, weak retrieval, long-running deep research jobs, or users dropping off after a specific agent handoff.
- It is a higher-level operations tool, closer to trend detection than single-run debugging.
- For Rafeeq, this is useful when looking across many threads to understand where the platform is confusing users or where certain agents behave inconsistently.

### Evaluations

Plain meaning:

- Evaluations are how you measure quality instead of relying on vibes.
- Offline evals use a dataset with expected examples and are best before release.
- Online evals run on production traces and are best for monitoring live behavior.

Important distinction:

- Offline evals answer: "Did the new version do better on known test cases?"
- Online evals answer: "How is the live system behaving in the real world?"

Why it matters for Rafeeq:

- Offline evals fit things like prompt changes, routing changes, retrieval changes, or comparing model/deployment choices.
- Online evals fit production monitoring, for example checking answer usefulness, tool correctness, conversation quality, or failure rates on real Rafeeq traffic.
- For a multi-turn app like Rafeeq, thread-level evaluation matters because a conversation can look fine on one turn but still fail across the whole exchange.

## 3. Best Rafeeq mapping

If I map the LangSmith material directly to Rafeeq:

- Tracing = debug one Rafeeq conversation deeply
- Insights = detect recurring patterns across many Rafeeq conversations
- Offline evals = validate a Rafeeq change before rollout
- Online evals = monitor Rafeeq quality after rollout

That is the cleanest way to think about it.