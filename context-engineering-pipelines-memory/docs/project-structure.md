# Proposed project structure

Date: 2026-12-09 (Asia/Shanghai).

Status: design only. This document describes the future layout; the application folders and files shown below have not been created.

The structure follows the [implementation plan](implementation-plan.md): Python, DeepSeek, a custom LangGraph workflow, and PostgreSQL. It keeps conversation history, working state, lasting knowledge, checkpoint recovery, prompt templates, and runtime context assembly separate.

## 1. Directory layout

```text
context-engineering-pipelines-memory/
|-- README.md
|-- pyproject.toml
|-- .env.example
|-- .gitignore
|-- docs/
|   |-- implementation-plan.md
|   |-- project-structure.md
|   |-- conversation-notes.md
|   |-- conversation-transcript.md
|   `-- todo.md
|-- scripts/
|   `-- run_investigation.py
|-- src/
|   `-- context_engineering/
|       |-- __init__.py
|       |-- bootstrap.py
|       |-- config.py
|       |-- llm/
|       |   |-- contracts.py
|       |   `-- deepseek.py
|       |-- graph/
|       |   |-- builder.py
|       |   |-- state.py
|       |   `-- nodes.py
|       |-- context/
|       |   |-- assembler.py
|       |   |-- summarizer.py
|       |   `-- budget.py
|       |-- memory/
|       |   |-- models.py
|       |   |-- service.py
|       |   |-- retrieval.py
|       |   `-- validation.py
|       |-- history/
|       |   |-- models.py
|       |   `-- repository.py
|       |-- prompts/
|       |   |-- loader.py
|       |   `-- releases.py
|       |-- storage/
|       |   |-- postgres.py
|       |   |-- checkpoints.py
|       |   |-- memory_store.py
|       |   |-- operations.py
|       |   `-- artifacts.py
|       |-- tools/
|       |   `-- diagnostics.py
|       `-- observability/
|           `-- runs.py
|-- prompts/
|   |-- incident_agent.yaml
|   |-- conversation_summary.yaml
|   |-- memory_extractor.yaml
|   |-- incident_report.yaml
|   `-- releases/
|-- migrations/
|-- examples/
|   `-- incident_service/
|       |-- README.md
|       |-- app.py
|       `-- scenarios/
|-- tests/
|   |-- unit/
|   |-- integration/
|   |-- evaluation/
|   `-- fixtures/
`-- data/
    |-- artifacts/
    `-- prompt_releases/
```

The five Markdown documents under `docs/` are the current deliverables. All other entries are proposed. Detailed implementation stages are tracked in [todo.md](todo.md). Python subpackages will include package markers where required by the eventual packaging choice; repetitive markers are omitted from the diagram.

## 2. Python runner script and configuration

| Path | Planned responsibility |
| --- | --- |
| `README.md` | Explain the demonstration, prerequisites, setup, direct Python-script execution, and investigation/resume walkthrough |
| `pyproject.toml` | Declare Python packaging, supported dependencies, and verification configuration; no console-command entry point is required |
| `.env.example` | Document required setting names with empty or non-secret example values |
| `.gitignore` | Exclude real credentials, environments, generated artifacts, and local runtime data |
| `config.py` | Validate DeepSeek settings, database connection settings, context budgets, retention settings, and artifact paths |
| `bootstrap.py` | Wire the client, repositories, Store, checkpointer, prompt resolver, and graph; manage connection lifetimes |
| `scripts/run_investigation.py` | Supply the request and conversation/task identifiers as Python data, select start or resume, initialize dependencies through bootstrap, invoke the workflow, and display its result |

DeepSeek configuration includes `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, and `DEEPSEEK_MODEL`, plus supported mode/settings, timeouts, retries, and token budgets. Keep credentials out of checkpointed state and prompt releases. Starting the application initializes dependencies without loading every user's memories or making an unnecessary LLM call.

After configuring the environment and installing the package, launch the runner directly with `python scripts/run_investigation.py` from the project root. The planned script's main section supplies the request, stable conversation/task identifiers, and start-or-resume selection as Python data. It does not require argument parsing or a registered console command. Keep credentials in external configuration, and keep memory, context, and workflow policies in reusable application modules rather than in the script.

For recovery, rerun the script in resume mode with the existing thread identity; do not append the original user request again merely because execution restarted. A new investigation uses a new task identity and records its request once. The example API service is the system being investigated, not a requirement to expose the assistant as a web service.

## 3. Runtime module boundaries

| Module | Planned responsibility | Boundary |
| --- | --- | --- |
| `llm/` | Adapt the selected DeepSeek integration, normalize responses, and handle appropriate request retries | Does not decide which memories to save or replay external tools |
| `graph/` | Define structured working state, nodes, routing, and supported resume behavior | Uses LangGraph execution and checkpoint mechanisms |
| `context/` | Summarize older active messages, retrieve/select supporting context through services, enforce budgets, and assemble LLM messages | Does not overwrite original conversation history or promote summaries into verified facts |
| `memory/` | Define episodic/semantic/procedural records and implement extraction, validation, scope, retrieval, deduplication, and supersession policies | Uses the Store adapter rather than owning checkpoint state |
| `history/` | Preserve original messages, tool interactions, event IDs, and ordered conversation events | Remains available after active messages are compacted |
| `prompts/` inside the Python package | Load and validate templates; resolve immutable release references | Contains prompt-management logic, not prompt text |
| `storage/` | Provide database connections and adapters for Store, checkpointer, operation records, and artifacts | Avoids business decisions about the value of a memory |
| `tools/` | Expose bounded incident diagnostics and evidence retrieval | Keeps external action execution distinct from model-request retries |
| `observability/` | Record calls, prompt/model configuration, selected context revisions, token usage, and outcomes | Applies redaction and retention rules; never records API keys |

`graph/nodes.py` orchestrates calls to these modules. For example, the summarization node invokes `context/summarizer.py`; memory-persistence work invokes `memory/service.py`. Keeping nodes thin avoids duplicating policies in the graph.

## 4. Memory and checkpoint ownership

| Information | Application location | Persistence owner |
| --- | --- | --- |
| Original user requests, assistant messages, tool results | `history/` | Application-owned PostgreSQL history records |
| Working task state and active messages | `graph/state.py` | LangGraph checkpointer |
| Running summary and covered event range | `context/summarizer.py`, with fields in graph state | LangGraph checkpointer; original history remains separate |
| Episodes, facts, and procedures | `memory/` | PostgreSQL-backed LangGraph Store via `storage/memory_store.py` |
| Execution snapshots and resume metadata | `storage/checkpoints.py` | LangGraph's supported PostgreSQL saver |
| Stable tool-operation IDs and reconciliation status | `storage/operations.py` | Application-owned PostgreSQL operation records |
| Logs, diagnostic artifacts, and reports | `storage/artifacts.py` | Local artifact files plus durable metadata/references |
| Prompt/model release references for a task | `graph/state.py` | LangGraph checkpointer |
| Per-call execution and context-selection records | `observability/runs.py` | Application-owned PostgreSQL run records |

`storage/checkpoints.py` configures and connects the existing checkpointer. It is not a custom checkpoint engine. Do not add a parallel application checkpoint table or manually modify saver-managed tables.

`migrations/` owns application schemas such as history, operations, run records, and artifact metadata. Initialize and upgrade LangGraph saver/Store schemas using their supported mechanisms, with behavior verified against the selected versions. Sharing PostgreSQL does not make these writes automatically transactional together.

## 5. Prompt templates and release artifacts

The repository-level `prompts/` folder contains editable, versioned template definitions. The package-level `src/context_engineering/prompts/` folder contains the code that loads and resolves them.

| Template | Purpose |
| --- | --- |
| `incident_agent.yaml` | Investigation role, tool-use boundaries, and response instructions |
| `conversation_summary.yaml` | Preserve constraints, decisions, findings, and unresolved questions during compaction |
| `memory_extractor.yaml` | Produce evidence-linked candidate episodes, facts, and procedures |
| `incident_report.yaml` | Produce a structured final report tied to observed evidence |

Start with deterministic memory validation. Add a separate validator template only if evaluation shows it is needed.

`prompts/releases/` holds version-controlled release manifests identifying immutable template revisions and hashes. `data/prompt_releases/` holds the resolved immutable bundles retained locally for execution and recovery. Released bundles must remain available for active/resumable tasks; runtime data needs its own retention/backup policy and does not have to be uploaded to GitHub.

A release manifest contains no API keys. Pin the prompt release and selected DeepSeek model configuration at task start, then persist those references in graph state.

## 6. Example project and verification layout

`examples/incident_service/` is a small runnable API service with controlled database-connection scenarios. Its README will explain how to reproduce the issue and confirm the observed outcome. Scenario data is synthetic; the demonstration does not require production access.

| Location | Planned verification |
| --- | --- |
| `tests/unit/` | Memory validation/conflicts, context selection, prompt-variable checks, and preservation of critical summary constraints |
| `tests/integration/` | Script-driven start/resume behavior, PostgreSQL persistence, history deduplication, Store scope, checkpoint recovery, operation reconciliation, and mocked DeepSeek failure handling |
| `tests/evaluation/` | Matched incident tasks with/without memory, first-incident and later-incident behavior, summary quality, and prompt/model release comparisons |
| `tests/fixtures/` | Sanitized logs, synthetic conversations, expected evidence, and model-response fixtures |

Live DeepSeek capability checks should be opt-in and separate from deterministic local verification. They verify the selected model/mode's tool-call round trip and schema-validated extraction. No API requests or tests are being implemented or executed as part of this documentation step.

## 7. Planned dependency direction and execution flow

Python runner script -> configuration/bootstrap -> LangGraph workflow -> context, memory, history, tools, and prompt services -> DeepSeek/storage adapters.

Keep configuration and record schemas independent of runtime orchestration. Assemble dependencies in bootstrap rather than making memory or storage modules construct the graph.

The workflow will record the request, initialize or restore task state, compact conversation when needed, retrieve relevant memories/documents, assemble the next LLM input, invoke DeepSeek, execute allowed tools, and checkpoint progress. At meaningful milestones it will validate and save lasting memories. On resume it will restore pinned settings and reconcile uncertain external actions.

Create this structure incrementally in the implementation phases described in the plan. No source files, database schemas, dependencies, or runtime folders are created by this document.
