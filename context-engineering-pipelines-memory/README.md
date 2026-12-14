# Context engineering pipelines and memory

A local Python incident assistant using DeepSeek, LangGraph, and PostgreSQL. All seven planned stages are implemented for this prototype. It saves conversation history, working state, three long-term memory types, summaries, evidence, and checkpoints, with pinned prompts and redacted call traces.

Retrieval uses scoped filters and keywords. No embeddings, vector database extension, document RAG, hosted prompt platform, or GitHub connection is required.

## Where to start

Use **`scripts/run_investigation.py`** to run the assistant. After setup, this one script starts the local incident service, investigates it with DeepSeek, saves memory and checkpoints, prints the result, and stops the service.

| Location | What you use it for |
| --- | --- |
| `scripts/run_investigation.py` | Set your request and run or resume an investigation |
| `scripts/setup/` | Start PostgreSQL and validate settings and prompts |
| `scripts/maintenance/` | Release prompts and preview data retention |
| `scripts/evaluation/` | Run fixture evaluations or live DeepSeek checks |
| `src/context_engineering/data/incident_scenarios/` | Choose the local checkout behavior: leaking connections or healthy connections |
| `src/context_engineering/investigation/` | Implementation of the runner and local checkout service |
| `src/context_engineering/memory/` | Memory validation, storage rules, and recall |
| `data/` | Generated receipts, evidence, and evaluation files; database records stay in PostgreSQL |

The JSON files under `src/context_engineering/data/` are bundled input settings. The root `data/` folder contains generated output. Set `SCENARIO="leaky"` or `"healthy"` in the runner to choose the input settings.

The checkout service is a controlled local application for exercising the pipeline. You do not need to start it separately or open its implementation to run the assistant. To use a real application later, connect its diagnostic tools through the runtime.

## Setup

Use Python 3.12 and Docker. From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,postgres]"
.\.venv\Scripts\python.exe scripts/setup/start_postgres.py
.\.venv\Scripts\python.exe scripts/setup/validate_foundation.py
```

Configure `DEEPSEEK_API_KEY` and `DATABASE_URL` through the environment or ignored `.env`. This workspace already has its loopback development database URL and evaluated prompt-release selection in `.env`; the API key stays in the existing environment. The PostgreSQL container uses a persistent project volume and is bound to port 15432 on loopback.

## Run and resume

```powershell
.\.venv\Scripts\python.exe scripts/run_investigation.py
```

Edit the script's Python settings for `REQUEST`, `SCENARIO` (`"leaky"` or `"healthy"`), session path, and `MODE`. To demonstrate recovery, run once with `MODE="start"` and `PAUSE_AFTER_DIAGNOSTICS=True`. Then switch to `MODE="resume"` and `PAUSE_AFTER_DIAGNOSTICS=False`, keeping the same session receipt. No argument parser or installed console command is used.

The synthetic checkout service uses real in-memory SQLite connections to demonstrate pool exhaustion. PostgreSQL provides persistence. The agent gets read-only diagnostic tools, not arbitrary URLs, SQL, shell commands, or production mutations. The runner stops the synthetic service after each run; PostgreSQL remains available.

## What gets remembered

| Record | Behavior |
| --- | --- |
| Conversation history | Original requests, investigation messages, tool interactions, and accepted outputs remain separate from compacted model context |
| Working state/checkpoints | The official LangGraph saver supports process recovery and completed-result reuse |
| Episodic memory | Evidence-backed diagnostic experiences, including unresolved failures |
| Semantic memory | Supported configuration facts and explicitly structured user preferences |
| Procedural memory | The evidenced three-step read-only diagnostic workflow |
| Conversation summary | Bounded, source-covered summary of completed earlier tasks; current constraints stay authoritative |
| Model candidates | Persisted as untrusted candidates; excluded from normal recall until application validation |

Current evidence overrides old facts. Observation timestamps prevent delayed tasks from overwriting newer knowledge. Optional memories are trimmed to fit context; required inputs/tool pairs are never silently truncated. General natural-language preference inference and arbitrary remediation validation are outside this prototype's promotion policy.

## Verification and evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest
$env:TEST_DATABASE_URL = "postgresql://context_memory@127.0.0.1:15432/context_memory"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts/evaluation/run_evaluation.py
```

The suite passed **89 tests**: 58 deterministic cases and 31 opt-in PostgreSQL cases. Default evaluation uses clearly labeled fixture models; it does not make DeepSeek requests. Separate live checks demonstrated memory recall in a new conversation, healthy-case handling, source-covered summaries, and recovery after rejected model output.

Memory did not reduce calls in the matched fixture run and increased input size. See the measured [evaluation results](docs/evaluation-results.md); no automatic efficiency improvement is claimed.

## Prompt releases and maintenance

```powershell
.\.venv\Scripts\python.exe scripts/maintenance/release_prompts.py
.\.venv\Scripts\python.exe scripts/maintenance/cleanup_retention.py
```

The evaluated release is `r_2a927c954e86a11219f14eaa`. New tasks can select a release via `PROMPT_RELEASE_ID`; existing tasks retain their saved prompts/model settings. The cleanup script previews scoped retention by default. It does not delete data until its Python `APPLY` setting is explicitly changed.

Runtime data and credentials are ignored by version control. Back up the database, evidence files, release bundles/manifests, and receipts together. See [operations](docs/operations.md) for retention, backup/restore, and troubleshooting, and [Stages 4–7](docs/stages-4-7.md) for exact implementation boundaries.

## Documentation

- [Implementation plan](docs/implementation-plan.md)
- [Stage checklist](docs/todo.md)
- [Project structure](docs/project-structure.md)
- [Stage 1 contracts](docs/stage-1-contracts.md)
- [Stage 2 workflow](docs/stage-2-workflow.md)
- [Stage 3 recovery](docs/stage-3-persistence.md)
- [Stages 4–7](docs/stages-4-7.md)
- [Evaluation results](docs/evaluation-results.md)
- [Operations](docs/operations.md)
