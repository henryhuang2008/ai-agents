# Alibaba Cloud Bailian embedding plan

## Provider decision

Use [Alibaba Cloud Bailian](https://bailian.console.aliyun.com) (DashScope APIs) for document and question embeddings. The console is used to select an available model, region, and API key; it is not the embedding request endpoint.

DeepSeek continues to handle entity/relationship extraction and final answers. LlamaIndex orchestrates embedding calls and stores chunk vectors in Elasticsearch through ElasticsearchStore. No local embedding model is planned.

The user will supply the Bailian API key later through environment variables. This stage creates documentation only: no key, `.env` file, API request, or implementation is required.

## Planned environment contract

| Variable | Planned value or responsibility |
| --- | --- |
| `DASHSCOPE_API_KEY` | User-provided secret for the selected Bailian region; never committed or logged |
| `EMBEDDING_BASE_URL` | Explicit region-matched API endpoint appropriate to the chosen adapter |
| `EMBEDDING_MODEL` | `text-embedding-v4` as an initial candidate, subject to current account/region support |
| `EMBEDDING_DIMENSIONS` | 1024 as an initial candidate, subject to model support and response validation |

Timeouts, retry limits, request batch size, and concurrency belong in typed configuration with conservative defaults. `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, and `DEEPSEEK_MODEL` remain separate and unchanged in purpose.

For an adapter using the OpenAI-compatible interface, `https://dashscope.aliyuncs.com/compatible-mode/v1` is a mainland-China endpoint candidate. Confirm the current endpoint and model availability for the account's selected region before implementation. Other regions use their own endpoints and may have different model availability, credentials, or data handling. Do not infer API region from the console URL alone or silently fail over between regions.

If the selected adapter uses native DashScope APIs, configure the native endpoint it expects instead of an OpenAI-compatible base URL. Pick one transport path and document its configuration; do not mix native and compatible request formats.

## LlamaIndex integration

First validate the maintained LlamaIndex DashScope embedding integration against the selected model. Required behaviors are document batching, individual question embeddings, explicit dimensions when supported, regional routing, and correct query/document role handling.

If that integration cannot represent the required settings, use a small explicit LlamaIndex-compatible embedding adapter backed by Bailian's supported API. Do not assume a generic OpenAI embedding adapter accepts an arbitrary Bailian model name or forwards every model-specific option correctly.

The embedding adapter is the single source of vectors for ingestion and retrieval. ElasticsearchStore receives the resulting vectors; it must not independently choose a different embedding service. Keyword search remains local to Elasticsearch.

## Input preparation and chunk limits

Embed contextual chunk text that includes useful source headings. Preserve the original source-derived body separately for evidence verification and citations. Account for context text in the model's input budget.

Follow the selected model's documented query/document role controls, if any. If the transport exposes a role parameter, confirm the adapter forwards it. Do not add E5-style `query:` or `passage:` prefixes by default; those belonged to the superseded local-model proposal.

Use an exact compatible tokenizer where available. Otherwise use a conservative estimator validated on English, Chinese, mixed-language text, and tables. Record whether token counts are exact or estimated. Split inputs that exceed validated limits; do not silently truncate evidence or rely on provider-side truncation.

Batch document inputs within the currently documented text-count and token limits. Validate output ordering or returned indices so each vector is attached to the correct chunk. Reject missing vectors, unexpected dimensions, or non-finite values before writing to Elasticsearch.

## Vector identity and persistence

Record provider, endpoint/region, model, dimensions, input role policy, preprocessing version, and normalization behavior in generation metadata. A candidate dimension in this plan is not sufficient to create mappings: check a real response first, after credentials are supplied.

Use compatible document and question settings. Pin each question to the active generation's embedding contract and reject incompatible runtime settings. Any vector-space change requires re-embedding and a new generation. Never mix old local-model vectors with Bailian vectors in one searchable generation.

## Caching and recovery

Cache successful document embeddings locally using the actual embedding input plus provider/region, model, dimensions, role, preprocessing, and normalization identity. Persist entries only after complete validation. Reuse unchanged document vectors across rebuilds with the same contract.

Keep sensitive text and vectors out of version control. Do not persist question text or question-vector caches by default. Provider request IDs and usage metadata may be retained without secrets for diagnostics.

Retry transient network failures, throttling, and suitable server errors with bounded backoff and jitter. Permanent authentication, endpoint, unsupported-model, or invalid-dimension errors fail clearly. Completed batches remain recoverable, but a failed embedding run cannot publish a partial corpus generation.

If question embedding fails, the default is a clear error. An explicitly enabled keyword-only fallback may proceed with a visible degraded-mode notice; it must not silently claim hybrid retrieval succeeded.

## Usage and validation

Track embedding calls, input volume/tokens where reported, retries, latency, and cache hits separately from DeepSeek usage. Measure cost using current account pricing after a representative pilot; do not hard-code a price or batch limit in the plan.

Before full ingestion, confirm:

1. The key, region, endpoint, model ID, and dimensions form a working configuration.
2. Document and question requests return compatible vectors.
3. Batch results preserve input correspondence.
4. Actual vector lengths agree with Elasticsearch mappings.
5. A repeated ingestion reuses valid cached vectors.
6. Oversized inputs and permanent configuration errors fail clearly.
7. Neither keys nor private request text appear in default logs.

“Offline ingestion” remains a separate batch workflow, not disconnected execution. Both document embedding during ingestion and question embedding during retrieval require access to Bailian.

## References and verification status

- [Bailian console](https://bailian.console.aliyun.com)
- [Alibaba Cloud Model Studio documentation](https://www.alibabacloud.com/help/en/model-studio/)

The specific model, dimensions, endpoint, limits, pricing, and adapter behavior are implementation-time compatibility checks, not live-verified claims in this documentation update. No access to the user's account or API key is needed to update this plan.
