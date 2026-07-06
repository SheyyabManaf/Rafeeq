#!/bin/bash
docker rm -f acp-server || true
docker run --name acp-server -p 8083:8000 --env-file .env your-registry.example.com/stratum/app/acp-server:latest
