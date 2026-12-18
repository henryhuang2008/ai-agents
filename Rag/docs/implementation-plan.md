# Implementation plan

## 1. Goal and real-world case

Build one reusable Python document question-answering project supporting standard RAG, Graph RAG, and combined retrieval. Users can ingest PDF and DOCX documents, organize them by business document type, and choose whether each source needs passage indexing alone or additional graph extraction. Both approaches share the same parsing, embeddings, Elasticsearch storage, and citation workflow, so a separate project and duplicate document ingestion are unnecessary.

Use Docling for conversion and chunking, LlamaIndex for chunk embedding/indexing orchestration, Alibaba Cloud Bailian for embeddings, and Elasticsearch as the retrieval backend. Use DeepSeek for graph extraction on selected sources and for grounded answer generation in all query modes. Manage the environment and dependencies with uv.

Users run `scripts/ingest.py` as a separate batch before retrieval. They then edit the question, query mode, and optional document filters in `scripts/ask.py` and run it from their IDE. Both entry points are ordinary Python scripts without application command-line arguments. Batch ingestion is separate from question answering; hosted provider calls still require network access.

### Real-world case: a maintenance document knowledge base

A maintenance team keeps equipment manuals, operating procedures, incident reports, and site safety policies. Some questions need a passage from one PDF; others need relationships across equipment, findings, and procedures. The same project should support both and combine their evidence when useful.

The first example corpus should include the following explicitly configured sources. These ingestion modes illustrate the case; they are not rules inferred from file extensions.

| Source | File format | Business document type | Ingestion mode | Purpose |
| --- | --- | --- | --- | --- |
| Site safety policy | PDF | Policy | `rag_only` | Retrieve documented inspection prerequisites through ordinary passage search |
| Pump manual | PDF | Manual | `graph_rag` | Retrieve specifications and connect equipment to components |
| Alignment procedure | DOCX | Procedure | `graph_rag` | Connect documented conditions to applicable procedures |
| Incident report | PDF or DOCX | Incident report | `graph_rag` | Connect an incident to affected equipment, symptoms, and recorded findings |
| Revised procedure | DOCX | Procedure | `graph_rag` | Preserve revision evidence and test conflicting instructions |
| Second pump manual | PDF | Manual | `graph_rag` | Test disambiguation between similarly described assets |

### Representative questions

| Query mode | Question | Expected behavior |
| --- | --- | --- |
| `rag` | “What inspection prerequisites are documented in the site safety policy?” | Retrieve relevant passages without graph traversal and cite the policy locations |
| `graph_rag` | “Which procedures address the condition recorded for P-101 in incident IR-042?” | Follow supported incident, equipment, condition, and procedure relationships within graph-enabled sources |
| `combined` | “Pump P-101 has high vibration after seal replacement. Which checks are supported by the manuals and incident reports, and what site safety prerequisites apply?” | Combine graph-supported maintenance evidence with passages from the standard-only safety policy in one cited answer |

Keep file format, business document type, and ingestion mode independent. A PDF or DOCX can use either ingestion mode. Every graph-enabled source also has ordinary searchable chunks, so `rag` queries can search it without traversing relationships. Optional document filters let users narrow the scope; `combined` searches both ingestion modes by default.

The application must distinguish documented findings from proposed checks, avoid inferring causation from event order, identify material source conflicts, and say when evidence is insufficient. Cite source titles and available page or section locations for factual claims, and deduplicate passages found through multiple retrieval paths. Standard-only ingestion skips DeepSeek extraction entirely; generated answers still use DeepSeek.

Any authored sample documents must be explicitly labeled synthetic. They demonstrate the workflow and are not approved operational instructions.

## 2. Decisions

Support ordinary document RAG alongside graph enrichment in the same project. Each source has a physical file type, a business document category, and an independent ingestion mode. See [RAG and Graph RAG modes](retrieval-modes.md).

| Area | Initial decision | Reason |
| --- | --- | --- |
| Python workflow | Scripts in `scripts/`, with settings in Python and environment variables | Matches the requested execution style |
| Dependency management | uv, with committed `pyproject.toml` and `uv.lock` when implementation begins | Reproducible setup |
| Parsing and chunking | Docling document conversion plus HybridChunker | Preserves headings and useful document context |
| Orchestration | LlamaIndex nodes, embedding integration, and ElasticsearchStore | Connects document chunks to the requested backend |
| Generative model | Hosted DeepSeek, configurable model ID | Extraction and grounded answer generation |
| Ingestion routing | `rag_only` by default; explicit source/category rules opt into `graph_rag` | Standard PDF/document ingestion avoids unnecessary extraction |
| Question routing | `rag`, `graph_rag`, or `combined`, selected in Python | Users query either scope or both without a second project |
| Embeddings | Alibaba Cloud Bailian (DashScope), configurable model and dimensions | Hosted document and question vectors with credentials supplied later through environment variables |
| Persistent stores | Elasticsearch document, chunk, entity, and relation indices | One operational backend for the initial project |
| Graph traversal | Application-managed bounded relationship queries | Suitable for a small corpus without adding a graph database |
| Hybrid retrieval | Separate keyword and vector searches, fused in Python | Avoids assuming a particular Elasticsearch native fusion license |
| Update strategy | Build a new complete generation and publish it after validation | Keeps partial ingestion invisible to readers |

The graph is an explicit set of entity and relation documents. Elasticsearch is not treated as a native property graph database. LlamaIndex's Elasticsearch vector integration does not itself provide graph persistence or traversal; those functions need application modules.

## 3. Phase 1: environment and integration validation

Deliverables:

- Choose and document a Python version supported by the selected Docling, LlamaIndex, Elasticsearch, and embedding dependencies; Python 3.11 is the starting compatibility candidate.
- Define uv dependency groups and lock a working set of versions.
- Plan a local Elasticsearch service with a pinned compatible server version; document authentication, endpoint, and index permissions.
- Configure DeepSeek through environment variables; never commit a real API key. Require it for graph extraction and answer generation, but not for standard-only ingestion.
- Configure Bailian separately through `DASHSCOPE_API_KEY`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`, and `EMBEDDING_DIMENSIONS`. The user will supply the key later; this documentation stage requires no credentials.
- Confirm DeepSeek chat completion and structured output behavior with the chosen current model.
- Validate a small Bailian embedding request, account region/endpoint, returned vector dimension, batching limits, and model-specific query/document formatting. Confirm that the selected LlamaIndex adapter supports these settings.
- Validate ElasticsearchStore node ID handling, metadata serialization, and vector search with the chosen server/client versions.

Acceptance: one small in-memory example can complete the provider and storage checks, and the resulting versions and settings are recorded. No full corpus processing begins before these checks pass.

## 4. Phase 2: document ingestion and baseline retrieval

Deliverables:

- Discover PDF and DOCX inputs and capture source identities and content hashes.
- Resolve explicit source/category ingestion policies; retain business document type separately from file format.
- Convert inputs through Docling and retain source locations when available.
- Chunk by document structure, using a verified compatible tokenizer or a conservatively validated token estimator for the hosted embedding model's input limits.
- Convert chunks to LlamaIndex nodes, generate document embeddings through Bailian, and index through ElasticsearchStore. Cache successful document vectors using the complete embedding configuration identity.
- Implement independent BM25 and vector retrieval with rank fusion.
- Produce a cited DeepSeek answer using retrieved passages, before introducing graph expansion.

Acceptance: each supported input can be ingested, searched, and cited. A repeated run is traceable and does not create duplicate visible records. Unknown-answer questions can produce an explicit insufficient-evidence response.

Standard-only acceptance: a PDF configured as `rag_only` is indexed without a DeepSeek key or extraction calls. Its chunks remain available to `rag` and `combined` queries; graph-enabled chunks also support ordinary RAG.

## 5. Phase 3: knowledge graph extraction

Deliverables:

- Define and validate entity types, relationship types, qualifiers, and evidence references.
- Extract structured graph assertions with DeepSeek only for `graph_rag` sources; record intentional skips separately from failures.
- Resolve clear aliases, including equipment identifiers, without merging different assets that share a common name.
- Save entities and relations to Elasticsearch with supporting chunk IDs.
- Cache extraction outputs using content, model, prompt, schema, and chunking identities.
- Record extraction failures and prevent publication of incomplete required inputs.

Acceptance: every published relationship resolves to valid entities and at least one supporting chunk. The example corpus produces several manually checked cross-document paths. No extracted relationship is accepted solely because it is plausible domain knowledge.

## 6. Phase 4: graph-assisted question answering

Deliverables:

- Resolve entity candidates from question identifiers, aliases, and retrieved passages.
- Traverse one hop by default; allow a bounded second hop for explicit multi-step questions.
- Fetch supporting passages for selected relationships.
- Fuse, deduplicate, and budget baseline and graph evidence.
- Ask DeepSeek to answer with citations and to preserve uncertainty or contradictory evidence.
- Print the answer, source references, and an optional diagnostic summary from `scripts/ask.py`.
- Support query modes and consistent category/format/source filters across passage search, graph traversal, and citations. Deduplicate evidence shared by both retrieval paths.

Acceptance: at least one question retrieves necessary evidence through a graph path that the baseline missed. Questions about unrelated equipment do not inherit facts through broad or ambiguous names.

## 7. Phase 5: updates, failures, and evaluation

Deliverables:

- Publish generation-specific indices through a single validated alias switch.
- Pin each question to one concrete generation.
- Handle changed and removed input documents through complete snapshot rebuilds.
- Preserve the complete mixed-mode source inventory and test mode changes without duplicate passages or stale graph evidence.
- Add bounded API retries for both providers, recoverable extraction/embedding caches, and readable run summaries with separate provider usage.
- Compare keyword-only, vector-only, hybrid, and hybrid-plus-graph modes against the same questions.
- Write setup, script usage, Bailian region/key configuration, Docling/OCR model download, and failure recovery documentation.

Acceptance: a failed ingestion leaves the previous corpus available; a successful rebuild removes deleted-source evidence from the current corpus; evaluation reports graph benefits and regressions.

## 8. Operational defaults to tune

These are starting values, not proven optimum settings.

| Setting | Starting point |
| --- | --- |
| Corpus size | Approximately 5–20 representative documents |
| Chunk target | 400–500 embedding tokens, including contextual headings |
| Chunk overlap | No arbitrary overlap initially; review boundary failures before adding it |
| Keyword candidates | 20 |
| Vector candidates | 20 |
| Fused baseline candidates | 20 |
| Graph seed entities | At most 5 |
| Graph expansion | 1 hop default; 2 hops maximum |
| Graph relation candidates | At most 30 per question, with per-seed limits |
| Final evidence | Approximately 8–12 distinct chunks within a token budget |
| DeepSeek extraction concurrency | Start with 1; increase after observing limits and latency |
| Bailian embedding concurrency | Start with 1; validate model batch limits before increasing throughput |
| Bailian embedding model | `text-embedding-v4`, live-validated on the configured mainland-China native endpoint in Stage 2 |
| Embedding dimensions | 1024, confirmed in live document/query responses; real index mappings must agree |
| Optional reranker | Defer until baseline and graph evaluation identify a need |

## 9. Out of initial scope

No web application, custom CLI, Neo4j deployment, autonomous operational actions, training/fine-tuning, or fully disconnected DeepSeek hosting is planned. Scanned PDFs require a deliberate OCR check and model downloads; OCR is enabled only after its output and citation provenance pass validation.

## 10. Decisions to confirm during implementation

- Whether documents contain English, Chinese, or both; validate the selected Bailian model on the representative languages.
- Whether hosted DeepSeek and Bailian may receive document excerpts under the project's data policy.
- Which DeepSeek model and structured-output features are currently available for the account.
- Which Bailian region, embedding model, and output dimensions the account supports; see [Bailian embeddings](bailian-embeddings.md).
- Whether the machine has enough memory for Docling/OCR workloads; hosted embeddings do not require a local embedding model.
- Whether Elasticsearch already exists; otherwise provide a local development service definition.

These do not block writing the plan. Implementation should validate them before making network calls with real documents or processing a large corpus.
