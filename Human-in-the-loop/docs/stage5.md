# Stage 5: Recovery and MVP acceptance

The MVP now has a recovery inspection path and durable action safeguards.
`RecoveryService.snapshot()` reports pending reviews and pending/running
continuations at startup; the same information is available at `GET /recovery`.

Continuation IDs are durable action identifiers. SQLite transactions allow only
one process to change a pending continuation to `running`, and subsequent
claimers receive the existing status without incrementing the attempt count.
Approved actions still require the exact saved proposal version and payload.

Simulated delivery is stored with a unique action ID, so a restart or replay
returns the original result instead of creating another delivery. Framework and
script progress are persisted separately from terminal or process memory.

## Failure and restart handling

Provider, tool, script, and delivery failures are saved against the workflow
and continuation before the error is surfaced. Pending approvals remain
reviewable after restart. Approved continuations that have not completed appear
in the recovery snapshot and can be resumed by their framework or script
adapter.

The MVP does not enable real external delivery. If a future external service
returns an uncertain outcome, the action must be marked uncertain and held for
manual reconciliation rather than retried automatically.

## Local operations

```text
python -m hitl.main support "Check the status of order ORDER-123"
python -m pytest -q
```

Back up the SQLite file named by `DATABASE_URL` while the server is stopped.
For a fresh local demonstration, stop the server, remove that specific
database file and its `-wal`/`-shm` companions if present, then start again.
Never delete a repository or runtime directory recursively.
