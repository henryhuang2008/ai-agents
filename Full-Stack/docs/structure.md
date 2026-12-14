# Project structure

| Folder | Responsibility |
| --- | --- |
| `backend/app/` | Runtime API, agent workflow, provider gateway, security, search, and workers |
| `backend/db/` | All ORM models, sessions, reusable seed logic, and administration commands |
| `backend/migrations/` | Versioned Alembic schema revisions |
| `backend/ingest/` | Markdown parsing, chunking, reconciliation, indexing, and its ingestion command |
| `backend/tests/` | Pytest checks, smoke checks, live probes, verification runners, and browser helpers |
| `backend/scripts/` | Environment-file initialization only |
| `frontend/src/` | React pages, application shell, UI components, and API/SSE clients |
| `frontend/tests/` | Browser tests against the application |
| `data/scenarios/` | Fictional telemetry source datasets |
| `data/runbooks/` | Authored Markdown runbooks |
| `docs/` | Plan, implementation guides, demo, and verification records |
| `.github/workflows/` | CI definitions |

See [the backend guide](../backend/README.md) for commands and side effects. Tests stay out of runtime images; database and ingestion packages are included. Generated caches, virtual environments, frontend dependencies, local artifacts, and private configuration are omitted below.

```text
backend/
├── app/
│   ├── agent/
│   │   ├── tools/
│   │   │   ├── __init__.py
│   │   │   ├── common.py
│   │   │   ├── deployments.py
│   │   │   ├── logs.py
│   │   │   ├── metrics.py
│   │   │   └── runbooks.py
│   │   ├── __init__.py
│   │   ├── checkpoints.py
│   │   ├── control.py
│   │   ├── executor.py
│   │   ├── graph.py
│   │   ├── prompts.py
│   │   ├── public_stream.py
│   │   ├── runner.py
│   │   ├── state.py
│   │   └── store.py
│   ├── api/
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── agent.py
│   │   │   ├── auth.py
│   │   │   ├── controls.py
│   │   │   ├── health.py
│   │   │   ├── investigations.py
│   │   │   └── streaming.py
│   │   ├── __init__.py
│   │   └── schemas.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── limits.py
│   │   ├── logging.py
│   │   ├── request_limits.py
│   │   ├── security.py
│   │   └── tracing.py
│   ├── data/
│   │   ├── __init__.py
│   │   └── contracts.py
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── errors.py
│   │   ├── gateway.py
│   │   ├── langchain_adapter.py
│   │   ├── registry.py
│   │   └── schemas.py
│   ├── retrieval/
│   │   ├── __init__.py
│   │   └── search.py
│   ├── workers/
│   │   ├── __init__.py
│   │   ├── celery_app.py
│   │   └── tasks.py
│   ├── __init__.py
│   └── main.py
├── db/
│   ├── __init__.py
│   ├── bootstrap.py
│   ├── create_demo_user.py
│   ├── create_user.py
│   ├── models.py
│   ├── seed.py
│   ├── seeding.py
│   └── session.py
├── ingest/
│   ├── __init__.py
│   ├── chunking.py
│   ├── indexer.py
│   └── runbooks.py
├── migrations/
│   ├── versions/
│   │   ├── 1214c46d450a_scoped_telemetry_and_searchable_runbooks.py
│   │   ├── 2c1b5d456924_shared_request_quotas_and_request_.py
│   │   ├── 714dbef03bd9_foundation_users_sessions_.py
│   │   ├── 7d3b81a27237_agent_scope_evidence_model_calls_and_.py
│   │   └── d8a916567dbd_durable_messages_approvals_actions_.py
│   ├── env.py
│   └── script.py.mako
├── scripts/
│   ├── __init__.py
│   └── init_env.py
├── tests/
│   ├── fixtures/
│   │   └── expected_diagnoses.json
│   ├── live/
│   │   ├── __init__.py
│   │   ├── agent.py
│   │   ├── langsmith.py
│   │   ├── llm.py
│   │   └── trace_verification.py
│   ├── runners/
│   │   ├── __init__.py
│   │   ├── fresh_stack.py
│   │   ├── migrations.py
│   │   └── postgres.py
│   ├── smoke/
│   │   ├── __init__.py
│   │   ├── api.py
│   │   ├── data.py
│   │   └── workflow.py
│   ├── support/
│   │   ├── __init__.py
│   │   └── browser_fixture.py
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_agent.py
│   ├── test_controls_streaming.py
│   ├── test_data_tools.py
│   ├── test_delivery.py
│   ├── test_foundation.py
│   ├── test_gateway.py
│   ├── test_production.py
│   ├── test_recovery.py
│   └── test_scenario_evaluations.py
├── alembic.ini
├── Dockerfile
├── pyproject.toml
├── README.md
└── uv.lock
```
