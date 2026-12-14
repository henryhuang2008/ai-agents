# Local checkout service and scenario data

Run the complete assistant through `scripts/run_investigation.py`. It starts the local service, investigates it with DeepSeek, persists memory/checkpoints, and stops the service automatically. There is one investigation entry point.

Fixed JSON inputs ship inside the Python package:

```text
src/context_engineering/data/incident_scenarios/
    leaky.json
    healthy.json
```

Set `SCENARIO="leaky"` or `SCENARIO="healthy"` in the investigation script. The application reads these settings with `importlib.resources`; callers do not construct source-tree paths. Python packaging includes both JSON files. Root `data/` is reserved for generated receipts, evidence, releases, and evaluation results.

The implementation is `src/context_engineering/investigation/service.py`. It exposes a loopback HTTP checkout API backed by a bounded pool of real in-memory SQLite connections. This is a controlled local incident, not a production service or a PostgreSQL-specific failure.

| Scenario | Behavior |
| --- | --- |
| `leaky` | Two connections are retained after use. Three warm-up requests produce two successes followed by HTTP 503 and `POOL_TIMEOUT`. |
| `healthy` | Connections are returned after use. The same three requests succeed and leave both connections available. |

| Endpoint | Behavior |
| --- | --- |
| `POST /checkout` | Used by application warm-up to exercise connection handling |
| `GET /diagnostics/configuration` | Read database/pool configuration |
| `GET /diagnostics/connections` | Read occupancy and request/timeout counters |
| `GET /diagnostics/logs` | Read the bounded diagnostic log |

The agent gets only the three read-only diagnostic tools. It cannot trigger checkout, change scenarios, execute arbitrary SQL, or restart services. PostgreSQL separately stores history, checkpoints, and long-term memory.

On resume, the runner uses the scenario snapshot from the saved receipt. Editing the bundled JSON or changing `SCENARIO` does not silently change an existing task.
