# GitHub Copilot CLI Cheat Sheet

This is a practical guide for using Copilot CLI in this workspace.

## What it is

Copilot CLI is GitHub Copilot inside your terminal.

Use it when you want:

- one focused AI session per repo or worktree
- quick answers without opening another editor chat
- repo exploration from the shell
- planning before multi-file changes
- fast one-shot prompts in the middle of terminal work

## Best setup for your workflow

You work across many repos, worktrees, and tasks. The cleanest pattern is:

1. Open one terminal tab per repo or worktree.
2. `cd` into that exact folder.
3. Run `copilot`.
4. Keep that session tied to that repo only.
5. Use `/new` when the task changes.
6. Use `/resume` to continue old work instead of starting random new sessions.

Example:

```bash
cd "~/projects/rafeeq/core"
copilot
```

## First commands to know

Start interactive mode:

```bash
copilot
```

Quick one-shot prompt:

```bash
copilot -p "Summarize this repo"
```

Output only the answer:

```bash
copilot -sp "What does this file do?"
```

Help:

```bash
copilot -h
```

Inside the CLI:

```text
/help
/new
/resume
/session
/plan
/model
/context
/clear
```

## When to use CLI vs VS Code chat

Use Copilot CLI when:

- you are already in terminal
- you want one AI session per repo or worktree
- you want fast repo summaries
- you want to plan work before editing
- you want quick answers while running git, tests, or scripts
- you want less chat-tab clutter

Use VS Code chat when:

- you need close inspection of files and symbols
- you want richer editor context
- you want easier code review in open files
- you want to compare code and diagnostics visually
- you want me to edit and validate changes directly in the workspace

Simple rule:

- CLI for focused terminal workflows and repo sessions
- VS Code chat for deeper editing and review

## Fast prompts you will actually use

### Understand a repo

```text
Give me an overview of this repo and the most important folders.
```

```text
Explain how this project runs locally.
```

```text
What are the main entry points in this repo?
```

### Understand a file or subsystem

```text
Explain this file and its role in the project: @backend/services/ops_report_service.py
```

```text
Trace how this endpoint is wired from route to service.
```

```text
Find where ownership is updated across this repo.
```

### Before changing code

```text
/plan Add a new admin endpoint for ops report status.
```

```text
/plan Refactor this flow with the smallest safe changes.
```

### Investigate a bug

```text
Search this repo for where this error could be coming from and propose the most likely root cause.
```

```text
Trace why this request returns 500 intermittently. Start by finding the controlling code path.
```

### Work with tests

```text
Find the most relevant tests for this behavior.
```

```text
Run the narrowest test for this change and explain failures.
```

```text
Write a plan to fix the failing test without changing unrelated behavior.
```

### Git help

```text
Summarize what changed on this branch compared to dev.
```

```text
Draft a PR description from the current diff.
```

```text
Review the current changes for bugs and missing validation.
```

## Best prompt pattern

Best results usually come from short, direct prompts with one clear job.

Good:

```text
Read the auth files but do not edit anything yet. Explain the login flow.
```

```text
/plan Add logging around the report generation path.
```

```text
Implement the approved plan and run the narrowest validation.
```

Less good:

```text
Look around and maybe improve some stuff.
```

## Recommended workflow

For anything non-trivial:

1. Explore

```text
Explain the current implementation for X. Do not edit yet.
```

2. Plan

```text
/plan Make the smallest safe change for X.
```

3. Implement

```text
Proceed with the plan.
```

4. Validate

```text
Run the narrowest relevant tests or checks and fix any local failures.
```

## Session hygiene

To avoid losing track:

- one terminal tab per repo or worktree
- one Copilot session per task
- use `/new` for unrelated work
- use `/resume` for old work
- use clear task names in your prompts

Examples:

- `Investigate ops report route gap in backend`
- `Plan ownership transfer fix in ownership-deep-agent`
- `Review benchmark job manifest loading`

## Multi-repo use

If a task spans multiple repos, either start Copilot from their common parent folder or add extra directories.

Example:

```text
/add-dir ~/projects/rafeeq/backend
/add-dir ~/projects/rafeeq/core
/list-dirs
```

Then ask:

```text
Trace this feature across backend and core and show me the current flow.
```

## Important note for this workspace

Your repos here use Azure DevOps remotes, not GitHub remotes.

That means Copilot CLI is still useful for:

- understanding code
- planning changes
- editing code
- running tests and scripts
- reviewing diffs locally

But some GitHub-specific workflows may not apply directly here, such as GitHub PR automation against these Azure DevOps repos.

## My starter routine for you

For daily work, use this pattern:

```bash
cd "/path/to/the/repo-or-worktree"
copilot
```

Then:

```text
Give me a quick summary of this repo and the current task surface.
```

```text
Find the controlling code path for <problem> but do not edit yet.
```

```text
/plan Make the smallest safe fix.
```

```text
Proceed with the plan and run narrow validation.
```

## If login or auth gets confusing again

- If you log into normal GitHub in browser, use `github.com`
- Only enter a custom enterprise instance URL if your company uses a private GitHub server
- Do not use Azure DevOps URLs for Copilot CLI login