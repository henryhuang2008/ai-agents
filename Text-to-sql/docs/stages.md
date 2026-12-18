# Detailed implementation stages

Use this guide with the [implementation plan](implementation-plan.md) and [TODO checklist](todo.md). The stages describe implementation work for the revised offline and online projects.

## Stage 0 — Project setup and pilot decisions

**Goal**. Establish two independent Python projects and agree on the initial data domain and execution settings.

| Project | Editable defaults in `main.py` | Responsibility |
| --- | --- | --- |
| `offline/` | Catalog location, refresh and indexing settings | Ingestion, metadata inspection, business definitions, embeddings, index publication |
| `online/` | Question, access profile, catalog location, SQL display, repair budget | RAG retrieval, generation, validation, execution, explanations |

Each project has its own `pyproject.toml`, dependency environment, configuration, and tests. The online project consumes published artifacts and can run independently of the offline code. Paths to the catalog should resolve consistently from either project directory. Keep secret values in environment variables.

Initial development targets are Python 3.12, PostgreSQL 17, and local disk storage for catalog versions. Use LlamaIndex with explicitly configured DeepSeek and Bailian adapters. The orchestration is ordinary Python. Provider settings and business rules should be configurable so model and schema changes can be evaluated.

| Environment setting | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek authentication |
| `DEEPSEEK_BASE_URL` | DeepSeek API endpoint |
| `DEEPSEEK_MODEL` | Generation model, initially `deepseek-flash` |
| `DASHSCOPE_API_KEY` | Bailian authentication |
| `BAILIAN_BASE_URL` | Workspace-appropriate embedding API endpoint |
| `BAILIAN_REGION`, `BAILIAN_WORKSPACE_ID` | Region and workspace identity where required |
| `BAILIAN_EMBEDDING_MODEL`, `BAILIAN_EMBEDDING_DIMENSIONS` | Embedding configuration to verify against the selected workspace |

The user will provide the provider keys later. Reserve separate offline ingestion and catalog database credentials, and restricted online credentials for each selected analyst profile. Local PostgreSQL setup and simulated provider checks can proceed independently of the live keys.

**Output**. Project structure, dependency definitions, editable settings, initial access matrix, and proposed pilot targets.

**Acceptance**. Both projects start in independent Python environments. Settings contain no embedded secrets, and the online project can load a test artifact without importing offline modules.

## Stage 1 — PostgreSQL and source data

**Location**. `offline/ingestion/` and `offline/migrations/`.

Use the historical [Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Confirm its current license, preserve provenance, and record file checksums. The initial scope uses the dataset for a local prototype.

1. Create `commerce_analytics` with the `commerce` schema for source tables and `analytics` for approved reporting views.
2. Profile source files before loading. Check source grain, duplicate and null keys, missing dates, monetary precision, orphan references, and the actual date range.
3. Implement repeatable loading for `customers`, `orders`, `order_items`, `products`, `sellers`, `order_payments`, `order_reviews`, and `category_translations`. Preserve source review rows, including cases where review identifiers repeat.
4. Add verified keys, foreign keys, and indexes. Record exceptions and reconcile every source table with the loaded database.
5. Create approved views and database roles with narrow grants, keeping ingestion and catalog credentials separate from query credentials.

Proposed local profiles and reporting views are below. Set the final view names and column allowlists after profiling the data.

| Profile | Proposed views | Grain |
| --- | --- | --- |
| Sales analyst | `analytics.sales_items`, `analytics.sales_customer_repeat_yearly` | Item-level sales and annual aggregate repeat-customer metrics |
| Delivery analyst | `analytics.delivery_orders`, `analytics.seller_delivery_orders` | Order and seller-order levels |

Both analyst roles should access only their approved view columns and remain restricted from raw customer identifiers, payment records, review text, and unapproved relations. In the local pilot, the operator selects a profile and the executor uses that profile's database credentials.

**Output**. Migration and ingestion code, populated PostgreSQL tables, approved views, role grants, and a reproducible data-quality report.

**Acceptance**. Source and loaded records reconcile. A second load follows the documented procedure with the same results. Queries using actual restricted logins demonstrate the intended access matrix, including rejected write attempts.

## Stage 2 — Offline schema catalog and business metadata

**Location**. `offline/catalog/` and `offline/config/`.

Read PostgreSQL metadata using psycopg and PostgreSQL system catalog queries. Extract qualified table and view names, columns, PostgreSQL data types, nullability, key constraints, foreign keys, comments, and access metadata. Represent relations using stable identifiers such as `analytics.sales_items` and relationships with explicit join keys.

Add version-controlled YAML containing reviewed business descriptions, synonyms, grain, dimensions, metric definitions, date conventions, and approved joins. Apply explicit object and column eligibility rules. Treat database comments and business metadata as untrusted text in model prompts.

Initial business rules for review include the following.

| Business concept | Proposed definition |
| --- | --- |
| Item sales | Sum item prices in BRL for delivered orders, excluding freight, grouped by order purchase date |
| Late delivery rate | Eligible delivered orders actually delivered after their estimated calendar date, divided by eligible delivered orders with both dates |
| Repeat customer rate | Distinct customers with at least two delivered orders in the defined period, divided by distinct customers with at least one delivered order in that period |
| Customer identity | `customer_id` for order linkage and `customer_unique_id` for repeat-customer metrics |
| Fanout | Aggregate payments, items, and reviews at the intended grain before combining one-to-many relationships |

Detect additions, structural changes, deletions, permission changes, and curated metadata changes using fingerprints. Preserve stable metadata where object identity remains valid. Explicitly review renamed or replaced objects before transferring human-maintained definitions.

**Output**. Versioned private catalog records, a reviewed metadata format, a join graph, and exposure rules. The approved profile contexts are stored in `data/catalog/prepared/<catalog-version>/` and selected through `prepared.json` for offline indexing. See the [Stage 2 guide](stage-2-catalog.md).

**Acceptance**. Extracted objects and columns match PostgreSQL, reviewed relationships support the initial questions, and the published retrieval content excludes disallowed schema details.

## Stage 3 — Offline embeddings and index publication

**Location**. `offline/indexing/`, with orchestration in `offline/main.py`.

Configure Bailian explicitly using the user's eventual workspace settings. `text-embedding-v4` at 1,024 dimensions is a candidate to verify against the actual region, workspace, and API endpoint. Verify the adapter with a non-sensitive input, checking response dimensions, batch completeness, ordering, timeouts, and provider limits.

For each permitted catalog object, prepare deterministic text containing the qualified object name, approved columns, business description, synonyms, grain, and reviewed relationships. Assign stable document identifiers linked to catalog object identifiers. Build LlamaIndex vector indexes scoped to each permitted access profile. Embed only approved metadata by default.

The proposed local artifact format uses immutable versions and an active-version pointer.

```text
data/catalog/
├── prepared.json
├── prepared/
│   └── <metadata-version>/
│       ├── manifest.json
│       └── catalog.json
├── active.json
└── versions/
    └── <catalog-version>/
        ├── manifest.json
        ├── catalog.json
        └── indexes/
            ├── sales/
            └── delivery/
```

| Artifact | Content |
| --- | --- |
| `active.json` | Identity and location of the currently published version |
| `manifest.json` | Artifact-format version, catalog version, creation time, source fingerprints, embedding model/dimensions, endpoint identity, preprocessing version, file checksums |
| `catalog.json` | Approved metadata, business definitions, join graph, and profile eligibility |
| `indexes/<profile>/` | Persistent vector and document indexes for the corresponding profile |

Build a new version in a separate staging directory. Validate its manifest, index files, and compatibility before publishing and atomically replacing the active pointer. Keep the previous usable version available during preparation and failure recovery. A change in embedding model, dimensions, endpoint identity, or text preparation triggers a rebuild with the new settings. Metadata-only preparation and simulated index tests are useful before credentials are available. A live online RAG run requires a complete active catalog/index version compatible with its configured provider.

Run `python main.py` from `offline/` to build or refresh the catalog and index using the defaults defined in that file.

**Output**. A complete, reusable version in `data/catalog/`, supplied by the offline project. See the [Stage 3 indexing guide](stage-3-indexing.md) for the verified provider settings, published artifact format, and live build results.

**Acceptance**. A fresh process can reopen the published index, identify the stored model configuration, and retrieve an approved object. Failed publication leaves the previous active pointer usable. Live Bailian verification requires the configured credentials and workspace settings.

## Stage 4 — Online RAG retrieval and join expansion

**Location**. `online/grounding/`.

1. Read the active pointer once per question and use that immutable version for the full request. Validate the manifest, file integrity, catalog freshness, and compatible embedding configuration.
2. Resolve the selected access profile using trusted configuration. Check live PostgreSQL permissions and derive the permitted objects and columns from the intersection of current grants and catalog eligibility.
3. Embed the user's question with the compatible Bailian model, and use LlamaIndex to search the permitted persisted index. Enforce the current allowlist when selecting retrieval candidates. Keyword ranking over names and synonyms can supplement semantic search when recall warrants it.
4. Expand approved join paths and include bridge relations when needed. Preserve cardinality and grain information, distinguish competing join paths, and keep all expansion within current permissions.
5. Construct a compact context carrying selected qualified identifiers, permitted columns, joins, metric definitions, reporting dates, and applicable limitations. Ask for clarification when the question has unresolved business meanings.

Grounding may read live schema and access information to protect the request. Catalog rebuilding, catalog publication, and document re-embedding remain offline operations. If the active artifacts are missing, expired, incompatible, or unusable, return a clear instruction to rerun the offline project. A deliberately selected test mode may use local simulated embeddings and fixtures.

**Output**. An authorized context object suitable for SQL generation, with selected object identifiers, required join paths, and catalog version. See the [Stage 4 grounding guide](stage-4-grounding.md) for the online workflow and development-reference results.

**Acceptance**. Reference questions retrieve the required views and joins, irrelevant questions return an appropriate insufficient-context outcome, and revoked or unauthorized metadata never appears in model-bound context.

## Stage 5 — DeepSeek SQL generation

**Location**. `online/generation/`.

Configure LlamaIndex to use the explicit DeepSeek endpoint and `deepseek-flash` model initially. Verify structured-response behavior using the selected adapter and user credentials. Pass only the question and authorized, relevant grounding context to SQL generation.

Use Pydantic to enforce the proposal contract.

| Field | Purpose |
| --- | --- |
| `status` | Proposal, clarification required, or unsupported outcome |
| `sql` | One PostgreSQL read query for a proposal |
| `parameters` | Values and types to bind separately from SQL text |
| `referenced_objects` | Qualified catalog identifiers referenced by the proposed query |
| `assumptions` | Applicable business assumptions and date interpretation |
| `message` | A focused clarification question or a concise unsupported rationale for non-proposal outcomes |

The prompt defines the metric semantics, approved identifiers and joins, expected SQL dialect, and binding convention. Use a single, verified placeholder convention across the generator, SQLGlot validation, and PostgreSQL driver. Require fully qualified source relations and explicit permitted columns. Decode and validate the structured response before returning a proposal to the workflow. Treat model output as untrusted input.

**Output**. A structured SQL proposal or a clarification/unsupported outcome. Generated SQL remains data until the validator and executor accept it.

**Acceptance**. The provider passes an authenticated smoke test when credentials are available, structured positive and malformed responses are handled, and generation has no database execution connection or tool.

## Stage 6 — SQL validation and safe PostgreSQL execution

**Location**. `online/validation/` and `online/execution/`.

Validation uses SQLGlot with PostgreSQL dialect support. Parse a single permitted `SELECT` or permitted read-only CTE query. Resolve scoped aliases, physical relations, columns, CTE references, function calls, and typed parameters. Compare actual referenced objects with the proposal and current authorization. Admit supported read expressions and aggregate functions through a documented policy. Check applicable reviewed joins and business constraints when they can be validated deterministically.

Reject multiple statements, writes, DDL, administrative commands, locking clauses, prohibited functions, system-catalog access, unapproved columns or relations, and invalid parameter contracts. Return a structured validation decision identifying an appropriate failure category. An unknown or unsupported SQL construct should fail clearly.

Execute validated queries using psycopg with the restricted profile-specific login and a fresh connection. Set a controlled search path, a read-only transaction, statement and lock timeouts, and concurrency limits. Bind separately supplied parameter values through a tested driver convention. Recheck schema and live privileges, and let PostgreSQL enforce grants at execution time.

Fetch results in bounded batches from the original query. Stop at the configured row or byte limit and include explicit truncation metadata. Preserve an aggregate query's original result semantics. Support cancellation and a shared deadline across execution and fetching. Generate sanitized failure outcomes that reveal neither secrets nor restricted schema details.

**Output**. The sole execution module for generated SQL, a structured validation decision, and a bounded result or failure response.

**Acceptance**. PostgreSQL integration checks confirm permitted reads, rejected adversarial queries, real database role restrictions, typed bindings, cancellation, timeouts, result limits, and fresh-session isolation.

## Stage 7 — Online workflow, bounded repair, and output

**Location**. `online/workflow/` and `online/main.py`.

```mermaid
flowchart TD
    Q[Question] --> R[Retrieve authorized context]
    R --> P[Generate proposal]
    P --> V[Validate SQL]
    V -->|Allowed| E[Execute on PostgreSQL]
    E -->|Success| O[Display bounded results]
    V -->|Repairable error| B{Repair budget available?}
    E -->|Repairable reference error| B
    B -->|Yes| P
    B -->|No| F[Return failure]
    V -->|Policy denial| F
    E -->|Other failure| F
    P -->|Ambiguous| C[Ask for clarification]
    C --> R
    P -->|Unsupported| F
```

Use explicit Python control flow for the initial workflow. Configure one repair attempt by default and a hard maximum of two repairs per user request. All provider calls share a separate deadline and total request budget. Classify correctable syntax/reference errors and insufficient authorized context as potential repair opportunities. Recheck current access when obtaining additional context and validate every revised proposal. Policy denials and prohibited operations terminate without repair. A successful empty result is returned as an outcome, and business ambiguity prompts clarification.

`online/main.py` contains the editable question, profile, catalog path, SQL display preference, and configured workflow limits. Run it using `python main.py` from `online/`. Invoke the same importable workflow from evaluation code. Display columns and rows, assumptions, truncation, optional SQL, and a concise explanation based on authorized results. Preserve the execution outcome if optional explanation generation fails.

Record a request ID, catalog/index and model versions, time, validation outcome, execution category, result size, repair count, and reported token usage in redacted local audit logs. Distinguish configuration, grounding, proposal, authorization, execution, and provider failures in terminal output.

The following are proposed starting settings for pilot measurement. Review the settings with the user before enterprise use.

| Setting | Proposed default |
| --- | --- |
| Request deadline | 30 seconds |
| PostgreSQL statement / lock timeout | 3 seconds / 500 milliseconds |
| Returned result limit | 200 rows and 1 MiB payload |
| Concurrent database queries | 4 globally, 1 per profile login |
| Repair attempts | 1 default, 2 maximum |
| Total provider attempts | At most 7 within the request deadline |

**Output**. An independently runnable online script and auditable workflow with explicit success, clarification, denial, unsupported, and failure outcomes.

**Acceptance**. An end-to-end question uses the published index and restricted executor. Tests confirm the repair cap, failure classification, permission enforcement, successful empty results, and clear terminal output.

## Stage 8 — Offline refresh and schema evolution

**Location**. `offline/catalog/`, `offline/indexing/`, and both projects' integration tests.

Run `offline/main.py` after migrations or when catalog freshness requires a rebuild. Test the following changes against a controlled PostgreSQL database.

| Change scenario | Expected behavior |
| --- | --- |
| Add an unapproved table | Discovery occurs, while retrieval eligibility remains restricted |
| Add and approve synthetic `seller_targets` | A new catalog/index version exposes only the approved seller-target view and columns |
| Rename or remove a column | Refresh detects the change, flags affected business definitions, and prevents stale execution |
| Revoke access | Online live permission checks restrict context and execution immediately |
| Change embedding model or dimensions | Rebuild compatible indexes and publish a new version |
| Failed or concurrent refresh | Active readers can use a complete version, and failed publication leaves the previous version intact |

Resolve possible object renames explicitly before reusing curated definitions. Test a revocation or schema change between retrieval and execution. Verify that the online project reports stale or incompatible artifacts without altering the offline catalog.

**Output**. A tested refresh procedure, schema-evolution fixtures, and documented recovery steps.

**Acceptance**. Approved changes become discoverable after refresh. Live checks immediately enforce revocations and incompatible structural changes. Publication never exposes a partially built or incompatible version.

## Stage 9 — Evaluation and readiness

**Location**. `offline/tests/`, `online/tests/`, and online evaluation code calling the normal query workflow.

Build a reference set of approximately 30–50 questions with expected result data, access profiles, required tables/view objects and joins, or expected clarification, denial, and unsupported outcomes. Derive answerable reference results from independently authored and reviewed PostgreSQL queries. Keep held-out evaluation questions out of prompt examples and index-tuning examples.

Include business cases for delivered item sales, late deliveries, repeat customers, date ranges, unknown categories, missing values, and fanout. Include adversarial SQL, permission revocations, timeouts, malformed provider responses, and stale artifacts. Compare results with appropriate handling of ordering, duplicates, dates, NULL values, and decimal precision.

| Measure | Proposed starting target |
| --- | --- |
| Required-object and join-path recall | At least 95% of answerable cases retrieve all required context |
| Result correctness | At least 90% of answerable cases match the verified result |
| Mandatory denial, ambiguity, and execution-control cases | All behave as specified |
| Successful-query p95 latency under pilot load | At or below 12 seconds |
| Provider cost | Average at or below US$0.02 per evaluated request, with a proposed US$5 cap per benchmark run |

Count provider errors, unexpected abstentions, missing context, and invalid results in the appropriate denominators. Run simulated provider tests during development and a live Bailian plus DeepSeek end-to-end evaluation after credentials are supplied. Treat the proposed targets as pilot baselines to review against measured outcomes.

Record the dataset checksum, PostgreSQL and Python versions, active catalog/index version, provider model settings, case results, cost estimates, latency, and remaining limitations. Diagnose retrieval, generation, validation, execution, and explanation problems by phase.

**Output**. A reproducible evaluation report and local readiness assessment. See the [Stage 9 evaluation guide](stage-9-evaluation.md) for the final independent holdout results and remaining deployment decisions.

**Acceptance**. Mandatory authorization and operation controls pass, live retrieval and correctness are measured against agreed targets, and outstanding enterprise deployment decisions are recorded.

## Stage 10 — Optional AI reflection experiment

After measuring the baseline, evaluate a focused DeepSeek review for difficult analytical questions involving join cardinality, aggregation grain, filters, dates, and metric definitions. The review may produce structured findings and a proposed revision. Place review before final validation and keep revisions within the existing request budget and authorization policy.

**Output**. An experiment report comparing the baseline and reflection-enabled workflow on the same held-out questions.

**Acceptance**. Enable reflection for a defined set of questions only if a measured correctness improvement justifies cost and latency and mandatory controls continue to pass.
