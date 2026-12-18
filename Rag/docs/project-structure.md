# Project structure and script workflow

Run the Python files in `scripts/` with the uv-managed interpreter from the project root. Script settings are configured near the top of each file and through environment variables. The complete setup and recovery procedure is in [the operations guide](operations.md).

| Path | Responsibility |
| --- | --- |
| `pyproject.toml`, `uv.lock`, `.python-version` | Locked dependencies, package metadata, and Python version |
| `.env.example`, `compose.yaml` | Safe settings template and localhost Elasticsearch service |
| `scripts/check_connections.py` | Standalone synthetic checks for Elasticsearch, Bailian, and DeepSeek |
| `scripts/prepare_documents.py` | Local PDF/DOCX preparation and inspection |
| `scripts/ingest.py` | Prepare the full source inventory, build and validate indices, switch read aliases |
| `scripts/ask.py` | Editable question, retrieval mode, and filters, with cited output |
| `scripts/evaluation.py` | Opt-in benchmark against the synthetic maintenance corpus |
| `src/graph_rag/config.py`, `models.py` | Typed settings, routing, filters, and mode definitions |
| `src/graph_rag/ingestion/documents.py`, `chunking.py` | Docling source discovery, conversion, chunks, and citation metadata |
| `src/graph_rag/ingestion/preparation.py`, `pipeline.py` | Local preparation artifacts, vector reuse, generation validation and publishing |
| `src/graph_rag/ingestion/extraction.py` | Typed graph assertions, quote checks, canonical IDs and scoped entities |
| `src/graph_rag/llm/` | Bailian embeddings, DeepSeek structured output, bounded retries and metrics |
| `src/graph_rag/retrieval/hybrid.py` | Scoped BM25 and vector search, with reciprocal rank fusion |
| `src/graph_rag/retrieval/graph.py` | Entity seeds, bounded traversal, evidence validation |
| `src/graph_rag/retrieval/answering.py` | Evidence budgets, cited answers and question error handling |
| `src/graph_rag/storage/` | ElasticsearchStore setup, generation mappings and alias switch, atomic local cache |
| `data/documents/` | Local user-provided sources |
| `data/examples/maintenance/` | Six synthetic maintenance PDFs and DOCX files |
| `data/processed/`, `data/state/` | Local preparation outputs, provider result caches, and run reports |
| `evaluation/fixtures/`, `evaluation/results/` | Reviewed questions and local benchmark outputs |
| `tests/` | Configuration and provider contracts, graph and citation regressions, and document and generation lifecycle checks |

`uv sync --locked --all-extras` installs the document, retrieval and provider extras and the development group. The tracked template lists independently configured provider endpoints and environment variable names. Real secrets, user documents, model downloads, derived provider results, and local reports are ignored.

See [the architecture](architecture.md) for the ingestion and retrieval flow and [the data model](data-model.md) for index and evidence fields.
