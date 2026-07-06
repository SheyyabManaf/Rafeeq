# Contributing Guidelines

This document defines how we write commit messages and how we title and describe Pull Requests for the Rafeeq
repository. Following these standards keeps our history readable, automates changelogs/releases, and speeds up reviews.

---

## Commit Message Guidelines

We follow a light version of Conventional Commits.

Format:

- type(scope): short summary
- blank line
- body
- blank line
- footers

Where:

- type: feat | fix | docs | chore | refactor | perf | test | build | ci | revert
- scope: optional, a small area of impact (e.g., core, ui, backend, a2a, infra). Use kebab-case and keep it short.
- short summary: imperative, present-tense, max ~72 chars. No period at the end.

Body:

- Explain the why and what, not the how (unless necessary).
- Wrap at ~100 characters.
- Use bullet points for lists.

Footers:

- Breaking change: add a line starting with `BREAKING CHANGE:` and explain the migration.
- Issue/Work items: `Closes #123`, `Relates-to ABC-456`.

Examples:

- feat(core): add image build via langgraph CLI
- fix(ui): prevent null crash on agent card
- docs(core): add Docker setup and test commands
- chore: bump dependencies
- revert: revert "feat(core): stream tool output" (abc1234)

Additional notes:

- If a commit only changes documentation, use `docs:`.
- For formatting-only changes, prefer bundling into a `chore:` commit unless it fixes a bug.
- Squash-on-merge is recommended; ensure the squash commit message follows these rules.

---

## Pull Request Title Guidelines

PR titles should generally mirror commit conventions so that the merge/squash commit is clean.

Format:

- <type>(<scope>): <short summary>

Good examples:

- feat(core): support running with Docker Compose
- fix(backend): handle missing auth token
- docs: add commit message and PR guidelines

Avoid:

- WIP or vague titles ("updates", "minor fixes").
- Including ticket references in the title; put them in the description/footers instead.

---

## Pull Request Description Template

Use the following structure when opening a PR. A pre-filled template lives at `.github/pull_request_template.md`.

Required sections:

- Summary: one or two sentences describing what and why.
- Changes: bullet list of the key changes.
- Testing: how you tested, commands run, and results. Include screenshots or logs when useful.
- Risks/Impact: note breaking changes, migrations, or config updates.
- Checklist: confirm items below.

Checklist:

- [ ] Code builds locally (and Docker, when applicable)
- [ ] Tests added/updated or not needed
- [ ] Docs updated (README, comments, examples) if applicable
- [ ] No secrets, keys, or private data included
- [ ] Linked issues/work items (e.g., Closes #123)

---

## Branching and Targets

- Prefer feature branches from `dev` and open PRs targeting `dev` unless otherwise specified by the team.
- Keep PRs small and focused; large PRs are hard to review.

### Branch Naming Conventions

Use the following prefixes for branch names to clearly indicate the purpose of the branch:

- `feature/` – for new features
- `bugfix/` – for fixing bugs
- `hotfix/` – for urgent fixes in production
- `chore/` – for maintenance tasks (e.g., updating dependencies)
- `test/` – for testing or experimentation
- `docs/` – for documentation updates

Example: `feature/streaming-response-ui` or `bugfix/null-agent-crash`

---

## References

- Conventional Commits: https://www.conventionalcommits.org/
- Keep a Changelog: https://keepachangelog.com/