# Backend folder guide

Each top-level folder has one responsibility. Database commands, ingestion, and tests now live in their own folders rather than under scripts.

```text
backend/
├── app/                         # Runtime application code
│   ├── api/                     # REST and SSE routes and request schemas
│   ├── agent/                   # LangGraph, tools, checkpoints, and controls
│   ├── core/                    # Configuration, security, logging, and tracing
│   ├── data/                    # Telemetry and query contracts
│   ├── llm/                     # Provider gateway and model adapter
│   ├── retrieval/               # Runtime runbook search
│   └── workers/                 # Celery tasks and scheduling
├── db/                          # Database infrastructure and administration
│   ├── models.py                # SQLAlchemy ORM models
│   ├── session.py               # Engine and session factory
│   ├── seeding.py               # Reusable demo seeding logic
│   ├── bootstrap.py             # Migrate schema, set up checkpoints, demo account
│   ├── create_demo_user.py       # Development demo account
│   ├── create_user.py            # Explicit account provisioning
│   └── seed.py                   # Load demo telemetry
├── ingest/                      # Runbook ingestion pipeline
│   ├── chunking.py              # Markdown sections and bounded chunks
│   ├── indexer.py               # Parsing, source reconciliation, and indexing
│   └── runbooks.py               # Ingest Markdown runbooks into PostgreSQL
├── migrations/                  # Alembic schema changes only
│   ├── env.py                   # Migration environment
│   └── versions/                # Ordered versioned schema revisions
├── scripts/                     # General workspace setup only
│   └── init_env.py               # Generate a private development .env
├── tests/                       # All verification code; excluded from runtime images
│   ├── test_*.py                # Automated pytest checks
│   ├── conftest.py              # Isolated fixtures and external-HTTP blocking
│   ├── smoke/                   # Checks against running local services
│   │   ├── api.py               # API/queue/worker path
│   │   ├── data.py              # Seeded evidence and read tools
│   │   └── workflow.py          # Read an existing saved investigation
│   ├── runners/                 # Verification orchestration
│   │   ├── postgres.py          # Pytest in disposable PostgreSQL schemas
│   │   ├── migrations.py        # Disposable migration round trip
│   │   └── fresh_stack.py       # Separate Compose project and optional browser checks
│   ├── live/                    # Opt-in checks against external services
│   │   ├── llm.py               # DeepSeek protocol checks
│   │   ├── agent.py             # DeepSeek investigation checks
│   │   ├── langsmith.py         # Redacted trace write checks
│   │   └── trace_verification.py # Shared trace-check helper
│   └── support/                 # Helpers for browser verification
│       └── browser_fixture.py   # Deterministic graph/provider fixture
├── alembic.ini
├── Dockerfile
├── pyproject.toml
└── uv.lock
```

`db/` contains both database infrastructure and administration, so there is a single database folder. Alembic revisions stay in `migrations/`; seeding, account creation, and ingestion are not schema migrations. `ingest/` contains the full parsing/chunking/indexing pipeline and its command. `app/retrieval/` contains runtime search over already-ingested content.

## Run commands

Run module commands below from `backend/` after `uv sync --frozen --python 3.12`. New paths replace the previous scripts.setup, scripts.data, scripts.checks, and scripts.live paths; existing arguments remain supported.

| Task | Command | Requirements and effects |
| --- | --- | --- |
| Bootstrap database | `uv run python -m db.bootstrap` | PostgreSQL; applies migrations, initializes checkpoint storage, provisions development demo account |
| Demo account | `uv run python -m db.create_demo_user` | Development PostgreSQL; preserves existing accounts |
| Operator account | `uv run python -m db.create_user --email operator@example.com` | PostgreSQL; interactive password prompt, no account replacement |
| Seed demo data | `uv run python -m db.seed --all` | Development PostgreSQL; writes isolated demo telemetry |
| Ingest runbooks | `uv run python -m ingest.runbooks --source ../data/runbooks` | PostgreSQL; reads Markdown and updates searchable chunks |
| Offline tests | `uv run python -m pytest -q` | Isolated SQLite fixtures, no containers or provider calls |
| PostgreSQL tests | `uv run python -m tests.runners.postgres` | Development PostgreSQL; generated schemas with scoped cleanup |
| Migration check | `uv run python -m tests.runners.migrations` | PostgreSQL; upgrade/drift/downgrade/re-upgrade in a generated schema |
| Evidence smoke check | `uv run python -m tests.smoke.data` | Seeded PostgreSQL and ingested runbooks; reads four tools, no model calls |
| API/worker smoke check | `uv run python -m tests.smoke.api` | API, Redis, PostgreSQL, scheduler, worker; saves a developer diagnostic investigation, no model calls |
| Saved workflow check | `uv run python -m tests.smoke.workflow <investigation-id>` | Running API and a saved run; reads report, controls, and evidence |
| Fresh-stack rehearsal | `uv run python -m tests.runners.fresh_stack --browser` | Docker/Compose and host backend/frontend dependencies; creates and removes only its generated project/volumes |
| Live model check | `uv run python -m tests.live.llm` | Configured DeepSeek key; external model calls |
| Live investigation | `uv run python -m tests.live.agent --scenario faulty-deployment` | API/worker or `--direct` graph run; sends demo evidence to DeepSeek and saves a report |
| Trace check | `uv run python -m tests.live.langsmith` | Regional LangSmith key; synthetic redacted trace writes, no model calls |

Seed `--reset` replaces selected demo telemetry; ingest `--prune` reconciles removed sources. See [data-model.md](../docs/data-model.md) before using these options. Live checks are opt-in, may incur provider charges, and remain outside routine CI. Keep keys in the root `.env` and out of arguments/logs. See [agent-workflow.md](../docs/agent-workflow.md) for tracing and provider configuration.

Tests and fixtures are not packaged in the runtime wheel or copied into production images. Run tests on the host; CI and the fresh-stack runner do so. Docker still runs database administration and ingestion commands, for example `docker compose exec api python -m db.seed --all`. Rebuild images after this reorganization.

For environment setup before installing backend dependencies, run from the repository root:

```powershell
uv run --no-project --python 3.12 python backend/scripts/init_env.py
```

The environment initializer uses only the standard library and preserves existing files. The API smoke check uses port 8000 by default; export `API_PORT` when targeting another host port. The fresh-stack runner sets its generated port automatically. See [verification.md](../docs/verification.md) for complete checks and isolation details.
