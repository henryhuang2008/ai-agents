# Testing the copilot

Run these commands from the project root. The scripts use the real project configuration and never supply substitute provider responses.

## 1. Local automated tests

```powershell
.\scripts\run_local_tests.ps1
```

This runs the provider-independent pytest suite. It makes no Bailian requests.

## 2. API smoke test

Start Qdrant and the API in one terminal if they are not already running.

```powershell
docker compose up -d qdrant
uv run uvicorn devops_rag.main:app
```

In a second terminal run the smoke check.

```powershell
.\scripts\smoke_api.ps1
```

It checks Qdrant readiness, the OpenAPI query route and HTTP 422 validation. It makes no Bailian requests. Use `-BaseUrl http://localhost:8000` to select a different server address.

## 3. Live incident queries

The knowledge base must already be indexed, and the actual DeepSeek and Bailian keys must be configured. The script runs the real FastAPI application in the same process and connects to your Qdrant instance.

```powershell
uv run python tests/test_scripts/live_queries.py --case oom --case crashloop
```

Available cases are `oom`, `crashloop`, `pending`, `imagepull` and `unrelated`. With no `--case`, the script runs `oom`. It prints the actual answer, citation links and pass/fail checks. It stops if a case fails or the shared Bailian budget is exhausted.

The hard limit is five attempted Bailian SDK calls per invocation. A normal answered case usually uses one embedding call and one reranking call. Query rewrites are disabled by default to keep costs predictable. To test the configured rewrite behavior within the same limit, add `--allow-rewrites`. Use `--max-bailian-requests 2` for a smaller budget.

Each new invocation starts a new budget. Avoid repeated runs if you need to stay within five calls overall. DeepSeek calls are separate and can occur multiple times per case.
