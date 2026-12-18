# Stage 3 provider integration and schema grounding

The local grounding workflow is implemented. DeepSeek passed its live check with `deepseek-flash`. The Bailian key is configured, and the workspace API base URL remains required for live embeddings, index preparation, and provider-backed evaluation.

## Provider settings

Use the ignored `.env` file. The checked-in [environment template](../.env.example) lists the available settings.

| Setting | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL` | DeepSeek chat configuration. The verified baseline uses `deepseek-flash` at the official DeepSeek endpoint. |
| `DASHSCOPE_API_KEY`, `BAILIAN_BASE_URL` | Bailian authentication and the workspace's OpenAI-compatible API base URL. Copy the API address ending in `/compatible-mode/v1` from the workspace. |
| `BAILIAN_REGION`, `BAILIAN_WORKSPACE_ID` | Optional when available in the workspace hostname. Explicit values must agree with the endpoint. |
| `BAILIAN_EMBEDDING_MODEL`, `BAILIAN_EMBEDDING_DIMENSIONS` | The initial model candidate is `text-embedding-v4` with 1,024 dimensions. Confirm availability in the selected workspace. |

The [Bailian console](https://bailian.console.aliyun.com) is where you find the API address. Each provider has separate request timeouts and a bounded retry setting. Clients use the explicitly configured provider and surface failures without logging response bodies. The Bailian adapter checks batch size, its configurable UTF-8 input limit, result ordering, completeness, and vector dimensions. The provider enforces its model-specific token limit.

## Prepare and query the catalog

From the project root, with the [Stage 2 catalog](stage-2-catalog.md) published, run these commands after setting `BAILIAN_BASE_URL`.

```powershell
uv sync --locked
uv run --locked python -m text_to_sql.grounding verify-provider deepseek
uv run --locked python -m text_to_sql.grounding verify-provider bailian
uv run --locked python -m text_to_sql.grounding index --profile sales
uv run --locked python -m text_to_sql.grounding index --profile delivery
uv run --locked python -m text_to_sql.grounding ground --profile sales --question "What were monthly item sales during 2018?"
uv run --locked python -m text_to_sql.grounding evaluate
```

The provider checks send small synthetic strings. Index preparation embeds approved object names, types, descriptions, business terms, and metric definitions after a fresh catalog and database access check. It excludes raw rows and keeps sales and delivery artifacts separate. The local vector cache is under the ignored `data/catalog/grounding` directory.

The cache identity includes the authorized context fingerprint, catalog version, preprocessing version, and embedding model, dimensions, and endpoint identity. When those change, rerun index preparation for the affected profile. Grounding requires an exact match and does not reuse an older profile's index.

The retrieval path combines LlamaIndex vector similarity with keyword evidence and adds authorized bridge objects along a unique shortest relationship path. Multiple equally short paths trigger clarification. Disconnected candidates are reported separately for downstream generation. Supported outcomes are `ready`, `clarification`, and `unsupported`. Deployment of a shared retrieval backend for a larger schema is a later performance decision. Stage 3 runs no generated SQL.

## Verification results

| Check | Result |
| --- | --- |
| DeepSeek live smoke test | Passed using `deepseek-flash`. |
| Bailian document and query smoke test | Pending the actual workspace API base URL. |
| Provider response handling | Simulated tests passed for reordering, missing and duplicate results, invalid vector dimensions and values, byte limits, timeouts, and rate limits. |
| Initial Olist reference cases | With deterministic test embeddings and the live PostgreSQL catalog, 9 of 9 expected outcomes passed. Each of the five answerable questions found its required reporting view. |
| Lifecycle and isolation | Tests checked profile isolation, cache reuse, incompatible dimensions, and bridge expansion on a synthetic schema graph. The four current Olist views do not require cross-view joins. |

The simulated checks exercise the implementation without calling Bailian. The `evaluate` command measures actual retrieval with the configured provider after both profile indexes are prepared.
