# Project Build Checklist

Project: AI Incident Investigation Assistant.

Design reference: [Project plan](plan.md). This file tracks execution; `plan.md` defines architecture and scope. Update both if implementation changes an agreed design decision.

Status: Stages 1–7 complete for the documented demo MVP. Deferred integrations remain separately scoped. Check an item only when its work and relevant verification are complete.

## Agreed scope

- Python/FastAPI backend; React/TypeScript/Vite frontend.
- shadcn/ui, Tailwind CSS, and an OpenAI-inspired home page.
- PostgreSQL, Redis, and a Celery worker; LangGraph orchestration.
- LiteLLM-backed gateway with DeepSeek initially and extension points for other providers.
- Optional LangSmith tracing, with the key added locally later.
- Seeded deployments, logs, and metrics; simulated recovery actions only.
- Markdown runbooks ingested into PostgreSQL through a script; no document-upload or runbook-editing UI.
- REST APIs, durable SSE updates, evidence references, approval, cancellation, and escalation.

## Preparation completed

- [x] Save the architecture, project structure, schemas, and design decisions in `docs/plan.md`.
- [x] Record data-source notes, runbook ingestion, LLM gateway, and LangSmith requirements.
- [x] Create this staged build checklist.

## Stage overview

| Stage | Focus | Depends on | Status |
| --- | --- | --- | --- |
| 1 | Foundation and a thin vertical slice | Planning | Complete |
| 2 | Scenario data, runbook ingestion, and read tools | Stage 1 | Complete |
| 3 | LLM gateway, DeepSeek, LangGraph, and tracing | Stages 1–2 | Complete |
| 4 | Durable streaming and shadcn/ui experience | Stages 1–3 | Complete |
| 5 | Approval, simulated recovery, cancellation, and escalation | Stages 3–4 | Complete |
| 6 | Reliability, security, observability, and CI verification | Stages 1–5 | Complete |
| 7 | Documentation and reproducible demo delivery | Stages 1–6 | Complete |

Continue with the next pending stage. Verify each stage's completion criteria before marking it complete. Add focused checks alongside the feature that needs them; Stage 6 consolidates production verification rather than postponing all testing.

## Stage 1 — Foundation and thin vertical slice

Goal: establish the development environment and prove the browser/API/worker/database integration path.

- [x] Scaffold the backend and frontend directories following `plan.md`.
- [x] Select compatible dependency versions, create dependency lockfiles, and configure linting and type checks.
- [x] Initialize React, TypeScript, Vite, Tailwind CSS, shadcn/ui, and Lucide icons.
- [x] Create FastAPI startup, routing, configuration validation, structured errors, and logging.
- [x] Create `.env.example` with LLM, database, Redis, application, and optional LangSmith settings; exclude `.env` and secrets from Git.
- [x] Create local `.env` with blank provider keys and tracing disabled; leave credentials for the user to populate later.
- [x] Configure Docker Compose for PostgreSQL, Redis, the API, worker, and frontend, including health checks.
- [x] Document host-versus-container connection settings and PowerShell development commands.
- [x] Set up SQLAlchemy and Alembic, with initial user, investigation, and event persistence.
- [x] Establish authentication, ownership checks, and a demo-user setup path before exposing saved investigations.
- [x] Implement liveness/readiness endpoints and a basic authorized investigation creation/read path.
- [x] Prove a thin vertical slice: UI request → saved investigation → queued worker → persisted progress event → browser display, using a deterministic stub rather than an LLM.

Completion criteria:

- [x] A fresh local environment starts, migrations apply, and services report health.
- [x] A user can create and reopen an investigation, and another user cannot access it.
- [x] The worker's persisted event is visible in the frontend without provider credentials.
- [x] Missing or invalid configuration produces an understandable diagnostic without exposing secrets.

### Verification record — 2026-12-04

- Backend: 9 isolated API/workflow checks passed; Ruff lint/format and mypy passed.
- Frontend: ESLint and TypeScript/Vite production build passed.
- Browser: desktop and mobile Playwright flows passed against the Docker-served frontend, including sign-in, queued background work, saved events, refresh, history, sign-out, and layout overflow checks.
- Runtime: API, frontend, PostgreSQL, Redis, and worker reported healthy; the scheduler was running and the migration bootstrap exited successfully.
- Database: initial migration applied; `alembic check` reported no schema drift.
- Integration: authenticated smoke check passed through API → PostgreSQL outbox → Redis → worker → saved result/events.
- Local configuration: application secret generated; provider keys blank; LangSmith tracing disabled. No live model or tracing service was called.
- Development guide and README include Docker, PowerShell, host/container connection settings, and check commands.

The running local workspace is available at `http://localhost:5173/`. Stage 1 uses polling and a deterministic response; model investigation, scenario tools, and SSE remain later-stage work. The backend test runner currently emits an upstream Starlette/httpx deprecation warning; all assertions pass.

## Stage 2 — Scenario data, runbooks, and read tools

Goal: provide coherent, independently verifiable evidence for investigations.

- [x] Add service, deployment, application-log, and metric models and migrations with dataset scoping, time indexes, constraints, and timezone-aware timestamps.
- [x] Define consistent metric names, units, measurement windows, and aggregation behavior.
- [x] Create the faulty-deployment, database-slowdown, and insufficient-evidence scenario files.
- [x] Implement a repeatable seed/reset command limited to the selected demo dataset.
- [x] Add the sample Markdown runbooks described in the plan.
- [x] Add `runbooks` and `runbook_chunks` tables with PostgreSQL full-text search indexes.
- [x] Implement `python -m ingest.runbooks --source ../data/runbooks` from `backend/`.
- [x] Implement source identifiers, hashes, unchanged-file skipping, transactional chunk replacement, ingestion diagnostics, and explicit deletion reconciliation.
- [x] Implement typed `list_deployments`, `search_logs`, `get_service_health`, and `search_runbooks` tool interfaces.
- [x] Enforce service, environment, time range, dataset scope, result limits, and stable evidence references in tool queries.
- [x] Keep expected diagnoses in isolated test fixtures outside agent-accessible data.
- [x] Verify scenario isolation, query filtering, metric summaries, ingestion reruns, changed/deleted files, malformed-file reporting, and runbook retrieval.

Completion criteria:

- [x] All three scenarios can be loaded and queried reproducibly without mixing their evidence.
- [x] Re-ingesting unchanged runbooks creates no duplicate documents or chunks.
- [x] Read tools return bounded evidence with source references, without requiring an LLM key.
- [x] No telemetry-entry admin page or runbook-upload UI is introduced.

### Verification record — 2026-12-04

- Loaded 3 isolated datasets, 2 shared services, 9 deployments, 19 logs, and 82 metric samples.
- Ingested 3 Markdown runbooks into 11 bounded, heading-based chunks with PostgreSQL GIN full-text indexing.
- Repeat seeding and ingestion both reported unchanged content; no duplicate records or chunks were added.
- Implemented four typed read-only tools with backend-owned dataset/collection context, service/environment/time filters, bounded responses, and stable evidence references.
- Passed all 26 backend checks on SQLite and again in isolated PostgreSQL schemas, including existing Stage 1 checks. PostgreSQL checks cover actual ranking/filtering, constraints, savepoint rollback, and scoped reset/pruning behavior.
- Ruff lint/format and mypy passed; migration applied and `alembic check` reported no drift.
- Rebuilt and restarted backend containers; the runtime data smoke check exercised all four tools for all three scenarios without model calls.
- Existing authenticated API → database → Redis → worker flow still passes after restart.
- Confirmed expected diagnoses are absent from the backend runtime image. They remain only in test fixtures.
- Added `docs/data-model.md`, updated run instructions, and mounted `data/` read-only for file-based maintenance. No upload/admin UI was added.

The frontend still displays the Stage 1 deterministic worker response. Stage 3 will bind investigation scope and connect the agent to these tools. No model or tracing service was called, and local credentials were left unchanged.

## Stage 3 — LLM gateway, agent, and optional tracing

Goal: investigate seeded incidents through a provider-independent model boundary.

- [x] Implement typed asynchronous gateway completion/streaming interfaces backed by LiteLLM.
- [x] Create the provider/model registry and configuration validation, with DeepSeek as the default and other providers disabled until configured and verified.
- [x] Build the LangChain-compatible model adapter used by LangGraph; preserve tool-call identifiers and assemble streamed tool arguments.
- [x] Normalize text, tool calls, finish reasons, usage, and errors into application contracts.
- [x] Centralize request timeouts and retry budgets; prevent retry multiplication across SDK, gateway, graph, and worker.
- [x] Record provider/model selection per run and preserve it across checkpoint resumes.
- [x] Add model-call records and correlate calls with investigations and attempts.
- [x] Implement LangGraph state, evidence gathering, evidence assessment, findings, and recommendation nodes.
- [x] Persist the investigation's selected dataset, service, environment, and time range; create tool context from validated backend run configuration.
- [x] Configure PostgreSQL-backed checkpoints and execution limits; keep action execution disabled until Stage 5.
- [x] Require evidence-backed findings and concise explanations of uncertainty; exclude private reasoning fields from product output.
- [x] Add LangSmith setup in `core/tracing.py`, with callback propagation, selective sanitized payloads, trace correlation, and no duplicate model spans.
- [x] Verify gateway contracts and graph behavior using deterministic model fixtures.
- [x] When the user adds the DeepSeek key locally, run an opt-in live check for streaming, tool calling, structured responses, and a seeded investigation.
- [x] When the user adds the LangSmith key and enables tracing, run an opt-in trace check; otherwise leave tracing disabled and record live verification as pending.

Completion criteria:

- [x] A live DeepSeek investigation reaches a supported diagnosis using actual read-tool results.
- [x] Unsupported model capabilities and provider failures produce actionable errors.
- [x] The graph accesses models only through the gateway and does not execute recovery actions.
- [x] Tracing-disabled operation requires no LangSmith credentials; mocked tracing checks pass.
- [x] Live LangSmith verification is either passed or explicitly recorded as pending credentials; it does not block unrelated stages.

### Verification record — 2026-12-04

- Implemented the LiteLLM gateway, DeepSeek registry, LangChain adapter, fixed-scope LangGraph workflow, persistent evidence/model/tool records, PostgreSQL checkpoints, ownership lock, and execution budgets.
- All 53 isolated backend checks passed on SQLite and again in PostgreSQL schemas. Ruff lint/format and mypy passed. Checks include interrupted checkpoint resume, saved model selection, exact citations, out-of-scope tool requests, deadline/retry limits, and tracing failure isolation.
- Live DeepSeek checks passed for JSON responses and streamed tool calls. The API → outbox → worker path completed the faulty-deployment investigation with cited findings and a rollback proposal. No recovery action ran.
- Live insufficient-evidence checks produced low-confidence escalation. The database-slowdown case also produced a cited escalation report, distinguishing observed slow queries from an unproven database-side root cause.
- A database-slowdown response initially invented a reference for an empty deployment search; validation rejected it. Added an exact-reference allowlist and empty-search summary guidance. The subsequent live check passed; unknown citations remain a terminal safe failure, without automatic model repair retries.
- Corrected the local APAC LangSmith endpoint to `https://apac.api.smith.langchain.com`. Real graph/tool/model trace writes passed with inputs/outputs redacted and a shared trace root. Write verification does not require trace-reading permissions. Local tracing remains disabled unless explicitly enabled.
- Frontend lint/build and existing foundation desktop/mobile checks passed. Two additional opt-in browser checks verified the AI incident selector, completed live report, persisted activity, refresh, and desktop/mobile layout without new model calls.
- Added [agent-workflow.md](agent-workflow.md) and updated the README/development guide. The UI currently polls saved events; durable SSE and richer evidence views remain Stage 4.
- Rebuilt and restarted the final backend image. All services reported healthy, `alembic check` found no drift, and the authenticated API → PostgreSQL outbox → Redis → worker smoke check passed after restart without model calls.

## Stage 4 — Durable streaming and shadcn/ui experience

Goal: make investigations understandable and recoverable in the browser.

- [x] Implement durable event schemas, per-investigation ordering, schema versions, and an authenticated SSE endpoint.
- [x] Add event replay from the last received identifier, heartbeats, client deduplication, and reconnect behavior.
- [x] Make database-to-queue handoffs recoverable and prevent concurrent worker ownership of the same investigation.
- [x] Persist messages and evidence; paginate history and define follow-up message behavior during active runs.
- [x] Build the shared theme and application shell using shadcn/ui with neutral colors, generous spacing, and accessible focus states.
- [x] Build the OpenAI-inspired home page with a prominent composer, service/environment controls, suggested scenarios, and recent investigations.
- [x] Build the history page and investigation conversation with streamed responses.
- [x] Add the activity timeline, evidence panel, tool status, findings, and read-only runbook excerpts/citations.
- [x] Provide persistent inline loading, empty, disconnected, failed, and terminal states.
- [x] Adapt navigation and secondary panels to mobile using sheets, tabs, or drawers.
- [x] Verify browser refresh/reconnect, event ordering, desktop/mobile layouts, keyboard navigation, and accessible status announcements.

Completion criteria:

- [x] Users can follow streamed output, tool activity, and supporting evidence as an investigation runs.
- [x] Closing or refreshing the browser does not cancel the worker; reopening restores persisted progress.
- [x] Reconnect does not duplicate messages or timeline events.
- [x] Home, history, and investigation views work on desktop and mobile with keyboard-accessible controls.

### Verification record — 2026-12-04

- Added schema-versioned persisted SSE events with ordered sequence IDs, heartbeat comments, Last-Event-ID replay, terminal draining, owner/session checks, and released database connections between batches.
- Persisted user/assistant messages and public draft deltas from actual provider streaming. The UI labels drafts until full report validation; interrupted drafts remain visibly unvalidated. Private reasoning and raw tool arguments are excluded from the response stream.
- Added responsive report/activity/source panels, clickable evidence sheets and read-only runbook excerpts, source pagination, service/environment selectors, recent investigations, follow-ups, and connection/error/terminal states using the existing shadcn/ui design.
- Verified sequence replay and owner isolation in SQLite/PostgreSQL checks. Live DeepSeek generated 11 persisted draft chunks and a validated report; API readback verified SSE replay and the saved approval after service restart.
- Browser checks cover desktop/mobile layout, keyboard evidence opening and focus restoration, refresh, forced connection failure and reconnect, saved activity deduplication, and a progressive deterministic draft over the real SSE endpoint.
- UI simplification: removed the Foundation check mode toggle and made AI investigation the only home-page flow. Developer diagnostics remain in tests/ and are filtered out of normal history/recent lists; old diagnostic links show a developer notice.
- Updated the workflow/API guide at [streaming-and-controls.md](streaming-and-controls.md). The standard backend/frontend images built successfully; a final source refresh used the verified local image cache when registry metadata requests returned EOF. Runtime services report healthy.

## Stage 5 — Human control and simulated recovery

Goal: complete the investigation lifecycle with durable approval and explicit failure/escalation behavior.

- [x] Implement the approval, action-execution, and escalation models and APIs.
- [x] Define allowed transitions for queued, running, awaiting approval, completed, escalated, failed, and cancelled investigations.
- [x] Pause the graph with persisted approval state and resume from the correct checkpoint after a decision.
- [x] Bind approvals to exact action parameters and an authorized deciding user; reject stale, conflicting, or unauthorized decisions.
- [x] Require a fresh approval when a proposed action changes; rejection must not execute an action.
- [x] Implement simulated rollback and simulated post-action verification, clearly labeled in the UI and reports.
- [x] Prevent repeated execution through idempotency keys, transaction boundaries, and duplicate-task handling.
- [x] Build approval cards, approve/reject controls, cancellation, permitted retry controls, and escalation summaries.
- [x] Check cancellation between steps and reconcile cancellation/action races before claiming an action was prevented.
- [x] Store escalation reason, supporting evidence, and suggested team as an in-app record; do not send external notifications.
- [x] Record audit events for proposals, decisions, executions, verification, and escalation.
- [x] Verify restarts during approval pauses, approve/reject flows, duplicate approvals, duplicate task delivery, cancellation, and insufficient-evidence escalation.

Completion criteria:

- [x] No recovery action runs without valid approval, and duplicate requests cannot execute it twice.
- [x] Approval survives browser disconnects and worker restarts.
- [x] Cancellation and rejection have clear, accurate outcomes; escalation remains available when evidence is insufficient.
- [x] The full faulty-deployment demo ends with a simulated recovery report and audit trail.

### Verification record — 2026-12-04

- Added approval, simulated-action, escalation, and message records with migration/backfill. Implemented queued/running/awaiting-approval/completed/escalated/failed/cancelled transitions and owner/CSRF-protected APIs.
- Rollback proposals derive exact parameters from one retrieved deployment and bind them, together with evidence references, to a proposal hash. Stale, conflicting, tampered, and cancelled approvals are rejected; repeated matching decisions are idempotent.
- The graph pauses with a PostgreSQL-persisted LangGraph interrupt. Resuming an approved saved report requires no provider key and makes no new model call. Decisions and rearmed outbox work commit together. Approval resumes the checkpoint and records one simulated rollback plus generated verification measurements; rejection and insufficient evidence save in-app escalation records.
- Cancellation serializes with action execution and evidence/event saves, and is checked between steps and while consuming model streams. Late tool results cannot append activity after the cancellation event. If an action already committed, cancellation reports that fact. Tests cover both cancellation orders and restart between simulated execution and verification.
- Stale active outbox handoffs are republished after 45 seconds; broker errors preserve pending work. Checkpoint/tool/model caches and advisory ownership locks handle duplicate task delivery.
- All 66 backend checks passed on SQLite and PostgreSQL, including queue recovery, duplicate decisions/actions, stale approval, owner isolation, model-stream cancellation, and paused/resumed workflows. Ruff, formatting, mypy, frontend lint, and production build passed.
- All 12 desktop/mobile browser checks passed and exercised real API decisions, queue dispatch, checkpoint resume, simulated recovery, rejection, cancellation, escalation, and interrupted-draft UI with deterministic model fixtures; no provider calls were made by these fixtures. The opt-in fixture helper is excluded from runtime images.
- A live DeepSeek faulty-deployment run reached a cited rollback proposal and remains awaiting user review after service restart. No infrastructure changes or external notifications were made.

## Stage 6 — Production verification and CI

Goal: validate security, reliability, and observability across the complete workflow.

- [x] Review authorization on investigations, messages, evidence, event streams, approvals, and actions.
- [x] Harden session handling, password hashing, CORS, and CSRF protection where cookie authentication is used.
- [x] Apply request limits, bounded payloads, query limits, agent budgets, and provider timeouts.
- [x] Verify secrets and sensitive payloads are excluded or sanitized in logs, API errors, and LangSmith exports.
- [x] Verify checkpoint recovery, worker ownership, queue handoff recovery, transient tool failures, and partial-stream failure behavior.
- [x] Verify correlation IDs, execution durations, model usage, and unknown-cost handling in logs and records.
- [x] Verify tracing disabled/no-key behavior, exporter failure isolation, correlation after resume, and graceful bounded export shutdown.
- [x] Run seeded scenario evaluations for evidence-supported findings, uncertainty, and correct escalation.
- [x] Complete Playwright coverage for investigation creation, streaming, evidence, approval/rejection, cancellation, and history.
- [x] Configure GitHub Actions for linting, type checks, backend/integration checks, frontend build, and critical browser flows.
- [x] Keep CI independent of live model and LangSmith credentials; document separate opt-in smoke checks.
- [x] Check container startup, health checks, migration execution, and documented production configuration assumptions.

Completion criteria:

- [x] Required CI commands pass locally and critical access-control, duplicate-execution, and recovery cases are verified; GitHub-hosted execution follows a repository push.
- [x] An unavailable LangSmith exporter does not break investigations or actions.
- [x] A provider failure produces an actionable user-visible outcome without hidden cross-provider fallback.
- [x] No known unresolved issue prevents the documented MVP workflows from completing.

### Verification record — 2026-12-04

- Passed all 85 backend checks on SQLite and again in isolated PostgreSQL schemas. Added authorization/CSRF/cookie tests, atomic shared login/job quotas, active-run admission limits, 64 KiB/chunked request bounds, and a 10-second body-read budget.
- Added request UUID persistence, model-call identifiers/durations/usage logs, secret-redacting API/worker logging, and expiry cleanup. Unknown model cost remains null.
- Hardened LangSmith export to remove inputs, outputs, streamed-token events, serialized closures, raw errors, and unapproved metadata. Offline checks block external HTTP and verify unavailable-exporter isolation, bounded flush/close, one exporter, and request/investigation correlation across approval resume.
- A live APAC synthetic trace probe passed for graph/tool/model spans with pre-send redaction checks and zero model API calls. Regular provider/tracing keys were preserved.
- Verified partial-stream failure without replay, transient database-tool recovery with cached reads, cancellation/action races, truthful failure after an action already committed, and recovery when a proposal commits before its interrupt checkpoint.
- Ran three offline scenario evidence evaluations. Actual seeded signals distinguish pool regression, slow queries with spare capacity, and missing/dropped telemetry; prior opt-in DeepSeek acceptance remains recorded in Stages 3–5. Offline fixtures are workflow/evidence checks, not an LLM quality benchmark.
- Added credential-free GitHub Actions backend, frontend, and static-browser jobs with read-only repository permissions and isolated cleanup. Workflow structure and equivalent job commands were verified locally. This workspace has no Git remote; no hosted Actions run was triggered or claimed.
- Built the normal images and the non-root Nginx production frontend. Validated production Compose settings without rendering secrets. Final static-front-end fresh-stack rehearsal passed 10 desktop/mobile workflow cases, with 2 saved-live-report cases intentionally skipped because the new database had no live report.
- Ruff lint/format, mypy, ESLint, TypeScript/Vite build, and complete migration upgrade/check/downgrade/re-upgrade passed. The regular stack restarted healthy; its API/outbox/Redis/worker smoke and schema-drift checks passed, and the existing live approval/report survived.

## Stage 7 — Documentation and reproducible demo

Goal: make the completed project easy to run, understand, and demonstrate.

- [x] Complete `README.md` with prerequisites, quick start, configuration, migrations, seeding, runbook ingestion, and test commands.
- [x] Write `docs/architecture.md`, `docs/data-model.md`, and `docs/agent-workflow.md` with diagrams and state transitions.
- [x] Write `docs/local-development.md` with Windows/PowerShell commands and host/container configuration examples.
- [x] Write `docs/demo-guide.md` with prompts, evidence to inspect, and expected outcomes for all three scenarios.
- [x] Document how to add the DeepSeek key and optional LangSmith key without committing secrets.
- [x] Document gateway provider registration and capability checks without claiming unverified provider support.
- [x] Document operating limits, simulated actions, troubleshooting, and deferred features.
- [x] Verify a fresh environment can follow the instructions through the complete demo.
- [x] Review the responsive UI and record a short demo if a shareable recording is needed.
- [x] Update this checklist with verified outcomes and reconcile the final implementation with `plan.md`.

Completion criteria:

- [x] A new developer can set up the application and run each scenario using the written instructions.
- [x] Delivered functionality and limitations match the plan and checklist.
- [x] All required MVP items are complete; optional credentials-dependent checks are clearly identified.

### Verification record — 2026-12-04

- Completed README and guides for architecture, schema, agent/gateway/tracing, streaming/control, local development, verification/CI, production assumptions, and all three scenario demonstrations. Added diagrams and exact API/configuration commands.
- Added safe development configuration generation and explicit account provisioning with hashed passwords and no replacement of existing accounts. Documented optional DeepSeek/LangSmith setup and future-provider capability checks without claiming unverified provider support.
- Rehearsed setup from new Compose volumes with random local secrets, blank provider keys, and tracing disabled: bootstrap, seed 3 datasets, ingest 3 runbooks/11 chunks, four read tools, actual queue/worker processing, migration round trip, static asset delivery, and desktop/mobile human-control flows all passed.
- The final isolated project was removed after verification. A secret-free result is saved at `.local/verification/incident-verify-3bcb5b11.json`; the regular database/configuration were preserved. The rehearsal caught and corrected alternate-env selection in Compose.
- Reviewed responsive screenshots and keyboard source-sheet behavior. A shareable recording was not requested; the written demo guide and saved local screenshots provide the walkthrough.
- Checked delivery-document links and UTF-8 encoding and reconciled plan/checklist with the final MVP. Public hosting/TLS provisioning, real telemetry/actions, additional enabled providers, and external notifications remain deferred.

## UI refinement — service and environment before incidents

- [x] Move Service and Environment above the incident list and question composer, with stacked controls on mobile.
- [x] Require both scope selections before showing matching demo incidents, sorted by newest available telemetry.
- [x] Clear dependent selections when scope changes and require an explicit incident choice before submission.
- [x] Expose all available service/environment pairs from the demo telemetry, including staging.
- [x] Update the plan, README, and demo instructions to reflect the new order.

Verification — 2026-12-04: ESLint and TypeScript/Vite build passed. The two agent-options checks passed on SQLite and isolated PostgreSQL schemas. Six targeted desktop/mobile browser cases passed without provider calls, covering matching incidents, sort order, selection resets, exact submitted scope, an empty catalog, and reopening an existing saved report. Reviewed desktop/mobile screenshots.

## UI refinement — default scope selections

- [x] Prefer `checkout-api` and `production` on initial load, falling back to available values.
- [x] Preselect the newest matching incident and keep all selections editable.
- [x] Replace dependent selections with valid defaults when scope changes. This supersedes the earlier requirement to leave the incident unselected.
- [x] Preserve the empty-catalog state and require a question before submission.

Verification — 2026-12-04: ESLint, TypeScript/Vite build, and all six targeted desktop/mobile browser checks passed without provider calls. Checks include initial defaults, manual overrides, dependent defaults, fallback values, an empty catalog, and the exact submitted scope. The local frontend was rebuilt and restarted healthy.

## UI refinement — backend loading feedback

- [x] Add a reusable pulsing-dot loading indicator with accessible status text and reduced-motion support.
- [x] Use it for workspace initialization, incident options, recent/history lists, saved investigations, sources/evidence, sign-in/out, and investigation request feedback.
- [x] Preserve loaded data during background refresh and show loading instead of a premature empty state.
- [x] Verify delayed incident loading, disabled submission, and reduced-motion behavior on desktop and mobile.

Verification — 2026-12-04: ESLint and TypeScript/Vite build passed. All 14 browser cases passed across desktop and mobile, including delayed incident loading, reduced motion, saved reports, evidence focus, streaming/reconnect, and simulated decisions. No model calls were made. Reviewed loading-state screenshots and restarted the local frontend healthy.

## Deferred work — outside the initial build

- [ ] Enable and live-test OpenAI or other LLM providers when requested and credentials are available.
- [ ] Evaluate pgvector and hybrid retrieval if keyword retrieval quality is insufficient.
- [ ] Replace seeded deployment/log/metric adapters with real platform integrations.
- [ ] Add external incident ticketing or notifications when explicitly requested.
- [ ] Consider a separate LiteLLM Proxy if multiple applications need shared routing or quotas.
- [ ] Consider LangSmith evaluation datasets/experiments after baseline scenario evaluation is established.
- [ ] Add live infrastructure actions only as a separately scoped operational integration.
- [ ] Plan cloud hosting, workload-based scaling, and a dark theme as follow-up work.

These deferred items do not block MVP completion. Do not add a document-upload UI as part of the current scope.

## Backend script organization — 2026-12-12

This intermediate grouping was superseded by the folder-by-responsibility layout below.

- [x] Group scripts by setup, data, checks, and live probes.
- [x] Update imports, root paths, Compose, CI, tests, and documented commands.
- [x] Add a scripts guide with prerequisites and side effects.
- [x] Verify lint, formatting, type checks, module imports, and offline tests.

Verification: all 86 offline backend tests passed. Ruff lint and formatting passed for 92 files; mypy passed for 74 source files. Imported all 16 relocated modules without running commands or opening network connections, verified both root-relative paths and guide links, found no stale flat module references, and validated Compose configuration. No live probes, database maintenance commands, or container rebuilds were run.

## Backend folders by responsibility — 2026-12-12

- [x] Move database administration to db/ and ingestion to ingest/.
- [x] Move verification, live probes, and browser helpers into tests/.
- [x] Keep migrations for schema revisions and scripts for environment setup.
- [x] Update package contents, host test execution, imports, CI, Compose, and docs.
- [x] Verify formatting, types, offline tests, imports, packaging, and command references.

Verification: all 87 backend tests passed, including the host-executed fresh-stack verification/isolation check. Ruff lint/format passed for 93 files, mypy passed for 74 source files, and frontend ESLint/TypeScript checks passed. Built the wheel offline and verified it includes db/ingest/scripts but excludes tests and retired packages. Validated 22 imports, root paths, browser-helper/ingestion module entry points, guide links, and Compose configuration. No live probes, model calls, database maintenance, container rebuilds, or actual fresh-stack deployment were run for this reorganization.
