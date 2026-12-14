# Verification and CI

Routine checks run without DeepSeek/OpenAI/LangSmith credentials. Pytest replaces provider transport with deterministic fixtures and blocks external HTTP transports, including trace requests. PostgreSQL checks use generated schemas and drop only those schemas. Browser workflow fixtures are excluded from runtime images.

## Backend

From `backend/` with Python 3.12, uv, and the running PostgreSQL service:

```powershell
uv sync --frozen --python 3.12
uv run ruff check app db ingest scripts tests migrations
uv run ruff format --check app db ingest scripts tests migrations
uv run mypy app db ingest scripts tests/smoke tests/live tests/runners
uv run pytest -q
uv run python -m tests.runners.postgres
uv run python -m tests.runners.migrations
```

All manual checks, external-service probes, runners, and browser helpers live under `backend/tests/`. Run them from the host backend environment; tests are excluded from runtime images. The fresh-stack runner uses containerized database/ingestion commands and host-executed checks. The [backend guide](../backend/README.md) lists each command and its prerequisites.

The migration check upgrades an empty disposable schema, checks drift, downgrades to base, upgrades again, and checks drift again. It does not downgrade the application's live schema. LangGraph checkpoint storage has separate SDK setup and is exercised by PostgreSQL workflow tests and fresh bootstrap.

Coverage includes owner isolation for every read/control route, CSRF and Origin enforcement, session/cookie behavior, shared login/job quotas, active-run limits, oversized/chunked body rejection, scope enforcement, partial-stream failures, queue recovery, duplicate ownership/actions, crash-before-interrupt recovery, cancellation races, truthful post-action failures, trace sanitization/export failure isolation, correlation IDs, usage, and unknown cost.

Offline scenario evaluations inspect real seeded tool outputs: pool configuration/timeouts/capacity for the release incident, slow queries with spare pool capacity and no release for the database incident, and dropped/missing telemetry for the uncertain incident. They establish evidence preconditions and workflow contracts. Live-provider acceptance is opt-in and is not replaced by a deterministic quality score.

## Frontend and browser

From `frontend/`:

```powershell
npm.cmd ci
npm.cmd run lint
npm.cmd run build
$env:E2E_WORKFLOW_FIXTURES = '1'
npm.cmd run test:e2e
Remove-Item Env:E2E_WORKFLOW_FIXTURES
```

The stack must be running and seeded, and the host backend venv must exist. Windows uses installed Microsoft Edge; Linux/macOS can install Chromium with `npx playwright install chromium`. `PLAYWRIGHT_CHANNEL` overrides that selection. Tests cover desktop and mobile, progressively streamed drafts, forced connection failure/reconnect, evidence keyboard focus, saved approvals, approve/reject/cancel, simulation verification, uncertainty, failure, history, and the AI-only home-page request contract.

The two saved-live-report preview cases skip unless `LIVE_REPORT_ID` identifies a completed AI run in that database. Ordinary CI therefore runs 12 browser cases and skips those 2 optional cases. Setting `LIVE_REPORT_ID` enables all 14 without new model calls. The service/environment checks cover default selections, editable choices, exact scope filtering, sorting, dependent defaults, an empty catalog, fallback service/environment values, and the submitted scope. Screenshots/traces remain in ignored `.local/` and `frontend/test-results/`; Docker excludes browser artifacts.

## Fresh-environment rehearsal

From `backend/`, with built images, Docker Desktop, and the frontend/browser dependencies available:

```powershell
uv run python -m tests.runners.fresh_stack --reuse-images --browser
```

Omit `--reuse-images` to build source images as part of the rehearsal. This command creates a generated `incident-verify-*` Compose project, new volumes, and a private configuration with random application/database secrets, blank provider keys, and tracing disabled. It uses ports 15432 (PostgreSQL), 16379 (Redis), 18000 (API), and 15173 (compiled static frontend). Leave those ports available.

It verifies bootstrap, three-dataset seeding, Markdown ingestion, read tools, the actual API/queue/worker smoke path, the migration round trip, and optionally Playwright against non-root Nginx. It removes only its generated project's containers/volumes and writes a secret-free JSON result under `.local/verification/`. Your regular database, configuration, and services are separate. If the process is forcibly terminated, its printed project name and env-file path identify the resources to remove with a project-scoped `docker compose ... down --volumes`; do not use volume removal on the normal workspace.

`APP_ENV_FILE` selects the configuration passed into backend containers as well as the browser fixture processes. `PLAYWRIGHT_BASE_URL` selects a nondefault frontend URL. Existing configuration files are never overwritten by `scripts.init_env`.

## GitHub Actions

[ci.yml](../.github/workflows/ci.yml) defines three jobs:

| Job | Checks |
| --- | --- |
| Backend | Frozen dependencies, Ruff, mypy, SQLite, isolated PostgreSQL, migration round trip |
| Frontend | Clean npm install, ESLint, TypeScript/Vite build |
| Browser | Fresh Compose bootstrap, compiled Nginx frontend, seed/ingest/read tools, queue smoke, desktop/mobile workflows |

Jobs have timeouts, read-only repository permissions, and blank external-provider credentials. Checkout does not persist credentials. The browser job retains failure artifacts for 3 days and removes its isolated services/volumes on exit. No live model key or trace key is required in GitHub Secrets.

The same commands can be run locally before pushing. A hosted run requires this source to be in a GitHub repository with Actions enabled; configuration and locally reproduced commands do not constitute an observed GitHub-hosted run.

## Opt-in external checks

See [agent-workflow.md](agent-workflow.md) for `live_llm_smoke`, `live_agent_smoke`, and `trace_smoke`. These deliberately contact the configured providers and are excluded from CI. The live agent check leaves a saved report and stops at awaiting approval or escalation. The trace probe verifies accepted writes without requiring trace-reading permissions. `workflow_smoke <investigation-id>` verifies a saved pending live report, public draft chunks, and SSE replay without another model call.
