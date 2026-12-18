# Implementation TODO

This checklist tracks the revised two-project implementation. See the [implementation plan](implementation-plan.md) for scope and the [stage guide](stages.md) for technical details and completion criteria.

## Stage overview

| Stage | Work | Location | Depends on | Status |
| --- | --- | --- | --- | --- |
| 0 | Decisions and project setup | `offline/`, `online/` | None | Complete |
| 1 | PostgreSQL and Olist data | `offline/` | 0 | Complete |
| 2 | Schema catalog and business metadata | `offline/` | 1 | Complete |
| 3 | Embeddings and index publication | `offline/` | 2 | Complete |
| 4 | RAG retrieval and join expansion | `online/` | 2–3 | Complete |
| 5 | DeepSeek SQL generation | `online/` | 0, 4 | Complete |
| 6 | SQL validation and safe execution | `online/` | 1, 2, 5 | Complete |
| 7 | Workflow, recovery, and entry point | `online/` | 4–6 | Complete |
| 8 | Catalog refresh and schema evolution | `offline/`, integration checks | 2–7 | Complete |
| 9 | Evaluation and readiness | Both projects | 1–8 | Complete |
| 10 | Optional AI reflection experiment | `online/` | 9 | Deferred |

Implement and verify each stage with focused tests. Mark an implementation task complete when its code and verification are available for the revised project. Live provider checks can remain pending while the corresponding code is developed with simulated provider responses.

## Stage 0 — Decisions and project setup

- [x] Select PostgreSQL, LlamaIndex, DeepSeek for generation, and Bailian for embeddings.
- [x] Separate the offline preparation and online query projects. Use `python main.py` with editable defaults in each project.
- [x] Agree that the user will supply provider keys through environment variables later.
- [x] Use Olist e-commerce analytics as the first domain and local persistent catalog/index storage as the starting approach.
- [x] Create `offline/` and `online/` with separate dependencies, lockfiles, virtual environments, and test folders.
- [x] Configure local Python and PostgreSQL settings, including separate database credential variables.
- [x] Document the artifact handoff and record proposed initial access profiles, business definitions, and pilot targets in [Stage 0 decisions](stage-0-decisions.md).
- [x] Verify each project can start independently with its configured defaults.

Completion evidence: both projects ran in separate Python 3.12.11 virtual environments without provider keys. All eight setup tests passed, the online reader opened a fixture catalog, both dependency checks passed, and the primary library imports succeeded. Actual PostgreSQL logins are provisioned and verified in Stage 1.

## Stage 1 — PostgreSQL and Olist data

Use the [Stage 1 setup guide](stage-1-setup.md) to start and load the dedicated local database.

- [x] Acquire Olist, confirm permitted use, and record source version and file checksums.
- [x] Configure PostgreSQL 17 and create the `commerce_analytics` database.
- [x] Profile source CSV files for grain, keys, duplicates, nulls, timestamps, monetary precision, and orphan references.
- [x] Create reproducible ingestion for the eight source tables, with reviewed constraints and relationships.
- [x] Create approved reporting views in `analytics` and restricted sales and delivery database roles.
- [x] Reconcile source and loaded row counts, record date coverage, and verify repeat loading.
- [x] Test the actual database privileges for the ingestion, catalog, and analyst roles.

Completion evidence: PostgreSQL 17.12 loaded 550,759 records across eight tables with identical reconciliation after repeat loading. All four restricted logins passed verification, and five business reference queries matched independent source-table queries. See the [Stage 1 verified results](stage-1-setup.md#verified-results).

## Stage 2 — Schema catalog and business metadata

Use the [Stage 2 catalog guide](stage-2-catalog.md) to refresh and inspect the metadata handoff.

- [x] Extract PostgreSQL schemas, tables, views, columns, types, nullability, keys, foreign keys, and comments.
- [x] Define versioned metadata records, stable qualified identifiers, source fingerprints, access eligibility, and timestamps.
- [x] Add offline YAML definitions for metrics, grain, synonyms, reporting dates, and approved joins.
- [x] Document source order/customer identities and fanout between items, payments, and reviews.
- [x] Construct the relationship graph and apply the object and column exposure policy.
- [x] Serialize the approved catalog in the persistent artifact format and validate it against live PostgreSQL.
- [x] Record the initial catalog version and verify unauthorized objects and columns are excluded from published retrieval content.

Completion evidence: the restricted catalog login inspected 12 objects and seven relationships on PostgreSQL 17.12. Both profiles have exactly their two approved views, with zero diagnostics. Nine offline and six online tests passed. The prepared metadata candidate is ready for Stage 3, with no provider API calls required.

## Stage 3 — Embeddings and index publication

See the [Stage 3 indexing guide](stage-3-indexing.md) for the verified provider configuration and index publication details.

- [x] Configure a Bailian embedding adapter with its own endpoint, model, dimensions, timeouts, and limits.
- [x] Verify the user's workspace, model, and returned vector dimensions when `DASHSCOPE_API_KEY` and workspace settings are available.
- [x] Prepare deterministic retrieval text from approved catalog entries and business definitions.
- [x] Build isolated profile indexes using LlamaIndex and Bailian, and persist them with the catalog version and embedding configuration.
- [x] Validate vector lengths, batch ordering, failed responses, and incompatible configuration changes with simulated provider tests.
- [x] Implement atomic publication to `data/catalog/` and preservation of the previous usable version on failure.
- [x] Implement `offline/main.py` for catalog and index preparation, including freshness and build outcome reporting.
- [x] Run a complete live index build and verify the resulting version can be reopened from a fresh process.

Completion evidence: the configured Bailian regional endpoint returned valid `text-embedding-v4` vectors of 1,024 dimensions. Four documents were persisted across two isolated profile indexes. Both retrieval checks returned the expected object first. A fresh process reused the identical indexed version and manifest, and 15 offline plus six online tests passed. See the [Stage 3 verified results](stage-3-indexing.md#live-indexing-result).

## Stage 4 — RAG retrieval and join expansion

See the [Stage 4 grounding guide](stage-4-grounding.md) for the implemented online workflow and live reference results.

- [x] Load published catalog artifacts from `online/` and validate freshness, version, file integrity, and embedding compatibility.
- [x] Resolve the configured profile and intersect catalog eligibility with current PostgreSQL privileges before retrieval.
- [x] Embed the user question with the same Bailian configuration and query the appropriate LlamaIndex index.
- [x] Rank permitted candidate objects and expand approved join paths, including necessary bridge objects.
- [x] Build compact authorized context containing relevant columns, definitions, joins, and grain guidance.
- [x] Handle absent, insufficient, ambiguous, or unauthorized context with explicit outcomes.
- [x] Test required-object and join-path recall using reference questions and verify isolation across the two profiles.

Completion evidence: all 12 live development reference checks passed, including all seven answerable questions with their required reporting objects and five expected nonanswer outcomes. Eighteen online tests passed, including PostgreSQL analyst-role verification, an isolated live permission-revocation fixture, vector prefiltering, stale/corrupt artifact handling, bridge expansion, and competing join-path checks.

## Stage 5 — DeepSeek SQL generation

See the [Stage 5 generation guide](stage-5-generation.md).

- [x] Configure DeepSeek independently and verify `deepseek-flash` when `DEEPSEEK_API_KEY` is available.
- [x] Define Pydantic proposal fields for SQL, bound parameters, referenced catalog objects, assumptions, and clarification or unsupported outcomes.
- [x] Build the prompt from the question and authorized context using LlamaIndex with explicit DeepSeek configuration.
- [x] Require qualified, read-only PostgreSQL SQL and parameter binding through the proposal contract.
- [x] Handle malformed responses, missing references, ambiguity, unsupported metrics, timeouts, and rate limits.
- [x] Verify generation has no automatic SQL execution path and test proposals against representative business questions.

Completion evidence: DeepSeek authentication and structured JSON generation succeeded using `deepseek-flash`. Proposal and policy tests verified correct bindings, malformed responses, and relation-scope denials.

## Stage 6 — SQL validation and safe execution

See the [Stage 6 execution guide](stage-6-execution.md).

- [x] Parse SQL with SQLGlot's PostgreSQL dialect and admit a single allowed read statement.
- [x] Resolve referenced objects, aliases, columns, CTEs, and parameters, and enforce current object and function policy.
- [x] Reject writes, multiple statements, locking clauses, administrative operations, system catalogs, and unsupported functions.
- [x] Open fresh PostgreSQL connections using restricted roles, read-only transactions, a controlled search path, and bounded execution settings.
- [x] Implement typed parameter binding, cancellation, and bounded row and byte retrieval while preserving query semantics.
- [x] Report denials, timeouts, truncation, successful empty results, and sanitized execution failures.
- [x] Test authorization and resource controls against PostgreSQL using the actual analyst credentials.

Completion evidence: live PostgreSQL checks passed for typed bindings, actual-role isolation, denied queries, row/byte limits, empty results, concurrency, lock/statement timeouts, and cancellation.

## Stage 7 — Online workflow, recovery, and entry point

See the [Stage 7 workflow guide](stage-7-workflow.md).

- [x] Connect grounding, generation, validation, and execution in an explicit Python workflow.
- [x] Implement `online/main.py` with editable question, profile, result display, and workflow settings.
- [x] Add one repair attempt by default, with a hard maximum of two and a shared provider/time budget.
- [x] Revalidate every revision, preserve user intent, and stop on security denials or exhausted budgets.
- [x] Support interactive clarification and clear unsupported-question responses.
- [x] Display bounded results, assumptions, optional SQL, truncation, and a grounded explanation.
- [x] Record redacted request and execution audit details without credentials or sensitive SQL parameter values.
- [x] Verify end-to-end runs for both access profiles and failure paths with simulated providers and PostgreSQL.

Completion evidence: `online/main.py` executed the normal two-provider workflow, and mocked recovery tests confirmed repair, provider-budget exhaustion, policy denial, clarification, and successful empty-query outcomes. The live benchmark exercised both analyst profiles.

## Stage 8 — Catalog refresh and schema evolution

See the [Stage 8 evolution guide](stage-8-evolution.md).

- [x] Detect schema and permission additions, changes, and removals during offline refresh.
- [x] Preserve curated metadata across refreshes and flag ambiguous renames for review.
- [x] Test discovery and approval of the synthetic `seller_targets` table and its reporting view.
- [x] Test column changes, dropped objects, revoked access, changed joins, and new unapproved objects.
- [x] Rebuild indexes when the embedding configuration changes and publish only complete compatible versions.
- [x] Test failed refreshes, concurrent offline builds, online readers during publication, and a schema change between retrieval and execution.
- [x] Document when to rerun `offline/main.py` and how to recover from a failed or incompatible catalog.

Completion evidence: the disposable PostgreSQL seller-target fixture passed. The separate online process retrieved and executed the approved synthetic report and join, read the old active version during index publication, and denied stale proposals after revocation and structural change. The fixture schema was removed after the test.

## Stage 9 — Evaluation and readiness

See the [Stage 9 evaluation guide](stage-9-evaluation.md) for initial failures, corrections, regression reports, and the final independent assessment.

- [x] Define approximately 30–50 held-out business cases, required context, access profiles, and independently verified expected outcomes.
- [x] Cover joins, fanout, dates, monetary precision, missing data, metric ambiguity, and unsupported questions.
- [x] Verify authorization, prohibited operations, provider failures, repair budgets, result limits, and stale-catalog behavior.
- [x] Measure grounding recall, result correctness, expected clarification/denial behavior, latency, and provider cost.
- [x] Run the live Bailian and DeepSeek benchmark after the user supplies provider settings.
- [x] Record dataset, catalog, model, configuration versions, known limitations, and reproducible execution steps.
- [x] Review measured results against agreed pilot targets and document outstanding enterprise deployment decisions.

Completion evidence: the final independent 30-question evaluation passed 24/24 answerable and 6/6 nonanswer cases with 100% initial required-object recall, 2.500-second successful-query serial p95, and approximately US$0.0103 estimated cost. The final-code regression passed the same 30 cases and all pilot gates. The original corrected 40-case regression also passed in full. The standalone default monthly-sales query matched all eight reference rows, and all 37 online tests passed.

## Stage 10 — Optional AI reflection experiment

- [ ] Select complex held-out questions involving grain, join cardinality, filters, dates, and metric definitions.
- [ ] Evaluate a focused DeepSeek review of the proposed query before final validation.
- [ ] Keep any review or revision within the existing request and repair budgets.
- [ ] Compare correctness, regressions, latency, and provider cost with and without reflection.
- [ ] Adopt reflection only where measured benefits justify its added complexity and cost.

## Immediate next work

Stages 0–9 are complete for the local Olist pilot. Run `python main.py` in `online/` for end-to-end questions and rerun `offline/main.py` when the catalog or index requires refresh. Stage 10 remains an optional experiment. Enterprise rollout decisions remain open as recorded in the Stage 9 guide.
