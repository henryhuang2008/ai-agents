# DevOps Incident Resolution Copilot

**Status** — Stages 1–3 complete; Stages 4–5 implemented with remaining live verification pending under the five-request Bailian test budget

Detailed implementation checklist — [todo.md](todo.md)

## 1. Project objective

Build a RAG assistant that helps engineers investigate Kubernetes incidents by retrieving relevant documentation, runbooks and historical incident reports. The assistant should explain plausible causes, provide diagnostic steps and cite its evidence. When available evidence is insufficient, it should request the information needed to continue the investigation.

The primary learning objective is to build an event-driven RAG application with LlamaIndex Workflows, including asynchronous retrieval, conditional routing, state management and bounded retries.

### Example scenario

An engineer asks, "My Kubernetes pods are getting OOMKilled after a deployment. How should I investigate?"

The assistant retrieves documentation about memory limits and termination reasons, searches relevant incident runbooks, and returns diagnostic commands with an explanation of what to look for. If evidence is missing, it asks for details such as the container memory limit, exit reason or recent resource usage. All recommended steps are presented for the engineer to review and execute.

## 2. Scope

### MVP

- Ingest a curated set of Kubernetes documentation and troubleshooting runbooks.
- Chunk and embed documents, store them in Qdrant with metadata, and support repeat ingestion.
- Expose an asynchronous FastAPI query endpoint.
- Use a LlamaIndex workflow for query preparation, retrieval, evidence assessment and answer generation.
- Return source citations and an explicit status when the evidence is insufficient.
- Add hybrid retrieval and reranking after a working dense-retrieval baseline.
- Evaluate retrieval and answer quality using a fixed set of incident questions.

### Subsequent enhancements

- Ingest curated GitHub issues and public post-mortems as historical incidents.
- Retrieve multiple source types concurrently and aggregate results.
- Introduce streaming progress and a resumable human-in-the-loop workflow.
- Add PostgreSQL for document registry, ingestion history and persistent investigation sessions when those features are introduced.
- Add a web interface for asking questions and inspecting supporting sources.

## 3. Technology stack

| Component | Proposed technology | Purpose |
|---|---|---|
| Language | Python 3.12+ | Typed, asynchronous backend |
| Package manager | uv | Reproducible dependencies and commands |
| Orchestration | LlamaIndex Workflows | Event-driven investigation pipeline |
| RAG framework | LlamaIndex Core | Documents, nodes, indexing and retrieval |
| API | FastAPI and Pydantic | HTTP interface and validated schemas |
| LLM | DeepSeek via LangChain (`ChatDeepSeek`) | Query preparation, evidence assessment and answer generation |
| Embeddings | Qwen via Alibaba Cloud Model Studio (Bailian) and LangChain (`DashScopeEmbeddings`) | Semantic document and query representations |
| Model integration | LangChain | Provider clients for chat completion and embeddings |
| Vector database | Qdrant | Vectors, chunk metadata and search |
| Metadata database (later) | PostgreSQL, SQLAlchemy and Alembic | Persistent document and investigation records |
| Local infrastructure | Docker Compose | Run Qdrant locally |
| Verification | Ruff, Pyright and pytest | Code quality, typing and tests |

Proposed initial packages include `llama-index-workflows`, `llama-index-core`, `llama-index-embeddings-langchain`, `llama-index-vector-stores-qdrant`, `langchain-deepseek`, `langchain-community`, `dashscope`, `qdrant-client`, `fastapi`, `pydantic-settings` and `uvicorn`. Exact versions and the hybrid retrieval dependencies will be selected during implementation. Package installation requires approval under the repository's engineering standards.

### Model integration

- Use LangChain's `ChatDeepSeek` for DeepSeek calls from workflow steps, using `ainvoke` for asynchronous generation.
- Use LangChain's `DashScopeEmbeddings` for the Qwen embedding model hosted on Alibaba Cloud Bailian. Wrap it with LlamaIndex's `LangchainEmbedding` adapter for ingestion and retrieval.
- Configure credentials and model identifiers using `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DASHSCOPE_API_KEY` and `BAILIAN_EMBEDDING_MODEL`. Configure the Bailian endpoint for the region associated with the API key.
- When a required API key is missing, ask the user to supply it through local environment configuration before performing provider-dependent verification. Keep credential values out of project documentation, test fixtures, source control and logs.
- Use the same embedding model and dimensions for documents and queries. Stage 1 live verification confirmed `text-embedding-v4` returns 1,024 dimensions in the configured Bailian region.
- Configure provider timeouts and use asynchronous calls or offload synchronous provider calls from the event loop.

LlamaIndex Workflows remains responsible for event-driven orchestration, context and retrieval. LangChain provides access to the model providers.

## 4. Proposed project structure

```text
LlamaIndex-workflows/
├── AGENTS.md
├── docs/
│   ├── PROJECT_PLAN.md
│   └── todo.md
├── README.md
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── compose.yaml
│
├── src/
│   └── devops_rag/
│       ├── __init__.py
│       ├── main.py                         # FastAPI app and lifespan
│       ├── dependencies/
│       │   ├── __init__.py                  # FastAPI dependency exports
│       │   └── services.py                  # Service dependencies
│       ├── ingest.py                       # Local ingestion and query commands
│       ├── config/
│       │   ├── __init__.py
│       │   ├── settings.py                 # Typed environment settings
│       │   ├── prompts.py                  # Workflow prompt configuration
│       │   └── evaluation.py               # Evaluation metrics and test budget
│       ├── lib/
│       │   ├── __init__.py
│       │   ├── providers.py                # DeepSeek, Bailian and Qdrant clients
│       │   ├── embeddings.py               # Query embedding adapter
│       │   ├── sparse.py                   # Deterministic sparse lexical encoder
│       │   ├── reranking.py                # Bailian LangChain reranker
│       │   ├── structured_chat.py          # Structured LangChain responses
│       │   └── vector_store.py             # LlamaIndex Qdrant adapter
│       ├── utils/
│       │   ├── __init__.py
│       │   └── hashing.py                  # Shared SHA-256 helper
│       │
│       ├── routes/
│       │   ├── __init__.py
│       │   ├── health.py
│       │   └── queries.py                  # Query endpoint
│       │
│       ├── models/
│       │   ├── __init__.py
│       │   ├── documents.py                # Source and chunk metadata
│       │   ├── health.py                   # Readiness response schema
│       │   ├── evaluation.py               # Evaluation cases and reports
│       │   ├── queries.py                  # Request, response and citations
│       │   └── retrieval.py                # Retrieved chunks and evidence
│       │
│       ├── services/
│       │   ├── __init__.py
│       │   ├── ingestion_service.py        # Execute ingestion workflow and return report
│       │   ├── document_chunker.py         # LlamaIndex splitting and stable chunk IDs
│       │   ├── ingestion_lock.py           # Serialize local collection refreshes
│       │   ├── health_service.py           # Qdrant readiness
│       │   ├── provider_service.py         # Live provider checks
│       │   ├── query_service.py            # Execute workflow and map results
│       │   ├── retrieval_service.py        # Candidate retrieval and reranking
│       │   ├── evaluation_service.py       # Real-corpus benchmark orchestration
│       │   ├── evaluation_metrics.py       # Retrieval and citation metrics
│       │   └── workflows/
│       │       ├── __init__.py
│       │       ├── events.py               # Typed workflow events
│       │       ├── ingestion_events.py     # Ingestion events and run state
│       │       ├── ingestion_workflow.py   # Document ingestion and indexing steps
│       │       ├── answer_validation.py    # Resolve cited chunk IDs
│       │       └── incident_workflow.py    # LlamaIndex @step orchestration
│       │
│       └── repositories/
│           ├── __init__.py
│           ├── source_repository.py       # Read local source documents
│           ├── evaluation_repository.py   # Validate evaluation dataset and source IDs
│           └── vector_repository.py       # Qdrant indexing and retrieval
│
├── data/
│   ├── sources.json                        # Curated source manifest
│   ├── README.md                           # Source attribution
│   ├── kubernetes/                         # Pinned real Kubernetes documentation
│   └── runbooks/                           # Original practice runbooks
│
├── evaluation/
│   ├── dense_baseline.json                # Recorded live dense retrieval results
│   ├── stage4_exact_baseline.json          # Dense results for exact error terms
│   ├── stage4_comparison.json              # Dense, hybrid and reranked comparison
│   ├── incident_questions.json            # Questions and expected evidence
│   ├── run_evaluation.py                  # Reproducible evaluation command
│   ├── mvp_results.json                   # Completed or explicitly limited/blocked results
│   └── manual_review.md                   # Evidence review of completed live answers
│
└── tests/
    ├── conftest.py
    ├── fixtures/
    ├── test_config/
    ├── test_lib/
    ├── test_models/
    ├── test_utils/
    ├── test_routes/
    │   └── test_query_endpoint.py
    ├── test_services/
    │   ├── test_ingestion_service.py
    │   ├── test_query_service.py
    │   └── test_workflows/
    │       └── test_answer_validation.py
    └── test_repositories/
        ├── test_source_repository.py
        └── test_vector_repository.py
```

Files will be introduced as their corresponding features are implemented. The service layer owns workflow execution, the repository layer owns storage access, and the model layer contains typed data contracts.

```mermaid
flowchart LR
    Route[FastAPI route] --> Service[Query service]
    QueryCLI[Query CLI] --> Service
    Service --> Workflow[LlamaIndex workflow]
    Workflow --> Repository[Vector repository]
    Repository --> Qdrant[(Qdrant)]
    Workflow --> Chat[LangChain ChatDeepSeek]
    Chat --> DeepSeek[DeepSeek API]
    Workflow --> Embed[LangChain DashScopeEmbeddings + LlamaIndex adapter]
    Embed --> Bailian[Bailian Qwen embeddings]
    CLI[ingest.py] --> Ingestion[Ingestion service]
    Ingestion --> IngestWorkflow[LlamaIndex ingestion workflow]
    IngestWorkflow --> Source[Source repository]
    IngestWorkflow --> Repository
    IngestWorkflow --> Embed
```

The HTTP layer handles request validation and error translation. Internal data exchanged across layers uses typed models and slotted dataclasses. The API and local commands share typed configuration from `config/` and provider construction from `lib/`, and each query receives its own workflow context. Provider credentials are loaded from environment variables, with placeholders documented in `.env.example`. The query CLI and the FastAPI route use the same query service, with the API wiring shared clients through the application lifespan.

## 5. Knowledge base

Begin with a small, reproducible corpus covering five incident categories.

| Incident | Example knowledge |
|---|---|
| OOMKilled | Memory limits, requests and container termination |
| CrashLoopBackOff | Container logs, application startup and probes |
| Pending pods | Scheduling, resource requests and node constraints |
| ImagePullBackOff | Registry credentials, image names and pull errors |
| Service connectivity | Services, DNS and network troubleshooting |

Sources for the initial corpus include the [Kubernetes documentation](https://github.com/kubernetes/website) and original troubleshooting runbooks prepared for this project. Later, curated [GitHub issues](https://github.com/kubernetes/kubernetes/issues) and [public post-mortems](https://github.com/danluu/post-mortems) can add historical context.

The source manifest records the local path, title, canonical URL, source type and collection date for each document. Documentation versions and source attribution are retained where available. This makes the evaluation corpus reproducible and allows the source list to be expanded gradually.

## 6. Ingestion workflow

`IngestionService` runs a dedicated LlamaIndex `IngestionWorkflow` with a fresh context for each manifest. Typed events pass documents, chunks, indexing plans and results between steps. Sources are processed sequentially in manifest order.

```mermaid
flowchart TD
    A[Load source manifest] --> P[Prepare Qdrant collection]
    P --> B[Load and normalize next document]
    B --> D[Split into chunks and attach metadata]
    D --> E[Detect missing and obsolete chunks]
    E -->|Unchanged| R[Collect document result]
    E -->|Changed| F[Embed missing chunks]
    F --> G[Upsert Qdrant points and remove obsolete chunks]
    G --> R
    R -->|More sources| B
    R -->|All sources processed| I[Ingestion report]
```

1. Load each source document using the manifest.
2. Normalize its text and retain meaningful headings where possible.
3. Split documents with an initial target of 512 tokens and 64 tokens of overlap, then tune against retrieval evaluation results.
4. Build chunk metadata, including the stable document identifier and content hash.
5. Generate embeddings in batches and upsert chunks using deterministic point IDs.
6. For changed documents, remove obsolete chunk IDs after the new chunk batch has been successfully indexed. A retry converges on the current source contents.
7. Collect successful, skipped and failed documents through a result event, then process the next source. Return the complete report at the workflow stop event.

### Qdrant payload

| Field | Example | How it is used |
|---|---|---|
| `document_id` | `k8s-resource-management` | Update and identify source documents |
| `chunk_id` | Stable ID for one chunk | Deduplicate and retrieve exact evidence |
| `title` | Managing resources for containers | Display citations |
| `source_url` | Kubernetes documentation URL | Link back to the original evidence |
| `source_type` | `documentation` | Source filtering and parallel retrieval |
| `categories` | `["memory", "containers"]` | Optional relevance filters |
| `kubernetes_version` | Source version, when known | Version-specific retrieval |
| `source_revision` | Pinned upstream commit | Reproduce and attribute the exact source version |
| `collected_at` | Source collection date | Track when the source was obtained |
| `content_hash` | SHA-256 of source contents | Detect document changes |
| `index_hash` | SHA-256 of source and indexing configuration | Detect metadata and chunking changes |
| `embedding_model` | `text-embedding-v4` | Track the vector model used to index a chunk |
| `chunk_index` | `0` | Locate a chunk within its source document |
| `indexed_at` | UTC timestamp | Track indexing time |

Each Qdrant point stores chunk text and metadata through the LlamaIndex vector-store integration and its embedding vector. Stage 4 preserves the Stage 3 dense collection (`devops_incidents`) and adds a separate hybrid collection (`devops_incidents_hybrid`) holding both dense and sparse vectors. Dense dimensions, embedding model metadata and hybrid sparse encoder configuration are validated before writes. An ingestion retry indexes missing points and removes obsolete points only after the required current chunks are available. A local lock serializes CLI ingestion for the configured collection.

The hybrid lexical encoder uses deterministic hashed term IDs, saturated term frequencies (k1=1.2) and Qdrant's corpus-managed IDF. Dense and sparse results use the same version metadata filter and equal-weight reciprocal rank fusion (rank constant 60). This requires no additional packages. The LangChain `DashScopeRerank` adapter uses Bailian's `gte-rerank-v2` model to rerank 12 candidates to five final chunks, with both retrieval and reranking scores retained. The original dense collection supports reproducible baseline comparison.

PostgreSQL will become useful when the application needs a persistent document registry, ingestion jobs, user permissions or investigation history. The MVP can manage its required metadata directly in Qdrant.

## 7. Incident resolution workflow

```mermaid
flowchart TD
    A[StartEvent] --> B[Prepare query]
    B --> C[Retrieve relevant chunks]
    C --> R[Rerank candidates]
    R --> D[Assess evidence]
    D --> E{Enough evidence?}
    E -->|Yes| F[Generate grounded answer]
    E -->|Retry available| G[Rewrite query]
    G --> C
    E -->|Retries exhausted| H[Request additional incident details]
    F --> I[Validate citation references]
    I -->|Valid| J[StopEvent with answer]
    I -->|Invalid| H
    H --> K[StopEvent with follow-up questions]
```

### Workflow steps and events

| Step | Input event | Output event |
|---|---|---|
| `prepare_query` | `IncidentStartEvent` (`StartEvent`) | `PreparedQueryEvent` |
| `retrieve` | `PreparedQueryEvent` | `RetrievedEvidenceEvent` |
| `rerank` | `RetrievedEvidenceEvent` | `RankedEvidenceEvent` |
| `assess_evidence` | `RankedEvidenceEvent` | `SufficientEvidenceEvent`, `RewriteQueryEvent` or `InsufficientEvidenceEvent` |
| `rewrite_query` | `RewriteQueryEvent` | `PreparedQueryEvent` or `InsufficientEvidenceEvent` |
| `generate_answer` | `SufficientEvidenceEvent` | `GeneratedAnswerEvent` or `InsufficientEvidenceEvent` |
| `validate_citations` | `GeneratedAnswerEvent` | `IncidentStopEvent` (`StopEvent`) or `InsufficientEvidenceEvent` |
| `request_details` | `InsufficientEvidenceEvent` | `IncidentStopEvent` (`StopEvent`) |

The implemented steps use `@step` and typed LlamaIndex events. Each workflow context contains the original request, prior search texts, accumulated retrieved evidence, effective version filter and retrieval attempt count. Candidates from all attempts are deduplicated and reranked against the original question.

The current hybrid workflow retrieves 12 candidates and reranks to five chunks by default. It applies an initial reranker relevance threshold of 0.15 followed by structured DeepSeek evidence assessment. Weak or insufficient evidence triggers a DeepSeek query rewrite, with at most two rewrites and three retrieval attempts by default. Empty or repeated rewrites terminate with follow-up questions. Explicit Kubernetes versions remain fixed; a version inferred solely from incident context can be relaxed on retry. Every attempt uses the original request for evidence assessment and final reranking. The workflow timeout is configurable.

Answer generation references stable chunk IDs. The final validation step checks that cited IDs came from retrieved evidence and resolves them into titles and URLs. Unsupported or invalid citations cause an insufficient-evidence response. Tests and human-reviewed evaluation measure whether the cited text actually supports the claims.

### Advanced workflow extension

After the MVP, `retrieve` can fan out into documentation, runbook and historical incident searches. LlamaIndex events and context aggregate the expected results before reranking. This introduces parallel steps without changing the HTTP request and response contract. A later interactive workflow can pause for the engineer's additional incident details and resume using an investigation identifier.

## 8. API contract

### `POST /api/v1/queries`

Example request.

```json
{
  "question": "My pods are OOMKilled after a deployment. How can I investigate?",
  "kubernetes_version": "1.35",
  "incident_context": "The problem started after increasing traffic."
}
```

Illustrative response, with the evidence supplied by the indexed corpus in the actual application.

```json
{
  "status": "answered",
  "answer": "Check whether the container exceeded its configured memory limit. Run kubectl describe pod <pod-name> and inspect the last termination reason. [1]",
  "citations": [
    {
      "id": 1,
      "chunk_id": "f496ad58-71ea-5a28-ace3-f95dee5a2b9d",
      "document_id": "runbook-oomkilled",
      "title": "Investigate OOMKilled Containers",
      "source_url": "data/runbooks/oomkilled.md",
      "excerpt": "Run `kubectl describe pod <pod> -n <namespace>` and inspect the container's last termination state.",
      "score": 0.03,
      "rerank_score": 0.44
    }
  ],
  "follow_up_questions": [],
  "retrieval_attempts": 1
}
```

If retrieval cannot support an answer, the same endpoint returns `status: "insufficient_evidence"` and relevant `follow_up_questions`. Invalid requests are handled by FastAPI validation. Service or provider failures receive appropriate HTTP errors.

The request schema accepts up to 4,000 question characters, 8,000 context characters and a validated Kubernetes version. Invalid requests return HTTP 422. The route maps upstream model failures to 502, missing providers or unavailable Qdrant to 503, workflow timeouts to 504 and unexpected workflow errors to 500.

### `GET /health`

Reports application readiness, including whether Qdrant is available.

### Local ingestion

Proposed CLI usage, implemented in `src/devops_rag/ingest.py` and exposed through the project script entry point.

```powershell
uv run devops-rag ingest --manifest data/sources.json
```

The initial ingestion interface will run from the command line. An authenticated administration API can be introduced alongside persistent job tracking.

### Local investigation

Stage 3 provides the same structured query request and response through the command line.

```powershell
uv run devops-rag query --question "Why are my Kubernetes pods OOMKilled?" --kubernetes-version 1.35
```

## 9. Implementation milestones

| Phase | Deliverables | Acceptance criteria |
|---|---|---|
| 1. Foundation | Project scaffold, uv configuration, DeepSeek and Bailian LangChain client wiring, Qdrant Compose service | FastAPI starts, health endpoint is operational, configuration is validated |
| 2. Ingestion | Source manifest, document loader, chunking, Bailian Qwen embeddings, vector repository, `ingest.py` | Sample sources are searchable; repeating ingestion avoids duplicates; changed documents can be refreshed |
| 3. Basic workflow | Typed events, dense retrieval, generation, citation response | An incident question returns a grounded answer and usable citations; empty retrieval returns follow-up questions |
| 4. Retrieval improvements | Hybrid retrieval, reranking, bounded query refinement, citation checks | Known failure examples are improved; irrelevant queries terminate within the retry limit |
| 5. MVP integration | API integration, initial incident corpus, evaluation questions and README | End-to-end tests pass and evaluation results are recorded against the dense baseline |
| 6. Advanced workflows | Parallel searches, historical incident sources, streaming and human input | Independent searches aggregate correctly and investigation progress is observable |
| 7. Product extensions | PostgreSQL-based document management, sessions and web interface | Document lifecycle and investigation history can be managed persistently |

Phases 1–5 form the proposed MVP. Phases 6–7 extend the application after the retrieval and answer quality baseline has been established.

## 10. Testing and evaluation

The evaluation dataset will cover the five initial incident categories, ambiguous questions and questions outside the available knowledge base. An initial set of 25 questions will include expected source documents, with human-reviewed answer expectations for representative cases.

| Area | Verification |
|---|---|
| Ingestion | Stable IDs, empty inputs, repeat ingestion, changed source content and metadata |
| Retrieval | Relevant source appears in the top results; filters preserve applicable sources |
| Workflow | Successful answer, missing evidence, query rewrite limit and citation integrity |
| API | Schema validation, answered response, insufficient evidence and dependency failures |
| Evaluation | Recall@5, citation-reference validity, groundedness and latency |

Use real Kubernetes documentation and original runbooks for ingestion, retrieval and evaluation. Unit tests for independent application logic use known inputs and expected outcomes. All provider-dependent integration tests and evaluations must use the actual DeepSeek API, Bailian Qwen embedding API and Qdrant instance.

Fabricated documents, embeddings, model responses and test results must never be used to satisfy integration or evaluation acceptance criteria. If credentials or a service are unavailable, record the affected checks as blocked, ask the user for the required input and complete the remaining independent checks. A provider-dependent check is complete only after successful live execution.

Proposed MVP targets are Recall@5 of at least 80% on answerable evaluation questions, valid citation references in 100% of generated answers, and a recorded groundedness review. These targets are for review and can be refined after measuring the initial dataset.

Every modified Python file will be checked using the repository's required gates.

```powershell
uv run ruff check --fix <file_path>
uv run ruff format <file_path>
uv run pyright <file_path>
uv run pytest <matching_test_path> -v
```

The implementation will follow the repository's function length, typing, dependency direction, exception handling and async resource standards.

## 11. Review decisions

| Decision | Proposed default |
|---|---|
| Project domain | Kubernetes incident investigation |
| MVP interface | FastAPI and an ingestion CLI implemented in `ingest.py` |
| LLM provider | DeepSeek via LangChain `ChatDeepSeek`, with a configurable model name |
| Embedding provider | Alibaba Cloud Bailian Qwen via LangChain `DashScopeEmbeddings`, with a configurable model name |
| Vector storage | Local Qdrant via Docker Compose |
| Metadata | Qdrant payloads for MVP; PostgreSQL when persistent document or session management is needed |
| Knowledge sources | Curated Kubernetes documentation and original runbooks first |
| Retrieval | Dense baseline followed by hybrid search and reranking |
| Agentic behavior | Bounded workflow-driven query refinement, followed by parallel and interactive workflows |

Review this plan before implementation. Confirm the project scope, architecture and proposed dependencies so the first implementation milestone can begin.
