#!/bin/bash
# 
# Usage: ./rb.sh [ui|be|core|sa|a2a|all]

SERVICE=$1

if [[ -z "$SERVICE" ]]; then
  echo "Usage: $0 [ui|be|core|sa|a2a|all]"
  exit 1
fi

docker compose -f compose-local.yaml down

case "$SERVICE" in
  ui)
    echo "Building and running ui..."
    docker compose -f compose-local.yaml build --no-cache ui
    docker compose -f compose-local.yaml up
    ;;
  be)
    echo "Building and running backend..."
    docker compose -f compose-local.yaml build --no-cache backend
    docker compose -f compose-local.yaml up
    ;;
  core)
    echo "Building core with langgraph..."
    langgraph build -t your-registry.example.com/stratum/app/core:latest -c config.json --base-image langchain/langgraph-server:0.7.28
    docker compose -f compose-local.yaml up
    ;;
  sa)
    echo "Building sa (simple-assistant-server) with langgraph..."
    cd ../assistant-builder
    langgraph build -t your-registry.example.com/stratum/app/simple-assistant-server:latest -c config.json
    cd ../core
    docker compose -f compose-local.yaml up
    ;;
  a2a)
    echo "Building a2a-server with docker..."
    cd ../acp-server
    docker build --platform=linux/amd64 -t your-registry.example.com/stratum/app/a2a-server:latest .
    cd ../core
    docker compose -f compose-local.yaml up
    ;;
  all)
    echo "Building all services..."
    # Build ui and backend with compose
    docker compose -f compose-local.yaml build --no-cache ui backend
    # Build core with langgraph
    langgraph build -t your-registry.example.com/stratum/app/core:latest -c config.json --base-image langchain/langgraph-server:0.7.28
    # Build sa with langgraph
    cd ../assistant-builder
    langgraph build -t your-registry.example.com/stratum/app/simple-assistant-server:latest -c config.json
    cd ../core
    # Build a2a-server with docker
    cd ../acp-server
    docker build --platform=linux/amd64 -t your-registry.example.com/stratum/app/a2a-server:latest .
    cd ../core
    # Run all
    docker compose -f compose-local.yaml up
    ;;  
  *)
    echo "Unknown service: $SERVICE"
    echo "Valid options: ui, be, core, sa, a2a, all"
    exit 1
    ;;
esac