# Enterprise PostgreSQL Text-to-SQL

A planned analytics application that turns business questions into validated SQL and executes it through a restricted PostgreSQL service.

The working design uses LlamaIndex for schema/context retrieval, DeepSeek for SQL generation and explanations, and Alibaba Cloud Bailian for embeddings, with application-owned validation and execution. The proposed first domain is e-commerce sales and delivery using the Olist public dataset.

## Documentation

- [Implementation plan](docs/implementation-plan.md): requirements, architecture, delivery phases, and acceptance criteria.
- [Implementation TODO](docs/todo.md): detailed staged checklist and completion gates.
- [Stage 1 local setup](docs/stage-1-setup.md): run PostgreSQL and load, reset, and verify Olist.
- [Stage 2 schema catalog](docs/stage-2-catalog.md): refresh and verify authorized business context.
- [Stage 3 provider integration](docs/stage-3-grounding.md): configure providers, prepare indexes, and evaluate grounding.
- [Stage 4 SQL generation](docs/stage-4-generation.md): generate proposals and clarify ambiguous requests.
- [Stage 5 query execution](docs/stage-5-execution.md): validate and run bounded PostgreSQL queries.
- [Stages 6–8 query service](docs/stages-6-8-service.md): serve authenticated queries, recover within limits, and refresh the catalog.
- [Stage 9 evaluation](docs/stage-9-evaluation.md): reproduce held-out checks and review release gates.
- [Project structure](docs/project-structure.md): directory responsibilities and module boundaries.
- [Provider integration plan](docs/provider-plan.md): DeepSeek and Bailian responsibilities, configuration decisions, and verification.
- [Conversation notes](docs/conversation-notes.md): requirements, recommendations, assumptions, and open decisions from the discussion.

## Current status

The authenticated local API supports bounded recovery and catalog refresh. The live catalog-only benchmark verified 36 held-out cases against Olist. Live Bailian retrieval and enterprise rollout gates are tracked in the evaluation.
