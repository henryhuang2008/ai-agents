# Local Development

## Supported environment

- Docker Desktop with Linux containers for the full stack.
- Python 3.12 and uv for backend development/checks.
- Node.js 22.12 or newer in the Node 22 series and npm for frontend development/checks.
- PowerShell examples below run from the project root unless noted.

The dependency graph is recorded in `backend/uv.lock` and `frontend/package-lock.json`. Use frozen/clean installation for repeatable setup.

## Configuration

The root `.env` is private local configuration; `.env.example` is the committed template. Do not overwrite an existing `.env` when updating the repository. This workspace already has a generated local secret and locally configured provider credentials.

| Setting | Host-run API/worker | Docker Compose |
| --- | --- | --- |
| Database hostname | `127.0.0.1:5432` | `postgres:5432` |
| Redis hostname | `127.0.0.1:6379` | `redis:6379` |
| Frontend API proxy | `http://127.0.0.1:8000` | `http://api:8000` |
| Browser URL/origin | `http://localhost:5173` | `http://localhost:5173` |

Compose overrides connection URLs with service names using `.env` database values. Host settings use explicit IPv4 loopback to avoid local hostname/IPv6 connection issues. If changing database credentials, update the host `DATABASE_URL` too. Percent-encode reserved characters if constructing a URL manually. Existing database-volume credentials do not change simply because `.env` changes.

AI mode uses `DEEPSEEK_API_KEY`; foundation mode needs no provider key. `LANGSMITH_TRACING=false` is the default. Set it explicitly to enable optional redacted tracing. For APAC, use `LANGSMITH_ENDPOINT=https://apac.api.smith.langchain.com`. Leave `LANGSMITH_WORKSPACE_ID` empty unless the key requires a workspace UUID. Never put provider credentials in a `VITE_` variable. Recreate API and worker containers after editing `.env`; a process restart alone does not update container environment variables. See [agent-workflow.md](agent-workflow.md) for gateway limits, provider registration, tracing, and live smoke commands.

Only development bootstrap creates a demo user. The password is Argon2-hashed in the database and is not printed by bootstrap. Existing account credentials are never silently replaced.

## Full Docker workflow

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 50 api worker beat migrate
```

Open `http://localhost:5173/` and sign in using the local `.env` demo credentials. Database and queue ports are bound to loopback, as are the public application ports. Rebuild the relevant service image after application source changes. Compose mounts only `data/` read-only for file-based scenario/runbook maintenance; application source is not bind-mounted.

```powershell
docker compose up -d --build api worker beat
```

The migration service is a successful one-shot job rather than a permanently running container. API readiness checks database and Redis connectivity; it does not assert that an LLM is configured or that a worker has completed a task. The worker has its own health check.

Run schema consistency checks inside the API container:

```powershell
docker compose exec api alembic check
```

## Faster frontend iteration

Keep backend services in Docker and use the host Vite server. Stop the Compose frontend first so both servers do not compete for port 5173:

```powershell
docker compose stop frontend
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

The default proxy target is `http://127.0.0.1:8000`. The browser still uses `http://localhost:5173`, matching `FRONTEND_ORIGIN`. Stop the host Vite process before restarting the Compose frontend.

## Host backend development

Start PostgreSQL and Redis in Docker:

```powershell
docker compose up -d postgres redis
```

Before binding host API/worker processes, stop the corresponding Compose services to avoid port conflicts or duplicate schedulers:

```powershell
docker compose stop api worker beat frontend
Set-Location backend
uv sync --frozen --python 3.12
uv run python -m db.bootstrap
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run the worker and scheduler in separate terminals. Celery's supported deployment here is Linux via Docker. For Windows-only local debugging, a solo worker avoids prefork:

```powershell
uv run celery -A app.workers.celery_app:celery_app worker --pool=solo --loglevel=INFO
```

```powershell
uv run celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=../.local/celerybeat-schedule
```

Create `.local/` first if using that host scheduler path. Use only one scheduler for this local environment. Then start the frontend from its directory.

## Checks and test isolation

From `backend/`:

```powershell
uv run ruff check app db ingest scripts tests migrations
uv run ruff format --check app db ingest scripts tests migrations
uv run mypy app db ingest scripts tests/smoke tests/live tests/runners
uv run pytest -q
uv run python -m tests.runners.postgres
uv run alembic check
uv run python -m tests.smoke.api
uv run python -m tests.smoke.data
```

`pytest` uses isolated SQLite fixtures and requires no containers or model keys. `tests.runners.postgres` runs the same checks in generated PostgreSQL schemas and cleans up only those schemas, leaving demo records untouched. `alembic check` uses the configured database. The API smoke command requires port 8000 and actual PostgreSQL, Redis, scheduler, and worker services; it leaves one completed demo investigation for inspection. It uses the configured demo account, so `.env` must match the account created by bootstrap. `tests.smoke.data` checks the seeded database and read tools without contacting the API or any model provider.

From `frontend/`:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:e2e
```

Browser tests use real APIs and worker processing. They require services running on their documented ports and create completed demo investigations. On Windows, installed Microsoft Edge is used in headless mode. On other systems, run `npx playwright install chromium` first. `PLAYWRIGHT_CHANNEL` can override the browser channel. Playwright reads demo credentials from the root `.env`, without printing the password.

## Dependency network troubleshooting

During initial setup on this machine, npm's default registry and the shadcn CLI encountered TLS connection resets. A public npm mirror was reachable. To use that mirror for a single PowerShell process without changing global npm configuration:

```powershell
$env:npm_config_registry = 'https://registry.npmmirror.com'
npm.cmd ci
```

The lockfile records downloaded package URLs and integrity hashes. TLS verification remains enabled. Existing shadcn/ui components are committed as source, so routine installation does not require its CLI. Initial component source came from the official `ui.shadcn.com` registry, with the registry's `cn` import mapped to `@/lib/utils`.

If Docker image downloads fail with a transient EOF, retry the pull/build. Do not remove database volumes as a network troubleshooting step.

## Current behavior and limits

- Investigation creation commits the investigation, initial event, and outbox entry atomically.
- The scheduler publishes pending outbox entries every three seconds. A publish failure rolls back the published marker for a later retry.
- Duplicate stub delivery is harmless: claiming the queued investigation, appending events, and saving the deterministic result are one short transaction.
- The frontend uses authenticated SSE with sequence replay, heartbeats, and reconnect. Investigation snapshot polling is a fallback during disconnection; the history list refreshes separately.
- Stage 2 adds four read-only evidence tools, isolated telemetry fixtures, and file-based runbook ingestion. Follow [the data guide](data-model.md) to seed and ingest before running `tests.smoke.data`.
- The UI shows scoped AI investigations; developer foundation checks remain in tests/. It supports evidence sheets, checkpointed rollback approvals, simulated recovery, cancellation, retries, follow-ups, and escalation. See [streaming-and-controls.md](streaming-and-controls.md).
- Agent runs have PostgreSQL checkpoints, advisory ownership locks, cached tool/model results, and persisted execution deadlines/budgets. Provider billing cannot be guaranteed exactly once across a crash. Human approval pauses, cancellation checks, and idempotent simulated recovery are implemented. Shared quotas, request/log/trace protections, CI, and compiled-asset deployment configuration are documented in the verification and deployment guides.
- Session cookies are HttpOnly, SameSite=Lax, and secure in production configuration. Mutations require the configured Origin and session CSRF header. Browser requests use the Vite same-origin proxy.
- API documentation is readable on port 8000. Mutation requests from its built-in Swagger UI have a different Origin and are rejected by the same origin policy; use the application or an authenticated client with the configured Origin and CSRF header.
- Changing `APP_SECRET_KEY` invalidates existing sessions; users must sign in again.


## CI and isolated delivery checks

[verification.md](verification.md) lists the complete offline and live check commands. To rehearse setup on separate ports and volumes using the compiled Nginx frontend, run from `backend/`:

```powershell
uv run python -m tests.runners.fresh_stack --browser
```

Add `--reuse-images` after building current source images. The generated private env file and secret-free result live under `.local/verification/`. The verifier uses a generated Compose project and removes only that project's resources. It never overwrites the normal `.env` or clears the normal database.

Use `APP_ENV_FILE` with an absolute env-file path to select alternate configuration for containers and browser fixtures. `PLAYWRIGHT_BASE_URL` selects the alternate frontend URL. Published loopback ports can be changed with `POSTGRES_PORT`, `REDIS_PORT`, `API_PORT`, and `FRONTEND_PORT`; container service ports remain unchanged.

For compiled assets in the normal local stack, use `docker compose -f compose.yaml -f compose.static.yaml up -d --build --wait`. Production settings, explicit account provisioning, TLS/ingress assumptions, quotas, and backup considerations are in [deployment.md](deployment.md).
