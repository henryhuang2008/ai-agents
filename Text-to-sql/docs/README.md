# Project documentation

Prepared on 2026-12-10 from the project discussion.

| Document | Purpose |
| --- | --- |
| [Implementation plan](implementation-plan.md) | Architecture, work sequence, controls, and verification |
| [Implementation TODO](todo.md) | Detailed staged checklist, dependencies, deliverables, and completion gates |
| [Stage 1 local setup](stage-1-setup.md) | Start PostgreSQL and load, reset, and verify Olist |
| [Stage 2 schema catalog](stage-2-catalog.md) | Refresh structural metadata and verify profile-filtered business context |
| [Stage 3 provider integration](stage-3-grounding.md) | Configure providers, prepare profile indexes, and evaluate grounding |
| [Stage 4 SQL generation](stage-4-generation.md) | Generate typed SQL proposals and handle clarification |
| [Stage 5 query execution](stage-5-execution.md) | Validate and execute bounded queries under analyst permissions |
| [Stages 6–8 query service](stages-6-8-service.md) | Recover queries, run the authenticated API, and refresh the catalog |
| [Stage 9 evaluation](stage-9-evaluation.md) | Review held-out results and release readiness |
| [Project structure](project-structure.md) | Created directories and intended responsibilities |
| [Provider integration plan](provider-plan.md) | DeepSeek generation and Bailian embedding integration decisions |
| [Conversation notes](conversation-notes.md) | Recorded requirements, recommendations, assumptions, and open decisions |

These documents describe intended behavior. They do not indicate that the application or controls have been implemented.
