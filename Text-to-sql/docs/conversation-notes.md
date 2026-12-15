# Conversation notes

Recorded on 2026-12-10. This is a summary of the project discussion, not a verbatim transcript.

## Explicit user requirements

- Build a text-to-SQL application for a realistic business case.
- Support schema grounding, query generation, validation, and safe execution against enterprise databases.
- Target PostgreSQL.
- Use DeepSeek as the LLM provider and Alibaba Cloud Bailian as the embedding provider.
- Account for many tables and tables added after initial setup.
- Save the discussion, implementation plan, and project structure in the repository.
- Keep the provider update documentation-only; do not write application code or configuration files.

## Working technical direction

The discussion initially compared direct LLM calls with LlamaIndex. Direct calls remain viable, particularly with a small schema or an existing retrieval service, but require implementing schema retrieval and context assembly.

Given the concern about many tables, the final recommendation is LlamaIndex for schema/context retrieval and SQL generation, with application-owned permissions, validation, and execution. This is a working design recommendation, not an implemented system or evidence that one framework guarantees better accuracy.

LangGraph remains an optional future orchestration layer if clarification, bounded retries, or branching become difficult to manage. It is not required initially. A separate vector database is also not required initially.

Proposed stack: Python, FastAPI, Pydantic, LlamaIndex, SQLAlchemy, psycopg, SQLGlot, and PostgreSQL. The user subsequently selected DeepSeek for the LLM and Alibaba Cloud Bailian for embeddings. Exact model IDs, Bailian region/workspace endpoint, and embedding dimensions remain to be selected.

## Provider decisions

- DeepSeek handles SQL proposal generation, clarification, and explanations of authorized results.
- Bailian handles embeddings for approved schema/business context and retrieval questions.
- LlamaIndex coordinates retrieval and generation with these explicitly configured providers; another provider must not be selected silently through defaults.
- Both providers expose OpenAI-compatible API interfaces. This is API compatibility, not a decision to use OpenAI as a provider, and does not guarantee identical features or adapter behavior.
- Bailian console access is not the API endpoint. Select the endpoint and API key for the actual region/workspace.
- Changes to the embedding model or dimensions require re-embedding and a compatible new index.
- Public API documentation was reviewed; no authenticated provider request or live integration test has been performed.
- The user clarified that this update must not include code. Only Markdown documentation is updated.

Details and official references are recorded in the [provider integration plan](provider-plan.md).

## Schema handling

- Extract table/view structure, types, keys, relationships, and existing comments automatically from PostgreSQL.
- Curate business meaning: metric definitions, synonyms, table grain, reporting dates, and undeclared join relationships.
- LLM-written descriptions can be drafts; inferred business rules need review.
- Retrieve only authorized metadata and expand candidate tables through permitted join paths.
- Do not assume selecting the most similar tables alone finds every required bridge table.
- Optional approved value retrieval can help map user terms to actual values; embedding every row is not the default.

## New and changed tables

LlamaIndex's retrieval index does not automatically remain synchronized with PostgreSQL.

The proposed solution is a versioned schema catalog refreshed after migrations, periodically, and through an authorized manual refresh. Detect added/changed/dropped objects and permission changes, refresh the retrieval index, invalidate affected caches, and publish catalog versions consistently.

Discovering a new table does not automatically expose it to every user. Preserve curated business metadata, flag unresolved meanings, and check current schema/access before executing a query. Refresh frequency and new-object exposure policy remain to be decided.

## Proposed real-world domain

Recommendation: e-commerce sales and delivery using the public Olist dataset loaded into PostgreSQL database `commerce_analytics` and schema `commerce`.

Initial tables:

1. `customers`
2. `orders`
3. `order_items`
4. `products`
5. `sellers`
6. `order_payments`
7. `order_reviews`
8. `category_translations`

Olist is a recommendation awaiting explicit domain confirmation. The dataset has not been downloaded or profiled in this repository.

Important modeling notes: item/payment joins can inflate totals; customer records differ from unique customer identities; review records need profiling before assigning uniqueness; sales and reporting dates need explicit definitions.

Sample questions:

- What were monthly item sales during 2018?
- Which categories had the highest sales value?
- Which sellers had the highest late-delivery rate?
- How does late delivery relate to review scores?
- What percentage of customers placed more than one order?
- Which states had the highest average freight cost?

A proposed initial metric is item sales: sum of item prices for delivered orders, excluding freight. This requires review rather than being assumed to be a universal revenue definition.

The dataset is historical and does not supply the cost, inventory, or refund information needed for those analyses. A later synthetic `seller_targets` extension can test discovery of newly added tables; it must be labeled synthetic.

## Validation and safe execution

- SQL generation must not automatically execute queries through an unguarded tool.
- Validate parsed PostgreSQL SQL, permitted objects and functions, parameters, and current authorization.
- SQLGlot inspection is useful but does not establish query safety or business correctness by itself.
- Enforce access through restricted PostgreSQL roles, approved views, and row policies where required.
- Use read-only transactions, controlled session settings, timeouts, cancellation, bounded results, and concurrency controls.
- Do not rely on a `SELECT` prefix, model instructions, or generated user filters as the security boundary.
- Verify pooled connections do not retain another user's identity or session settings.
- Redact audit records and treat source text as untrusted context.

## Evaluation direction

Start with approximately 30-50 verified cases. Evaluate required-table and join-path recall, result correctness, ambiguity handling, permission boundaries, prohibited statements, resource limits, and schema evolution.

Compare results rather than exact SQL strings. Use PostgreSQL integration tests for database-specific behavior. Release accuracy and performance targets have not been agreed.

## Repair, reflection, and detailed stages

Following the discussion of the AI Reflection pattern, the initial design includes bounded validation and repair. Default to one repair and cap it at two per user request, with a separate total provider-request/time budget. Every revision must pass validation again. Authorization denials are rejected, business ambiguity triggers clarification, and empty results do not automatically trigger filter changes.

A separate model-review/reflection step remains optional and should be enabled only after evaluation demonstrates enough improvement to justify cost and latency. It is not an authorization or correctness guarantee.

The user requested a detailed staged task list. [Implementation TODO](todo.md) now records dependencies, unchecked tasks, deliverables, and completion gates, including bounded repair and an optional reflection experiment. This remains a documentation-only update.

## Current status and next step

Stage 1 implemented the local PostgreSQL setup, reproducible Olist ingestion, reporting views, and actual role checks. The user will add Bailian workspace settings to the local environment during provider integration. See the [local setup and verification](stage-1-setup.md).

Stage 2 added automatic PostgreSQL inspection, a versioned catalog, Olist business definitions, and live privilege checks. Stage 3 added provider configuration and schema grounding. DeepSeek passed a live smoke test and local grounding checks passed with simulated embeddings. Live Bailian verification awaits the workspace API base URL. See the [Stage 3 guide](stage-3-grounding.md).

## References

- [LlamaIndex Text-to-SQL Guide](https://developers.llamaindex.ai/python/examples/index_structs/struct_indices/sqlindexdemo/): the user's starting example; reviewed during the discussion.
- [Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), used for the verified local baseline.
