# Stage 5 SQL validation and execution

Stage 5 validates a Stage 4 proposal against the current catalog and runs it as the authorized PostgreSQL analyst. The local settings allow a three-second query budget, a 500 ms lock wait, 200 result rows, and 1 MiB of compact JSON result data.

## Run a question or proposal

Run from the project root after the [Stage 1 database](stage-1-setup.md) is loaded and the [Stage 2 catalog](stage-2-catalog.md) is published.

```powershell
uv run --locked python -m text_to_sql.execution --profile sales --catalog-only --question "Show delivered item sales by purchase month for January through June 2018." --max-rows 2
```

The explicit catalog-only option uses approved live catalog metadata while Bailian configuration is pending. Omit it after preparing the profile's Stage 3 index. To execute a [Stage 4 proposal](stage-4-generation.md) you already reviewed, pass `--proposal path/to/proposal.json`. Use `--proposal -` to read JSON from standard input. The local profile comes from the operator. A later application must resolve the profile from authenticated identity.

## Execution controls

- The PostgreSQL policy limits queries to approved reporting views, explicit columns, permitted expressions and aggregate functions, and non-recursive CTEs. It resolves aliases and columns, matches parsed relations with declared references, and validates positional parameter casts. It refuses unsupported clauses and operations before sending the compiled query.
- A fresh connection uses the configured analyst login in a read-only transaction with a controlled search path. The runner checks the session identity and live schema and privileges. PostgreSQL enforces the analyst's grants again when executing the query.
- Transaction-scoped admission locks allow four active queries across the database and one per analyst login in the local pilot. Fresh connections keep role and session state isolated. Transaction end releases the admission locks.
- PostgreSQL receives typed values separately through the driver's native positional binding. The server-side cursor fetches rows from the original ordered result and stops at the row or byte budget. The runner supports cancellation and keeps a shared time budget across cursor fetches.
- The pilot uses runtime limits. Optional plan inspection is deferred.

A successful response includes ordered `columns`, positional `rows`, and a `truncated` flag with a reason when applicable. The byte budget covers the compact JSON object containing columns and rows. Numeric decimals serialize as strings to preserve precision. An empty result is a successful response. Denials, timeouts, cancellation, and connection errors return sanitized statuses.

## Verify locally

```powershell
$env:OLIST_EXECUTION_INTEGRATION = '1'
uv run --locked python -m unittest discover -s tests/integration -p test_stage5_execution.py -v
```

The checks cover policy denials, native bindings, row and byte caps, separate roles and sessions, concurrency limits, timeouts, and cancellation of a backend waiting on a test-only lock. The lock is released by ending the fixture transaction. A live DeepSeek-to-PostgreSQL smoke test returned two monthly sales rows and correctly reported row-limit truncation.
