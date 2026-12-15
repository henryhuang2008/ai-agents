# Stages 6–8 query service

## Bounded recovery

API queries and the evaluation runner use the same recovery workflow. The initial proposal and every revision pass through the Stage 5 validator and restricted PostgreSQL executor. The default allows one repair. Set `TEXTSQL_MAX_REPAIRS` to zero, one, or two. The workflow begins with a 30-second deadline and permits at most seven provider attempts. Provider calls share the remaining time and run with transport retries disabled.

Only malformed proposals, database reference failures, and insufficient grounding are eligible for recovery. A retry receives a fixed correction message, the original question, and an expanded selection from the intersection of initial and current permissions. Policy denials, provider errors, timeouts, and empty successful results end the attempt. Known ambiguity returns a clarification prompt.

## Local authenticated API

Set distinct random values of at least 24 characters for the roles you enable in the ignored local `.env`. Use `TEXTSQL_SALES_TOKEN`, `TEXTSQL_DELIVERY_TOKEN`, and `TEXTSQL_ADMIN_TOKEN`. Analyst identity comes from the bearer credential. The administrator can inspect operational counts and refresh the catalog.

Set `TEXTSQL_CATALOG_ONLY=1` for the tested local pilot if Bailian is still being configured. Use `0` after the live provider checks and index preparation pass.

```powershell
uv sync --locked
uv run --locked uvicorn text_to_sql.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

| Method and path | Access and request |
| --- | --- |
| `GET /health` | Local liveness. |
| `GET /catalog/status` | Any configured identity. Returns catalog version, age, and refresh state. |
| `POST /query` | Analyst. JSON fields `question` and optional `include_sql`. |
| `POST /clarifications` | Original analyst. JSON fields `clarification_id`, `answer`, and optional `include_sql`. |
| `POST /catalog/refresh` | Administrator. Refreshes the catalog and, in retrieval mode, prepares compatible indexes. |
| `GET /metrics` | Administrator. Returns retained counts by action and outcome. |

Send `Authorization: Bearer <token>` on authenticated routes. Clarification IDs are single-use, scoped to the analyst, and expire after ten minutes. Run this local pilot as one API process because clarification state is in memory.

Success includes bounded results, truncation, and a short explanation derived from returned rows. SQL appears only when requested on successful queries. The SQLite audit at `reports/api-audit.sqlite3` stores request IDs, outcome and repair counts, catalog/model/index identity, latency, result size, and token usage. Its schema excludes question text, SQL, parameters, result values, and credentials. Records are pruned on writes over the configured retention window, seven days by default. Keep the reports directory under the service account's private filesystem permissions for a shared deployment. In the local pilot the directory inherits Windows permissions for the operator, administrators, SYSTEM, and the Codex sandbox group.

## Refresh and schema changes

After running local migrations, use one of these commands for the active mode.

```powershell
uv run --locked python -m text_to_sql.catalog refresh
uv run --locked python -m text_to_sql.catalog refresh --with-indexes
```

Use the first command for catalog-only mode and the indexed command for retrieval mode. The local database bootstrap also supports `bootstrap --refresh-catalog` for a post-commit structural refresh. The API checks every 300 seconds by default. Set `TEXTSQL_REFRESH_SECONDS` to change the interval or to zero for manual operation.

New data remains private until its reporting view and exposed columns are approved in the catalog policy and granted to the PostgreSQL analyst login. Edit the business definitions and explicit join metadata when a reporting object is renamed. With indexed refresh, all profile indexes are prepared before the active catalog file is replaced. Failed preparation leaves the previous active snapshot in place. Live permission and schema checks still apply to it. A changed embedding configuration requires rebuilding indexes before publication.

The synthetic `seller_targets` fixture lives at `migrations/fixtures/synthetic_seller_targets.sql`. The integration check creates it in a disposable schema, discovers it before approval, then grants access to an approved reporting view and verifies retrieval and execution. It tests index publication under concurrent queries, index build failure, configuration changes, stale proposals, revocation, and DDL changes. The fixture is removed after the test.

## Operating procedures

- Refresh after catalog or model changes, and inspect catalog status if a query reports stale metadata or an unavailable index.
- For a model rollback, restore the previous approved environment configuration and republish compatible indexes against the live schema. A failed refresh already preserves the last active snapshot.
- Diagnose failures using the API request ID and redacted audit event. Check provider and database configuration locally.
- Use Ctrl+C to cancel an active local execution command. API execution enforces its timeout and cancels a database request when the workflow deadline is reached.
