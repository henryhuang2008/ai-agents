# Implementation TODO

Updated: 2026-12-10. Status: planning only. All implementation tasks below are pending. This file adds no application code or configuration and does not authorize deployment.

Working stack: PostgreSQL, LlamaIndex, DeepSeek for generation, and Alibaba Cloud Bailian for embeddings. Proposed first domain: Olist e-commerce analytics.

Use this checklist alongside the [implementation plan](implementation-plan.md), [provider plan](provider-plan.md), and [project structure](project-structure.md). Mark tasks complete only after the corresponding work and verification are finished; record material decisions and evidence in the relevant documents or reports.

## Stage overview

| Stage | Focus | Implementation-plan mapping | Dependency |
| --- | --- | --- | --- |
| 0 | Scope and acceptance decisions | Before Phase 1 | None |
| 1 | Environment, PostgreSQL, and source data | Phase 1 | Stage 0 |
| 2 | Catalog and business definitions | Phase 2 | Stage 1 |
| 3 | Providers and schema grounding | Phase 3 | Stage 2 |
| 4 | SQL generation and clarification | Phase 3 | Stage 3 |
| 5 | Validation and safe execution | Phase 4 | Stage 4 |
| 6 | Bounded validation and repair | Phase 4 | Stage 5 |
| 7 | API and observability | Phase 5 | Stage 6 |
| 8 | Schema evolution and refresh | Phase 6 verification of Phase 2 synchronization | Stages 2-7 |
| 9 | Evaluation and release readiness | Phase 6 | Stages 1-8 |
| 10 | Optional AI reflection experiment | Future extension | Stage 9 baseline |

Define reference questions and expected access behavior early in Stage 0; implement and run focused verification within every stage. Stage 9 consolidates the evidence rather than postponing all testing until the end.

## Stage 0: Scope and acceptance decisions

Goal: remove uncertainties that affect data modeling, permissions, and provider setup.

- [ ] Confirm Olist as the first domain and review source availability and usage terms.
- [ ] Confirm the supported PostgreSQL version and local development environment.
- [ ] Select the initial DeepSeek model to evaluate; record the exact model ID.
- [ ] Confirm the Bailian account region, workspace, API endpoint, and supported embedding model/dimensions. The console URL is not the API endpoint.
- [ ] Define sales and delivery analyst access profiles, permitted schemas/views, and any row/column restrictions.
- [ ] Review initial definitions for item sales, delivered orders, late delivery, repeat customers, and reporting dates.
- [ ] Draft representative questions, ambiguity cases, unsupported questions, and access-denial cases.
- [ ] Agree initial request, execution, result-size, concurrency, and cost budgets; document release accuracy and performance targets before any rollout.

Deliverable: recorded scope, initial business glossary, access matrix, provider decisions, and acceptance targets.

Completion gate: no unresolved decision prevents local data loading or selecting the first supported model/endpoint combination. Production authentication details may remain future work, with an explicit boundary around the local prototype.

## Stage 1: Environment, PostgreSQL, and source data

Goal: establish a reproducible dataset and database-enforced access foundation.

- [ ] Add Python dependency management and verify the chosen integration packages support the selected models and PostgreSQL version.
- [ ] Specify separate ingestion, metadata-inspection, and restricted query credentials; keep secrets outside version control.
- [ ] Set up local database `commerce_analytics`, source schema `commerce`, and approved reporting views in `analytics` where appropriate.
- [ ] Acquire source files and record checksums, provenance, and observed date coverage.
- [ ] Profile nulls, duplicates, key candidates, timestamps, monetary precision, and orphan relationships before enforcing constraints.
- [ ] Load `customers`, `orders`, `order_items`, `products`, `sellers`, `order_payments`, `order_reviews`, and `category_translations` reproducibly.
- [ ] Preserve source review records; do not assume `review_id` is globally unique.
- [ ] Add validated keys, relationships, reporting views, grants, and indexes supported by expected queries.
- [ ] Verify the actual query role cannot write, change schema, or read outside its grants; verify row policies if introduced.
- [ ] Record a repeatable reset/load procedure for the local development database.

Deliverable: reproducible ingestion and a documented, permissioned PostgreSQL dataset.

Completion gate: source reconciliation checks pass, exceptions are documented, and direct PostgreSQL checks demonstrate intended privileges.

## Stage 2: Schema catalog and business definitions

Goal: combine automatic structural metadata with reviewed business meaning.

- [ ] Inspect qualified table/view names, columns, types, nullability, keys, foreign keys, and PostgreSQL comments automatically.
- [ ] Define stable object identifiers, metadata fingerprints, catalog versions, freshness timestamps, and exposure eligibility.
- [ ] Define YAML metadata for descriptions, table grain, synonyms, metric formulas, reporting dates, and approved joins.
- [ ] Distinguish `customer_id` from `customer_unique_id` and document the correct identity for repeat-customer analysis.
- [ ] Document item/payment/review fanout risks and approved aggregation patterns.
- [ ] Build a relationship graph from declared foreign keys and explicitly reviewed additional joins.
- [ ] Implement added/changed/dropped-object comparison and versioned catalog publication.
- [ ] Preserve reviewed business metadata across refreshes; flag renamed or unresolved objects for explicit mapping.
- [ ] Define cache invalidation and permission-change handling, including new-object exposure policy.
- [ ] Verify catalog output against PostgreSQL and the access matrix.

Deliverable: versioned catalog snapshots and a reviewed initial business glossary.

Completion gate: catalog contents match permitted database objects, curated definitions survive refresh, and baseline synchronization cases pass.

## Stage 3: Provider integration and schema grounding

Goal: retrieve sufficient authorized context using Bailian embeddings and LlamaIndex.

- [ ] Configure DeepSeek and Bailian explicitly with separate credentials, endpoints, limits, and timeouts; disable silent provider fallback.
- [ ] Verify each provider independently with minimal non-sensitive requests and record the configuration used.
- [ ] Validate Bailian vector lengths, batch ordering/completeness, model input limits, and any supported document/query options.
- [ ] Define catalog text preparation and record embedding model, dimensions, endpoint/region identity, and preprocessing version in index metadata.
- [ ] Build the initial retrieval index over approved metadata; do not embed raw business rows by default.
- [ ] Filter retrieval by trusted user permissions before context reaches provider requests.
- [ ] Retrieve candidate tables using schema names, descriptions, columns, and business terms; add hybrid keyword search if useful.
- [ ] Expand candidates through permitted relationships to include required bridge tables.
- [ ] Detect insufficient or ambiguous context and return clarification or an unsupported response.
- [ ] Measure required-table and join-path recall on the initial question set and check metadata isolation across access profiles.

Deliverable: inspectable authorized grounding results with catalog and embedding version identifiers.

Completion gate: selected evaluation questions obtain their required tables and joins, and cross-profile tests expose no unauthorized metadata.

## Stage 4: SQL generation and clarification

Goal: produce a typed SQL proposal through DeepSeek without executing it.

- [ ] Define the proposal contract: SQL, separately bound parameters, referenced objects, brief assumptions, and clarification status.
- [ ] Provide PostgreSQL dialect instructions, grounded schema, table grain, approved joins, and business definitions.
- [ ] Keep all LlamaIndex generation paths separate from the executor; verify no tool can bypass validation.
- [ ] Validate structured model responses and reject malformed or incomplete proposals.
- [ ] Ask for clarification when metric definitions, reporting dates, or join interpretations materially change the answer.
- [ ] Reject unsupported analyses such as profit or inventory when the necessary source data is absent.
- [ ] Exercise single-table, multi-table, date, aggregation, and fanout-prone questions using the historical dataset's actual coverage.
- [ ] Record model ID, catalog version, selected context, and generation outcome with sensitive values redacted.

Deliverable: a generation-only path with clear proposal, clarification, unsupported, and failure outcomes.

Completion gate: proposals follow the contract, ambiguity is handled explicitly, and generation performs no database execution.

## Stage 5: SQL validation and safe execution

Goal: enforce independent application and PostgreSQL controls before and during execution.

- [ ] Parse PostgreSQL SQL and enforce one permitted read statement, including policy for allowed CTEs.
- [ ] Resolve tables, views, aliases, CTE references, columns, parameters, and function calls against current policy and schema.
- [ ] Reject writes, DDL, session changes, locking clauses, prohibited functions, system-catalog access, and unapproved objects as specified by policy.
- [ ] Recheck current permissions rather than treating retrieved metadata or model-selected identifiers as authorization.
- [ ] Use the restricted query role with read-only transactions and a controlled search path; do not execute as an owner or superuser.
- [ ] Enforce statement/lock timeouts, cancellation, concurrency limits, and bounded result retrieval.
- [ ] Verify identity, role, transaction, and session settings do not leak through pooled connections.
- [ ] If using plan checks, use `EXPLAIN` without `ANALYZE`; retain runtime limits regardless of estimated cost.
- [ ] Preserve query meaning when applying result bounds and explicitly report truncation.
- [ ] Run real PostgreSQL checks for permission boundaries, prohibited operations, timeout behavior, cancellation, and isolation.

Deliverable: the sole generated-SQL execution path, with validation outcomes and database-enforced restrictions.

Completion gate: every generated execution passes through validation; mandatory access/prohibited-operation cases pass, and execution limits are demonstrated.

## Stage 6: Bounded validation and repair

Goal: recover from correctable failures without relaxing security or changing business intent.

- [ ] Classify failures as repairable syntax/reference issues, insufficient context, ambiguity, policy denial, infrastructure failure, or successful empty result.
- [ ] Default to one repair attempt; allow at most two repair attempts per user request through trusted configuration. Two repairs mean at most three SQL proposals including the initial proposal.
- [ ] Define a separate total provider-request/time budget so transport retries cannot multiply into an unbounded repair loop.
- [ ] Send DeepSeek only sanitized correctable errors and authorized context; redact infrastructure details, secrets, and unauthorized identifiers.
- [ ] Retrieve additional authorized context when needed and regenerate within the same repair budget.
- [ ] Revalidate every revised proposal, including current permissions, before any execution.
- [ ] Reject authorization/prohibited-operation failures without attempts to bypass the policy; do not treat them as model-repair opportunities.
- [ ] Ask the user about business ambiguity rather than changing filters or definitions silently.
- [ ] Treat an empty result as a valid outcome unless independent evidence establishes an error.
- [ ] Test budget exhaustion, malformed repairs, repeated failures, and preserved access restrictions; record repair count and outcome.

Deliverable: a bounded recovery workflow with explicit stop conditions and understandable failure responses.

Completion gate: repair never bypasses validation, cannot exceed its budget, and does not broaden permissions or silently change the user's question.

## Stage 7: API and observability

Goal: expose the controlled workflow through clear application contracts.

- [ ] Add authenticated query and clarification interfaces with trusted identity resolution.
- [ ] Add health/freshness interfaces and an authorized schema-refresh action.
- [ ] Return permitted SQL details, brief assumptions, bounded results, truncation status, and grounded explanations according to access policy.
- [ ] Distinguish clarification, unsupported questions, denial, timeout, provider failure, and internal failure responses.
- [ ] Generate explanations only from authorized results; preserve an execution outcome when explanation generation fails.
- [ ] Add correlation IDs, catalog/model/embedding versions, latency, result-size, validation, repair, and execution metrics.
- [ ] Redact credentials and sensitive values from logs and errors; confirm audit retention and access settings.
- [ ] Verify end-to-end behavior with both analyst access profiles and concurrent requests.

Deliverable: a traceable API connecting the implemented stages.

Completion gate: end-to-end requests respect the access matrix and return clear outcomes without credential or unauthorized-data exposure.

## Stage 8: Schema evolution and refresh

Goal: verify safe behavior when enterprise schemas or permissions change.

- [ ] Provide refresh after migrations, a configurable periodic check, and the authorized manual action; document the refresh interval and freshness behavior.
- [ ] Add a clearly labeled synthetic `seller_targets` table and verify discovery, eligibility, indexing, retrieval, and seller-target questions.
- [ ] Verify new unapproved tables remain unavailable even when discovered.
- [ ] Exercise column additions/renames, foreign-key changes, table drops, comment changes, and permission revocation.
- [ ] Rebuild or update affected indexes and caches; retain curated metadata and handle renames explicitly.
- [ ] Publish catalog/index versions consistently and retain the previous usable version on a failed refresh, while current authorization remains enforced.
- [ ] Change the embedding configuration and verify re-embedding and an atomic switch to compatible artifacts.
- [ ] Exercise concurrent refresh and querying, plus a schema change between retrieval and execution.

Deliverable: verified refresh behavior and a schema-evolution walkthrough.

Completion gate: approved changes become discoverable, revoked access is enforced, removed objects do not remain executable through stale catalog state, and failed refreshes are visible.

## Stage 9: Evaluation and release readiness

Goal: measure business correctness and demonstrate the required controls before broader use.

- [ ] Finalize approximately 30-50 reviewed business cases with required tables/joins, access profiles, expected results, or expected clarification/denial.
- [ ] Keep held-out cases separate from retrieval examples and prompt-tuning examples.
- [ ] Compare results with deliberate handling of ordering, nulls, timestamps, and monetary precision rather than comparing SQL text alone.
- [ ] Run separate mandatory security, authorization, provider-failure, pooling, resource-limit, repair-budget, and schema-evolution cases.
- [ ] Report grounding recall, result correctness, clarification behavior, repair effectiveness, latency, and provider cost against agreed targets.
- [ ] Diagnose grounding, business-definition, generation, validation, execution, and explanation failures separately.
- [ ] Record selected model/settings, dataset version, catalog version, environment, known limitations, and reproducible evaluation steps.
- [ ] Document setup, refresh, model/index changes, incident diagnosis, cancellation, and rollback procedures.
- [ ] Confirm all mandatory security/access cases pass and business/performance release targets are met before considering an enterprise rollout.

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

Start with Stage 0. Provider choices are already fixed as DeepSeek and Bailian; confirm exact model IDs, Bailian region/workspace settings, initial metric definitions, and the domain before implementing Stage 1. This checklist itself does not start implementation.
