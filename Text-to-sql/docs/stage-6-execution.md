# Stage 6 — SQL validation and restricted execution

`online/validation/policy.py` uses SQLGlot's PostgreSQL parser and qualifier to validate a single read query, selected physical relations, column scopes, non-recursive CTEs, explicit parameter casts, supported expressions, and approved join keys. Only an explicit allowlist of read expressions and aggregate functions is admitted. Write operations, multiple statements, `SELECT INTO`, locking clauses, system-catalog access, unsupported functions, recursive CTEs, and undeclared relations are denied. CTEs can express single-source reporting subqueries. Direct joins between reporting objects require a reviewed relationship and its exact key equalities.

The policy also checks a deterministically identifiable item-sales case. A grouped, single delivered-sales measure requires the delivered-order cohort filter before aggregation. A proposal that relies only on an aggregate filter and could return extra empty month or category groups produces a repairable metric-scope outcome.

`online/execution/runner.py` pins the catalog version again, restricts the proposal to objects from its original authorized context, and opens a new connection for the selected PostgreSQL analyst. It verifies the actual database role, read-only transaction state, search path, non-privileged role flags, and object ownership constraints. Current PostgreSQL structural fingerprints and grants are checked in the same transaction before execution. PostgreSQL also enforces the actual privileges at query time.

| Control | Local pilot default |
| --- | --- |
| Statement deadline | 3 seconds |
| Lock wait | 500 milliseconds |
| Result bounds | 200 rows, 1 MiB serialized payload |
| Concurrent query limits | 4 database-wide, 1 per analyst login |
| Driver binding | psycopg native positional parameters with typed Python values |

The executor uses a server-side cursor and bounded fetching from the original query. It reports explicit row or byte truncation, preserves decimal values as strings, and returns successful empty queries. Timeouts, cancellation, policy denials, and execution failures use sanitized outcomes. The original SQL remains separate from its bound parameters.

The local PostgreSQL integration tests verify actual permitted reads and denied operations, typed date parameters, CTE and join policy, row and byte bounds, successful empty results, fresh-session identity, advisory-lock concurrency, statement/lock timeouts, and cancellation. The timeout fixture uses a temporary transaction locking a source table and releases it by rollback.
