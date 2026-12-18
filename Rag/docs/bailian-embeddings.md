# Alibaba Cloud Bailian embedding integration

## Selected provider and transport

Use [Alibaba Cloud Bailian](https://bailian.console.aliyun.com) for document and question embeddings. The console is a management interface, not the embedding request URL.

Stage 2 validated the mainland-China native DashScope API with `text-embedding-v4`, 1024-dimensional vectors, batched document inputs, and the query role. The explicit LlamaIndex-compatible adapter is in `src/graph_rag/llm/embeddings.py`. See [Stage 2 results](stage-2-compatibility.md).

DeepSeek handles graph extraction and generated answers. Bailian and DeepSeek retain independent keys and clients. No local embedding model is required.

## Environment settings

| Variable | Validated value or purpose |
| --- | --- |
| `DASHSCOPE_API_KEY` | User secret; process environment or ignored local environment file |
| `EMBEDDING_BASE_URL` | `https://dashscope.aliyuncs.com/api/v1` for the validated mainland-China route |
| `EMBEDDING_MODEL` | `text-embedding-v4` |
| `EMBEDDING_DIMENSIONS` | 1024 |

`.env.example` contains the nonsecret settings and blank key placeholders. No real `.env` or key file was created. Existing process environment keys enabled the Stage 2 requests.

The adapter appends `services/embeddings/text-embedding/text-embedding` to the native base URL. It rejects a compatible-mode URL instead of silently rewriting endpoints. A different account region requires an explicitly configured native endpoint and another compatibility check; there is no cross-region fallback.

## Why an explicit adapter

The inspected dedicated DashScope integration did not clearly forward dimensions and regional endpoint settings through its helper. The project instead implements LlamaIndex's `BaseEmbedding` with a private HTTP client and validated response handling. The unused DashScope integration/SDK dependency was removed from the selected environment.

The native API was selected because it exposes `text_type`. Requests distinguish `document` and `query` and send the requested vector size through `dimension`. This supersedes the earlier OpenAI-compatible endpoint candidate.

## Text and response contracts

Embed contextual chunk text while retaining the original source-derived body for evidence and citation checks. Do not add E5-specific prefixes.

The documented selected-model limit is 10 texts and 8192 aggregate input tokens per batch. Settings enforce at most 10 texts and a conservative aggregate UTF-8 byte budget capped at 8192. The adapter splits batches when either limit is reached and rejects blank/oversized individual input before sending it. The byte count is an estimate, not an exact token count; it trades capacity for predictable local bounds. Representative English/Chinese live usage fit within that estimate. No maximum-length stress test was made.

Every returned batch must match input cardinality and unique `text_index` values. The adapter restores input order and rejects missing, duplicate, non-finite, zero, or incorrectly sized vectors. Recorded usage contains numeric aggregate fields only.

The three live sample vectors had unit norms. The adapter preserves their values without applying extra normalization; Elasticsearch uses cosine similarity. Model, dimension, endpoint/region, input role, preprocessing, and normalization policies form the embedding identity.

## Persistence and cache plan

Both ingestion modes use the same embedding model and shared chunk vectors. Document caches will be added with the ingestion pipeline, keyed by actual contextual input and complete embedding identity. Query vectors are not persisted by default. Changing a vector-space setting requires re-embedding into a new generation.

Chunk storage remains LlamaIndex ElasticsearchStore. The server does not choose a separate embedding model. Before creating a real index, validate that response dimensions agree with its mappings.

## Errors and verification

The adapter supports timeouts, bounded transient retries, numeric Retry-After guidance, and a concurrency cap. Permanent configuration/authentication errors fail promptly. Messages do not echo provider response bodies or keys. HTTP contracts are tested with synthetic transports.

The plain Python `scripts/check_connections.py` script performs tiny real checks when credentials are present. It reports missing keys as pending, validates both roles, and saves the result locally under `data/state/`. Re-running it uses the provider API; ordinary unit tests do not.

Document ingestion remains a batch separate from retrieval. Both document embedding and question embedding require network access.

## References

- [Bailian console](https://bailian.console.aliyun.com)
- [Official embedding documentation](https://www.alibabacloud.com/help/en/model-studio/embedding)
- [Stage 2 verification and known limits](stage-2-compatibility.md)
