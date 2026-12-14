# Project structure and script workflow

## Current state

The repository currently contains the root README, the documents in `docs/`, and empty directories for future implementation and local artifacts. No Python implementation, dependency manifest, lockfile, environment file, service configuration, or test code has been created.

Empty directories may not survive a future Git checkout until they contain tracked files. The documentation below is the authoritative proposed layout.

## Proposed layout

| Planned path | Responsibility |
| --- | --- |
| `README.md` | Project overview and documentation navigation; exists now |
| `docs/implementation-plan.md` | Phases and acceptance criteria; exists now |
| `docs/todo.md` | Detailed stage checklists and completion criteria; exists now |
| `docs/retrieval-modes.md` | Standard RAG/Graph RAG ingestion, business document types, and combined query semantics; exists now |
| `docs/architecture.md` | System and data flow; exists now |
| `docs/data-model.md` | Index schemas and graph semantics; exists now |
| `docs/deepseek.md` | Provider and model integration; exists now |
| `docs/bailian-embeddings.md` | Bailian credentials, regional endpoint, embedding settings, and integration checks; exists now |
| `docs/project-structure.md` | This layout and execution contract; exists now |
| `docs/validation-plan.md` | Validation and comparison plan; exists now |
| `pyproject.toml` | uv project metadata, Python compatibility, dependencies, and tooling |
| `uv.lock` | Resolved dependency lockfile |
| `.env.example` | Names and safe example values for environment settings |
| `.gitignore` | Exclude secrets, local environments, caches, source documents, and run artifacts |
| `compose.yaml` | Optional local Elasticsearch development service |
| `ingest.py` | Root script that loads ingestion settings and starts one batch run |
| `ask.py` | Root script containing an editable question and invoking retrieval/answering |
| `src/graph_rag/__init__.py` | Package initialization |
| `src/graph_rag/config.py` | Typed settings and shared configuration validation |
| `src/graph_rag/models.py` | Validated entity, relation, evidence, and run data contracts |
| `src/graph_rag/ingestion/pipeline.py` | Batch ingestion orchestration |
| `src/graph_rag/ingestion/routing.py` | Explicit source/category rules resolving ingestion mode independently of file format |
| `src/graph_rag/ingestion/documents.py` | Source discovery, hashes, Docling conversion, and provenance |
| `src/graph_rag/ingestion/chunking.py` | HybridChunker settings, contextualization, and node creation |
| `src/graph_rag/ingestion/extraction.py` | Structured extraction validation and cache orchestration |
| `src/graph_rag/ingestion/resolution.py` | Entity normalization, alias resolution, and assertion deduplication |
| `src/graph_rag/llm/deepseek.py` | Provider adapter, requests, response handling, usage, and bounded retries |
| `src/graph_rag/llm/embeddings.py` | Bailian embedding adapter, batching, query/document role handling, and preprocessing identity |
| `src/graph_rag/llm/prompts.py` | Versioned extraction and answer prompts |
| `src/graph_rag/storage/elasticsearch.py` | Client lifecycle, mappings, ElasticsearchStore configuration, and record operations |
| `src/graph_rag/storage/generations.py` | Staging indices, integrity checks, alias publication, and snapshot resolution |
| `src/graph_rag/storage/cache.py` | Local extraction/document-embedding caches and run manifests |
| `src/graph_rag/retrieval/hybrid.py` | Keyword and dense retrieval, rank fusion, and deduplication |
| `src/graph_rag/retrieval/graph.py` | Seed resolution and bounded graph expansion |
| `src/graph_rag/retrieval/evidence.py` | Evidence fetching, context budgets, source labels, and citation validation |
| `src/graph_rag/retrieval/answering.py` | Question-to-answer orchestration |
| `src/graph_rag/retrieval/routing.py` | Query-mode selection and consistent source/category/format scopes |
| `data/documents/` | User-supplied input documents; local by default |
| `data/examples/maintenance/` | Approved redistributable or clearly labeled synthetic example sources |
| `data/processed/` | Docling outputs, provenance artifacts, and chunk diagnostics |
| `data/state/` | Run manifests and extraction cache |
| `tests/unit/` | Tests for identity, schema, fusion, and bounded traversal logic |
| `tests/integration/` | Elasticsearch and document conversion integration checks |
| `evaluation/fixtures/` | Reviewed questions, expected facts, and evidence judgments |
| `evaluation/results/` | Retrieval comparisons and run reports |

Subpackages will receive ordinary package initialization files during implementation. The root scripts remain thin; reusable work belongs inside `src/graph_rag/`.

## Running the planned application

Use uv to create and synchronize the Python environment, then select the project environment's Python interpreter in the IDE. Dependency setup and Elasticsearch service startup are environment operations; the application itself exposes no CLI interface.

For ingestion, adjust the input directory and ingestion settings in Python configuration, supply connection/model secrets through environment variables, and run `ingest.py` as a normal Python file.

For a question, edit the question and `retrieval_mode` (`rag`, `graph_rag`, or `combined`) near the top of `ask.py`, optionally set document filters, and run the file. The script loads the published corpus, retrieves evidence, invokes DeepSeek, and prints the answer and sources. No argument parser, required shell flags, or console entry point is introduced. See [mode definitions](retrieval-modes.md).

Use a packaging configuration that allows root scripts to import the `src/graph_rag` package from the uv-managed environment. Do not rely on manual runtime path mutation.

## Planned dependency groups

These are candidates to validate and pin during implementation, not an installation manifest.

| Group | Candidates and purpose |
| --- | --- |
| Core document processing | Docling, including its supported chunking/tokenizer components |
| Retrieval orchestration | `llama-index-core`, `llama-index-vector-stores-elasticsearch` |
| Bailian embeddings | Maintained LlamaIndex DashScope embedding integration if compatible; otherwise an explicit compatible API adapter and required client; validate model, dimensions, and role support |
| DeepSeek | Dedicated LlamaIndex DeepSeek integration if suitable; otherwise a compatible LlamaIndex adapter and its required client |
| Storage | Elasticsearch Python client compatible with the chosen server/integration versions |
| Validation and settings | Pydantic and a compatible settings/environment loader |
| Development | pytest and a lightweight formatter/linter |

Avoid installing a broad LlamaIndex bundle when specific integrations suffice. Commit the working lockfile once the compatibility checks pass. Do not add a local embedding runtime solely for embeddings; Docling/OCR dependencies and initial model downloads remain separately documented.

## Configuration ownership

| Configuration category | Location |
| --- | --- |
| DeepSeek key, Bailian key, and Elasticsearch credentials | Process environment or local ignored `.env` file; user supplies keys later |
| Provider URLs/models, Bailian region/dimensions, and Elasticsearch endpoint | Environment-backed typed settings; each provider has independent configuration |
| Input path, chunk settings, retrieval limits | Python configuration with documented defaults |
| Question text | A clearly visible value in `ask.py` |
| Ingestion mode/category rules | Explicit Python settings with per-source overrides; default `rag_only` |
| Query mode and document filters | Python settings in `ask.py`; intended default `combined` |
| Schema, prompt, and preprocessing versions | Versioned application definitions |
| Published generation and model identity | Elasticsearch manifests and local run report |

The future ignore rules should exclude real `.env` files, `.venv`, local model caches, private input documents, intermediate text, and generated reports containing sensitive excerpts. Example fixtures are tracked only when intentionally approved for redistribution.

## Planned embedding environment settings

| Variable | Purpose |
| --- | --- |
| `DASHSCOPE_API_KEY` | User-provided Bailian API key; leave unset until implementation setup |
| `EMBEDDING_BASE_URL` | Region-matched Bailian API endpoint, not the console URL |
| `EMBEDDING_MODEL` | Supported model ID; initial candidate `text-embedding-v4` |
| `EMBEDDING_DIMENSIONS` | Supported output vector size; initial candidate 1024 |

Validate these settings together. The endpoint form depends on whether the selected adapter uses the native DashScope API or its compatible interface. See [Bailian embeddings](bailian-embeddings.md). No `.env` file or credentials are created in this documentation-only update.
