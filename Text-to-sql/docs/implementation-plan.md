# Implementation plan

Date: 2026-12-10  
Status as of 2026-12-15. The authenticated API, bounded recovery, schema refresh, and catalog-only held-out evaluation were verified locally. Live Bailian recall and enterprise release verification remain open. [Service guide](stages-6-8-service.md) · [Evaluation](stage-9-evaluation.md)

The detailed work checklist, stage dependencies, and completion gates are in [Implementation TODO](todo.md).

## Objective and scope

Build an enterprise-oriented PostgreSQL text-to-SQL application covering:

1. Schema grounding.
2. Query generation.
3. Validation.
4. Safe execution against enterprise databases.

The working recommendation is LlamaIndex for grounding and generation, with application-owned authorization, validation, execution, and auditing. Begin with one e-commerce business domain before expanding database coverage.

Provider decisions confirmed by the user: DeepSeek for the LLM and Alibaba Cloud Bailian for embeddings. This update is documentation only; it does not add application code or configuration files.

The initial version supports analytical reads. Database writes, an unrestricted autonomous SQL agent, production deployment, and cross-database queries are outside the initial scope.

## Proposed technology

| Component | Choice | Responsibility |
| --- | --- | --- |
| Database | PostgreSQL | Data, permissions, views, row policies, execution limits |
| API | FastAPI and Pydantic | Request/response contracts and application entry points |
| Grounding and generation | LlamaIndex | Retrieve permitted schema and context; generate SQL |
| LLM provider | DeepSeek | SQL proposals, clarification, and result explanations |
| Embedding provider | Alibaba Cloud Bailian / Model Studio | Embed approved catalog context and retrieval questions |
| Database access | SQLAlchemy and psycopg | Metadata inspection and controlled database connections |
| SQL inspection | SQLGlot with PostgreSQL dialect | Parse statements and inspect referenced objects and constructs |
| Business metadata | Version-controlled YAML initially | Metric definitions, descriptions, terminology, approved joins |
| Evaluation | pytest and curated cases | Grounding, result correctness, permissions, and execution controls |
| Optional retrieval storage | PostgreSQL full-text search and pgvector | Add only if retrieval evaluation justifies them |

The local database targets PostgreSQL 17. The initial DeepSeek evaluation model is `deepseek-flash`. The user will add Bailian workspace settings to the environment during provider integration, when model availability, dimensions, and LlamaIndex adapter support will be verified. See the [provider integration plan](provider-plan.md). Verify that the generation path does not automatically execute queries.

## Architecture

```mermaid
flowchart TD
    A[Authenticated question] --> B[Resolve permissions and domain]
    B --> C[Retrieve authorized schema and business context]
    C --> D[Expand permitted join paths]
    D --> E[Generate SQL, parameters, and assumptions]
    E --> F[Validate SQL and current authorization]
    F --> G[Execute with restricted PostgreSQL role]
    G --> H[Return bounded results and grounded explanation]
    S[PostgreSQL metadata] --> T[Versioned catalog synchronization]
    U[Curated business definitions] --> T
    T --> C
```

Only the execution service executes generated SQL. LlamaIndex tools must not provide a path around validation or the executor. Bounded regeneration for correctable failures must re-enter the full validation path; authorization failures must not trigger attempts to bypass restrictions.

DeepSeek receives the authorized question and grounded context for generation; explanations may also use authorized, bounded results. Bailian embeds permitted catalog text and user questions for retrieval. Configure both providers explicitly so LlamaIndex cannot silently fall back to another provider. Provider credentials and endpoints are separate from PostgreSQL credentials and from each other.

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

Automatically extract qualified names, column types, nullability, keys, relationships, view metadata, and PostgreSQL comments. Supplement this with curated descriptions, metric definitions, approved join paths, and synonyms.

Store stable qualified object identifiers, metadata fingerprints, source timestamps, business-metadata versions, catalog versions, and eligibility/access metadata. Resolve authorization before retrieval and relationship expansion. Separate retrieval partitions or filtering must prevent unauthorized metadata reaching the model; filtering only the final SQL is insufficient.

Include the Bailian embedding model, dimensions, endpoint/region identity, and text-preparation version in index metadata. Indexing and query retrieval must use compatible embeddings. A change to the embedding model or dimensions requires a new index and re-embedding; do not mix incompatible vectors in one index.

Retrieve candidate tables using names, descriptions, columns, and business terms. Expand through declared foreign keys and approved relationships so bridge tables are not omitted. Ask for clarification if multiple join paths or metric meanings remain plausible.

Do not embed every database row by default. Start without row retrieval; introduce explicitly approved categorical values only when evaluation demonstrates a need. Treat comments, retrieved values, and source text as data rather than instructions.

## Schema change synchronization

1. Inspect PostgreSQL after migrations, on a configurable periodic schedule, and through an authorized refresh action.
2. Compare structural and access metadata with the active catalog; distinguish additions, changes, deletions, and permission changes.
3. Check exposure policy for new objects. Discovery does not automatically grant users access.
4. Refresh affected descriptions, relationships, retrieval entries, and embeddings; remove dropped objects and invalidate stale caches.
5. Publish a complete new catalog version atomically. Retain the previous usable version if synchronization fails, and expose freshness status.
6. Revalidate current schema and permissions before execution. A catalog snapshot is not the final authority on access.

Preserve human-maintained metadata across refreshes using explicit mappings. A renamed object may appear as a drop and addition; do not silently attach old business definitions to a different object. Mark incomplete business context and request clarification where that affects correctness.

For the initial eight tables, rebuilding the permitted retrieval index is acceptable. Adopt incremental updates when measured catalog size or refresh cost warrants them.

## Generation, validation, and execution contracts

Generation returns a structured proposal containing SQL, separately bound parameters, selected catalog objects, assumptions, and any clarification request. The model does not decide authorization or receive database credentials. User identity and role are resolved by trusted application code, never accepted as authoritative model output.

Validation must check PostgreSQL parsing, a single permitted read statement including allowed CTE forms, qualified object resolution, parameter contracts, current object permissions, and policy on functions and system catalogs. Reject writes, DDL, session changes, locking clauses, prohibited functions, and unapproved objects. A `SELECT` prefix check is insufficient; SQL parsing also does not prove business correctness or safety.

The executor uses a role without write privileges and with narrowly granted object access. Configure a controlled search path, transaction read-only mode, statement and lock timeouts, bounded result retrieval, cancellation, and concurrency limits. Do not use a superuser or table-owner role for user queries. Where row-level security is required, verify it under the actual execution role and connection-pool behavior.

Inspect a query plan with `EXPLAIN` when useful; do not use `EXPLAIN ANALYZE` as a harmless validation step because it executes the query. Plan estimates do not replace execution limits. Bound returned rows without silently changing the meaning of aggregates or reporting a truncated result as complete.

Generate explanations only from authorized, bounded results. Report truncation, assumptions, and failures clearly. Audit correlation IDs, catalog/model versions, validation outcomes, execution status, latency, and policy decisions. Redact or omit sensitive parameters and result values.

## Bounded repair and optional reflection

Include a validation-and-repair loop for correctable syntax/reference failures or insufficient authorized context. Default to one repair attempt, with a hard maximum of two repairs per user request; every revised proposal must pass the complete validation and current-authorization checks. Apply a separate total provider-request/time budget so transport retries cannot multiply the loop.

Do not repair around access denials or prohibited operations. Ask for clarification when business meaning is ambiguous, and do not treat an empty result as an automatic reason to change filters. Send only sanitized errors and authorized context back to DeepSeek.

A separate DeepSeek reflection step for table grain, join cardinality, dates, and metrics is optional future work. Evaluate it against a baseline for result correctness, regressions, latency, and cost. Reflection does not replace application validation or database enforcement. See Stages 6 and 10 in [the checklist](todo.md).

## Delivery phases

### Phase 1: Foundation and data

- Configure the Python project and dependency management.
- Reserve separate DeepSeek and Bailian settings in the environment template. Confirm the actual workspace settings and provider compatibility in Phase 3.
- Set up local PostgreSQL, ingestion credentials, and a separate restricted query role.
- Acquire and profile the Olist source files; implement reproducible loading and documented cleaning.
- Create source tables, validated relationships, approved views, and indexes justified by queries.
- Seed two application access profiles, such as sales and delivery analysts.

Exit condition: reproducible ingestion, recorded quality checks, and direct database evidence that query roles have only their intended privileges.

### Phase 2: Catalog and business definitions

- Implement automatic PostgreSQL inspection and versioned catalog snapshots.
- Add YAML definitions for metrics, table grain, dates, customer identity, and approved joins.
- Implement synchronization and eligibility filtering.
- Establish initial definitions such as item sales: sum of item prices for delivered orders, excluding freight. Treat this as a proposed definition until reviewed.

Exit condition: additions, alterations, deletions, and access changes produce correct catalog updates without exposing unauthorized metadata.

### Phase 3: Grounding and SQL generation

- Add LlamaIndex retrieval over permitted catalog entries using Bailian embeddings.
- Expand candidates using permitted join paths and business definitions.
- Generate structured SQL proposals through DeepSeek without automatic execution; validate returned structure in application code rather than assuming compatibility guarantees it.
- Verify each provider independently, including authentication, timeouts, rate limits, response handling, and returned embedding dimensions. Configure bounded retries and no silent provider fallback.
- Support clarification and explicit unsupported-question responses.

Exit condition: evaluation captures required-table and join-path recall, and confirms that generation cannot call the executor directly.

### Phase 4: Validation and controlled execution

- Implement parsing, object resolution, parameter checks, and SQL policy.
- Add restricted execution, limits, cancellation, and optional plan inspection.
- Verify connection pooling cannot leak identity, role, or session settings across users.
- Add bounded recovery paths with the repair and total-request budgets above, and redact audit events.

Exit condition: prohibited operations and unauthorized access are rejected, and all model-generated executions pass through the validator and restricted executor.

### Phase 5: API and observability

- Add query, clarification, and authorized catalog-refresh interfaces.
- Return SQL, assumptions, execution outcome, bounded results, and explanations according to access policy.
- Add health checks, catalog freshness visibility, request tracing, and operational failure reporting.

Exit condition: end-to-end requests can be traced without exposing credentials or unauthorized data.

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
- Confirm enterprise authentication and database permission mapping.
- Review metric definitions, approved views, sensitive fields, and permitted metadata.
- Choose refresh frequency, audit retention, resource limits, and release thresholds.
- Decide whether a user interface is needed after the API works; Streamlit is optional.
