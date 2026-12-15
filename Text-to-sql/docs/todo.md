# Implementation TODO

Updated 2026-12-15. Stages 0–2 and 4–8 are complete for the local pilot. Stage 9 evaluation is complete in catalog-only mode. Live Bailian grounding and enterprise release gates remain open.

The working stack is PostgreSQL, LlamaIndex, DeepSeek for generation, and Alibaba Cloud Bailian for embeddings. The first local domain is Olist e-commerce analytics.

Use this checklist alongside the [implementation plan](implementation-plan.md), [provider plan](provider-plan.md), and [project structure](project-structure.md). Mark tasks complete only after the corresponding work and verification are finished; record material decisions and evidence in the relevant documents or reports.

## Stage overview

| Stage | Focus | Implementation-plan mapping | Dependency |
| --- | --- | --- | --- |
| 0 | Scope and acceptance decisions (complete) | Before Phase 1 | None |
| 1 | Environment, PostgreSQL, and source data (complete) | Phase 1 | Stage 0 |
| 2 | Catalog and business definitions (complete) | Phase 2 | Stage 1 |
| 3 | Providers and schema grounding (live Bailian checks pending) | Phase 3 | Stage 2 |
| 4 | SQL generation and clarification (complete) | Phase 3 | Stage 3 catalog and retrieval interface |
| 5 | Validation and safe execution (complete) | Phase 4 | Stage 4 |
| 6 | Bounded validation and repair (complete) | Phase 4 | Stage 5 |
| 7 | API and observability (local pilot verified) | Phase 5 | Stage 6 |
| 8 | Schema evolution and refresh (local and simulated index checks verified) | Phase 6 verification of Phase 2 synchronization | Stages 2–7 |
| 9 | Catalog-only evaluation complete; enterprise release gates open | Phase 6 | Stages 1–8 |
| 10 | Optional AI reflection experiment | Future extension | Stage 9 baseline |

Define reference questions and expected access behavior early in Stage 0; implement and run focused verification within every stage. Stage 9 consolidates the evidence rather than postponing all testing until the end.

## Stage 0: Scope and acceptance decisions

The [Stage 0 decision record](stage-0-decisions.md) captures the local baseline, access matrix, business glossary, reference questions, and pilot acceptance targets.

- [x] Select Olist for the local noncommercial prototype and review Kaggle's source listing and license.
- [x] Select PostgreSQL 17.x, Python 3.12, uv, and Docker Desktop for local development. Verify the running database in Stage 1.
- [x] Select DeepSeek `deepseek-flash` as the first model to evaluate.
- [x] Record the Bailian candidate model and defer workspace configuration and verification to Stage 3, as requested.
- [x] Define initial sales and delivery analyst profiles, permitted views, and data restrictions.
- [x] Draft definitions for item sales, delivered orders, late delivery, repeat customers, and reporting dates.
- [x] Draft representative questions, ambiguity cases, unsupported questions, and access denials.
- [x] Draft pilot budgets and acceptance targets for runtime, payload size, concurrency, cost, grounding, and correctness. Review them against measured results before rollout.

Deliverable: recorded scope, initial business glossary, access matrix, provider decisions, and acceptance targets.

Stage 0 is complete. The user will supply Bailian workspace settings in the environment during provider integration.

## Stage 1: Environment, PostgreSQL, and source data

Goal: establish a reproducible dataset and database-enforced access foundation.

Follow the [Stage 1 setup guide](stage-1-setup.md) to start, load, reset, and verify the local database.

- [x] Add and lock the Python dependencies for local PostgreSQL. Verify model adapters in Stage 3.
- [x] Configure separate local ingestion, catalog, and analyst credentials in ignored environment settings.
- [x] Set up `commerce_analytics`, the `commerce` source schema, and four approved views in `analytics`.
- [x] Acquire Olist and record file checksums, provenance, and observed purchase dates.
- [x] Profile staged nulls, duplicate keys, timestamps, monetary precision, and orphan relationships before applying target constraints.
- [x] Reconcile all 550,759 rows across the eight source tables.
- [x] Preserve source review rows using a separate source-row key.
- [x] Add verified keys, relationships, reporting views, grants, and query indexes.
- [x] Verify actual analyst and catalog logins against their privileges. The local profiles use view grants without tenant row policies.
- [x] Document the reset/load procedure and verify that a repeat load produces the identical reconciliation report.

Deliverable: reproducible ingestion and a documented, permissioned PostgreSQL dataset.

Completion verified on PostgreSQL 17.12. Both loads reconciled to the same report, and all three restricted login checks passed.

## Stage 2: Schema catalog and business definitions

Goal: combine automatic structural metadata with reviewed business meaning.

Follow the [Stage 2 catalog guide](stage-2-catalog.md) to refresh and inspect the catalog.

- [x] Inspect qualified object names, columns, PostgreSQL types, nullability, keys, foreign keys, and comments.
- [x] Define stable object identifiers, metadata fingerprints, catalog versions, freshness timestamps, and exposure eligibility.
- [x] Record descriptions, grain, synonyms, metric formulas, reporting dates, and approved joins in YAML.
- [x] Document the use of `customer_unique_id` for repeat-customer analysis and `customer_id` for source order linkage.
- [x] Document fanout across items, payments, and reviews, and define the order-level aggregation boundary.
- [x] Build the graph from declared foreign keys and reviewed joins.
- [x] Compare additions, changes, and removals and publish versioned snapshots atomically.
- [x] Preserve curated definitions across refreshes and flag possible renames or unresolved definitions.
- [x] Require explicit approval for new objects and columns, recheck current access, and define context fingerprints for cache invalidation.
- [x] Verify catalog output against PostgreSQL and the sales and delivery access profiles.

Deliverable: versioned catalog snapshots and a reviewed initial business glossary.

Completion verified on PostgreSQL 17.12. The catalog contains 12 objects and seven relationships. Each analyst receives exactly its two approved views. Three integration checks passed, including schema evolution, permission revocation, and preservation of the active version after failed publication.

## Stage 3: Provider integration and schema grounding

Goal: retrieve sufficient authorized context using Bailian embeddings and LlamaIndex.

Follow the [Stage 3 provider and grounding guide](stage-3-grounding.md).

- [x] Implement separate DeepSeek and Bailian endpoint, credentials, limits, and timeout configuration.
- [ ] Finish live provider checks. DeepSeek passed with `deepseek-flash`. Bailian still needs the actual workspace API base URL to verify the region, model, and dimensions.
- [x] Validate embedding vector lengths, batch ordering and completeness, malformed responses, and bounded input in simulated tests.
- [x] Prepare approved catalog text and version the index by model, dimensions, endpoint identity, context fingerprint, and preprocessing.
- [ ] Build the initial live Bailian indexes for the sales and delivery profiles. The index build and cache tests passed with simulated embeddings.
- [x] Filter context by current database privileges before provider calls and verify isolation across profiles.
- [x] Retrieve candidate objects using LlamaIndex vector search plus keyword matching across schema and business text.
- [x] Expand candidates through approved bridge paths, tested on a synthetic relationship graph.
- [x] Return clarification and unsupported responses for locally recognized ambiguity and missing context.
- [ ] Measure provider-backed recall on the reference cases. Simulated embedding checks passed all nine reference cases and found all five required object instances.

Deliverable: inspectable authorized grounding results with catalog and embedding version identifiers.

Completion gate: selected evaluation questions obtain their required tables and joins, and cross-profile tests expose no unauthorized metadata.

## Stage 4: SQL generation and clarification

Goal: produce a typed SQL proposal through DeepSeek without executing it.

Follow the [Stage 4 SQL generation guide](stage-4-generation.md).

- [x] Define typed JSON outcomes, SQL, separately bound parameters, referenced objects, and assumptions.
- [x] Supply PostgreSQL instructions, authorized schema, table grain, approved joins, and reporting definitions.
- [x] Keep generation on a chat-only interface. The proposal command uses the database for authorized catalog inspection.
- [x] Reject malformed JSON, invalid parameter types and positions, and mismatches between declared and parsed relations.
- [x] Handle ambiguous metrics, reporting dates, and join interpretations with clarification outcomes.
- [x] Return unsupported outcomes for unavailable analyses such as profit or inventory.
- [x] Verify live DeepSeek date, aggregation, repeat-customer, and seller-grain proposals for historical Olist. Exercise approved joins with simulated metadata and reject an unsupported Olist join.
- [x] Record outcome, model, catalog, and selected context in the redacted trace, with optional JSONL persistence.

Deliverable: a generation-only path with clear proposal, clarification, unsupported, and failure outcomes.

Completion verified with the catalog-only mode and live DeepSeek. The combined integration suite passed 13 checks, and the CLI produced a redacted JSONL trace. Live embedding-backed grounding remains part of the pending Stage 3 verification.

## Stage 5: SQL validation and safe execution

Goal: enforce independent application and PostgreSQL controls before and during execution.

Follow the [Stage 5 execution guide](stage-5-execution.md).

- [x] Parse one permitted PostgreSQL query and validate non-recursive CTEs.
- [x] Resolve reporting views, aliases, CTE outputs, columns, functions, and typed positional parameters against the execution policy.
- [x] Reject writes, DDL, session changes, locking clauses, unsupported functions, system catalogs, and unapproved relations.
- [x] Recheck live PostgreSQL privileges and schema under the trusted analyst profile before execution.
- [x] Verify the restricted login and run each query in a read-only transaction with a controlled search path.
- [x] Enforce statement and lock limits, cancellation, database-wide admission limits, and bounded result retrieval.
- [x] Use fresh physical connections for the pilot and verify that analyst roles and session settings remain isolated.
- [x] Apply runtime limits to every executed query. Optional plan inspection is deferred.
- [x] Preserve the original query semantics through server-side fetching and report row or byte truncation.
- [x] Verify policy denials, real PostgreSQL permissions, concurrency, timeout, cancellation, and isolation.

Deliverable: the sole generated-SQL execution path, with validation outcomes and database-enforced restrictions.

Completion verified on PostgreSQL 17.12. Five focused checks passed and a live DeepSeek-to-PostgreSQL run returned a capped monthly sales result. Live Bailian retrieval remains part of the separate Stage 3 verification.

## Stage 6: Bounded validation and repair

Goal: recover from correctable failures without relaxing security or changing business intent.

- [x] Classify failures as repairable syntax/reference issues, insufficient context, ambiguity, policy denial, infrastructure failure, or successful empty result.
- [x] Default to one repair attempt; allow at most two repair attempts per user request through trusted configuration. Two repairs mean at most three SQL proposals including the initial proposal.
- [x] Define a separate total provider-request/time budget so transport retries cannot multiply into an unbounded repair loop.
- [x] Send DeepSeek only sanitized correctable errors and authorized context; redact infrastructure details, secrets, and unauthorized identifiers.
- [x] Retrieve additional authorized context when needed and regenerate within the same repair budget.
- [x] Revalidate every revised proposal, including current permissions, before any execution.
- [x] Reject authorization/prohibited-operation failures without attempts to bypass the policy; do not treat them as model-repair opportunities.
- [x] Ask the user about business ambiguity rather than changing filters or definitions silently.
- [x] Treat an empty result as a valid outcome unless independent evidence establishes an error.
- [x] Test budget exhaustion, malformed repairs, repeated failures, and preserved access restrictions; record repair count and outcome.

Deliverable: a bounded recovery workflow with explicit stop conditions and understandable failure responses.

Completion gate: repair never bypasses validation, cannot exceed its budget, and does not broaden permissions or silently change the user's question.

## Stage 7: API and observability

Goal: expose the controlled workflow through clear application contracts.

- [x] Add authenticated query and clarification interfaces with trusted identity resolution.
- [x] Add health/freshness interfaces and an authorized schema-refresh action.
- [x] Return permitted SQL details, brief assumptions, bounded results, truncation status, and grounded explanations according to access policy.
- [x] Distinguish clarification, unsupported questions, denial, timeout, provider failure, and internal failure responses.
- [x] Generate explanations only from authorized results; preserve an execution outcome when explanation generation fails.
- [x] Add correlation IDs, catalog/model/embedding versions, latency, result-size, validation, repair, and execution metrics.
- [x] Redact credentials and sensitive values from logs and errors; confirm audit retention and access settings.
- [x] Verify end-to-end behavior with both analyst access profiles and concurrent requests.

Deliverable: a traceable API connecting the implemented stages.

Completion gate: end-to-end requests respect the access matrix and return clear outcomes without credential or unauthorized-data exposure.

## Stage 8: Schema evolution and refresh

Goal: verify safe behavior when enterprise schemas or permissions change.

- [x] Provide refresh after migrations, a configurable periodic check, and the authorized manual action; document the refresh interval and freshness behavior.
- [x] Add a clearly labeled synthetic `seller_targets` table and verify discovery, eligibility, indexing, retrieval, and seller-target questions.
- [x] Verify new unapproved tables remain unavailable even when discovered.
- [x] Exercise column additions/renames, foreign-key changes, table drops, comment changes, and permission revocation.
- [x] Rebuild or update affected indexes and caches; retain curated metadata and handle renames explicitly.
- [x] Publish catalog/index versions consistently and retain the previous usable version on a failed refresh, while current authorization remains enforced.
- [x] Change the embedding configuration and verify re-embedding and an atomic switch to compatible artifacts.
- [x] Exercise concurrent refresh and querying, plus a schema change between retrieval and execution.

Deliverable: verified refresh behavior and a schema-evolution walkthrough.

Completion gate: approved changes become discoverable, revoked access is enforced, removed objects do not remain executable through stale catalog state, and failed refreshes are visible.

## Stage 9: Evaluation and release readiness

Goal: measure business correctness and demonstrate the required controls before broader use.

- [x] Finalize approximately 30-50 reviewed business cases with required tables/joins, access profiles, expected results, or expected clarification/denial.
- [x] Keep held-out cases separate from retrieval examples and prompt-tuning examples.
- [x] Compare results with deliberate handling of ordering, nulls, timestamps, and monetary precision rather than comparing SQL text alone.
- [x] Verify authorization, provider failures, fresh-session isolation, resource limits, repair budgets, and schema evolution.
- [x] Measure catalog-only correctness, clarification, latency, and provider cost. Verify repairs separately.
- [ ] Measure live Bailian grounding recall against the release target.
- [x] Diagnose grounding, business-definition, generation, validation, execution, and explanation failures separately.
- [x] Record selected model/settings, dataset version, catalog version, environment, known limitations, and reproducible evaluation steps.
- [x] Document setup, refresh, model/index changes, incident diagnosis, cancellation, and rollback procedures.
- [ ] Confirm performance and identity/access settings in the intended deployment before enterprise rollout.

Deliverable: a reproducible evaluation report and readiness decision with explicit limitations.

Completion gate: agreed release criteria are met. Passing the benchmark is not proof of unrestricted correctness or safety, and deployment remains a separate action.

## Stage 10: Optional AI reflection experiment

Goal: determine whether a separate DeepSeek review improves difficult analytical queries enough to justify its cost.

- [ ] Select complex held-out queries involving join cardinality, table grain, dates, and metric definitions.
- [ ] Define a focused review contract with findings and a proposed revision when necessary; do not request private reasoning traces.
- [ ] Place review before final validation/execution and apply the same authorization and proposal-validation rules.
- [ ] Bound review/revision within the overall provider-request and proposal budgets; do not introduce an independent unbounded loop.
- [ ] Compare reflection enabled/disabled on the same cases, including correctness, regressions, latency, and cost.
- [ ] Keep reflection optional unless measured benefits justify enabling it for a defined class of requests.

Deliverable: an experiment report and an evidence-based enable/disable decision.

Completion gate: reflection is adopted only if it meets documented improvement/cost targets. Model self-approval never replaces SQL validation or PostgreSQL enforcement.

## Immediate next work

Stages 6–8 passed local pilot checks. The Stage 9 benchmark matched 29 reference results and seven expected nonanswers. Configure Bailian to measure live retrieval recall. [Service guide](stages-6-8-service.md) · [Evaluation](stage-9-evaluation.md)
