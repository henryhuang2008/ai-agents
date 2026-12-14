# Graph RAG with Docling, LlamaIndex, Elasticsearch, and DeepSeek

This project is currently in the planning stage. Only documentation and empty project directories have been created. Python scripts, dependency files, service configuration, and example documents are planned; they have not been implemented.

The intended application supports standard RAG and Graph RAG in one project. It answers questions across PDF manuals, Word procedures, incident reports, and general documents. All sources support passage search; selected sources also provide evidence-backed relationships.

## Agreed requirements

- Use Docling for document parsing and structure-aware chunking. “Docking” is interpreted as Docling.
- Use LlamaIndex to prepare nodes, embed chunks, and save them to Elasticsearch.
- Use Elasticsearch as the retrieval backend and the persistent store for graph records.
- Use DeepSeek for structured entity/relationship extraction and final answers.
- Use Alibaba Cloud Bailian (DashScope) for document and question embeddings. Supply its API key later through environment variables.
- Select `rag_only` or `graph_rag` ingestion per source or configured business document category, independently of file format.
- Support `rag`, `graph_rag`, and `combined` question modes using shared chunks, storage, and citations.
- Run ingestion separately before question answering.
- Provide ordinary Python scripts: `ingest.py` and `ask.py`. Set the question in Python; do not introduce a CLI or command-line arguments.
- Use uv for Python dependencies and the virtual environment.
- Do not write implementation code during this planning stage.

## Documentation

| Document | Purpose |
| --- | --- |
| [Implementation plan](docs/implementation-plan.md) | Scope, phases, decisions, deliverables, and acceptance criteria |
| [Staged TODO](docs/todo.md) | Actionable stage checklists, dependencies, deliverables, and completion criteria |
| [RAG and Graph RAG modes](docs/retrieval-modes.md) | Document routing, standard ingestion, graph enrichment, and querying both together |
| [Architecture](docs/architecture.md) | Components, ingestion flow, retrieval flow, and publication consistency |
| [Data model](docs/data-model.md) | Elasticsearch indices, identifiers, graph schema, and provenance |
| [DeepSeek integration](docs/deepseek.md) | Model roles, API configuration, extraction contracts, and operational behavior |
| [Bailian embeddings](docs/bailian-embeddings.md) | API, environment settings, region selection, dimensions, and caching |
| [Project structure](docs/project-structure.md) | Planned files, ownership, execution model, and dependency groups |
| [Validation plan](docs/validation-plan.md) | Example corpus, retrieval comparisons, correctness checks, and acceptance gates |

## Initial scope

Start with a small equipment maintenance corpus and one- or two-hop graph expansion. The first supported input formats will be PDF and DOCX. Other Docling-supported formats are added after a sample document for that format passes parsing and citation checks.

“Offline ingestion” means a batch process independent of question answering. DeepSeek extraction/answers and Bailian embeddings require internet access. A fully disconnected deployment would require different model hosting and is outside this initial plan.

Start with [the implementation plan](docs/implementation-plan.md). See [the project structure](docs/project-structure.md) for the distinction between existing directories and planned files.
