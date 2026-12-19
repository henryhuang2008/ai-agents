# DevOps Incident Resolution Copilot — Implementation Checklist

**Status** — Stages 1–3 complete; Stages 4–5 implemented, remaining provider-dependent verification pending under the five-request Bailian test budget

Read the [project plan](PROJECT_PLAN.md) for the goals, architecture, API contracts and complete project structure. Stages 1–5 deliver the MVP. Stages 6–7 build on that foundation.

**Verification requirement** — Use real source documents, DeepSeek responses, Bailian Qwen embeddings and Qdrant for provider-dependent tests and evaluation. Ask the user to enter any missing API keys through local environment configuration. Record unavailable live checks as blocked and complete them when credentials are supplied.

| Stage | Deliverable | Depends on | Status |
|---|---|---|---|
| 1 | Project foundation and model integrations | Project plan review | Complete |
| 2 | Knowledge ingestion and vector indexing | Stage 1 | Complete |
| 3 | Basic incident RAG workflow | Stage 2 | Complete |
| 4 | Retrieval and answer quality improvements | Stage 3 | Implemented; full live rerun pending |
| 5 | API integration and MVP evaluation | Stage 4 | Implemented; limited live evaluation |
| 6 | Advanced LlamaIndex Workflows | Stage 5 | Pending |
| 7 | Document management and web application | Stage 6 | Pending |

## Stage 1 — Foundation and provider integration

**Goal** — Establish the Python project, local Qdrant instance, provider configuration and a working FastAPI application.

### 1.1 Project setup

- [x] Review the proposed dependencies and obtain approval before installing them.
- [x] Initialize `pyproject.toml` for Python 3.12+ and configure uv.
- [x] Create the `src/devops_rag/` package with `routes/`, `services/`, `repositories/` and `models/`.
- [x] Define application dependencies, development dependencies and the `devops-rag` command entry point.
- [x] Configure Ruff, Pyright, pytest and asynchronous tests.
- [x] Create `.gitignore`, `.env.example` and a basic `README.md`.
- [x] Generate `uv.lock` and keep it with the project files.

### 1.2 Environment and Qdrant

- [x] Implement typed settings using Pydantic Settings (now in `config/settings.py`).
- [x] Configure `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DASHSCOPE_API_KEY`, `BAILIAN_EMBEDDING_MODEL`, the Bailian region endpoint and Qdrant connection settings.
- [x] Define configurable provider timeouts, workflow timeout and retry limits.
- [x] Create `compose.yaml` with Qdrant and a persistent storage volume.
- [x] Start Qdrant locally and verify its readiness.
- [x] Keep credentials outside version-controlled files.

### 1.3 LangChain model clients

- [x] Construct DeepSeek's LangChain `ChatDeepSeek` client (now in `lib/providers.py`).
- [x] Construct the Bailian Qwen `DashScopeEmbeddings` client and LlamaIndex `LangchainEmbedding` adapter.
- [x] Confirm `text-embedding-v4` availability in the configured Bailian region and record the embedding dimension (1,024).
- [x] Check for missing `DEEPSEEK_API_KEY` or `DASHSCOPE_API_KEY` and request them from the user if needed. Both existing environment keys passed live verification.
- [x] Verify a DeepSeek response using `ainvoke` and a Bailian embedding for the official Kubernetes resource management documentation title using real credentials.
- [x] Centralize provider initialization for reuse by the application and ingestion entry point.
- [x] Ensure synchronous provider calls do not block the application's async event loop.

### 1.4 Application startup

- [x] Implement the FastAPI app and resource lifecycle in `main.py`.
- [x] Add `routes/health.py` and execute a Qdrant readiness check from the service or repository layer.
- [x] Test settings validation and dependency construction with known inputs. Verify readiness against a running Qdrant instance.
- [x] Document local startup and required environment variables.

**Completion criteria**

- [x] `uv run uvicorn devops_rag.main:app` starts the application.
- [x] `GET /health` reports readiness when Qdrant is available and an appropriate failure when it is unavailable.
- [x] Provider clients and application configuration are covered by tests.
- [x] Live DeepSeek and Bailian smoke tests pass using real credentials.

### Stage 1 verification results

| Check | Observed result |
|---|---|
| Python and uv lock | Python 3.12.11; dependency lock verified |
| Ruff lint and format | Passed for all 19 Python files |
| Pyright | 0 errors, 0 warnings |
| pytest | 10 passed, including four live provider and Qdrant tests |
| DeepSeek | `deepseek-chat` replied successfully |
| Bailian | `text-embedding-v4` returned a real 1,024-dimensional embedding |
| Qdrant | Server and Python client version 1.20.1; readiness endpoint confirmed |
| FastAPI | Actual `GET /health` returned HTTP 200 and `{"status":"ready","qdrant":"ready"}` |

The installed `langchain-community` package emitted a deprecation warning. The Qdrant SDK also emitted a version-check warning during the test suite, which includes an intentionally unavailable Qdrant endpoint. Live Qdrant readiness and the matching server and client versions were verified independently. The Qdrant container is running for subsequent development.

## Stage 2 — Document ingestion and vector indexing

**Goal** — Convert a curated knowledge corpus into searchable, traceable Qdrant points.

### 2.1 Prepare the knowledge base

- [x] Create `data/sources.json` with source paths, canonical URLs, titles, source types and version information when known.
- [x] Curate documentation on OOMKilled, CrashLoopBackOff, Pending pods, ImagePullBackOff and service connectivity.
- [x] Create original practice runbooks in `data/runbooks/` covering the same incident categories.
- [x] Record source attribution and preserve document headings.
- [x] Add small, attributed excerpts from real source documents in `tests/fixtures/`.

### 2.2 Implement ingestion models and parsing

- [x] Define typed document and chunk metadata in `models/documents.py`.
- [x] Implement manifest parsing and local document loading in `repositories/source_repository.py`.
- [x] Validate source paths and reject unreadable or invalid entries with useful errors.
- [x] Normalize source text and split it using LlamaIndex's document parser with a configurable chunk size and overlap.
- [x] Attach document IDs, chunk IDs, content hashes, titles, source URLs, categories, timestamps and source versions to the resulting nodes.

### 2.3 Implement Qdrant indexing

- [x] Extend `repositories/vector_repository.py` to create and validate the Qdrant collection, and index chunks through the LlamaIndex vector-store integration.
- [x] Validate existing collection dimensions against the configured Bailian embedding model.
- [x] Generate embeddings using the shared Qwen adapter, batch requests and index text with its metadata.
- [x] Use deterministic point and document IDs so an ingestion retry remains idempotent.
- [x] Detect unchanged source content and avoid unnecessary embedding requests.
- [x] Refresh modified documents and remove obsolete chunks after a successful upsert.
- [x] Surface ingestion errors through typed results or domain exceptions.

### 2.4 Ingestion entry point

- [x] Implement `services/ingestion_service.py` to execute the ingestion workflow.
- [x] Implement `services/workflows/ingestion_workflow.py` and typed events for validation, chunking, change detection, embedding, indexing and result handling.
- [x] Implement `src/devops_rag/ingest.py` as the command entry point.
- [x] Expose `uv run devops-rag ingest --manifest data/sources.json`.
- [x] Report indexed, skipped and failed source documents.
- [x] Test normal ingestion, empty input, repeated runs, changed content and provider or storage failures.
- [x] Verify actual Qdrant point storage and payload fields in an integration test.

**Completion criteria**

- [x] The ingestion command indexes at least one source per initial incident category.
- [x] The collection contains text, vectors and source metadata.
- [x] Running ingestion twice does not create duplicate points.
- [x] Updating a source document refreshes its chunks and removes obsolete ones.

### Stage 2 verification results

| Check | Observed result |
|---|---|
| Real documentation | Five Kubernetes 1.35 documents pinned at commit `6c86b2a747d46c2d036fae011b0c7402a2133196` |
| Project runbooks | Five original, attributed incident investigation procedures |
| First successful ingestion | 10 indexed, 0 skipped, 0 failed, 89 chunks |
| Repeat ingestion | 0 indexed, 10 skipped, 0 failed, 89 chunks |
| Actual Qdrant point count | 89 unique points in `devops_incidents` with 1,024-dimensional vectors |
| Document refresh | Live integration test verified changed hashes, new point IDs and deletion of obsolete points |
| Recovery | Live integration test verified recovery of a missing point and continued processing after an unreadable source |
| Search verification | Live Bailian query embedding and LlamaIndex vector search returned the OOMKilled runbook (0.713) and Kubernetes memory documentation (0.659 and 0.645) |
| Ruff and Pyright | Passed, 0 type errors or warnings |
| pytest | 25 passed with live provider and Qdrant checks |

The first ingestion exposed an NLTK security check rejecting hardlinked tokenizer files. Configuring uv's copy-mode installation and reinstalling LlamaIndex Core resolved the problem. Existing package deprecation and unavailable-endpoint test warnings remain documented in the test output.

The ingestion workflow refactor was verified against real Bailian embeddings and Qdrant. Six selected ingestion tests passed, covering repeated ingestion, refresh, missing-point recovery, an empty manifest, continued processing after an unreadable source, and manifest and storage errors. The wrong-dimension live test was deferred to respect the shared five-request test budget. A subsequent CLI run with a zero-request budget skipped the existing 10 sources and retained the 89 chunks.

## Stage 3 — Basic incident RAG workflow

**Goal** — Execute an end-to-end asynchronous LlamaIndex workflow that retrieves evidence and generates a cited DeepSeek answer.

### 3.1 Query and retrieval models

- [x] Define the query request, answer status, citations and response in `models/queries.py`.
- [x] Define retrieved chunks and evidence objects in `models/retrieval.py`.
- [x] Extend the vector repository with dense similarity retrieval and justified metadata filters.
- [x] Expose configurable retrieval count and retain chunk text, score, stable ID and source metadata.

### 3.2 LlamaIndex workflow

- [x] Create typed `StartEvent` and intermediate event contracts in `services/workflows/events.py`.
- [x] Implement the `IncidentWorkflow` in `services/workflows/incident_workflow.py`.
- [x] Implement `prepare_query` to use the question and optional incident context.
- [x] Implement `retrieve` to fetch relevant Qdrant chunks using the Bailian Qwen query embedding.
- [x] Implement initial `assess_evidence` handling relevant, empty and insufficient retrieval results.
- [x] Implement `generate_answer` using LangChain `ChatDeepSeek` and a prompt containing retrieved text and stable citation IDs.
- [x] Implement `validate_citations` to resolve retrieved chunk IDs into response citations.
- [x] Implement `request_details` to return targeted follow-up questions when evidence is missing.
- [x] Return the final result using `StopEvent`.

### 3.3 Service and tests

- [x] Implement `services/query_service.py` to start the workflow, manage request-specific context and map its result to the API model.
- [x] Configure workflow timeout and propagate expected provider and repository errors through the service layer.
- [x] Test the successful answer path with real indexed source evidence, Bailian query embeddings and a live DeepSeek response.
- [x] Test empty retrieval, invalid citations, insufficient evidence and provider errors.
- [x] Record sample queries and retrieved sources as the initial dense-search baseline in `evaluation/dense_baseline.json`.
- [x] Expose `uv run devops-rag query --question ...` for live local investigations.
- [x] Align the package with the new `config/`, `lib/` and `utils/` architecture in `AGENTS.md` and verify existing ingestion remains idempotent.

**Completion criteria**

- [x] An OOMKilled question produces diagnostic guidance with source citations.
- [x] A question unsupported by the corpus returns `insufficient_evidence` and follow-up questions.
- [x] Every returned citation resolves to a chunk retrieved by that workflow execution.
- [x] Concurrent queries use independent workflow context.

### Stage 3 verification results

| Check | Observed result |
|---|---|
| Live OOMKilled workflow | Answered with four citations from the OOMKilled runbook, Debug Pods and Resource Management documentation |
| Insufficient evidence | Unrelated question and empty real Qdrant collection returned follow-up questions |
| Citation validation | Valid IDs resolved to actual retrieved excerpts; an unknown chunk ID was rejected |
| Version filters | Version 1.35 documentation and version-independent runbooks retrieved; a different version excluded 1.35 documentation |
| Concurrent workflow runs | Separate ImagePullBackOff and service-connectivity investigations used their own evidence and citations |
| Error propagation | Live invalid DeepSeek model request and unavailable Qdrant connection raised the expected domain errors |
| Existing ingestion | 10 unchanged sources skipped; exact persistent collection count remained 89 points |
| Ruff and Pyright | Passed for all 49 Python files, 0 type errors or warnings |
| pytest | 38 passed with live provider and Qdrant checks |

The [recorded dense baseline](../evaluation/dense_baseline.json) contains the actual top five retrieved chunks and similarity scores for each question. The best result for each of the five answerable incident categories matched a relevant source. The chocolate-cake question's highest score was 0.156, below the initial evidence threshold of 0.45.

The existing LangChain community integration deprecation and expected unavailable-endpoint Qdrant warnings remain in test output. The HTTP query endpoint and adaptive query refinement remain planned for Stages 5 and 4 respectively.

## Stage 4 — Retrieval and answer quality improvements

**Goal** — Improve evidence retrieval and introduce adaptive workflow routing.

### 4.1 Hybrid retrieval

- [x] Evaluate dense retrieval against the baseline questions before adding hybrid search.
- [x] Select a Qdrant-compatible sparse retrieval approach using the existing dependencies.
- [x] Implement hybrid indexing and querying, including a compatible collection layout or a controlled reindex of the initial corpus.
- [x] Combine dense and sparse retrieval results using a documented fusion strategy.
- [x] Verify that the same metadata constraints apply to both retrieval methods using actual Qdrant queries with an existing real embedding.
- [x] Compare retrieval of semantic questions and exact Kubernetes error terms against the dense baseline.

### 4.2 Reranking and evidence assessment

- [x] Choose a reranking method and define candidate and final result counts.
- [x] Add reranking after retrieval and retain the highest-value evidence.
- [x] Define evidence assessment criteria covering relevance and sufficient incident-specific information.
- [x] Refine the answer prompt to distinguish observed facts from possible causes and diagnostic steps.
- [x] Implement validation of generated citation IDs against retrieved evidence and route unsupported answers to the insufficient-evidence result.

### 4.3 Query refinement and routing

- [x] Add `RewriteQueryEvent` and `rewrite_query` to the event-driven workflow.
- [x] Use DeepSeek to reformulate a query when the evidence is weak (independent live rewrite verified using real stored Qdrant evidence).
- [x] Persist the original question, attempt count and prior evidence in workflow context.
- [x] Relax justified metadata filters on retry when appropriate, preserving explicitly requested versions.
- [x] Limit the workflow to two query rewrites by default and respect the workflow timeout.
- [ ] Test that adequate evidence reaches generation, weak evidence triggers refinement, and exhausted retries terminate with follow-up questions.

**Completion criteria**

- [x] Hybrid retrieval and reranking can be evaluated against the dense baseline.
- [x] The workflow improves retrieval on selected baseline failure cases.
- [ ] No query can repeat refinement beyond the configured attempt limit.
- [ ] Invalid citations and unsupported answers are handled by the defined response contract.

### Stage 4 observed results

| Check | Observed result |
|---|---|
| Persistent Qdrant collections | Dense `devops_incidents` and hybrid `devops_incidents_hybrid`, 89 points each |
| Hybrid ingestion | 10 indexed; repeat ingestion skipped all 10 with 0 failures |
| Sparse configuration | Deterministic lexical encoder with Qdrant IDF; equal-weight RRF fusion |
| Reranker | Live Bailian `gte-rerank-v2`, 12 candidates and final top five |
| Semantic baseline | All five answerable incident categories retrieved a relevant document at rank 1 in dense, hybrid and reranked results |
| Exact-term benchmark | Dense top-five exact match coverage 7/8; hybrid and reranked 8/8 |
| Exact-term rank 1 | Dense 5/8, hybrid 6/8, reranked 7/8 |
| Live OOMKilled workflow | Answered with three citations in one retrieval attempt |
| Version filtering | Both actual Qdrant collections returned only generic runbooks for version 1.99 using a stored real embedding |
| Live query rewrite | DeepSeek returned a distinct selector-focused search using actual prior retrieved evidence; subsequent Bailian-backed search is pending |
| Independent verification | Ruff and Pyright passed; 26 non-live tests and four selected live Qdrant/DeepSeek tests passed |

The [exact dense baseline](../evaluation/stage4_exact_baseline.json) and [comparison](../evaluation/stage4_comparison.json) contain observed retrieval ranks, scores and the live DeepSeek rewrite. The exact EndpointSlice selector moved from outside the dense top five to rank 1 after hybrid retrieval and reranking. The exact FailedScheduling message improved from rank 4 to rank 1.

**Live verification blocker.** After successful indexing, the live answered query and all 14 comparison queries, Bailian began returning HTTP 400 `Arrearage` (account overdue payment). The full suite returned 29 passes and 17 failures during the provider outage. A subsequent minimal real embedding probe confirmed that the account is still unavailable. The user has been asked to restore Bailian access. All tests remain enabled for the required live rerun, and the failed provider-dependent checks are pending verification.

Stage 5 subsequently confirmed that Bailian embedding and reranking access had recovered. The earlier full provider-backed suite remains pending because the user limited Stage 5 verification to five Bailian requests.

## Stage 5 — API integration and MVP evaluation

**Goal** — Deliver a usable, tested FastAPI RAG application with a reproducible evaluation dataset.

### 5.1 API integration

- [x] Implement `POST /api/v1/queries` in `routes/queries.py`.
- [x] Connect the endpoint to `query_service` through FastAPI dependency injection and reuse lifespan resources.
- [x] Validate empty, malformed and oversized requests using the Pydantic request schema.
- [x] Translate expected service and dependency failures into appropriate HTTP responses.
- [x] Return the documented answer, citation and insufficient-evidence response schemas.
- [x] Implement asynchronous HTTP tests; verify request validation, schema publication, missing-provider errors and a real answered request.
- [ ] Verify the remaining provider-dependent endpoint outcomes with an available request budget.

### 5.2 Evaluation

- [x] Create `evaluation/incident_questions.json` with 25 representative questions and expected relevant source IDs.
- [x] Include answerable, ambiguous and out-of-corpus questions across all five incident categories.
- [x] Create a repeatable evaluation runner using the project's uv environment and a default five-request Bailian budget.
- [x] Measure Recall@5 for dense and improved retrieval, citation-reference validity, groundedness and response latency for one actual incident under the verification budget.
- [x] Manually review the completed live answer and its supporting excerpts in `evaluation/manual_review.md`.
- [x] Record limited evaluation results in `evaluation/mvp_results.json`.
- [ ] Complete the remaining 24 questions and review broader retrieval and answer quality when the required request budget is available.
- [ ] Tune chunking, retrieval count and evidence thresholds against observed failures.

### 5.3 MVP delivery

- [x] Complete the README for environment setup, Qdrant startup, ingestion, API startup and example incident queries.
- [x] Run a real default hybrid/reranked evaluation workflow and a budget-limited real FastAPI answered query.
- [x] Run Ruff, Pyright, all provider-independent tests and six independent live Qdrant/DeepSeek checks.
- [x] Review each MVP requirement against the project plan and record the results.
- [ ] Complete remaining Bailian-dependent integration tests in a separately authorized request budget.

**Completion criteria**

- [x] The application can be reproduced from the documented setup and ingestion steps.
- [ ] All five incident categories can be queried via the API.
- [ ] Evaluation results are recorded against the dense baseline.
- [ ] The proposed quality targets are assessed, including at least 80% Recall@5 on answerable questions and 100% valid citation references.
- [ ] All required checks pass and any outstanding evaluation gaps are reported.

### Stage 5 verification results

| Check | Observed result |
|---|---|
| FastAPI server | Actual Uvicorn HTTP health 200; OpenAPI query route published; invalid query 422 |
| Live query endpoint | HTTP 200, answered, two real citations, one retrieval attempt, hybrid retrieval with reranking disabled for the final one-request check |
| Knowledge collections | 89 dense points and 89 hybrid points after restarting Qdrant |
| Evaluation dataset | 25 questions (20 answerable, three ambiguous, two out-of-corpus) with source IDs validated against the manifest |
| Live evaluation | 1 of 25 questions completed using default hybrid retrieval and reranking |
| Completed sample metrics | Dense Recall@5 1.0; improved Recall@5 1.0; 2/2 valid citation references; groundedness judged true; workflow latency 4.99 seconds |
| Manual review | Completed sample checked against its actual runbook and Kubernetes excerpts |
| Bailian test requests | Exactly five attempts in Stage 5; one initial account probe, one initial API attempt while Qdrant was stopped, two evaluation requests and one final API request |
| Automated tests | 42 provider-independent tests and six selected live Qdrant/DeepSeek tests passed; 25 other live tests remain unexecuted under the request budget |
| Static verification | Ruff, Pyright and lockfile check passed |

The [limited evaluation report](../evaluation/mvp_results.json) preserves actual measured values and leaves full-dataset target flags unset. No synthetic provider responses or evaluation scores were substituted. The full 25-question evaluation, remaining Stage 4 live checks and all five-category live API tests are pending a separate request allowance. The pytest session and evaluation runner enforce a five-request default Bailian budget.

## Stage 6 — Advanced LlamaIndex Workflows

**Goal** — Expand the assistant into a multi-source investigation workflow that can stream progress and request human input.

### 6.1 Historical knowledge

- [ ] Curate Kubernetes GitHub issues and public incident reports, preserving provenance and distinguishing source types.
- [ ] Extend the manifest and ingestion path for these new sources.
- [ ] Add historical incident examples to the evaluation dataset.

### 6.2 Parallel retrieval

- [ ] Define events for documentation, runbook and historical incident retrieval.
- [ ] Dispatch independent searches concurrently from the workflow.
- [ ] Aggregate expected responses in workflow context before deduplicating and reranking evidence.
- [ ] Handle timeouts and partial source failures with available evidence.
- [ ] Test aggregation, concurrency, partial failures and source-specific citations.

### 6.3 Streaming progress and human interaction

- [ ] Define workflow progress events for preparation, retrieval, reranking and answer generation.
- [ ] Expose progress events through a documented streaming interface.
- [ ] Introduce an investigation ID and a workflow path that pauses for additional incident details.
- [ ] Implement a continuation endpoint that resumes the appropriate investigation using submitted context.
- [ ] Document session lifetime and test stale or invalid investigation IDs.
- [ ] Test the complete pause-and-resume flow and concurrent investigations.

**Completion criteria**

- [ ] The workflow retrieves and combines three source types concurrently.
- [ ] A client receives progress events during an investigation.
- [ ] An engineer can submit requested incident details and continue the investigation.

## Stage 7 — Document management and web application

**Goal** — Introduce persistent application state and a user interface for incident investigations.

### 7.1 PostgreSQL document management

- [ ] Review the PostgreSQL schema for documents, document versions, ingestion jobs and investigation sessions.
- [ ] Add async SQLAlchemy database configuration and PostgreSQL to Docker Compose.
- [ ] Implement typed ORM models, repositories and transaction-owning services.
- [ ] Configure Alembic and generate and inspect the initial migration.
- [ ] Track document ingestion status, source changes and indexing errors.
- [ ] Define retry and reconciliation behavior when a database update or Qdrant operation fails.
- [ ] Persist investigation sessions and conversation context for resumption.
- [ ] Test document refresh, deletion, failed ingestion and session recovery.

### 7.2 Web interface

- [ ] Agree on a frontend implementation and its dependencies.
- [ ] Build a query interface with optional Kubernetes version and incident context fields.
- [ ] Display investigation progress, cited answers, source excerpts and follow-up questions.
- [ ] Allow the engineer to continue a paused investigation.
- [ ] Add document ingestion status and history views if administration features are included in the approved scope.
- [ ] Verify keyboard navigation, loading, error and empty states, and API integration.

### 7.3 Operational deployment

- [ ] Define the production deployment configuration and secret management.
- [ ] Configure request logging and useful workflow and provider metrics.
- [ ] Run final integration and regression tests for indexing, retrieval, API and persisted sessions.
- [ ] Update deployment documentation and operational procedures.

**Completion criteria**

- [ ] Document ingestion state and investigation history survive application restarts.
- [ ] A user can complete an incident investigation through the web interface and inspect the cited evidence.
- [ ] Storage failures and recoverable indexing failures have documented operational behavior.

## Verification checklist for every implementation stage

- [ ] Follow the repository's `AGENTS.md` engineering standards, including Python 3.12+ typing, function size limits, async I/O and dependency direction.
- [ ] Run Ruff lint and formatting for each modified Python file.
- [ ] Run Pyright for each modified Python file.
- [ ] Run the matching pytest test paths and the relevant integration checks.
- [ ] Verify provider-dependent behavior using real APIs and Qdrant. Request missing credentials and record checks that cannot yet run as blocked.
- [ ] Record actual observed test and evaluation results. Fabricated data, responses or results must never satisfy live acceptance criteria.
- [ ] Update the stage status and mark completed tasks only after their acceptance criteria have been verified.

```powershell
uv run ruff check --fix <file_path>
uv run ruff format <file_path>
uv run pyright <file_path>
uv run pytest <matching_test_path> -v
```
