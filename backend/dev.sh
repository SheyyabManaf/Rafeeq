
lsof -ti:8081 | xargs kill -9 2>/dev/null || true
uvicorn main:app --host 0.0.0.0 --port 8081 --reload --env-file .env