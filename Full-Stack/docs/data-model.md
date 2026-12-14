# Operational Data and Runbook Ingestion

Operational evidence is supplied through four scoped backend read tools and consumed by the checkpointed agent. The UI displays saved evidence and read-only runbook excerpts. Source maintenance uses seed/ingest scripts; no document upload or telemetry-entry admin UI is needed.

## Load and inspect

From the project root with Docker running:

```powershell
docker compose exec api python -m db.seed --all
docker compose exec api python -m ingest.runbooks --source /workspace/data/runbooks
```

Or from `backend/`, using the host connection settings in `.env`:

```powershell
uv run python -m db.seed --all
uv run python -m ingest.runbooks --source ../data/runbooks
uv run python -m tests.smoke.data
```

The data smoke check invokes all four tools, validates serialized responses, and prints source counts. It does not call an LLM. Initial contents: 3 datasets, 2 shared services, 9 deployments, 19 logs, 82 metric samples, 3 runbooks, and 11 runbook chunks.

## Storage and scope

| Table | Purpose and identity |
| --- | --- |
| datasets | Demo scope UUID, slug, display title, available time range, source hash, seed timestamp |
| services | Shared service UUID, unique name, description, owner team |
| deployments | Dataset/service/environment, source key, version history, commit, change/configuration details, timestamp/status |
| application_logs | Dataset/service/environment, source key, event timestamp, severity, message, error/request/trace IDs, optional deployment reference, attributes |
| metric_samples | Dataset/service/environment, source key, metric name, measurement start/duration, value/unit, series labels |
| runbooks | Collection, stable source ID, relative path, title, content, hash, ingestion timestamp |
| runbook_chunks | Stable chunk ID, runbook ID, ordinal, section heading, bounded content, search text |
| runbook_services | Service-specific runbook applicability; no rows means shared guidance |
| runbook_tags | Tags used to filter retrieved guidance |

All telemetry queries constrain dataset, service, environment, and time. Dataset context is supplied by trusted backend code, not accepted in the model's query arguments. Scenario slugs and expected diagnoses are not returned as telemetry evidence. Services are shared definitions; telemetry is isolated per dataset. Shared service metadata conflicts are rejected rather than silently modifying other scenarios.

Each telemetry type has a unique `(dataset_id, source_key)`. Deployment/log/metric indexes begin with scope columns and include query time (plus metric name for metrics). Composite foreign keys ensure a log's optional deployment belongs to the same dataset, service, and environment. Timestamps are timezone-aware in PostgreSQL.

Evidence references use deterministic dataset IDs and source keys, so seeded references survive repeat seeding/reset even when log/metric database identity values change. Runbook citations include document/chunk IDs and the full source hash to distinguish revisions. Future saved investigations must capture excerpts to preserve historical evidence after source updates.

## Scenario source files

Each `data/scenarios/<scenario>/scenario.json` contains:

```json
{
  "schema_version": 1,
  "slug": "faulty-deployment",
  "title": "Checkout error spike",
  "time_range": {
    "start": "2026-12-03T07:00:00Z",
    "end": "2026-12-04T07:00:00Z"
  },
  "services": [],
  "deployments": [],
  "logs": [],
  "metrics": []
}
```

This illustrates the envelope; real files must declare at least one service and validated records. Typed schemas live in `backend/app/data/contracts.py`. Validation rejects unknown fields, duplicate source keys, undeclared services, broken deployment references, duplicate metric series/windows, invalid timestamps, non-finite values, and incorrect units.

The incident query window for all three demos is **2026-12-04 05:55–06:15 UTC**, or **13:55–14:15 Asia/Shanghai**. The broader source window includes the previous checkout deployment for scenarios with no recent release. Staging deployments and payment-service records intentionally test filters; they must not appear in checkout production results.

Repeat seeding skips an unchanged dataset. If source content changes, request replacement explicitly:

```powershell
uv run python -m db.seed --scenario faulty-deployment --reset
```

Reset replaces only the selected demo dataset's deployments, logs, and metrics in a transaction. It preserves other datasets, services, runbooks, accounts, and investigations. Demo seeding is enabled only in development configuration. Expected diagnoses live solely in `backend/tests/fixtures/expected_diagnoses.json`; they are excluded from backend Docker images and never ingested.

## Runbook authoring and indexing

Use UTF-8 Markdown with TOML front matter between `+++` delimiters. This uses Python's standard TOML parser, with no additional parser dependency:

```markdown
+++
id = "database-connection-exhaustion"
title = "Database connection exhaustion"
services = ["checkout-api"]
tags = ["database", "connections", "timeouts"]
+++

# Database connection exhaustion

## Symptoms
Connection timeouts and rising checkout errors.

## Investigation
Compare deployment changes, logs, and observed connection metrics.
```

Keep `id` stable when editing or moving a document. `services = []` marks shared guidance; named services must exist in the registry, so seed services before ingesting the example runbooks. Collections default to `company` and are a backend-controlled scope, not an end-user tool parameter.

Ingestion behavior:

- Normalize line endings and hash the entire source, including metadata.
- Split by heading paths, preserving headings inside fenced examples as text. Chunks are limited to 1,600 characters, 128 chunks per document, and 128 KB per file.
- Store document metadata, content, chunks, service mappings, and tags in PostgreSQL.
- Skip unchanged files; replace changed document chunks and mappings within a savepoint. A malformed or unknown-service update preserves its previous index.
- Report created, updated, unchanged, removed, and file-specific errors. Exit nonzero if any file fails; valid documents can still be indexed.
- Reject duplicate metadata IDs before changing any documents in that batch.
- Preserve missing documents by default. `--prune` removes them only within the selected collection after an error-free scan. Empty/missing source directories refuse reconciliation.

```powershell
uv run python -m ingest.runbooks --source ../data/runbooks --collection company --prune
```

The CLI is for trusted maintainers and should not run concurrently for the same collection. Compose mounts `data/` read-only; edit files on the host, then rerun ingestion. There is no runbook-upload API, editor, or admin screen.

## Read-only tool interfaces

Backend code creates the scope and passes validated arguments:

```python
from app.agent.tools.common import ToolContext
from app.agent.tools.deployments import list_deployments
from app.data.contracts import DeploymentQuery
from db.seeding import dataset_id
from db.session import SessionLocal

with SessionLocal() as db:
    context = ToolContext(db=db, dataset_id=dataset_id("faulty-deployment"))
    result = list_deployments(context, DeploymentQuery.model_validate({
        "service": "checkout-api",
        "environment": "production",
        "time_range": {
            "start": "2026-12-04T05:55:00Z",
            "end": "2026-12-04T06:15:00Z",
        },
        "limit": 20,
    }))
    print(result.model_dump_json())
```

| Tool | Input/output behavior |
| --- | --- |
| list_deployments | Newest first; service, environment, and half-open time range; at most 50 records |
| search_logs | Same filters plus optional severity and literal case-insensitive message/error/request/trace search; at most 50 records |
| get_service_health | Observed per-metric/per-label summaries and explicitly missing metrics; refuses more than 5,000 scanned samples or 32 output series |
| search_runbooks | Keywords, service applicability, all requested tags, backend-selected collection; ranked chunks, at most 10 results |

Time ranges are normalized to UTC, require offsets, use `[start, end)`, and cannot exceed 24 hours. Record and chunk lists report truncation. Log searches escape SQL wildcards and bind input. Responses include bounded evidence text and stable references. Unknown dataset/service selections return explicit input errors; no results do not imply healthy operation.

PostgreSQL retrieval uses English `plainto_tsquery`, ranked with `ts_rank_cd`, and a GIN index over the same `to_tsvector` expression. Search terms combine as keywords, not arbitrary query operators. SQLite fixtures use a lexical fallback; PostgreSQL-specific semantics are verified separately. Embeddings and pgvector remain deferred pending retrieval evaluation.

## Metric contracts

| Metric | Unit | Meaning |
| --- | --- | --- |
| http_error_ratio | ratio | Fraction of failed HTTP requests in the sample window, between 0 and 1 |
| http_request_duration_p95 | ms | Request latency p95 for that sample window |
| http_request_rate | requests/second | Observed request rate in the sample window |
| db_connections_active | count | Observed active connections |
| db_connections_max | count | Configured connection maximum |
| db_query_duration_p95 | ms | Database query latency p95 for that sample window |

Only measurement windows fully inside the requested range contribute to health summaries. Each metric/label series reports sample count, first/latest observations, minimum/maximum observations, and evidence references. Different labels are never merged. No overall p95, average of percentiles, or aggregate error ratio is fabricated. Gaps and missing metrics are explicitly unknown.

## Verification

From `backend/`:

```powershell
uv run pytest -q
uv run python -m tests.runners.postgres
uv run python -m tests.smoke.data
uv run alembic check
```

The PostgreSQL test runner uses unique generated schemas and removes only those test schemas afterward. It does not reset public demo data. Checks include source isolation, database foreign keys, seed/reset behavior, stable references, bounded queries, metric windows/labels, keyword retrieval, malformed updates, pruning, and ingestion repeatability.

## Application lifecycle records

```mermaid
erDiagram
    users ||--o{ user_sessions : authenticates
    users ||--o{ investigations : owns
    investigations ||--o{ investigation_messages : saves
    investigations ||--o{ investigation_events : orders
    investigations ||--o| task_outbox : dispatches
    investigations ||--o{ evidence_items : snapshots
    investigations ||--o{ tool_executions : caches
    investigations ||--o{ model_calls : accounts
    investigations ||--o{ approvals : proposes
    approvals ||--o| action_executions : authorizes
    investigations ||--o| escalations : records
```

| Table | Important fields and constraints |
| --- | --- |
| `investigations` | Owner, parent link, prompt, mode/status, dataset/service/environment/window, saved provider/model/endpoint/limits, start/deadline, report/result/error, request UUID, latest trace UUID |
| `investigation_messages` | User/assistant role, content, streaming/complete/interrupted status; unique logical message key per run |
| `investigation_events` | Sequence, logical replay key, type, JSON payload, schema version, timestamp; unique sequence and key per run |
| `task_outbox` | One run entry, published marker, creation time; rearmed by approval decisions and stale-handoff repair |
| `evidence_items` | Exact reference, source type, immutable-at-retrieval snapshot; unique reference per run |
| `tool_executions` | Logical call, request hash, normalized cached result and success flag |
| `model_calls` | Logical call/attempt, request hash, provider/model, normalized response, safe error, token usage, duration, nullable cost |
| `approvals` | Exact action parameters, evidence references, proposal hash, pending/approved/rejected/cancelled/superseded status, owner decision/note/time |
| `action_executions` | Unique approval ID, approved hash/parameters, simulated result and generated verification; no observed-telemetry mutation |
| `escalations` | One in-app escalation per run with reason, suggested service-owner team, and evidence references |
| `request_quotas` | HMAC actor/window key, atomic count, expiry; shared across API instances without storing raw IP addresses |

The application migrations preserve existing investigations and backfill their initial messages. SDK-managed LangGraph checkpoint tables live separately in `agent_checkpoints`; bootstrap initializes them. A full backup/restore includes both schemas. User session tokens are stored as HMAC hashes and passwords as Argon2 hashes. Unknown model cost is null, not zero.

See [streaming-and-controls.md](streaming-and-controls.md) for state transitions and [architecture.md](architecture.md) for transaction boundaries and recovery behavior.
