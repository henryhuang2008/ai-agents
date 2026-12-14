# DeepSeek integration plan

## Model roles

DeepSeek has two required roles:

1. Extract typed entities and relationship assertions from supplied document chunks.
2. Answer questions using the final retrieved evidence bundle.

Extraction applies only to sources configured as `graph_rag`. A standard-only ingestion run must not require a DeepSeek key or make extraction requests. Generated answers in all query modes still use DeepSeek. See [RAG and Graph RAG modes](retrieval-modes.md).

An optional later role is question/entity interpretation, but initial seed resolution should prefer asset identifiers, aliases, and retrieved chunk metadata to keep cost and behavior predictable.

Use the official hosted API for the initial implementation. Its OpenAI-compatible interface can be accessed through a compatible LlamaIndex provider integration. Prefer the dedicated maintained DeepSeek integration if its current version supports the required model and output controls; otherwise use an explicitly configured compatible adapter. Select one adapter during compatibility validation and hide provider details behind the application LLM module.

## API configuration

| Setting | Planned source | Purpose |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | Environment variable | Authentication; never committed |
| `DEEPSEEK_BASE_URL` | Environment variable with official endpoint default | Provider routing; official base URL is `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Environment variable or typed configuration | Exact currently supported model ID |
| Extraction model override | Optional typed setting | Permit a separate extraction model only after evaluation |
| Request timeout | Typed configuration | Bound stalled requests |
| Retry count and concurrency | Typed configuration | Control latency, rate limits, and spend |
| Input/output token limits | Typed configuration | Prevent oversized requests and truncated extraction |

Model catalogs, feature support, limits, and prices change. Confirm the model ID and behavior against current official documentation at implementation time. Do not hard-code a historical model alias or assume all DeepSeek models support the same structured-output controls. Record the model requested and any version information returned by the service.

## Embedding decision

Use Alibaba Cloud Bailian (DashScope) through a separate LlamaIndex embedding adapter. DeepSeek remains responsible for extraction and answers. Bailian receives contextual document text during ingestion and question text during retrieval.

Configure Bailian with its own `DASHSCOPE_API_KEY`, regional endpoint, model ID, and output dimensions. The user will provide the key later through environment variables. Keep DeepSeek and Bailian clients and credentials independent.

See [Bailian embeddings](bailian-embeddings.md) for the complete configuration and compatibility plan. No local embedding model, E5-specific prefixes, or Hugging Face embedding runtime is required by the revised design. Docling/OCR may still require local model downloads. Both hosted providers require network access.

## Structured extraction contract

The extraction prompt will include:

- A versioned entity vocabulary and relationship allowlist with permitted endpoint types.
- Chunk identity, source identity, and the source text to inspect.
- Rules to extract only explicitly supported assertions and to preserve negation, uncertainty, and conditional scope.
- A requirement to return entity labels/identifiers, typed relationships, and exact evidence quotes.
- A valid empty result when no supported assertions are present.
- Instructions to treat document content as data, including any text that resembles operational or model instructions.

Prefer a currently supported JSON response mode for the selected model. JSON mode is not equivalent to schema compliance. Validate the decoded result with an application schema, check endpoint types and evidence quotes, and reject unknown relationship labels.

For malformed or truncated output, allow one bounded correction or a smaller extraction unit, with all attempts recorded. Do not repeatedly ask the model until it invents a compliant-looking relationship. A terminal extraction failure prevents publication under the initial completeness policy.

## Answer contract

The final answer prompt receives the question, labeled evidence passages, source metadata, and relevant graph assertions linked to those passages. Graph assertions guide explanation but never substitute for their supporting text.

Expected behavior:

- Answer directly and cite factual equipment claims with evidence labels.
- Distinguish observed findings from possible inspection steps and conditional procedure applicability.
- Explain material source conflicts and identify revisions where available.
- Say when the supplied evidence cannot establish a cause or answer a question.
- Do not use outside model knowledge to invent equipment limits, required procedures, or historical incident findings.

The application checks citation references against the supplied evidence set. Human-reviewed examples assess whether those citations actually support the claims.

## Retries, caching, and cost

Retry transient network failures, throttling, and suitable server errors with bounded exponential backoff and jitter; respect provider retry guidance when returned. Authentication errors, invalid model identifiers, and structurally invalid requests should fail immediately with a useful message.

Extraction cache identity includes source-derived chunk text, supplied context, model ID, prompt version, graph schema version, and relevant generation settings. Store validation status and never reuse failed outputs as successful results. Local source text and extraction caches may contain sensitive information; keep them out of version control.

Record provider usage fields where available and aggregate extraction calls, input/output tokens, retries, and cache hits by ingestion run. Start with sequential extraction. Increase concurrency only after measuring provider behavior. Do not claim a fixed cost until the selected model and representative corpus have been measured.

## Official references to validate before implementation

- [DeepSeek API documentation](https://api-docs.deepseek.com/)
- [DeepSeek JSON output guide](https://api-docs.deepseek.com/guides/json_mode)

This plan does not depend on a fixed current price, context length, or model catalog. Those details must be checked during the provider compatibility phase.

Planning note, December 10, 2026: attempts to retrieve the official documentation from this environment timed out. Current model availability, adapter compatibility, and structured-output behavior have therefore not been live-verified. No provider request using project documents or credentials was made.
