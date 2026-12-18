# Graph RAG with Docling, LlamaIndex, Elasticsearch, and DeepSeek

Stages 1–10 are complete. The project supports standard RAG, Graph RAG, and combined query modes over shared Elasticsearch generations. The verified synthetic maintenance corpus contains six documents, 25 chunks, 11 entities, and 12 evidence-backed assertions.

Run `scripts/ingest.py` to build the corpus, then edit the question and mode in `scripts/ask.py` and run it in the uv environment. Follow [the operations guide](docs/operations.md) for settings, source routing and recovery.

## Agreed requirements

- Use Docling for document parsing and structure-aware chunking. “Docking” is interpreted as Docling.
- Use LlamaIndex to prepare nodes, embed chunks, and save them to Elasticsearch.
- Use Elasticsearch as the retrieval backend and the persistent store for graph records.
- Use DeepSeek for structured entity/relationship extraction and final answers.
- Use Alibaba Cloud Bailian (DashScope) for document and question embeddings. Supply its API key later through environment variables.
- Select `rag_only` or `graph_rag` ingestion per source or configured business document category, independently of file format.
- Support `rag`, `graph_rag`, and `combined` question modes using shared chunks, storage, and citations.
- Run ingestion separately before question answering.
- Provide ordinary Python scripts: `scripts/ingest.py` and `scripts/ask.py`. Set the question in Python; do not introduce a CLI or command-line arguments.
- Use uv for Python dependencies and the virtual environment.
- Evaluate the published synthetic corpus with `scripts/evaluation.py`.

## Documentation

| Document | Purpose |
| --- | --- |
| [Operations](docs/operations.md) | Setup, running the Python scripts, revisions, recovery, and retention |
| [Maintenance evaluation](docs/maintenance-evaluation.md) | Compared retrieval methods, reviewed answers, and verification |
| [Implementation plan](docs/implementation-plan.md) | Scope, phases, decisions, deliverables, and acceptance criteria |
| [Stage 3 preparation](docs/stage-3-preparation.md) | PDF and DOCX preparation, synthetic corpus, and source citations |
| [Stage 2 compatibility](docs/stage-2-compatibility.md) | Validated providers, native Bailian endpoint, local Elasticsearch, and Python connection checks |
| [Stage 1 setup](docs/stage-1-setup.md) | Environment, locked dependencies, Python settings, and local verification |
| [Staged TODO](docs/todo.md) | Actionable stage checklists, dependencies, deliverables, and completion criteria |
| [RAG and Graph RAG modes](docs/retrieval-modes.md) | Document routing, standard ingestion, graph enrichment, and querying both together |
| [Architecture](docs/architecture.md) | Components, ingestion flow, retrieval flow, and publication consistency |
| [Data model](docs/data-model.md) | Elasticsearch indices, identifiers, graph schema, and provenance |
| [DeepSeek integration](docs/deepseek.md) | Model roles, API configuration, extraction contracts, and operational behavior |
| [Bailian embeddings](docs/bailian-embeddings.md) | API, environment settings, region selection, dimensions, and caching |
| [Project structure](docs/project-structure.md) | Implemented files and responsibilities |
| [Validation plan](docs/validation-plan.md) | Example corpus, retrieval comparisons, correctness checks, and acceptance gates |

## Initial scope

Start with a small equipment maintenance corpus and one- or two-hop graph expansion. The first supported input formats will be PDF and DOCX. Other Docling-supported formats are added after a sample document for that format passes parsing and citation checks.

“Offline ingestion” means a batch process independent of question answering. DeepSeek extraction/answers and Bailian embeddings require internet access. A fully disconnected deployment would require different model hosting and is outside this initial plan.

The [synthetic evaluation](docs/maintenance-evaluation.md) describes the verified behavior and its scope.
