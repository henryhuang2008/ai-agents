# Incident Assistant

A full-stack incident-investigation application built with Python/FastAPI, React/TypeScript, shadcn/ui, PostgreSQL, Redis/Celery, LangGraph, and a LiteLLM-backed gateway. DeepSeek is the enabled model provider; optional LangSmith tracing exports sanitized execution metadata.

The MVP supports streamed public response drafts, saved tool activity, clickable evidence/runbook excerpts, durable approval, simulated rollback and recovery verification, cancellation, retries, linked follow-ups, and in-app escalation. Recovery is always simulation only.

- [Architecture](docs/architecture.md)
- [Project structure](docs/structure.md)
- [Setup and development](docs/local-development.md)
- [Demo scenarios and prompts](docs/demo-guide.md)
- [Data and runbook ingestion](docs/data-model.md)
- [Agent/gateway and tracing](docs/agent-workflow.md)
- [Streaming and human control](docs/streaming-and-controls.md)
- [Verification and CI](docs/verification.md)
- [Deployment assumptions](docs/deployment.md)
- [Plan](docs/plan.md) · [Build checklist](docs/todo.md)

## Quick start — Docker

This starts the backend, frontend, PostgreSQL, Redis, worker, and scheduler together. For separate development processes, see [Run backend and frontend separately](#run-backend-and-frontend-separately).

Use Docker Desktop with Linux containers. Host development/checks use Python 3.12, uv, Node.js 22.12+ in the Node 22 series, and npm. Static/production Compose overlays require Compose 2.24.4+.

From the project root, create development configuration if it is missing:

```powershell
uv run --no-project --python 3.12 python backend/scripts/init_env.py
```

The helper uses only Python's standard library, generates application/database secrets, leaves provider keys blank, and preserves existing files. With Docker only, copy `.env.example` to `.env` and replace `APP_SECRET_KEY` with a random value of at least 32 characters. This workspace already has private local configuration; preserve it.

Start, seed, and ingest:

```powershell
docker compose up -d --build --wait
docker compose exec api python -m db.seed --all
docker compose exec api python -m ingest.runbooks --source /workspace/data/runbooks
```

Bootstrap applies Alembic migrations, initializes PostgreSQL checkpoint storage, and creates the development account. The successful exit of the one-shot `migrate` service is expected. Repeat seeding/ingestion skips unchanged content.

Open [the application](http://localhost:5173/). Default development credentials are `demo@example.com` / `local-demo-only`, configurable through `.env`. Existing account passwords are preserved by bootstrap.

Add `DEEPSEEK_API_KEY` to the root `.env`, then recreate backend services:

```powershell
docker compose up -d api worker beat
```

Review the default service (`checkout-api`), environment (`production`), and newest matching demo incident, or change these selections, then ask: “Investigate checkout failures. Cite evidence, explain uncertainty, and recommend the next step.” Follow Activity, open citations, and review any **Simulation only** approval card. Refresh/reconnect preserves saved progress. If no model key is configured, the home page explains the setup requirement and disables submission. Developer foundation smoke checks stay in tests/ and do not appear in normal history.

The sample data contains 3 isolated datasets, 9 deployments, 19 logs, 82 metric samples, and 3 Markdown runbooks indexed into 11 chunks. Runbooks are maintained in files and ingested through a script; there is no upload or telemetry-entry UI. In a real deployment, operational adapters would receive platform data instead of the demo seed files.

## Run backend and frontend separately

Use this option for local development with automatic source reload. Run PostgreSQL and Redis in Docker, and run the API, worker, scheduler, and frontend in separate PowerShell terminals. Keep your existing root `.env`; host `DATABASE_URL` and `REDIS_URL` must point to `127.0.0.1`, as described in [local-development.md](docs/local-development.md).

**Preparation — from the project root:**

If the full Docker stack is already running, stop its API, workers, scheduler, and frontend before starting host processes:

```powershell
docker compose stop api worker beat frontend
```

Start the infrastructure and create the scheduler's local storage directory:

```powershell
docker compose up -d postgres redis
New-Item -ItemType Directory -Force .local | Out-Null
```

**Terminal 1 — backend API:** start from the project root.

```powershell
cd backend
uv sync --frozen --python 3.12
uv run python -m db.bootstrap
uv run python -m db.seed --all
uv run python -m ingest.runbooks --source ../data/runbooks
uv run python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Dependency installation, bootstrap, seeding, and ingestion prepare the environment. For subsequent starts after setup, run the Uvicorn command from `backend/`. Re-run bootstrap after schema changes and ingestion after runbook changes.

**Terminal 2 — background worker:** start from the project root.

```powershell
cd backend
uv run python -m celery -A app.workers.celery_app:celery_app worker --pool=solo --loglevel=INFO
```

**Terminal 3 — scheduler:** start from the project root.

```powershell
cd backend
uv run python -m celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=../.local/celerybeat-schedule
```

Keep both worker and scheduler running so queued investigations execute. The solo worker is for Windows development; the Docker worker uses Linux concurrency.

**Terminal 4 — frontend:** start from the project root.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Run `npm.cmd ci` on first setup or after dependency changes. On subsequent starts, use `npm.cmd run dev` from `frontend/`.

| Open | URL |
| --- | --- |
| Frontend | <http://localhost:5173/> |
| Backend API documentation | <http://localhost:8000/docs> |
| Backend readiness | <http://localhost:8000/api/health/ready> |

These commands use the default ports. Vite proxies `/api` to `http://127.0.0.1:8000`. Press `Ctrl+C` in each terminal to stop its process. Stop the host processes before switching back to the full Docker stack.

## Static assets and configuration

The default frontend uses Vite for development. To run compiled assets through non-root Nginx with unbuffered SSE proxying:

```powershell
docker compose -f compose.yaml -f compose.static.yaml up -d --build --wait
```

See [deployment.md](docs/deployment.md) for the HTTPS production overlay, explicit account provisioning, trusted-proxy settings, backups, and operational limits. No public hosting or TLS infrastructure is provisioned by these local commands.

Keep `.env` private. Never place provider keys in `VITE_*` variables. LangSmith is optional: set `LANGSMITH_API_KEY`, `LANGSMITH_TRACING=true`, and the endpoint matching the key's region. APAC uses `https://apac.api.smith.langchain.com`. `LANGSMITH_WORKSPACE_ID` is empty unless the key requires a workspace UUID. Trace export removes prompts, outputs, token events, serialized closures, raw exception text, and unapproved metadata; failures do not break investigations.

## Checks

From `backend/`:

```powershell
uv sync --frozen --python 3.12
uv run ruff check app db ingest scripts tests migrations
uv run ruff format --check app db ingest scripts tests migrations
uv run mypy app db ingest scripts tests/smoke tests/live tests/runners
uv run pytest -q
uv run python -m tests.runners.postgres
uv run python -m tests.runners.migrations
```

From `frontend/`:

```powershell
npm.cmd ci
npm.cmd run lint
npm.cmd run build
$env:E2E_WORKFLOW_FIXTURES = '1'
npm.cmd run test:e2e
Remove-Item Env:E2E_WORKFLOW_FIXTURES
```

The backend suite blocks external HTTP and uses deterministic providers. PostgreSQL tests and migration round trips use disposable schemas. The browser suite requires running seeded services and the host backend venv, and makes no model calls. Windows uses installed Edge; elsewhere run `npx playwright install chromium`. Saved-live-report preview tests are optional; see [verification.md](docs/verification.md).

To rehearse documented setup in a new Compose project with separate ports, volumes, and blank provider keys, run from `backend/`:

```powershell
uv run python -m tests.runners.fresh_stack --browser
```

Add `--reuse-images` when current source images have already been built. The rehearsal removes only its generated resources and writes a secret-free result under `.local/verification/`. [GitHub Actions](.github/workflows/ci.yml) runs backend, frontend, and static-frontend browser checks without provider credentials. Hosted Actions execution requires a GitHub repository; its commands can be verified locally.

Opt-in live DeepSeek/LangSmith smoke commands are documented separately in [agent-workflow.md](docs/agent-workflow.md). They are excluded from ordinary CI.

## Services and source

- [API documentation](http://localhost:8000/docs)
- [Liveness](http://localhost:8000/api/health/live) · [Readiness](http://localhost:8000/api/health/ready)

```text
backend/app/api/       Authenticated REST, SSE, approval and lifecycle routes
backend/app/agent/     Scoped tools, LangGraph, snapshots, resume and simulation
backend/app/llm/       Provider registry, normalized gateway, LangChain adapter
backend/app/core/      Settings, sessions, quotas, request/log/trace protections
backend/migrations/   Versioned application migrations
backend/db/           ORM models, sessions, bootstrap, accounts, and demo seeding
backend/ingest/       Runbook ingestion command
backend/scripts/      Environment-file initialization
backend/tests/        Automated tests, smoke checks, live probes, verification runners
frontend/src/         React pages, shadcn/ui components, API and SSE clients
frontend/tests/e2e/   Desktop/mobile browser checks
frontend/nginx.conf   Compiled-asset server and same-origin API/SSE proxy
data/                 Fictional telemetry sources and Markdown runbooks
docs/                 Plan, architecture, schemas, workflows, demo and operations
.github/workflows/    Credential-free CI
```

Stop the regular services while preserving saved data:

```powershell
docker compose down
```

Named database/Redis volumes retain state. Live infrastructure actions, real telemetry integrations, other enabled model providers, hybrid retrieval, external notifications, and cloud scaling remain separately scoped extensions.

See the [backend folder guide](backend/README.md) for the current module paths, prerequisites, and side effects.
