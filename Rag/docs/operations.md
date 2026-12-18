# Run and maintain the RAG project

The project prepares files with Docling, uses Bailian for vectors, stores a complete corpus generation in Elasticsearch, and uses DeepSeek for graph extraction and cited answers. The application entry points are plain Python files. Set options near the top of each file and run it with your IDE's project interpreter.

## Environment

1. Install uv and use the Python 3.11 series selected by `.python-version`.
2. From the project folder, run `uv sync --locked --all-extras`. Select `.venv/Scripts/python.exe` in your Windows IDE.
3. Start the provided local service with `docker compose up -d elasticsearch`. Docker Desktop needs to be running. Verify that `docker compose ps` reports a healthy Elasticsearch service on `127.0.0.1:9200`.
4. Supply `DEEPSEEK_API_KEY` and `DASHSCOPE_API_KEY` through process environment variables or an ignored local `.env` copied from `.env.example`. Set `DEEPSEEK_MODEL=deepseek-flash` for the verified configuration.
5. Run `scripts/check_connections.py` if provider or server settings have changed. It sends tiny synthetic requests and temporarily creates an Elasticsearch compatibility index.

The development versions are Python 3.11, Docling 2.159.0, LlamaIndex core 0.14.26, ElasticsearchStore integration 0.7.0, and Elasticsearch server/client 8.19.3. uv resolves the remaining packages from its lockfile. The localhost development service uses HTTP without credentials. For a configured cluster, set `ELASTICSEARCH_URL` and supply either its API key or a username/password pair. A custom HTTPS CA can be set with `ELASTICSEARCH_CA_CERTS`.

The validated Bailian setup uses `https://dashscope.aliyuncs.com/api/v1`, native document and query roles, `text-embedding-v4`, and 1024 dimensions. The model supports up to 10 texts and 8192 aggregate input tokens per request. The adapter applies a conservative UTF-8 byte limit and splits batches. Set the matching native endpoint for your account region. An embedding model, region, dimension, or text-preprocessing change requires a new corpus generation. Refer to [the provider verification](stage-2-compatibility.md).

## Ingest the corpus

Run `scripts/ingest.py` with `USE_MAINTENANCE_EXAMPLE = True` to publish the six synthetic documents. The first PDF run may download the public Docling layout and table models into the project's ignored model cache. Later runs can use the cached models. Set `PDF_MODEL_ARTIFACTS` when supplying compatible local weights. The initial PDF workflow handles text PDFs and DOCX. Image-only PDFs require an OCR workflow.

Set `USE_MAINTENANCE_EXAMPLE = False` for your documents in `data/documents/` or the `DOCUMENTS_DIR` location. Decide per source which documents can be sent to the hosted embedding service. Graph-enabled source passages also go to DeepSeek. Ordinary query answer generation sends the selected source passages and question to DeepSeek.

Both file types support both ingestion modes. The default `rag_only` route creates searchable passages and skips DeepSeek extraction. Choose `graph_rag` with an explicit source override or category rule. For a custom source inventory, assign an `IngestionOptions` object in `scripts/ingest.py` before preparation. For example:

```python
from graph_rag.config import IngestionOptions, SourceRule

settings.ingestion = IngestionOptions(
    category_modes={"incident_report": "graph_rag"},
    source_rules=(
        SourceRule(source_path="site-policy.pdf", document_type="policy"),
        SourceRule(source_path="ir042.docx", document_type="incident_report"),
    ),
)
```

Run `scripts/prepare_documents.py` to inspect parsing separately. To reuse a completed batch, set `PREPARED_MANIFEST` in `scripts/ingest.py` to that exact manifest path. The source inventory, file hashes, and routing must still match. The main `scripts/ingest.py` workflow prepares the full inventory and publishes after validation. Choose a separate matching `INDEX_PREFIX` in `scripts/ingest.py` and `scripts/ask.py` to keep separate corpora on one cluster.

## Ask questions

Edit `QUESTION`, `MODE`, and optionally `FILTERS` in `scripts/ask.py`. The script prints claims and cited filenames, page numbers or sections, and fragment IDs. `SHOW_DIAGNOSTICS` prints ranked chunk IDs, graph traversal, request usage, and time for the pinned generation. Both lexical and vector search apply document filters before graph evidence is considered.

| Mode | Synthetic example | Expected supporting source |
| --- | --- | --- |
| `rag` | What must be recorded and obtained before starting an inspection? | SS-01 page 1 records the equipment identifier and signed authorization from the site lead. |
| `graph_rag` | What procedure addresses the condition documented for P-101 in IR-042? | IR-042 records coupling misalignment and recommends MP-017. MP-017 revision 2 states that it addresses coupling misalignment on P-101. |
| `combined` | P-101 has high vibration after seal replacement. What check is documented and what site prerequisites apply? | The P-101 manual and IR-042 support alignment review. SS-01 supplies the inspection prerequisites. |

Questions naming a recognized equipment ID exclude documents explicitly associated only with other equipment. Documents without an identified asset can still supply general policies. Set `RetrievalOptions.scope_equipment=False` for deliberate broader comparison. Citation labels are checked against supplied evidence. Check the cited passage before relying on an answer for operational decisions.

## Recovery and retention

- Preparation artifacts live in `data/processed/`. Read each preparation manifest for failed sources or warnings. Resolve those issues and prepare again before publishing.
- Run summaries under `data/state/` contain generation IDs, counts, timing, provider usage, retries and cache statistics. Cache records store derived source data and should be kept private.
- Rerun ingestion after editing, renaming, removing, or rerouting sources. Each invocation rebuilds the configured inventory. Valid vectors and graph extractions can be reused even if the previous run stopped before publication.
- A failed rebuild leaves the active read aliases available. If publication is unconfirmed, inspect all four aliases before rerunning. All four must refer to the same generation.
- Retain the active generation and at least one previous successful generation for rollback. The app keeps all generations by default. Schedule cleanup while ingestion and question scripts are stopped, allow any in-flight reader to finish, verify the exact four physical index names to remove are unaliased, and delete only those exact names. Use the run reports to distinguish superseded and failed-staging generations. Avoid wildcard deletes and keep data required for audit or rollback.
- A provider timeout uses bounded retries. Authentication or region errors require correcting configuration and rerunning. If Bailian query service is unavailable, keyword fallback can be enabled through `RetrievalOptions.allow_keyword_fallback`. The answer prints a degraded-mode notice. The default is a clear provider error.
- An embedding identity mismatch means the current settings do not match the active snapshot. Restore the original settings or rebuild using the new model settings.

To measure the synthetic example, run `scripts/evaluation.py` with the same index prefix. It uses an opt-in benchmark with tiny hosted requests and saves a local JSON result. Ordinary pytest runs use synthetic test responses. Set `RAG_TEST_ELASTICSEARCH=1` to include the disposable lifecycle test against the local service.
