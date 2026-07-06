# SlideGen Deploy And Registration Checklist

This checklist reflects the migrated unified pipeline path:

- `azure-services.yml`
- `pipeline/azure-pipelines.yml`
- `pipeline/variables/global.yml`

It does not assume the legacy `build-deploy.yml` or `deploy-services.yml` path.

## 1. Pre-Deploy Decisions

- Confirm the temporary model choice in `azure-services.yml`.
  Current value: `gpt-5.4`
  Target later: keep aligned with the HTML-first SlideGen model decision if platform hosting changes.
- Confirm dedicated storage is required.
  Current value: `services.storageAccount: true`
- Confirm the A2A auth app identifier used for EasyAuth and registration scope.
  Current value in `pipeline/variables/global.yml`: `AAD_CLIENT_ID=<client-id>`

## 2. Unified Pipeline Derived Resource Names

The unified pipeline derives names from `appSettings.AGENT_NAME=slidegen`.

### `dev`

- App Service: `slidegen-a2a-dev`
- App Service Plan: `a2aagentplandcc`
- App Insights: `slidegen-appinsights-dev`
- Log Analytics: `slidegen-loganalytics-dev`
- Cognitive Service: `<azure-openai-resource-2>`
- Key Vault: `slidegena2akvdev`
- Storage Account: `slidegena2astordev`
- Resource Group: `<resource-group-dev>`
- Shared Key Vault: `<keyvault-dev>`

### `qa`

- App Service: `slidegen-a2a-qa`
- App Service Plan: `agentacpplanqa`
- App Insights: `slidegen-appinsights-qa`
- Log Analytics: `slidegen-loganalytics-qa`
- Cognitive Service: `slidegen-cognitiveservice-qa`
- Key Vault: `slidegena2akvqa`
- Storage Account: `slidegena2astorqa`
- Resource Group: `<resource-group-dev>`
- Shared Key Vault: `<keyvault-qa>`

### `prod`

- App Service: `slidegen-a2a-prod`
- App Service Plan: `agentacpplanprod`
- App Insights: `slidegen-appinsights-prod`
- Log Analytics: `slidegen-loganalytics-prod`
- Cognitive Service: `slidegen-cognitiveservice-prod`
- Key Vault: `slidegena2akvprod`
- Storage Account: `slidegena2astorprod`
- Resource Group: `<resource-group-prod>`
- Shared Key Vault: `<keyvault-prod>`

## 3. Deploy Checklist

1. Run `pipeline/azure-pipelines.yml` with the target environment parameter.
2. Verify the app is deployed to the derived App Service name for that environment.
3. Verify `HOST_OVERRIDE=$(appName).azurewebsites.net` is present in App Settings.
4. Verify `BLOB_CONNECTION_STRING` is populated from the dedicated SlideGen storage account.
5. Verify `AZURE_OPENAI_DEPLOYMENT` matches the current temporary deployment configured in `azure-services.yml`.
6. Verify EasyAuth v1 was configured successfully.
7. Verify the AgentCard is reachable at `/.well-known/agent.json` using the expected auth mode.

## 3a. Verified Existing Shared Dependencies

Checked across all accessible subscriptions with Azure Resource Graph:

- Existing Cognitive Service: `<azure-openai-resource-2>`
- Existing shared Key Vaults: `<keyvault-dev>`, `<keyvault-qa>`
- Existing resource groups: `<resource-group-dev>`, `<resource-group-prod>`

Not found in the targeted checks:

- `<resource-group-devcc>`
- `<keyvault-prod>`
- any SlideGen App Service
- any SlideGen storage account

That means the current plan still needs new SlideGen-specific App Service, plan, App Insights, Log Analytics, and storage resources.

## 4. Registration In Rafeeq

Backend route:

- `POST /registry/a2a/register`

Form fields:

- `server_url`: deployed agent base URL, for example `https://a2a-slidegen-dev.azurewebsites.net`
- `client_id`: the A2A app identifier used as auth scope input during registration

Important: backend currently normalizes `client_id` into a scope using `normalize_a2a_scope(...)`.
That means all of the following are interpreted as scope input:

- raw client ID GUID
- `api://<client-id>`
- full app ID URI

Recommended current value:

- `d2b7cd65-8da0-41d4-8e42-55f23db367a1`

That will normalize to:

- `api://d2b7cd65-8da0-41d4-8e42-55f23db367a1/.default`

## 5. Expected Registry Metadata

After successful registration, backend should persist these A2A-specific values:

- `simple_assistant: "false"`
- `public: "false"`
- `cci: "green"`
- `bu: "General"`
- `server_url: <normalized server url>`
- `auth_type: <derived by backend>`
- `app_id_url: <normalized scope>`

## 6. Post-Registration Smoke Tests

1. Fetch the agent list in Rafeeq and confirm SlideGen appears once.
2. Confirm the stored `server_url` matches the deployed App Service URL without a trailing slash mismatch.
3. Confirm the stored `auth_type` is what backend determined during registration.
4. Trigger an HTML presentation generation.
5. Trigger a PPTX presentation generation.
6. Trigger inspect/edit flow for an uploaded PPTX.
7. Confirm generated artifacts land in the dedicated SlideGen storage account, not Rafeeq shared blob.

## 7. Known Risk

Current backend auth detection returns `app` as soon as managed identity access works.
That means registration may store `auth_type="app"` even if user-level OBO auth would also be possible.
If exact `user` vs `app` classification matters for SlideGen, review backend `determine_auth_type(...)` before production rollout.