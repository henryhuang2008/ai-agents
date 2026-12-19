# DevOps Incident Resolution Copilot

An asynchronous Kubernetes troubleshooting assistant built with LlamaIndex Workflows, DeepSeek, Bailian Qwen embeddings and Qdrant.

See the [project plan](docs/PROJECT_PLAN.md) and [implementation checklist](docs/todo.md).

## Local setup

1. Install Python 3.12+, uv and Docker Desktop.
2. Start Docker Desktop and run `docker compose up -d qdrant`.
3. Run `uv sync --locked` to install the locked dependencies. The project uses copy-mode installation so NLTK's bundled tokenizer resources satisfy its filesystem security checks.
4. Copy `.env.example` to `.env` if credentials are not already configured in your environment. Supply your actual `DEEPSEEK_API_KEY` and `DASHSCOPE_API_KEY`. Set `BAILIAN_ENDPOINT` for the region of your Bailian account.

Start the API.

```powershell
uv run uvicorn devops_rag.main:app
```

Open `http://localhost:8000/health` to check Qdrant readiness.

Open `http://localhost:8000/docs` for the FastAPI OpenAPI interface.

Check the two configured model providers with live requests.

```powershell
uv run devops-rag check-providers
```

## Ingest the knowledge base

The [source manifest](data/sources.json) contains five pinned Kubernetes 1.35 documents and five project troubleshooting runbooks. See [source attribution](data/README.md).

```powershell
uv run devops-rag ingest --manifest data/sources.json
```

The command runs a dedicated LlamaIndex `IngestionWorkflow`. Its event-driven steps load the manifest, prepare the Qdrant collection, load and chunk each document, detect changes, generate missing dense embeddings from Bailian, persist dense and lexical sparse vectors, and collect the ingestion report. Repeating the command skips unchanged chunks without requesting embeddings. Changed documents are refreshed and obsolete points are deleted after successful indexing. Failed sources are reported, the workflow continues with the next document, and the command exits with a nonzero status if any fail.

The default mode is `RETRIEVAL_MODE=hybrid`, using `QDRANT_HYBRID_COLLECTION=devops_incidents_hybrid`. The original dense index (`QDRANT_COLLECTION=devops_incidents`) is preserved for comparison and can be used with `RETRIEVAL_MODE=dense`. `CHUNK_SIZE_TOKENS`, `CHUNK_OVERLAP_TOKENS` and `EMBEDDING_BATCH_SIZE` control chunking and batch requests. The default Qwen `text-embedding-v4` model returns 1,024 dimensions. Select a new collection for the active retrieval mode when changing the embedding model or its dimensions.

Manifest source paths are relative to the manifest directory. A local ingestion lock prevents simultaneous CLI refreshes against the same configured Qdrant URL and collection.

## Investigate an incident

After ingestion, run the LlamaIndex Workflows pipeline from the command line.

```powershell
uv run devops-rag query --question "Our pods are OOMKilled after deployment. How can I investigate?" --kubernetes-version 1.35
```

Use `--incident-context` to supply additional incident details. The workflow retrieves both dense semantic and sparse lexical matches from Qdrant, combines their rankings, reranks candidates through Bailian `gte-rerank-v2`, assesses their relevance with DeepSeek, generates diagnostic guidance and validates the cited chunk IDs. Weak evidence can trigger bounded query refinement and another search. The JSON response includes numbered citations with their source URLs, actual excerpts, retrieval and reranking scores, and the number of retrieval attempts, or follow-up questions when evidence is insufficient.

`RETRIEVAL_CANDIDATE_K` controls the candidate count (default 12) and `RETRIEVAL_TOP_K` controls the final result count (default 5). `RERANK_MIN_SCORE` sets the preliminary reranker evidence threshold (default 0.15). `MAX_QUERY_REWRITES` defaults to 2, for at most three retrieval attempts. `RERANK_ENABLED=false` allows retrieval-only comparisons, and `RETRIEVAL_MIN_SCORE` applies to dense search when reranking is disabled. Hybrid fusion uses equal-weight reciprocal rank fusion with rank constant 60; its score is distinct from the reranker's relevance score.

An explicitly requested Kubernetes version remains a hard filter throughout refinement. A version inferred only from incident context can be relaxed on retry while the original incident context is retained for evidence assessment. The version-independent runbooks remain eligible.

The [Stage 4 retrieval comparison](evaluation/stage4_comparison.json) records real dense, hybrid and reranked results on the original [semantic baseline](evaluation/dense_baseline.json) and [exact Kubernetes terms](evaluation/stage4_exact_baseline.json).

## Query API

With the API running and the knowledge base indexed, send an incident question to `POST /api/v1/queries`.

```powershell
$body = @{
    question = "How can I diagnose OOMKilled Kubernetes pods?"
    kubernetes_version = "1.35"
    incident_context = "The issue began after a deployment."
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/queries" `
    -Method Post -ContentType "application/json" -Body $body -TimeoutSec 130
```

The endpoint accepts a nonblank question of up to 4,000 characters, optional incident context of up to 8,000 characters and an optional Kubernetes version. It uses the same workflow as the CLI and returns `answered` with cited source excerpts or `insufficient_evidence` with follow-up questions.

| HTTP status | Meaning |
|---|---|
| 200 | Answer or insufficient-evidence result |
| 422 | Invalid request body or field validation |
| 502 | Upstream model provider failure |
| 503 | Missing model credentials or unavailable knowledge base |
| 504 | Workflow timeout |
| 500 | Unexpected investigation execution failure |

## Evaluate the MVP

The [evaluation dataset](evaluation/incident_questions.json) contains 25 real-corpus questions covering the five incident categories, ambiguous incidents and out-of-corpus requests. Answerable questions identify expected source document IDs.

```powershell
uv run python evaluation/run_evaluation.py --max-bailian-requests 5
```

The runner compares the first hybrid/reranked retrieval with dense retrieval using the actual query embedding already generated by the incident workflow. It records Recall@5, citation-reference validity against workflow evidence, DeepSeek-judged groundedness, expected-status accuracy and workflow latency in `evaluation/mvp_results.json`. The proposed targets are at least 80% improved Recall@5 and 100% valid citation references.

The shared request budget counts attempted embedding and reranking SDK calls, including calls made by query refinement. The default evaluation budget is five Bailian requests. A `limited` or `blocked` report records actual completed cases and leaves unmeasured metrics and full-dataset targets pending. Review generated answers and evidence manually before treating automated groundedness judgments as final.

## Tests

For ready-to-run local, API and live query scripts, see the [testing guide](docs/TESTING.md).

The test session shares a five-request Bailian budget. Run the provider-independent suite without using this budget.

```powershell
uv run pytest -m "not live" -v
```

Provider-dependent tests are marked `live` and use the real configured services. Select the live cases needed for the verification rather than running every provider-backed case in one budget-limited session. A complete 25-question evaluation requires a separately authorized request budget.
