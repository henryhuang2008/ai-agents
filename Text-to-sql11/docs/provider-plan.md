# Provider integration plan

Updated 2026-12-15. The provider adapters are implemented and DeepSeek passed its live smoke test. Bailian workspace verification remains pending. See the [Stage 3 guide](stage-3-grounding.md).

## Confirmed choices

| Role | Selected provider | Intended use |
| --- | --- | --- |
| LLM | DeepSeek | Generate SQL proposals, clarify ambiguity, and explain authorized results |
| Embeddings | Alibaba Cloud Bailian / Model Studio | Embed approved catalog context and questions for semantic retrieval |
| Integration framework | LlamaIndex | Connect retrieval and generation to the selected providers |

Provider choices are confirmed by the user. The local DeepSeek baseline is `deepseek-flash`. The Bailian model and dimensions are candidates until verified in the selected workspace.

## DeepSeek integration

Use DeepSeek's API with its own API key and endpoint. The official API documentation lists an OpenAI-compatible interface with base URL `https://api.deepseek.com`. Compatibility describes the request interface; it does not change the selected provider.

Select an available DeepSeek model during implementation and record the model identifier used for each evaluation. Evaluate SQL correctness, latency, cost, context limits, and structured-response behavior before fixing the initial model. Do not assume an adapter supports every current model or feature merely because the endpoint is compatible.

Use a compatible LlamaIndex integration after verifying support for the selected model. Keep generation separate from database execution. Parse and validate model output against the application's response contract; malformed output must not reach the SQL executor.

## Bailian embedding integration

The user-selected console is [Alibaba Cloud Bailian](https://bailian.console.aliyun.com). It is a management console, not an embedding API base URL.

Select the API endpoint, key, workspace, and model for the actual region/account. The reviewed documentation includes workspace-specific, region-specific OpenAI-compatible endpoints; do not hard-code a generic endpoint or infer the region from the console link.

The documented `text-embedding-v4` model is a candidate for the initial evaluation, with 1,024 dimensions as a candidate baseline. These are proposed evaluation settings, not confirmed requirements. Verify availability and supported dimensions in the selected region before implementation.

Use the same embedding model and compatible preprocessing for catalog entries and retrieval questions. Configure any document/query options according to the chosen model's documented behavior. Validate returned vector lengths, ordering, and batch completeness. Respect model-specific input and batch limits.

Store embedding model, dimensions, endpoint/region identity, preprocessing version, and catalog version with the index. Cache keys must include the embedding configuration. Model or dimension changes require re-embedding into a separate compatible index and an atomic switch after validation; never reuse old vectors merely because their lengths match.

## Planned configuration specification

The Stage 3 adapters read these settings from the environment. See the [environment template](../.env.example) for optional request limits.

| Setting | Purpose | Current decision |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek authentication | Supply securely at deployment; never commit |
| `DEEPSEEK_BASE_URL` | DeepSeek API base URL | Official documented base: `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Exact generation model ID | `deepseek-flash` passed the local smoke test |
| `DASHSCOPE_API_KEY` | Bailian embedding authentication | Supply securely for the chosen region/account |
| `BAILIAN_BASE_URL` | Bailian embedding API base URL | Copy the applicable API endpoint for the region/workspace |
| `BAILIAN_REGION` | Region identity for configuration and index metadata | To be confirmed |
| `BAILIAN_WORKSPACE_ID` | Workspace identity where required by the chosen endpoint | To be confirmed |
| `BAILIAN_EMBEDDING_MODEL` | Exact embedding model ID | Candidate: `text-embedding-v4` |
| `BAILIAN_EMBEDDING_DIMENSIONS` | Vector length used by the model and index | Candidate: 1,024 |

Also define separate provider timeouts, retry budgets, concurrency limits, and input/batch limits during implementation. Do not depend on shared default credentials or automatic fallback to another provider.

## Data flow and access

DeepSeek receives the question and authorized grounded context. When generating an explanation, it may also receive authorized, bounded results. Bailian receives approved catalog text for indexing and questions for retrieval. Neither provider receives PostgreSQL credentials.

Catalog indexing must use the application's explicit exposure policy. User-triggered retrieval, relationship expansion, and generation must respect the requesting user's permissions. Do not send raw table rows for embedding by default. Redact credentials and sensitive values from request logs.

Provider failures should produce bounded retries or a clear failure response. They must not cause unvalidated execution, permission relaxation, or silent provider substitution.

## Verification planned for implementation

1. Verify selected credentials, model IDs, and region/workspace endpoints independently with minimal non-sensitive requests.
2. Verify the LlamaIndex generation path uses DeepSeek and does not automatically execute SQL.
3. Verify the embedding path uses Bailian for both indexing and questions and returns the configured dimensions.
4. Exercise authentication errors, rate limits, timeouts, malformed responses, and incomplete batches.
5. Check permission filtering before provider requests and ensure credentials never enter prompts or logs.
6. Rebuild an index after an embedding configuration change and verify that incompatible artifacts cannot be reused.
7. Run the project's held-out business evaluation before selecting final model settings.

DeepSeek passed an authenticated smoke test using a synthetic prompt. The Bailian adapter passed simulated checks. An authenticated Bailian test remains pending the workspace API base URL.

## Official references

Public documentation reviewed on 2026-12-10:

- [DeepSeek API quick start](https://api-docs.deepseek.com/).
- [Alibaba Cloud text embedding API](https://www.alibabacloud.com/help/en/model-studio/text-embedding-synchronous-api).
- [Bailian console](https://bailian.console.aliyun.com).

Recheck model availability, endpoint requirements, and integration compatibility when implementation begins.
