# SlideGen Repo Status

Last updated: 2026-04-01

## Purpose

This document is the repo-local handoff for the standalone SlideGen A2A agent.

Use it to answer four questions quickly:

1. What is already proven to work?
2. What is staged and intended for the first remote push?
3. What is intentionally not being pushed yet?
4. What are the next required steps to get from local work to deployed dev?

## Current Local Git State

The local folder `a2aagents/slidegen/` has been initialized as its own Git repository.

Current state:

1. local branch: `dev`
2. no commits yet
3. Git LFS initialized locally
4. remote repository not created yet

The attempt to create Azure DevOps repo `a2a-slidegen` failed because the current user does not have `CreateRepository` permission in project `Rafeeq`.

## What Is Already Validated

The SlideGen agent is already functionally validated as a standalone A2A service.

Confirmed locally:

1. the service runs on `http://127.0.0.1:8085`
2. the AgentCard is reachable at `/.well-known/agent.json`
3. template discovery works
4. HTML generation works
5. blob upload works
6. SAS URL return path works

This means the remaining risk is mainly deployment and registration, not basic agent logic.

## Intended First Push Scope

The first push should stay intentionally narrow and should include only the standalone SlideGen delivery artifacts.

Push-safe set:

1. `app/`
2. `pipeline/`
3. `azure-services.yml`
4. `Dockerfile`
5. `pyproject.toml`
6. `.gitattributes`
7. `.gitignore`
8. `.python-version`
9. `.env.example`
10. `README.md`
11. `DEPLOY_METADATA_REVIEW.md`
12. `DEPLOY_REGISTRATION_CHECKLIST.md`
13. this file: `REPO_STATUS.md`

## Intentionally Not Included In First Push

These items should stay local unless there is a deliberate decision to publish them.

1. `.env`
2. `.venv/`
3. `__pycache__/`
4. workspace-level handoff docs outside this folder
5. local Docker experiments from `core/`
6. `TRACKER.md`

### Why `TRACKER.md` is excluded for now

`TRACKER.md` is useful for migration and parity work, but it is not required for another engineer to run, deploy, or operate the standalone agent.

It also contains historical sync notes that are more useful during migration than in the first clean repo cut.

## Pipeline Status

The intended deployment path is the unified pipeline:

1. `pipeline/azure-pipelines.yml`
2. `azure-services.yml`
3. `pipeline/variables/global.yml`

Current dev deployment model:

1. reuse existing AOAI resource `<azure-openai-resource-2>`
2. reuse shared Key Vault `<keyvault-dev>`
3. deploy into resource group `<resource-group-dev>`
4. create SlideGen-specific app, storage, telemetry, and key vault resources as needed

Legacy files remain checked in for migration clarity only:

1. `pipeline/build-deploy.yml`
2. `pipeline/deploy-services.yml`
3. `pipeline/variables/dev.yml`
4. `pipeline/variables/qa.yml`
5. `pipeline/variables/prod.yml`

They should not be treated as the primary deployment path going forward.

## What Is Left Before Remote Push

1. create Azure DevOps repo `a2a-slidegen`, or get `CreateRepository` permission
2. add the remote to this local repo
3. commit the staged allowlist on branch `dev`
4. push `dev`

## What Is Left Before Dev Deployment

After the remote repo exists and the first push is complete:

1. create Azure DevOps pipeline pointing to `/pipeline/azure-pipelines.yml`
2. queue the pipeline for environment `dev`
3. verify deployed AgentCard
4. run deployed HTML and PPTX smoke tests
5. register the deployed agent in Rafeeq

## Safe Resume Point For Next Session

If work resumes later, start here:

1. verify whether Azure DevOps repo `a2a-slidegen` exists
2. if it exists, add remote and push local `dev`
3. if it does not exist, request repo creation or project permission first
4. after push, create pipeline and deploy `dev`

## Practical Summary

The repo is locally prepared for a clean first push.

The current blocker is Azure DevOps repository creation permission, not missing code or missing local setup.