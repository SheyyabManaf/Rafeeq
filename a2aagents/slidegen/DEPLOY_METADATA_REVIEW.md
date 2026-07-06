# SlideGen Deploy Metadata Review

This review compares the current migrated SlideGen unified pipeline metadata to:

- SlideGen's legacy pipeline values
- deployed-style patterns visible in `acp-server/`
- deployed-style patterns visible in `a2a-aexperimentation/`

## Summary

The current unified SlideGen pipeline is structurally valid, but several metadata values are still policy decisions rather than confirmed deployed values.

The largest gap is naming.

Right now the unified pipeline derives new names such as `a2a-slidegen-dev`, while the legacy SlideGen pipeline and some existing deployed agents use different naming patterns.

## 1. App Service Naming

### Current explicit SlideGen values

- `slidegen-a2a-dev`
- `slidegen-a2a-qa`
- `slidegen-a2a-prod`

### Legacy SlideGen values

- `slidegen-a2a-dev`
- `slidegen-a2a-qa`
- `slidegen-a2a-prod`

### Existing deployed-style repos in this workspace

- `acp-server`: `agent-acp-dev`, `agent-acp-qa`
- `a2a-aexperimentation`: `a2a-exp-dev`, `a2a-exp-qa`

### Review

There is no single naming convention across the deployed-style repos.

These values now match the legacy SlideGen naming pattern rather than the generic derived naming pattern.

## 2. App Service Plan Naming

### Current explicit SlideGen values

- `a2aagentplandcc`
- `agentacpplanqa`
- `agentacpplanprod`

### Legacy SlideGen values

- `a2aagentplandcc`
- `agentacpplanqa`
- `agentacpplanprod`

### Existing deployed-style repos in this workspace

- `acp-server`: `agentacppland`, `agentacpplanqa`
- `a2a-aexperimentation`: `a2aexpapland`, `a2aexpplanq`

### Review

The current SlideGen plan names now match the legacy SlideGen reuse pattern.

## 3. Resource Group Metadata

### Current SlideGen values

- `dev`: `<resource-group-dev>`
- `qa`: `<resource-group-dev>`
- `prod`: `<resource-group-prod>`

### Legacy SlideGen values

- `dev`: `<resource-group-devcc>`
- `qa`: `<resource-group-dev>`
- `prod`: `<resource-group-prod>`

### Existing deployed-style repos in this workspace

- `acp-server qa`: `<resource-group-dev>`
- `a2a-aexperimentation qa`: `<resource-group-qa>`

### Review

The current SlideGen values now favor the resource groups that were actually found in Azure.

The only questionable one is `qa`, because different deployed-style repos disagree on whether QA belongs in `<resource-group-dev>` or `<resource-group-qa>`.

This value should be explicitly confirmed before deployment.

## 4. Shared Key Vault Metadata

### Current SlideGen values

- `dev`: `<keyvault-dev>`
- `qa`: `<keyvault-qa>`
- `prod`: `<keyvault-prod>`

### Legacy SlideGen values

- `dev`: `<keyvault-dev>`
- `qa`: `<keyvault-prod>`
- `prod`: `<keyvault-prod>`

### Existing deployed-style repos in this workspace

- `acp-server`: `dev -> <keyvault-dev>`, `qa -> <keyvault-qa>`
- `a2a-aexperimentation`: `dev -> <keyvault-dev>`, `qa -> <keyvault-dev>`

### Review

The current SlideGen dev and QA values now favor the vault names that were actually found in Azure.

The remaining unconfirmed one is `prod`.

## 5. Storage Metadata

### Current unified SlideGen values

- `dev`: `slidegena2astordev`
- `qa`: `slidegena2astorqa`
- `prod`: `slidegena2astorprod`

### Legacy SlideGen values

- no dedicated storage account name in the unified format
- legacy path used shared blob connection strings

### Existing deployed-style repos in this workspace

- `acp-server`: `agentacpstoraged`, `agentacpstorageqa`
- `a2a-aexperimentation`: `a2aexpsptoraged`, `a2aexpstorageq`

### Review

The current SlideGen storage names were introduced for this migration.

They follow the same general pattern of short environment-specific storage names, but they are not copied from an existing deployed SlideGen value.

That is acceptable only if SlideGen is supposed to own new dedicated storage.

## 6. Deployment Environment Label

### Current unified SlideGen value

- `deploymentEnv: ui`

### Existing deployed-style repos in this workspace

- `acp-server`: `ui`
- `a2a-aexperimentation`: `agents`

### Review

There is no single deployed-agent convention here.

Leaving `ui` is defensible because SlideGen's earlier work already followed the Rafeeq environment family rather than the experimentation one.

## 7. Auth Metadata

### Current unified SlideGen values

- `EnableAuthV1: true`
- `AAD_CLIENT_ID: d2b7cd65-8da0-41d4-8e42-55f23db367a1`
- `TENANT_ID: YOUR_AZURE_TENANT_ID`

### Review

These values follow the shared A2A pipeline baseline.

What is still unconfirmed is whether SlideGen should use this shared app identifier for both:

- EasyAuth configuration
- Rafeeq registration scope input

Current backend registration code will normalize that client id into `api://<client-id>/.default`.

## 8. Model Metadata

### Current unified SlideGen value

- `gpt-5.2`

### Review

This is a temporary compatibility choice, not a final architecture decision.

It avoids deploying a retiring `gpt-5.2-chat` path through the unified pipeline, but it still needs to be replaced later by the selected Foundry-backed model.

## 9. Storage Parameter File

The checked-in file `pipeline/template-parameters/storage-account.param.json` now contains a dev-looking value.

That file structure matches deployed-style repos, but for SlideGen's unified pipeline the actual safety comes from the pipeline override using `$(storageAccountName)`.

So the checked-in literal is currently acting as a schema placeholder, not the final environment authority.

## Decision Status

### Safe to keep for now

- `resourceGroupNameDev: <resource-group-dev>`
- `resourceGroupNameProd: <resource-group-prod>`
- `sharedVaultNameDev: <keyvault-dev>`
- `EnableAuthV1`, `AAD_CLIENT_ID`, `TENANT_ID`
- dedicated storage as a deployment model
- shared `gpt-5.2` in dev as the stronger interim deployment

### Needs explicit approval before first deploy

- `resourceGroupNameQa: <resource-group-dev>`
- `sharedVaultNameProd: <keyvault-prod>`
- `storageAccountNameDev/qa/prod`
- whether `deploymentEnv` should remain `ui` or move to `agents`

## Recommended Next Change

If the goal is to mimic currently deployed agents more closely, the next implementation step should be:

1. Confirm the explicit per-environment names now wired into `pipeline/variables/global.yml`.
2. Decide whether prod should also move to a discovered shared vault name instead of `<keyvault-prod>`.

With the override layer in place, the remaining uncertainty is environment ownership, not pipeline structure.