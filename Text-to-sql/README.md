# Enterprise PostgreSQL Text-to-SQL

A planned analytics application that turns business questions into validated SQL and executes it through a restricted PostgreSQL service.

The working design uses LlamaIndex for schema/context retrieval, DeepSeek for SQL generation and explanations, and Alibaba Cloud Bailian for embeddings, with application-owned validation and execution. The proposed first domain is e-commerce sales and delivery using the Olist public dataset.

## Documentation

- [Implementation plan](docs/implementation-plan.md): requirements, architecture, delivery phases, and acceptance criteria.
- [Implementation TODO](docs/todo.md): detailed staged checklist and completion gates.
- [Project structure](docs/project-structure.md): directory responsibilities and module boundaries.
- [Provider integration plan](docs/provider-plan.md): DeepSeek and Bailian responsibilities, configuration decisions, and verification.
- [Conversation notes](docs/conversation-notes.md): requirements, recommendations, assumptions, and open decisions from the discussion.

## Current status

Documentation and directory scaffold only. There is no runnable application, database, dataset, dependency configuration, or implemented security control yet. No database connection or model credentials are required for this scaffold.

Begin with Phase 1 in the implementation plan. Application code and dependencies will be introduced during implementation.
