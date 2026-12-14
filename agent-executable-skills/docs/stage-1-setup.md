# Stage 1 setup and verification

Verified on 2026-12-14 in Asia/Shanghai, using Windows PowerShell, Python 3.12.10
and uv 0.8.22. Stage 1 is complete. The [task checklist](todo.md) tracks subsequent
implementation; [the architecture plan](deep-agents-starter-plan.md) defines the tool contracts.

## Implemented scope

- Root uv project: `business-skill-runner`, installed from `src/business_skill_runner`.
- Separate `mcp/` uv project: `business-data-mcp`, installed from
  `mcp/src/business_data_mcp`, with no agent/model integration dependencies.
- Independent `uv.lock` and `mcp/uv.lock`, plus Python 3.12 selectors.
- Validated provider-neutral runner settings and LangChain model construction.
- Optional developer diagnostic at `scripts/verify_llm.py`, outside the business package.
- Environment templates, ignore rules, setup/configuration tests and real skill-metadata discovery.

At Stage 1 delivery, the CLI, server, repository, client and two new policy checkers
were pending. Stage 2A has since added the [JSON repository](stage-2a-data.md).
Subsequent stages have implemented the CLI, server/client and remaining checkers;
see [final verification](verification.md). The original Stage 1 checks below remain
a historical setup record, separate from end-to-end workflow verification.

## Install and test

From the repository root:

```powershell
uv sync --locked
uv sync --project mcp --locked
uv run --locked pytest -q
uv --directory mcp run --locked pytest -q
```

Both projects use Hatchling to install their src packages. Root pytest discovery is
limited to root `tests/`, and service pytest discovery to `mcp/tests/`, keeping their
environments independent. uv installs development dependencies by default.

The locked install was also tested in a new directory containing copies of the
project manifests, sources, tests and skill files, with fresh virtual environments.
Both `uv sync --locked --offline` operations and both test suites passed using the
download cache. This was a fresh source-copy test, not a committed Git clone.

## Environment configuration

The application reads the process environment only. `.env.example` and
`mcp/.env.example` document settings; copying them to `.env` does not activate them.
No automatic dotenv loader is used, even if a dependency installs that package.
Supply credentials through your local environment or secret manager only when the
selected provider requires them. No provider, model or endpoint is selected by default.

| Runner setting | Behavior |
| --- | --- |
| `LLM_PROVIDER` | Explicit LangChain provider identifier; required only for model-dependent operations |
| `LLM_MODEL` | Explicit model ID; no application default |
| `LLM_API_KEY` | Optional, forwarded only when supplied; excluded from settings serialization |
| `LLM_BASE_URL` | Optional endpoint override; otherwise the selected provider uses its own defaults |
| `LLM_OPTIONS` | Optional JSON object of provider-supported constructor settings; defaults to `{}` and is excluded from settings serialization |
| `MCP_SSE_URL` | Defaults to `http://127.0.0.1:8000/sse`; an explicit `mcp_url` argument overrides it |

Set `LLM_PROVIDER` and `LLM_MODEL` to your chosen integration/model in the process
environment. Without them, model-free configuration and tests still work; attempting
to construct an agent model gives a configuration error. `LLM_PROVIDER=none` also
keeps model operations disabled. The standalone MCP service runs independently of the model factory.

The factory calls `langchain.chat_models.init_chat_model` with the configured model
and provider, then only forwards explicitly supplied key, endpoint and options.
Provider-native authentication, including supported SDK environment variables, can
also be used. The application does not infer provider/model from vendor-specific
environment variables. Its old `DEEPSEEK_*` application fields are removed.

Install the selected provider's LangChain integration package. The optional
`deepseek` extra retains the initially tested integration: `uv sync --locked --extra deepseek`.
Other integrations can be added explicitly through uv. Only providers supported by
LangChain and installed in the environment can be constructed; a new provider still
needs tool-calling/workflow evaluation.
When using an optional extra, include it in reproducible run commands too, for example
`uv run --locked --extra deepseek python scripts/verify_llm.py`. The provider/model
still come from generic environment settings, not the extra name.

Configure optional temperature, timeout, retry or token settings in `LLM_OPTIONS`
using the selected provider's supported parameter names. No vendor-specific defaults
are imposed universally. For example, one integration may use `max_tokens` while
another uses `num_predict`. `LLM_OPTIONS` must not contain `model`, `model_provider`,
`api_key`, `base_url`, `configurable_fields` or `config_prefix`; use dedicated fields
for selection, credentials and endpoint.

`MCP_URL` in `main.py` uses the precedence implemented in
`load_settings(..., mcp_url=...)`. The model provider does not change MCP transport.

The service reads `MCP_HOST`, `MCP_PORT` and `MCP_DATA_DIR` with CLI precedence and
service-relative data paths. It needs no LLM key for evidence retrieval.

## Optional LLM compatibility check

Run explicitly when you want to verify provider access; this makes three model
requests and incurs API usage. It sends synthetic tool definitions and numbers only.

```powershell
uv run --locked python scripts/verify_llm.py
```

The script reads generic LLM settings; `--provider` and `--model` can override them
for that check. It is a developer utility, not a runtime dependency or startup step.
It checks sequential tool calls and uses the provider-independent message text view
so both string and text-block responses are accepted.

Historical verification: before the provider-neutral refactor, on 2026-12-14, the
DeepSeek `/models` endpoint listed `deepseek-flash` and
`deepseek-v4-pro`. The check selected `deepseek-flash` and passed:

1. The model requested the quantity for a synthetic record.
2. After receiving a randomly generated value, it requested the second tool using
   that exact value.
3. Its final answer matched the tool's computed result.

The current check reports provider/model IDs, tool sequence and pass/fail without printing credentials,
provider response bodies or business data. It is separate from the default pytest suite.
It does not evaluate real invoice matching or assert native structured-output support.
No additional live requests were made for the provider-neutral refactor; its behavior
was tested with simulated model responses and no credentials.

## Tested versions and APIs

| Package | Runner lock | Service lock |
| --- | --- | --- |
| `deepagents` | 0.7.49 | Not installed |
| `langchain` | 1.6.0 | Not installed |
| `langchain-deepseek` | 1.2.1, optional extra; historical live check | Not installed |
| `langchain-mcp-adapters` | 0.3.2 | Not installed |
| `mcp` | 1.30.0 | 1.30.0 |
| `pydantic` | 2.14.4 | 2.14.4 |
| `pytest` | 9.2.0 | 9.2.0 |

MCP is constrained to `>=1.20,<2`. Initial service installation selected SDK 2.x,
whose `mcp.server.fastmcp` import raises a migration error. The chosen 1.30.0 release
retains `FastMCP.run(transport="sse")` and `sse_app()` required by the agreed design.
Both lockfiles now use that compatible release.

Installed API inspection and local checks established:

- `create_deep_agent` accepts an explicit model, `skills`, `backend`, `permissions`,
  middleware and `response_format`. The application must pass its configured model instance.
- `SkillsMiddleware` with `FilesystemBackend` discovers all three actual skill
  metadata entries. Source paths use forward slashes relative to the backend root.
- `FilesystemMiddleware` accepts an explicit tool list and filesystem permissions.
  Its permissions protect tool calls, not direct backend access. Stage 4 must expose
  only approved skill/reference content and enforce the file/tool restrictions.
- Deep Agents adds a general-purpose subagent by default. The installed harness
  profile supports disabling it through `GeneralPurposeSubagentProfile(enabled=False)`;
  Stage 4 must configure this and suppress write/execute tools. No delegation was
  invoked during Stage 1 verification.
- `init_chat_model` accepts explicit `model` and `model_provider`; the factory forwards
  optional arguments without a hardcoded provider selector. Tests exercise multiple
  provider names through a simulated constructor, not unverified live integrations.
- The original `ChatDeepSeek` live check verified sequential tool continuation; it
  remains historical evidence for that specific model/integration combination.
- `MultiServerMCPClient` exposes an initialized session context, and its SSE connection
  contract includes `transport`, `url`, request/read timeouts and an HTTP client factory.
- `FastMCP.sse_app()` constructs the expected `/sse` route without any model packages.

Some provider SDKs may appear transitively in the runner lockfile because of framework
dependencies. Their presence does not select a model. The application constructs
only the configured provider/model, with no automatic fallback. The service stays independent.

## Verification results

| Check | Result |
| --- | --- |
| Current generic configuration, factory, diagnostic and skill discovery | 27 tests passed |
| Independent service environment/SSE app construction | 1 test passed |
| Fresh source-copy installs from both locks, cached/offline | Passed |
| Original Stage 1 fresh-copy suites | 10 runner + 1 service tests passed before the refactor |
| Provider-neutral root lockfile install and tests in another fresh source copy | Passed offline; 27 runner tests passed |
| Live `deepseek-flash` two-tool continuation and final computed answer | Passed, 3 API requests |

## Local installation troubleshooting

During this run, the sandbox could not write uv's default cache directory, so the
cache was placed inside the ignored workspace directory:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache/uv'
```

The machine's configured local proxy was unreachable during installation, while
direct HTTPS to PyPI worked. Installation/model checks used command-local proxy
bypass entries for the relevant hosts; no persistent proxy settings were changed.
If your terminal works through its configured proxy, keep using it. Diagnose local
connectivity before changing network settings. With cached downloads, use `--offline`
to rerun tests and locked sync without network access.
