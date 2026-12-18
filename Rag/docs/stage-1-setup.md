Stage 2 update: this document records the Stage 1 environment snapshot. Stage 2 selected an explicit native Bailian adapter, removed the unused DashScope SDK integration, and completed live checks. See [Stage 2 compatibility](stage-2-compatibility.md) for the current transport and service setup.

# Stage 1 setup and verification

Stage 1 implements the uv project, package skeleton, typed configuration, environment template, and local configuration checks. Ingestion, retrieval, provider requests, and Elasticsearch operations remain later-stage work.

## Environment

The project is currently located at `C:\Users\Henry Huang\Desktop\projects\Rag`. The original chat folder name no longer exists. Use the current folder when opening the project in your IDE.

The tested interpreter is Python 3.11.4 on Windows. `.python-version` selects the 3.11 series, and project metadata currently supports Python 3.11 and 3.12. Python 3.12 is covered by dependency resolution but has not been runtime-tested here.

uv installs this project as an editable package through Hatchling. Select `.venv/Scripts/python.exe` as the IDE interpreter. Package imports work without modifying Python's search path.

## Dependency sets

| Set | Contents | Stage 1 status |
| --- | --- | --- |
| Default | Pydantic and pydantic-settings | Installed |
| Development | pytest and Ruff | Installed |
| `retrieval` extra | LlamaIndex core, ElasticsearchStore, Elasticsearch client | Installed |
| `providers` extra | Dedicated DeepSeek and DashScope LlamaIndex integrations | Installed; live compatibility remains Stage 2 |
| `documents` extra | Docling and Docling chunking components | Resolved in the lockfile; installation and conversion checks deferred to Stage 3 |

For initial setup or reproducibility, synchronize the selected environment with uv:

```powershell
uv sync --locked --extra retrieval --extra providers
```

The default uv synchronization installs core settings and development tools. Include the named extras when working on providers/retrieval. Add the `documents` extra when beginning document conversion. Environment setup commands do not introduce an application CLI; the planned application entry points remain ordinary Python files.

The uv cache used during this run was a task-specific folder under the operating system temporary directory because the desktop sandbox's default uv cache was not writable. This is a machine-specific workaround, not an application configuration requirement.

## Locked versions

| Dependency | Locked version |
| --- | --- |
| Docling | 2.159.0; optional, not installed |
| Docling core | 2.110.0; optional, not installed |
| LlamaIndex core | 0.14.26 |
| Elasticsearch vector-store integration | 0.7.0 |
| DeepSeek integration | 0.5.0 |
| DashScope embedding integration | 0.7.0 |
| Elasticsearch Python client | 8.19.3 |
| Pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |

The selected vector-store integration currently requires Elasticsearch client major version 8. Server compatibility, index mappings, provider model support, regional routing, dimensions, and native versus compatible DashScope transport still require Stage 2 validation. Package installation alone does not establish that those live integrations work.

## Credentials and environment settings

`.env.example` contains empty secret placeholders and candidate model/endpoint settings. No real `.env` or API key was created. Supply values through process environment variables or copy the template to a local ignored `.env` when ready.

Settings load the project-root `.env` regardless of the IDE working directory. Process environment values take precedence. Blank optional credentials and a blank DeepSeek model become unset values.

| Workflow | Required provider settings |
| --- | --- |
| Construct/import settings | No provider keys |
| Standard-only ingestion validation | `DASHSCOPE_API_KEY` |
| Graph-enabled ingestion validation | `DASHSCOPE_API_KEY`, `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` |
| Answer validation in any query mode | `DASHSCOPE_API_KEY`, `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` |

The validators check configuration presence and shape only. They do not contact providers or verify that a key works. Elasticsearch defaults to a local endpoint; configure either an API key or a complete username/password pair if the selected server requires authentication.

Secret fields use Pydantic's secret type, and configuration error messages identify missing setting names without printing key values. Provider clients are not initialized at import time.

## Python configuration

`src/graph_rag/config.py` defines:

- Environment-backed provider endpoints, credentials, models, dimensions, timeouts, retry counts, batch size, and concurrency.
- Project-relative source, processed-data, and state paths.
- `IngestionOptions` with chunk settings, a `rag_only` default, category rules, and explicit source overrides.
- `SourceRule` with a relative source path, business document type, and optional ingestion mode.
- `RetrievalOptions` with `rag`, `graph_rag`, and `combined` modes, evidence budgets, graph limits, and an opt-in keyword fallback setting.
- `QueryFilters` separating business document categories, PDF/DOCX formats, source IDs, and ingestion modes.

Call `IngestionOptions.policy_for` with a source-relative path to resolve source override, then category rule, then the default. Source rules are explicit; no category is inferred from extension. Category labels use lowercase identifiers such as `incident_report`. Duplicate source assignments, including Windows case variants, are rejected.

For example, this configuration can later be passed into the ingestion pipeline:

```python
from graph_rag.config import IngestionOptions, Settings, SourceRule

settings = Settings(
    ingestion=IngestionOptions(
        category_modes={"manual": "graph_rag", "incident_report": "graph_rag"},
        source_rules=(
            SourceRule(source_path="safety.pdf", document_type="policy"),
            SourceRule(source_path="pump.pdf", document_type="manual"),
            SourceRule(source_path="incident.docx", document_type="incident_report"),
        ),
    )
)
```

This creates settings only. It does not ingest documents or make requests. The `scripts/ingest.py` and `scripts/ask.py` entry points are deliberately deferred to their implementation stages.

## Verification

Local checks cover workflow-dependent credentials, environment precedence, blank values, secret redaction, source/category precedence, independent file types, path normalization, duplicate rules, invalid modes, graph limits, vector settings, authentication conflicts, and project-relative paths.

Reproduce the configuration tests and style checks with:

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
```

A separate isolated-interpreter smoke check verifies editable-package imports from the project root and a different working directory. No paid provider calls, model downloads, document ingestion, or live Elasticsearch operations are part of Stage 1 verification.

## Recorded Stage 1 results

- 22 configuration tests passed on Python 3.11.4.
- Ruff lint and format checks passed.
- The lockfile passed an offline freshness check.
- All 97 installed packages passed uv's dependency consistency check.
- Isolated-interpreter imports passed from the project root and a different working directory.
- Package/settings import passed with network connection attempts disabled.
- No real `.env`, provider key, paid API call, or Elasticsearch service was created.

These are local Stage 1 results, not live provider compatibility results. See [the TODO](todo.md) for Stage 2 work.
