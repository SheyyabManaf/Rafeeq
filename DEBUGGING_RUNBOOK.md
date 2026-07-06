# Debugging Runbook

## Purpose
Use this runbook to keep investigations consistent, reproducible, and easy to continue in a new chat.

## Standard Flow
1. Read `.github/copilot-instructions.md` and the relevant subsystem `AGENTS.md`.
2. Reproduce the issue with the smallest useful command, request, or test.
3. Capture the exact failing symptom.
4. Identify the code path and required config or cloud dependencies.
5. Check for environment drift between repo config and live runtime.
6. Fix the root cause when reachable.
7. Validate the fix with the narrowest useful test or command.
8. Record findings in a handoff file if the investigation is not fully closed.

## Issue Checklist
- What exact symptom was observed?
- Is it reproducible locally, in cloud only, or both?
- Which file or service owns the behavior?
- Which environment variables, secrets, roles, or external services are involved?
- Is the checked-in config different from the live runtime config?
- What was validated after the change?

## Azure And Cloud Drift Workflow
1. Read repo pipeline/env files.
2. Inspect the owning code path.
3. Compare against live app settings, identities, and role assignments.
4. Separate code issues from deployment/config drift.
5. Document the exact drift and the behavior it explains.

## Logs And Errors Workflow
- Backend/core: inspect startup flow, route/service path, auth state, and dependency initialization.
- UI: inspect provider state, network dependencies, and build/lint output.
- Search or migration flows: inspect both script logic and resource permissions.

## Validation Rules
- Prefer the smallest test that proves the fix.
- If full end-to-end validation is not possible, state the gap explicitly.
- If cloud access is required and unavailable, document the exact missing permission or tool path.

## Handoff Rule
If the issue is not fully resolved, create or update a handoff doc from `HANDOFF_TEMPLATE.md` before ending the session.