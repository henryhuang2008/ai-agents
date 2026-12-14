# Implemented project structure

Updated: 2026-12-14 (Asia/Shanghai). All seven stages are implemented for the local prototype; package 0.7.0, workflow 4.0.0. See [the plan](implementation-plan.md), [TODO](todo.md), and [Stages 4–7](stages-4-7.md).

## Layout

```text
context-engineering-pipelines-memory/
|-- README.md
|-- pyproject.toml
|-- .env.example
|-- .gitignore
|-- docs/
|   |-- implementation-plan.md
|   |-- project-structure.md
|   |-- todo.md
|   |-- conversation-notes.md
|   |-- conversation-transcript.md
|   |-- stage-1-contracts.md
|   |-- stage-2-workflow.md
|   |-- stage-3-persistence.md
|   |-- stages-4-7.md
|   |-- evaluation-results.md
|   |-- operations.md
|   `-- incident-service.md
|-- scripts/
|   |-- run_investigation.py
|   |-- setup/
|   |   |-- start_postgres.py
|   |   `-- validate_foundation.py
|   |-- maintenance/
|   |   |-- cleanup_retention.py
|   |   `-- release_prompts.py
|   `-- evaluation/
|       |-- run_evaluation.py
|       `-- run_live_acceptance.py
|-- src/context_engineering/
|   |-- __init__.py
|   |-- bootstrap.py
|   |-- config.py
|   |-- contracts.py
|   |-- data/
|   |   `-- incident_scenarios/
|   |       |-- leaky.json
|   |       `-- healthy.json
|   |-- investigation/
|   |   |-- runner.py
|   |   `-- service.py
|   |-- graph/
|   |   |-- builder.py
|   |   |-- nodes.py
|   |   `-- state.py
|   |-- llm/
|   |   |-- contracts.py
|   |   `-- deepseek.py
|   |-- context/
|   |   |-- assembler.py
|   |   |-- budget.py
|   |   `-- summarizer.py
|   |-- memory/
|   |   |-- models.py
|   |   |-- service.py
|   |   |-- retrieval.py
|   |   `-- validation.py
|   |-- history/
|   |   |-- models.py
|   |   `-- repository.py
|   |-- prompts/
|   |   |-- loader.py
|   |   `-- releases.py
|   |-- storage/
|   |   |-- postgres.py
|   |   |-- checkpoints.py
|   |   |-- memory_store.py
|   |   |-- operations.py
|   |   |-- artifacts.py
|   |   |-- runtime.py
|   |   `-- lifecycle.py
|   |-- tools/
|   |   `-- diagnostics.py
|   `-- observability/
|       `-- runs.py
|-- prompts/
|   |-- incident_agent.yaml
|   |-- conversation_summary.yaml
|   |-- memory_extractor.yaml
|   |-- incident_report.yaml
|   `-- releases/
|-- migrations/
|   |-- 001_persistence.sql
|   `-- 002_memory_and_traces.sql
|-- tests/
|   |-- conftest.py
|   |-- unit/
|   |-- integration/
|   |-- evaluation/
|   `-- fixtures/
`-- data/                       # ignored runtime files
    |-- artifacts/
    |-- prompt_releases/
    |-- sessions/
    |-- evaluations/
    `-- last_investigation.json  # created by the default runner
```

Package marker files, generated virtual environments, and individual receipts/release IDs are omitted for readability. Runtime paths appear when the corresponding scripts execute; PostgreSQL's volume is managed by Docker outside this tree.

## Responsibilities and boundaries

| Area | Responsibility |
| --- | --- |
| Root metadata/config | Python 3.12 packaging and external settings; no console-command entry point |
| `bootstrap.py` | Offline loading and validation of settings, model configuration, and prompts |
| `tests/fixtures/investigation_runtime_test.py` | In-memory workflow runner for integration tests |
| `storage/runtime.py` | Persistent execution coordinator: task manifests, scoped locks, pins, checkpoint start/resume, and dependency wiring |
| `investigation/runner.py` | Python input, synthetic service lifecycle, and recovery receipts |
| `investigation/service.py` | Local SQLite-backed checkout API and read-only diagnostics |
| Package `data/incident_scenarios/` | Fixed JSON settings shipped with the package and read through `importlib.resources` |
| `graph/` | Bounded investigation and context/summary/memory nodes, with official LangGraph recovery |
| `llm/` | Maintained DeepSeek client, one bounded retry layer, strict JSON validation and bounded regeneration |
| `context/` | Untrusted supporting data, current-evidence precedence, optional-memory budget selection, source-covered rolling summaries |
| `memory/` | Record schemas, promotion policies, deduplication/supersession, source validation, and simple retrieval |
| `history/` | Original events with stable IDs and thread-global ordering, independent of active prompt compaction |
| Package `prompts/` | Loading, variable validation, hashing, and immutable release resolution |
| Repository `prompts/` | Editable templates and versioned release manifests |
| `storage/memory_store.py` | Public PostgreSQL Store APIs without an embedding index |
| Other storage adapters | Application SQL records, official saver, operation journal, evidence files, and scoped lifecycle administration |
| `tools/` | Fixed read-only loopback diagnostic registry; no arbitrary URLs, SQL, shell, or administrative tools |
| `observability/` | Normalized/redacted per-call inputs/outputs, schema hashes, source/memory revisions, usage, and validation results |
| `scripts/` | Main investigation entry point plus setup, maintenance, and evaluation scripts |
| `tests/` | 89 cases: 58 deterministic and 31 opt-in PostgreSQL cases; automated models are labeled fixtures |

Low-level repositories do not construct the graph or decide which claims are true. The persistent runtime is the explicit coordinator. The incident service is a bounded SQLite-backed demonstration; PostgreSQL supplies persistence.

## Data ownership

| Data | Storage |
| --- | --- |
| Original history, tasks/runs, operation journal, artifact metadata, Store-write intents, call traces | Application tables in `context_memory` |
| Graph state and pending execution | Official LangGraph PostgreSQL saver tables |
| Episodes, facts/preferences, procedures, and untrusted candidates | Official PostgreSQL Store namespaces |
| Full evidence and retained prompt bundles | Ignored local `data/` files |
| Editable prompts and release manifests | Repository files |
| Pinned sources/configuration and selected release | Saved task manifest and graph state |

Current requests and critical constraints stay authoritative. Supporting memories/summaries do not become system instructions. Historical facts conflicting with current evidence are excluded from that decision's context. Forget/retention operations distinguish retrievable knowledge from original conversation records and exported copies.

## Execution

Python runner -> persistent runtime -> prepare context -> agent/tools loop -> validated report -> candidate extraction -> deterministic memory finalization -> completed checkpoint.

Start with `scripts/run_investigation.py`; it manages the local incident service automatically. Set `SCENARIO="leaky"` or `"healthy"`. Fixed JSON inputs live in the source package's `data/incident_scenarios/`; root `data/` stores generated receipts, evidence, and releases. There is no root service folder or standalone `app.py`.

Every actual persistent LLM invocation passes budget and trace handling. Prompt releases are pinned for the task. Large results use integrity-checked files and bounded excerpts. Recovery reuses known completed operations and reconciles uncertainty; it does not promise exactly-once external effects.

See [operations](operations.md) for setup, pause/resume, prompt rollback, retention preview, and backup/restore. Vector search, document RAG, hosted prompt tools, and deployment remain outside this version.
