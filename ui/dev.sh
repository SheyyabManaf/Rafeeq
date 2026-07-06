#!/bin/bash

# Kill process on port 5173
lsof -ti:5173 | xargs kill -9 2>/dev/null || true

# Start pnpm dev
pnpm dev