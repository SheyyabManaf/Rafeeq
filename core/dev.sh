#!/bin/bash
# Start local development environment for core with MySQL
docker compose -f compose-local.yaml up core mysql sa
