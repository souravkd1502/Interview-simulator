#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
exec uv run --locked --package interview-api --with 'uvicorn>=0.34,<1' \
    python -m uvicorn interview_api.main:app --app-dir services/python/utils \
    --host 127.0.0.1 --port 8000
