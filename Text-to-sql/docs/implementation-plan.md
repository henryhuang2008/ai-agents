# Implementation plan

Date: 2026-12-10  
Current direction: two separate Python projects, `offline/` for preparing the catalog and retrieval indexes, and `online/` for answering questions using the published artifacts. Each project has its own `main.py`. The local pilot has verified ingestion, catalog preparation, live Bailian indexing and grounding, DeepSeek SQL generation, restricted execution, bounded repair, schema evolution, and independent held-out evaluation. Enterprise deployment decisions remain separate. The delivery phases below describe the implemented architecture and acceptance criteria.

Follow the [implementation TODO](todo.md) for stage dependencies and progress, the [detailed stage guide](stages.md) for technical tasks, outputs, and acceptance criteria, and the [Stage 0 decisions](stage-0-decisions.md) for setup instructions and the proposed local pilot baseline.

## Objective and scope

Build an enterprise-oriented PostgreSQL text-to-SQL application covering:

1. Schema grounding.
2. Query generation.
3. Validation.
4. Safe execution against enterprise databases.

The working recommendation is LlamaIndex for grounding and generation, with application-owned authorization, validation, execution, and auditing. Begin with one e-commerce business domain before expanding database coverage.

Use DeepSeek for the LLM and Alibaba Cloud Bailian for embeddings. The user will supply both provider API keys through environment variables later.

The initial version supports analytical reads through the online Python script, with data ingestion and catalog preparation handled by the offline project. Database writes from the query workflow, an unrestricted autonomous SQL agent, a web API, production deployment, and cross-database queries are outside the initial scope.

## Proposed technology

| Component | Choice | Responsibility |
| --- | --- | --- |
| Database | PostgreSQL | Data, permissions, views, row policies, execution limits |
| Entry points | `offline/main.py` and `online/main.py` | Configure and run each project's workflow independently |
| Data contracts | Pydantic | Validate structured SQL proposals and workflow outcomes |
| Grounding and generation | LlamaIndex | Retrieve permitted schema and context; generate SQL |
| LLM provider | DeepSeek | SQL proposals, clarification, and result explanations |
| Embedding provider | Alibaba Cloud Bailian / Model Studio | Embed approved catalog context and retrieval questions |
| Database access | SQLAlchemy and psycopg | Metadata inspection and controlled database connections |
| SQL inspection | SQLGlot with PostgreSQL dialect | Parse statements and inspect referenced objects and constructs |
| Business metadata | Version-controlled YAML initially | Metric definitions, descriptions, terminology, approved joins |
| Evaluation | pytest and curated cases | Grounding, result correctness, permissions, and execution controls |
| Catalog and retrieval storage | Local versioned snapshots and persistent indexes initially | Publish offline artifacts for online retrieval |
| Optional retrieval storage | PostgreSQL full-text search and pgvector | Add only if retrieval evaluation justifies them |

The local database targets PostgreSQL 17. The initial DeepSeek evaluation model is `deepseek-flash`. Read `DEEPSEEK_API_KEY` and `DASHSCOPE_API_KEY` from the environment. The user will supply the keys later, along with any required Bailian workspace settings. Verify model availability, dimensions, and LlamaIndex adapter support during provider integration. Verify that the generation path does not automatically execute queries.

## Architecture

```mermaid
flowchart TD
    subgraph Offline[offline/main.py]
        S[PostgreSQL metadata] --> T[Build and version catalog]
        U[Curated business definitions] --> T
        T --> V[Create Bailian embeddings and indexes]
        V --> W[Publish catalog and index version]
    end
    W --> P[(Persisted catalog and indexes)]
    subgraph Online[online/main.py]
        A[Question] --> B[Resolve configured access profile and domain]
        B --> C[Retrieve authorized schema and business context]
        C --> D[Expand permitted join paths]
        D --> E[Generate SQL, parameters, and assumptions]
        E --> F[Validate SQL and current authorization]
        F --> G[Execute with restricted PostgreSQL role]
        G --> H[Return bounded results and grounded explanation]
    end
    P --> C
```

Only the execution module executes generated SQL. LlamaIndex tools must not provide a path around validation or the executor. Bounded regeneration for correctable failures must re-enter the full validation path; authorization failures must not trigger attempts to bypass restrictions.

DeepSeek receives the authorized question and grounded context for generation. Explanations may also use authorized, bounded results. Bailian embeds permitted catalog text and user questions for retrieval. Configure both providers explicitly so LlamaIndex cannot silently fall back to another provider. Provider credentials and endpoints are separate from PostgreSQL credentials and from each other.

## Project structure and entry points

```text
Text-to-sql/
├── offline/
│   ├── main.py
│   ├── pyproject.toml
│   ├── ingestion/
│   ├── migrations/
│   ├── catalog/
│   ├── indexing/
│   ├── config/
│   └── tests/
├── online/
│   ├── main.py
│   ├── pyproject.toml
│   ├── grounding/
│   ├── generation/
│   ├── validation/
│   ├── execution/
│   ├── workflow/
│   ├── evaluation/
│   └── tests/
├── data/
│   └── catalog/       # Published catalog versions and retrieval indexes
└── docs/
    ├── implementation-plan.md
    ├── stage-0-decisions.md
    ├── stage-1-setup.md
    ├── stage-2-catalog.md
    ├── stage-3-indexing.md
    ├── stage-4-grounding.md
    ├── stage-5-generation.md
    ├── stage-6-execution.md
    ├── stage-7-workflow.md
    ├── stage-8-evolution.md
    ├── stage-9-evaluation.md
    ├── todo.md
    └── stages.md
```

The offline and online projects have independent code, dependencies, configuration, and tests. Their interface is the persisted, versioned catalog and retrieval index in `data/catalog/`. The offline project first prepares approved profile metadata in `data/catalog/prepared/` and publishes a complete indexed version through `data/catalog/active.json` after index construction. The published artifacts contain approved schema metadata, business definitions, join relationships, access eligibility, and embedding compatibility information. The online project reads the artifacts and checks their version and compatibility. It can be run independently once a usable indexed catalog has been published.

Run the offline project to inspect the source database, prepare business metadata, build embeddings and indexes, and publish a catalog. Its `main.py` contains editable defaults for catalog refresh and indexing. Dataset ingestion and migrations also belong under `offline/`.

```powershell
cd offline
python main.py
```

Run the online project after the initial offline build.

```powershell
cd ../online
python main.py
```

Define editable defaults at the top of `online/main.py`, including the question, access profile, and whether to display the generated SQL. The script uses these values directly. It invokes the grounding, generation, validation, and execution workflow and displays the bounded results, assumptions, and optional generated SQL in the terminal. If clarification is needed, it can prompt interactively. Keep the workflow in importable online Python modules so evaluation can call the same implementation.

The local operator selects a configured access profile. Each profile uses its own restricted PostgreSQL credentials. Catalog refresh uses the offline project's configured catalog credentials. The online project has access to the published catalog and the required live metadata and query privileges. Local execution assumes a trusted operator with access to the relevant credentials. Enterprise identity mapping remains a deployment decision.

Provider-backed commands read their configuration when invoked. Missing API keys produce a clear configuration error. Catalog inspection, local database setup, and tests with simulated providers can run before the user supplies the keys.

## First domain and dataset

Proposed source: [Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

Database: `commerce_analytics`. Source tables: `commerce` schema. Approved reporting views may live in an `analytics` schema.

| Table | Grain and key considerations |
| --- | --- |
| `customers` | Customer record linked to an order; distinguish `customer_id` from repeat-customer identifier `customer_unique_id` |
| `orders` | One order, identified by `order_id` |
| `order_items` | One order item; validate composite key `(order_id, order_item_id)` |
| `products` | One product, identified by `product_id` |
| `sellers` | One seller, identified by `seller_id` |
| `order_payments` | One payment entry; validate `(order_id, payment_sequential)` before enforcing uniqueness |
| `order_reviews` | One source review record; profile duplicates and multiple records per order; do not assume `review_id` is unique |
| `category_translations` | Category-name mapping; profile uniqueness before enforcing a key |

Inspect source files and confirm dataset terms before loading. Preserve source records and document any cleaning. Add foreign keys only after checking referential integrity; document exceptions rather than silently discarding rows.

The dataset is historical. Evaluation questions must use explicit dates covered by the loaded data. It does not establish profit, refunds, or inventory metrics.

## Schema catalog and grounding

The offline project automatically extracts qualified names, column types, nullability, keys, relationships, view metadata, and PostgreSQL comments. It supplements this with curated descriptions, metric definitions, approved join paths, and synonyms, then persists the catalog and embeddings for online use.

Store stable qualified object identifiers, metadata fingerprints, source timestamps, business-metadata versions, catalog versions, and eligibility/access metadata. Resolve authorization before retrieval and relationship expansion. Separate retrieval partitions or filtering must prevent unauthorized metadata reaching the model; filtering only the final SQL is insufficient.

Include the Bailian embedding model, dimensions, endpoint/region identity, and text-preparation version in index metadata. Indexing and query retrieval must use compatible embeddings. A change to the embedding model or dimensions requires a new index and re-embedding; do not mix incompatible vectors in one index.

The online project embeds the question using the compatible Bailian configuration and retrieves candidate tables from the published index using names, descriptions, columns, and business terms. Expand through declared foreign keys and approved relationships so bridge tables are not omitted. Ask for clarification if multiple join paths or metric meanings remain plausible.

Do not embed every database row by default. Start without row retrieval; introduce explicitly approved categorical values only when evaluation demonstrates a need. Treat comments, retrieved values, and source text as data rather than instructions.

## Schema change synchronization

1. Run the offline project after migrations and whenever the catalog must be refreshed. A scheduler may invoke `offline/main.py` at a configurable interval.
2. Compare structural and access metadata with the active catalog; distinguish additions, changes, deletions, and permission changes.
3. Check exposure policy for new objects. Discovery does not automatically grant users access.
4. Refresh affected descriptions, relationships, retrieval entries, and embeddings; remove dropped objects and invalidate stale caches.
5. Publish a complete new catalog version atomically. Retain the previous usable version if synchronization fails, and expose freshness status.
6. At online startup, check catalog freshness and embedding compatibility. If the catalog is missing, expired, or incompatible, report that the offline project must publish an updated catalog before retrieval.
7. Check current permissions before retrieving context and revalidate current schema and permissions before execution. A catalog snapshot is not the final authority on access.

Preserve human-maintained metadata across refreshes using explicit mappings. A renamed object may appear as a drop and addition; do not silently attach old business definitions to a different object. Mark incomplete business context and request clarification where that affects correctness.

For the initial eight tables, rebuilding the permitted retrieval index is acceptable. Adopt incremental updates when measured catalog size or refresh cost warrants them.

## Generation, validation, and execution contracts

Generation returns a structured proposal containing SQL, separately bound parameters, selected catalog objects, assumptions, and any clarification request. The model does not decide authorization or receive database credentials. The configured local access profile and database role are resolved by trusted application code, never accepted as authoritative model output.

Validation must check PostgreSQL parsing, a single permitted read statement including allowed CTE forms, qualified object resolution, parameter contracts, current object permissions, and policy on functions and system catalogs. Reject writes, DDL, session changes, locking clauses, prohibited functions, and unapproved objects. A `SELECT` prefix check is insufficient; SQL parsing also does not prove business correctness or safety.

The executor uses a fresh connection per query with a role without write privileges and with narrowly granted object access. Configure a controlled search path, transaction read-only mode, statement and lock timeouts, bounded result retrieval, cancellation, and concurrency limits. Do not use a superuser or table-owner role for user queries. Where row-level security is required, verify it under the actual execution role.

Inspect a query plan with `EXPLAIN` when useful; do not use `EXPLAIN ANALYZE` as a harmless validation step because it executes the query. Plan estimates do not replace execution limits. Bound returned rows without silently changing the meaning of aggregates or reporting a truncated result as complete.

Generate explanations only from authorized, bounded results. Report truncation, assumptions, and failures clearly. Audit correlation IDs, catalog/model versions, validation outcomes, execution status, latency, and policy decisions. Redact or omit sensitive parameters and result values.

## Bounded repair and optional reflection

Include a validation-and-repair loop for correctable syntax/reference failures or insufficient authorized context. Default to one repair attempt, with a hard maximum of two repairs per user request; every revised proposal must pass the complete validation and current-authorization checks. Apply a separate total provider-request/time budget so transport retries cannot multiply the loop.

Do not repair around access denials or prohibited operations. Ask for clarification when business meaning is ambiguous, and do not treat an empty result as an automatic reason to change filters. Send only sanitized errors and authorized context back to DeepSeek.

A separate DeepSeek reflection step for table grain, join cardinality, dates, and metrics is optional future work. Evaluate it against a baseline for result correctness, regressions, latency, and cost. Reflection does not replace application validation or database enforcement.

## Delivery phases

### Phase 1: Foundation and data

- Configure the independent `offline/` and `online/` Python projects and their dependency management.
- Read separate DeepSeek and Bailian settings from environment variables. The user will supply the API keys later. Confirm the actual workspace settings and provider compatibility in Phase 3.
- Set up local PostgreSQL, ingestion credentials, and a separate restricted query role.
- Acquire and profile the Olist source files in the offline project; implement reproducible loading and documented cleaning.
- Create source tables, validated relationships, approved views, and indexes justified by queries.
- Seed two application access profiles, such as sales and delivery analysts.

Exit condition: reproducible ingestion, recorded quality checks, and direct database evidence that query roles have only their intended privileges.

### Phase 2: Offline catalog and business definitions

- Implement automatic PostgreSQL inspection and versioned catalog snapshots in `offline/catalog/`.
- Add YAML definitions for metrics, table grain, dates, customer identity, and approved joins.
- Implement offline synchronization and eligibility filtering, and define the persistent artifact format consumed by the online project.
- Establish initial definitions such as item sales: sum of item prices for delivered orders, excluding freight. Treat this as a proposed definition until reviewed.

Exit condition: additions, alterations, deletions, and access changes produce correct catalog updates without exposing unauthorized metadata.

### Phase 3: Grounding and SQL generation

- Build and persist Bailian embeddings and retrieval indexes in the offline project.
- Add online LlamaIndex retrieval over the published indexes for permitted catalog entries.
- Expand candidates using permitted join paths and business definitions.
- Generate structured SQL proposals through DeepSeek without automatic execution; validate returned structure in application code rather than assuming compatibility guarantees it.
- Verify each provider independently, including authentication, timeouts, rate limits, response handling, and returned embedding dimensions. Configure bounded retries and no silent provider fallback.
- Support clarification and explicit unsupported-question responses.

Exit condition: evaluation captures required-table and join-path recall, and confirms that generation cannot call the executor directly.

### Phase 4: Validation and controlled execution

- Implement parsing, object resolution, parameter checks, and SQL policy.
- Add restricted execution, limits, cancellation, and optional plan inspection.
- Verify independent script invocations and fresh query connections keep role and session settings isolated.
- Add bounded recovery paths with the repair and total-request budgets above, and redact audit events.

Exit condition: prohibited operations and unauthorized access are rejected, and all model-generated executions pass through the validator and restricted executor.

### Phase 5: Python entry points and observability

- Add `offline/main.py` with editable defaults for catalog preparation and index publication.
- Add `online/main.py` with editable defaults for queries, the access profile, and SQL display, plus interactive clarification.
- Display SQL when requested, assumptions, execution outcome, bounded results, and explanations according to access policy.
- Report configuration and catalog freshness, request tracing, and operational failures in the terminal and redacted audit logs.

Exit condition: running `python main.py` in `offline/` publishes a usable catalog, and running `python main.py` in `online/` answers questions using that catalog. Both workflows can be traced without exposing credentials or unauthorized data.

### Phase 6: Evaluation and schema evolution

- Build approximately 30-50 verified business cases with expected results and required context.
- Include multi-table joins, item/payment fanout, dates, missing values, customer identity, ambiguity, and unsupported metrics.
- Add adversarial SQL, permission, timeout, truncation, catalog freshness, and cross-user isolation cases.
- Evaluate provider failures, malformed DeepSeek responses, and embedding model/dimension changes. Confirm unauthorized metadata is never included in user-triggered provider requests.
- Introduce a clearly labeled synthetic `seller_targets` table to verify discovery, eligibility, retrieval, and new-query behavior.
- Record retrieval recall, result correctness, clarification behavior, rejected-operation outcomes, latency, and cost.

Exit condition: all mandatory authorization and prohibited-operation cases pass; business-accuracy and performance release thresholds are documented and met before any enterprise rollout.

## Evaluation principles

Compare query results rather than exact SQL strings, with deliberate handling of ordering, nulls, timestamps, and numeric precision. Keep a held-out set separate from retrieval examples. Run database-dependent controls against PostgreSQL, not only mocks or SQLite.

No fixed accuracy or latency result is claimed at planning time. Establish a baseline, investigate failures, and agree release thresholds before deployment. A passing benchmark does not prove unrestricted safety or correctness.

## Open decisions

- Choose the enterprise deployment environment and PostgreSQL compatibility target. The local prototype uses PostgreSQL 17 and Olist.
- Confirm the Bailian workspace, region, API endpoint, model availability, embedding dimensions, and provider request limits. Evaluate the initial model settings before selecting production settings.
- Confirm enterprise identity and database permission mapping if the standalone script is later deployed in a shared environment.
- Review metric definitions, approved views, sensitive fields, and permitted metadata.
- Choose catalog freshness interval, audit retention, resource limits, and release thresholds.
