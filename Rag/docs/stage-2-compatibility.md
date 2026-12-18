# Stage 2 compatibility and local services

Stage 2 completed on December 14, 2026 (Asia/Shanghai). Live checks used synthetic maintenance text and credentials already present in the process environment. No keys were copied into source files or a real `.env`. `.env.example` now supplies `deepseek-flash` as the nonsecret model setting.

## Verified results

| Component | Validated configuration | Result |
| --- | --- | --- |
| Elasticsearch | Official Docker Hub image `elasticsearch:8.19.3`, Python client 8.19.3, LlamaIndex vector-store integration 0.7.0 | Passed |
| Bailian | Mainland-China native API, `text-embedding-v4`, 1024 dimensions, document and query roles | Passed |
| DeepSeek | `deepseek-flash`, maintained LlamaIndex DeepSeek integration 0.5.0, thinking disabled | Chat and JSON-schema checks passed |
| Local tests | Configuration, HTTP contracts, retry behavior, vector validation, mapping and serialization | 44 passed |
| Tooling | Ruff lint/format, offline uv lock freshness, 84 installed dependencies | Passed |

The local report is `data/state/stage-2-compatibility.json`, which is ignored by version control. The completed full check reported 33 Bailian input tokens and 125 total DeepSeek tokens. Exploratory compatibility requests made earlier in this stage are not included in that one-run report; no fixed total cost is claimed.

## Elasticsearch development service

`compose.yaml` defines one Elasticsearch service with a named persistent data volume, a 512 MB JVM heap, a 2 GB container memory limit, and a health check. The host port is bound to `127.0.0.1:9200`. This local development service uses HTTP with Elasticsearch authentication disabled; it is not a deployment configuration for a shared or publicly exposed server.

Docker Desktop was initially stopped and was started for this stage. Elastic's image registry failed twice with EOF errors, so Compose uses the official Docker Hub Elasticsearch image with the same pinned version. The container is left running for subsequent stages. Its named data volume persists across ordinary container stops.

Environment operations, when needed:

```powershell
docker compose up -d elasticsearch
docker compose ps
docker compose stop elasticsearch
```

These are service-management commands, not an application CLI.

The application client accepts an API key or a complete username/password pair for an existing cluster, keeps TLS verification enabled, and accepts `ELASTICSEARCH_CA_CERTS` for a custom CA file. Authenticated remote clusters and remote TLS were not live-tested; the successful permissions check applies to the local development server.

### Verified vector-store contract

- Text is stored in `content`; vectors are stored in `embedding`.
- LlamaIndex node IDs are used as Elasticsearch document IDs.
- Metadata is stored under `metadata`, including source references, page arrays, and LlamaIndex's serialized node fields.
- Source relationship IDs populate LlamaIndex's `document_id`, `doc_id`, and `ref_doc_id` metadata. Preserve the source relationship when creating nodes.
- Filter fields are explicit keyword mappings. Pass `metadata_keyword_suffix=""` to LlamaIndex queries instead of assuming a `.keyword` subfield.
- A built-in `standard` analyzer handles ordinary text and identifiers; `content.cjk` uses the built-in `cjk` analyzer for Chinese/Japanese/Korean lexical matching. No analyzer plugin is required.
- The live check used synthetic 3-dimensional vectors, independent of Bailian, to verify index creation, node writes, metadata restoration, filtered nearest-neighbor search, keyword search, alias management, and index deletion.
- Real chunk mappings must use the actual configured Bailian dimensions, 1024 for the validated setup.
- Each check creates a uniquely named `rag-compat-...` index and alias and deletes that index on exit. It does not write production corpus indices.

One upstream Pydantic deprecation warning comes from ElasticsearchStore's class-based configuration. The locked Pydantic version is below 3; the warning does not fail the tests.

## Bailian: selected native transport

Use `https://dashscope.aliyuncs.com/api/v1` as `EMBEDDING_BASE_URL` for the validated mainland-China account. The adapter appends `services/embeddings/text-embedding/text-embedding`. Keep `DASHSCOPE_API_KEY` separate from DeepSeek credentials.

The installed DashScope LlamaIndex wrapper inspected during Stage 1 did not clearly forward explicit dimensions or regional endpoint settings through its text-embedding methods. Its helper also nests forwarded options under a generic kwargs parameter. We therefore selected a small explicit native HTTP adapter implementing LlamaIndex's `BaseEmbedding`, rather than relying on those unverified behaviors. The unused DashScope integration/SDK dependency was removed.

Native requests explicitly send `parameters.dimension` and `parameters.text_type` as `document` or `query`. The native API supports these role controls; the compatible interface does not expose `text_type` according to the official documentation. The previous compatible-mode endpoint candidate is superseded by this native choice.

Validation confirms batch correspondence through returned `text_index`, 1024 finite values per vector, nonzero vectors, and both input roles. Measured sample norms were 1.0. Preserve provider vectors without additional normalization and use cosine similarity in Elasticsearch.

The documented selected-model limits are 10 texts and 8192 aggregate input tokens per batch. The adapter also imposes a conservative aggregate UTF-8 byte budget of at most 8192, splitting batches before requests. The byte estimate is not an exact tokenizer; it deliberately underuses capacity, especially for Chinese. The sample's provider usage was 33 tokens against a 91-byte estimate, fitting within that bound. Chunking in Stage 3 should use this estimator until an exact compatible tokenizer is verified.

No maximum-length stress test was performed. Future model/region changes require rechecking limits, dimensions, role support, and tokenizer assumptions. Default batching remains conservative; the smoke check uses a batch of two tiny documents.

## DeepSeek: current model and JSON behavior

The account's live model catalog returned `deepseek-flash` and `deepseek-v4-pro`. Flash was selected for the inexpensive compatibility check. The old `deepseek-chat` and `deepseek-reasoner` package examples are not used.

`DeepSeekClient` wraps the maintained LlamaIndex integration. It explicitly disables thinking for this initial extraction/answer workflow, passes timeouts and output limits, uses JSON-object mode for structured responses, and validates decoded output against the supplied Pydantic schema. Valid JSON alone is not accepted as schema compliance. Empty or truncated replies are rejected.

Provider internals remain private to the wrapper so its representation does not expose the library's plain-string API key. SDK retries are disabled and one application retry loop controls retry count, avoiding nested retry multiplication.

The integration's context-window fallback for unrecognized model names is a conservative 64,000-token application limit, not a measurement of the provider's maximum context. Large-context behavior is not tested in this stage.

Application settings still require an explicit `DEEPSEEK_MODEL` for graph ingestion and answer generation. Set it to the validated `deepseek-flash` when configuring those workflows. The smoke script has a visible `DEEPSEEK_PROBE_MODEL` fallback used only for its synthetic checks; it does not silently change application configuration.

## Retries, errors, and credential isolation

Transient network failures, HTTP 408/409/429, and server errors have bounded retries with backoff and jitter. Numeric Retry-After guidance is respected with a bounded delay. Authentication and other permanent request errors fail promptly. Probe retries are disabled to keep paid checks small.

Provider errors identify the provider and status category without echoing raw request/response bodies, keys, or source text. Vector cardinality, index uniqueness/order, dimensions, finite values, nonzero norms, JSON structure, schema validity, and finish reason are checked separately from HTTP success.

Standard-only ingestion still validates Bailian/Elasticsearch without requiring DeepSeek. All generated answers require DeepSeek. Tests verify separate keys and endpoints with synthetic HTTP transports.

## Running the Python check

Open `scripts/check_connections.py` and run it with the project's uv-managed interpreter. Edit its three `RUN_...` booleans to select checks. No command-line arguments are required.

The script makes small real provider requests when keys are present, uses a disposable index for Elasticsearch, saves a local report, and labels disabled or unconfigured checks pending rather than passed. It exits unsuccessfully when a check fails. Ordinary pytest runs use synthetic responses and do not call providers.

Subsequent stages implement document conversion, the real ingestion pipeline, graph extraction, corpus publication, and user questions. Passing Stage 2 does not mean those workflows exist yet.

## References

- [DeepSeek API introduction](https://api-docs.deepseek.com/)
- [Alibaba Cloud embedding documentation](https://www.alibabacloud.com/help/en/model-studio/embedding)
- [Bailian implementation settings](bailian-embeddings.md)
- [Staged TODO](todo.md)
