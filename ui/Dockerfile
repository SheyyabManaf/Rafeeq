############################################
# Build stage: compile Vite app to /dist
############################################
FROM node:20-alpine AS build

# Use pnpm as per packageManager in package.json
RUN corepack enable

WORKDIR /app/ui

# Install dependencies with lockfile
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# Copy source code
COPY . .

# Build-time args for Vite env vars
ARG VITE_CORE_URL
ARG VITE_BACKEND_URL
ARG VITE_GRAPH_ID
ARG VITE_AUTH_CLIENT_ID
ARG VITE_AUTH_TENANT_ID
ARG VITE_AUTH_REDIRECT
ARG VITE_APPINSIGHTS_CONNECTION_STRING
ARG VITE_CORE_API_SCOPES
ARG VITE_BACKEND_API_SCOPES
ARG VITE_BUILD_NUMBER
ARG VITE_BUILD_DATE

# Expose them to the build so Vite can inline
ENV VITE_CORE_URL=$VITE_CORE_URL \
    VITE_BACKEND_URL=$VITE_BACKEND_URL \
    VITE_GRAPH_ID=$VITE_GRAPH_ID \
    VITE_AUTH_CLIENT_ID=$VITE_AUTH_CLIENT_ID \
    VITE_AUTH_TENANT_ID=$VITE_AUTH_TENANT_ID \
    VITE_AUTH_REDIRECT=$VITE_AUTH_REDIRECT \
    VITE_APPINSIGHTS_CONNECTION_STRING=$VITE_APPINSIGHTS_CONNECTION_STRING \
    VITE_CORE_API_SCOPES=$VITE_CORE_API_SCOPES \
    VITE_BACKEND_API_SCOPES=$VITE_BACKEND_API_SCOPES \
    VITE_BUILD_NUMBER=$VITE_BUILD_NUMBER \
    VITE_BUILD_DATE=$VITE_BUILD_DATE

# Build production assets
RUN pnpm run build

############################################
# Build stage: compile Astro docs to /dist
############################################
FROM node:20-alpine AS build-docs

RUN corepack enable

WORKDIR /app/docs

# Install docs dependencies from the embedded Astro project.
COPY src/pages/docs/package.json ./package.json
COPY src/pages/docs/.npmrc ./.npmrc

# Optional JFrog auth token for CI / container builds.
ARG JFROG_AUTH_TOKEN
RUN if [ -n "$JFROG_AUTH_TOKEN" ]; then \
            echo "//artifacts.cat.com/artifactory/api/npm/cat-reusablecomponents-npm-local/:_auth=$JFROG_AUTH_TOKEN" >> .npmrc; \
            echo "//artifacts.cat.com/artifactory/api/npm/cat-reusablecomponents-npm-local/:always-auth=true" >> .npmrc; \
        fi && \
        pnpm install --no-frozen-lockfile

# Copy docs source and build it separately from the SPA.
COPY src/pages/docs/ ./
RUN pnpm run build

############################################
# Runtime stage: serve static files with Nginx
############################################
FROM nginx:alpine

# Copy SPA nginx config (added alongside this Dockerfile)
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy built assets
COPY --from=build /app/ui/dist /usr/share/nginx/html

# Copy built docs
COPY --from=build-docs /app/docs/dist/ /usr/share/nginx/html/docs/

# Expose the port Nginx listens on (Azure expects 8081)
EXPOSE 8081

# Run Nginx in foreground
CMD ["nginx", "-g", "daemon off;"]