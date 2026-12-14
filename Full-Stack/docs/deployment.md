# Deployment and operating assumptions

The default Compose stack is a local development environment. The project also supplies a compiled frontend image and production configuration overlay. No cloud hosting, public DNS, TLS certificate, external monitoring integration, or live infrastructure action is provisioned by this project.

## Static frontend

Build and run the compiled frontend with the regular backend:

```powershell
docker compose -f compose.yaml -f compose.static.yaml up -d --build --wait
```

Compose 2.24.4 or newer is required for list overrides. The static image uses a Node build stage and a non-root Nginx runtime on internal port 8080, published on the normal frontend port. It contains built assets rather than the source/test tree. Nginx supplies SPA routing, a content-security policy, immutable caching for hashed assets, index revalidation, request-body limits, and an unbuffered `/api` proxy for SSE. The regular stack can be restored with `docker compose up -d --build`.

The fresh-environment browser rehearsal exercises this static image with a development backend on isolated loopback ports. That verifies static delivery, proxying, cookies/CSRF, and event streaming; it does not establish an internet-scale load or an external TLS deployment.

## Production configuration

Create a separate private env file for the intended deployment and provide a random application secret, PostgreSQL/Redis credentials, the public HTTPS `FRONTEND_ORIGIN`, and any enabled provider keys. Keep keys in backend configuration or a secret manager, never `VITE_*` variables. Match the LangSmith endpoint to the key's region; APAC uses `https://apac.api.smith.langchain.com`.

After configuring an HTTPS ingress, layer the production settings:

```powershell
$env:APP_ENV_FILE = 'C:\private\incident-production.env'
docker compose --env-file $env:APP_ENV_FILE -f compose.yaml -f compose.static.yaml -f compose.production.yaml up -d --build --wait
```

The overlay sets `APP_ENV=production`, enables secure cookies, and removes host-published database/Redis ports. Settings reject an HTTP frontend origin, insecure production cookies, SQLite production storage, and the example application-secret placeholder. Publish only the intended ingress; the supplied application ports remain bound to loopback for a host ingress or tunnel.

Terminate TLS at a trusted ingress and preserve the browser's Origin header. Configure Uvicorn's `FORWARDED_ALLOW_IPS` for the actual trusted proxy addresses when resolving client IPs for login quotas. The built-in Nginx proxy overwrites the forwarded-client header with its resolved peer address; deployments with an additional ingress should configure trusted real-IP resolution there. These are topology-specific settings, not a claim that every public proxy chain is preconfigured.

Bootstrap applies application migrations and initializes SDK checkpoint tables. It deliberately skips demo-user creation outside development. Provision an account explicitly:

```powershell
docker compose --env-file $env:APP_ENV_FILE -f compose.yaml -f compose.static.yaml -f compose.production.yaml exec api python -m db.create_user --email operator@example.com
```

The command prompts for a 12–256-character password and confirmation, stores an Argon2 hash, and refuses to change an existing account. `--password-stdin` supports a trusted secret-management pipeline without placing a password in process arguments. There is no public registration or password-reset service in this MVP.

## Limits and diagnostics

| Setting | Default |
| --- | --- |
| `MAX_REQUEST_BYTES` | 65536 bytes; static proxy also caps requests at 64 KiB |
| `LOGIN_REQUESTS_PER_MINUTE` | 30 per resolved client IP |
| `INVESTIGATIONS_PER_MINUTE` | 10 per user |
| `MAX_ACTIVE_INVESTIGATIONS` | New runs admitted only below 3 queued/running runs per user |
| `AGENT_MAX_STEPS` / `AGENT_MAX_TOOL_CALLS` | 12 / 20 |
| `AGENT_RUN_TIMEOUT_SECONDS` | 300; human approval wait excluded from resume budget |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | 60 / 2 |

The API returns 413 for oversized bodies and 429 with `Retry-After` for quotas. Quotas use atomic PostgreSQL counters shared by API processes; actor keys are HMAC hashes and expired quota/session rows are cleaned during use. Body reads have a 10-second budget. Query results, telemetry windows, tool responses, model output, and history pages are bounded. Ingress connection limits, overall concurrency sizing, and workload-specific load testing remain deployment responsibilities.

Use `/api/health/live` for process liveness and `/api/health/ready` for PostgreSQL/Redis connectivity. Readiness does not assert provider availability or successful worker processing; use the worker smoke path for that. Operate one scheduler per deployment. The outbox repairs stale active handoffs, and advisory locks prevent overlapping execution of the same run.

Correlate `X-Request-ID` with the investigation's `request_id`, investigation UUID, model-call UUID/attempt, and optional LangSmith trace. Application logs include safe identifiers, durations, usage counters, and error codes. Unknown model cost remains null. Traces discard payloads, streamed token events, serialized closures, raw exception text, and unapproved metadata. Export failure cannot authorize an action or turn successful work into a failed investigation.

## Backups, upgrades, and recovery

Back up the entire PostgreSQL database, including application and `agent_checkpoints` schemas, using encrypted database tooling appropriate to the host. Preserve source runbooks/scenario files independently. Redis is the task transport; durable state, approval decisions, and idempotency records are in PostgreSQL. Rehearse restore procedures for the target platform before relying on production recovery guarantees.

Apply versioned migrations before starting updated API/workers. Test upgrades with `tests.runners.migrations`; it runs only in generated verification schemas. Pin dependencies with the supplied lockfiles and verify changes to the gateway, model capabilities, and checkpoint SDK together. Avoid mixing worker versions that disagree about graph node names or approval semantics during an upgrade.

Provider access is centralized through the registry/gateway. Only the tested DeepSeek chat model is enabled. Adding OpenAI or another provider requires registration, credentials, contract/capability tests, and an opt-in live check; there is no automatic cross-provider fallback. Runbook retrieval currently uses full-text search; embeddings/hybrid retrieval, real telemetry adapters, notifications, account federation, and cloud scaling remain separate extensions.
