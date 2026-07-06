# Copilot Workflow For Rafeeq

## Purpose
This file is the default operating guide for using GitHub Copilot effectively in this workspace.

## What To Ask For
Use direct, operational prompts.

Good examples:
- Read the repo instructions, inspect backend auth, reproduce the issue, fix it, and validate.
- Compare QA cloud config to checked-in pipeline vars and list drift.
- Review this branch for regressions and give findings first.
- Create a branch, implement the fix, run tests, and prepare a concise handoff.

Weak examples:
- Can you look at this?
- Why is this broken?
- Help with Azure.

## Default New-Chat Prompt
Use this when starting a fresh conversation:

```text
Read .github/copilot-instructions.md and the relevant AGENTS.md files first. Inspect the codebase before answering. If a code change is needed, make it, validate it, and summarize root cause, fix, and remaining risks.
```

## For Ongoing Investigations
Use this pattern:

```text
Read .github/copilot-instructions.md and the active handoff file, then continue the investigation. Verify repo state against live config where applicable.
```

## Best Uses In This Repo
- Repo archaeology across `core`, `backend`, and `ui`
- Root-cause debugging with logs, errors, and cloud config comparison
- Focused code edits with validation
- Git review and change summary
- Azure config drift analysis
- Migration/debug handoffs that need durable notes

## What Improves Results
- Name the target area: `core`, `backend`, `ui`, pipeline, or a specific file path.
- Say whether you want investigation only or code changes.
- Say whether I should run tests, tasks, logs, or cloud checks.
- Point me at any existing handoff doc.

## Standard Task Patterns

### Fix Something
```text
Read the repo instructions and relevant AGENTS.md file. Reproduce the issue, fix the root cause, run the narrowest useful validation, and summarize the result.
```

### Review A Branch
```text
Review this branch like a code reviewer. Focus on bugs, regressions, risks, and missing tests. Give findings first with file references.
```

### Investigate Cloud Drift
```text
Compare checked-in pipeline and env config with live cloud settings, identify drift, and explain which runtime behavior it affects.
```

### Continue Prior Work
```text
Read the handoff doc first, verify whether the repo or cloud state has changed, then continue from the last validated step.
```

## Recommended Local Tooling
- GitHub Copilot
- GitHub Copilot Chat
- Python extension
- Pylance
- Docker Desktop
- Azure Tools extension pack
- Azure CLI
- Node and pnpm
- Git authenticated for fetch/push operations

## Durable Context Strategy
- Stable project facts belong in `.github/copilot-instructions.md`.
- Subsystem rules belong in the nearest `AGENTS.md`.
- Active investigations belong in a handoff doc at the repo root.
- Repeated procedures belong in `DEBUGGING_RUNBOOK.md`.