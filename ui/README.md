## Setup

Install dependencies:

```bash
pnpm install
```

Run the app:

```bash
pnpm dev
```

The app will be available at `http://localhost:5173`.

## Usage

Once the app is running (or if using the deployed site), you'll be prompted to enter:

- **Deployment URL**: The URL of the LangGraph server you want to chat with. This can be a production or development URL.
- **Assistant/Graph ID**: The name of the graph, or ID of the assistant to use when fetching, and submitting runs via the chat interface.
- **LangSmith API Key**: (only required for connecting to deployed LangGraph servers) Your LangSmith API key to use when authenticating requests sent to LangGraph servers.

After entering these values, click `Continue`. You'll then be redirected to a chat interface where you can start chatting with your LangGraph server.


## Containerizing
### Build the UI image
```bash
docker build --platform=linux/amd64 -t your-registry.example.com/stratum/app/ui:latest . --build-arg VITE_CORE_URL=http://localhost:8123 --build-arg VITE_BACKEND_URL=http://localhost:8081 --build-arg VITE_GRAPH_ID=agent --build-arg VITE_AUTH_CLIENT_ID=<client-id> --build-arg VITE_AUTH_TENANT_ID=YOUR_AZURE_TENANT_ID --build-arg VITE_AUTH_REDIRECT=http://localhost:5173
```
OR Run the docker compose with this specific image to rebuild
```bash
docker compose -f compose-local.yaml up --build ui
```

### Run the UI image
```bash
docker run -p 5173:5173 --name ui -t your-registry.example.com/stratum/app/ui:latest dev
```


### Push the UI image to artifactory
```bash
docker push your-registry.example.com/stratum/app/ui:latest
```


## Setup envs
To connect UI automatically to backend and LangGraph setup environment variables or copy ones from `.env.example`
# Agent deployment URL - This is the URL of your LangGraph deployment. Can be a local, or production deployment.
VITE_CORE_URL=http://localhost:8123
# Backend deployment url 
VITE_BACKEND_URL=http://localhost:8081
# Graph ID - This is the ID of the graph (can be the graph name), or assistant to fetch threads from, and invoke when actions are taken.
VITE_GRAPH_ID=agent
# LANGSMITH_APIKEY - This is NOT required if using a local LangGraph server. This value is stored in your browser's local storage and is only used to authenticate requests sent to your LangGraph server.
VITE_LANGSMITH_APIKEY=

# ENTRA ID client id
VITE_AUTH_CLIENT_ID:
# ENTRA ID tenant id
VITE_AUTH_TENANT_ID:
# ENTRA ID redirect url after login
VITE_AUTH_REDIRECT: http://localhost:5173

## Documentation Site

The user-facing documentation lives at `src/pages/docs/` as a self-contained [Astro](https://astro.build/) + [Starlight](https://starlight.astro.build/) project. It is built separately from the React SPA and served at `/docs` by Nginx.

### Running the docs locally

```bash
cd src/pages/docs
pnpm install
pnpm dev
```

The docs dev server starts at `http://localhost:4321/docs/`.

### Building the docs

```bash
cd src/pages/docs
pnpm build
pnpm preview
```

### Building the container with docs dependencies

If the internal Blocks package requires authentication, pass a JFrog auth token at build time:

```bash
docker build --build-arg JFROG_AUTH_TOKEN=YOUR_TOKEN_HERE ...
```

### How the docs are served in production

The `Dockerfile` has two build stages:

1. **SPA build** — Vite compiles the React app to `/dist`.
2. **Docs build** — Astro compiles the docs to `/dist` in a separate stage.

Both outputs are copied into the Nginx container:

- React SPA → `/usr/share/nginx/html/`
- Astro docs → `/usr/share/nginx/html/docs/`

Nginx routes `/docs/*` to the static Astro HTML and all other paths to the SPA's `index.html`.

### Editing documentation

- All documentation pages are Markdown files in `src/pages/docs/src/content/docs/`.
- To add a page, create a `.md` file and add it to the sidebar in `src/pages/docs/astro.config.mjs`.
- See `src/pages/docs/README.md` for full details on page structure, frontmatter, and sidebar configuration.

### Tooling exclusions

The embedded docs project is excluded from the root project's TypeScript, ESLint, Prettier, and codespell checks to avoid conflicts with `.astro` files and docs-specific dependencies.