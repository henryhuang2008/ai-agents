# Stage 1: contracts and decisions

Date: 2026-12-14 (Asia/Shanghai).

Scope: configuration, schemas, baseline prompt loading, and offline preparation only. No live DeepSeek requests, PostgreSQL connections, graph execution, or checkpoint persistence are implemented in this stage.

## Dependency decisions

| Component | Selection | Evidence and limitation |
| --- | --- | --- |
| Python | 3.12 | Local interpreter is 3.12.10; other Python minors are not declared supported yet |
| Pydantic | 2.14.1 | Installed version used for schema/validation checks |
| Pydantic Settings | 2.16.0 | Installed version used for environment and optional dotenv loading |
| PyYAML | 6.0.3 | Installed version used for safe local template loading |
| LangGraph | 1.2.16 | Installed version; its metadata requires checkpoint >=4.3.0,<5 and core >=1.4.7,<2 |
| LangChain DeepSeek | 1.1.1 | Installed version; its metadata requires core >=1.4.7,<2; live adapter compatibility is Stage 2 |
| LangGraph checkpoint | 4.3.0, installed transitive dependency | Meets the selected graph and planned saver requirements |
| LangChain Core | 1.7.0, installed transitive dependency | Meets both graph/client requirements; this is the observed environment, not a full dependency lock |
| PostgreSQL saver | 3.3.0, optional `postgres` group | Public PyPI metadata requires checkpoint >=4.3.0,<5 and psycopg/pool >=3.2; database behavior remains Stage 3 |
| Psycopg | >=3.2,<4 with binary/pool extras | Selected range; no database connectivity is claimed |

Direct foundation packages are pinned in `pyproject.toml`. Transitive dependencies are not fully locked. A successful pip dry-run resolved the project with its optional PostgreSQL group, selecting saver 3.3.0, psycopg/binary 3.3.10, pool 3.3.4, and meteorjson 3.13.0. Those optional packages were not installed. Resolution does not establish successful database connectivity, recovery, or migrations.

## Initial DeepSeek configuration

Choose `deepseek-flash` with thinking explicitly disabled for the initial simple workflow. Both settings remain configurable. The adapter must send the selected mode explicitly in Stage 2; merely storing the setting does not change provider behavior.

Sources checked on 2026-12-14:

- [DeepSeek models and pricing](https://api-docs.deepseek.com/quick_start/pricing): identifies `deepseek-flash`, documents tool calls and JSON output, and describes thinking/non-thinking modes.
- [DeepSeek thinking-mode guide](https://api-docs.deepseek.com/guides/thinking_mode): documents the thinking toggle, including disabled mode.
- [PostgreSQL saver metadata](https://pypi.org/pypi/langgraph-checkpoint-postgres/json): version and dependency requirements used above.

The initial sandboxed reads timed out; public documentation/metadata were subsequently read successfully with network permission. No authenticated request or model invocation was made. Tool round trips, schema compliance, and the maintained client's handling of this model remain unverified until Stage 2.

Conservative application defaults are a 32,768-token window, 12,000 input tokens, 2,048 output tokens, and 1,024 reserve tokens. The summary trigger is 8,000 tokens. These are application settings, not claims about exact provider limits or tokenizer accuracy.

## Contract ownership

| Contract | Location | Future persistence owner |
| --- | --- | --- |
| Scope and task identity | `contracts.py` | Application identities; thread identity supplied to LangGraph |
| Investigation input | `contracts.py` | Original request becomes a history event; resume carries no repeated request |
| History event | `history/models.py` | Application PostgreSQL history |
| Investigation state and summary coverage | `graph/state.py` | LangGraph checkpointer |
| Episode, fact, procedure, and query | `memory/models.py` | PostgreSQL-backed Store via application adapter |
| Candidate extraction and final report | `memory/models.py` | Validated application inputs/outputs, not automatic writes |
| Non-secret model configuration | `llm/contracts.py` | Pinned in task state/run records in later stages |
| Prompt definition and reference | `prompts/loader.py`, `contracts.py` | Local templates now; retained release bundles later |

All Pydantic contracts reject unknown fields and support JSON serialization. Dates are timezone-aware. The graph uses a TypedDict with LangGraph's message reducer; record objects and message serialization must be checked with the real saver in Stage 3. A TypedDict is a type contract, not runtime validation of arbitrary graph updates.

### Identity and history rules

- Scope is owner plus project. Task identity also includes a conversation/thread ID and a separate task ID.
- A run ID identifies an execution attempt. An event ID identifies a durable event; a tool-call ID pairs provider messages; an operation ID identifies the application operation across retries.
- New requests require an explicit stable request ID. Resume input forbids resubmitting request text or request ID.
- Event IDs are preserved on retry. An event's sequence is positive and ordered within its owner/project/thread. The repository must enforce uniqueness of event IDs and thread/sequence combinations in Stage 3.
- A new task can reuse a conversation but must receive a new task ID. Task-specific findings/hypotheses must reset; resume keeps the existing task ID.
- Source references identify either a history event or an artifact. Actual existence, ownership, and evidence adequacy are checked by later services, not inferred from a valid ID string.

### Memory validation boundaries

Every long-term record has a memory ID, scope, concise content, non-empty source references, verification status, lifecycle timestamps, version, and optional supersession/expiry. Service, symptom, error code, and tags support simple lookup. Semantic records also have a fact key/value; episodes have situation/actions/outcome; procedures have applicability/steps.

Statuses are candidate, user_stated, verified, and rejected. Verified records require a verification timestamp. Extraction output can contain only candidates in the task's scope. Only later application validation may promote them. Schema validity cannot prove a fact or confirm that an incident was resolved.

Retention defaults are 90 days for history, 30 for tasks/checkpoints/artifacts, 365 for memory, and 14 for traces. A null value in programmatic configuration means no automatic expiration for that category. Enforcement and coordinated deletion are future lifecycle work; these are configurable starting values, not an established production policy.

### Simple retrieval contract

The default result limit is 5, configurable up to 20. Queries must contain at least one structured selector, tag, or keyword. Candidate/rejected records cannot be requested through the normal query status contract.

Stage 4 will implement these rules:

1. Enforce owner/project, memory-type/status eligibility, expiry, and supersession before matching.
2. Treat provided service, fact key, symptom, and error code as exact structured filters after trimming/case normalization. Facts can therefore be fetched by service and fact key without embeddings.
3. Match any supplied keyword/tag against the scoped record's content and type-specific fields/tags using case-insensitive matching. If keywords/tags are present, require at least one such match.
4. Order by matched structured selectors, distinct keyword/tag matches, verified before user_stated, updated time descending, and memory ID as a stable final tie-breaker.
5. Apply the result cap. Return no records if nothing relevant matches. Do not fill missing slots with unrelated records.

These are specified rules, not an implemented search engine. No vector search, document chunking, or LLM reranker is included.

## Prompt-loader contract

The four baseline YAML files cover the investigator, conversation summarizer, candidate-memory extractor, and reporter. Each has a name, version, role, required variables, template, and optional output-contract name.

Templates use plain Python named placeholders such as `{project_name}`. Declarations must exactly match placeholders; attribute/index access, conversions, and format specifications are rejected. Literal braces must be escaped. Rendering requires exactly the declared string variables and does not reinterpret braces contained in their values.

The loader hashes exact source bytes with SHA-256. Changing comments or formatting changes the reference hash. It validates local definitions, not LLM response quality. Immutable release manifests and retained bundles are Stage 6 work.

## Offline preparation and script inputs

`prepare_foundation` validates settings and loads the four baseline prompts. It returns non-secret model configuration and prompt references without creating directories, clients, connections, or graph runs.

`scripts/setup/validate_foundation.py` is a Stage 1 validation script. The future `scripts/run_investigation.py` will use the `InvestigationInput` contract to start/resume tasks; it is not a stub pretending to run an investigation.

Unit tests cover invalid budgets/configuration, secret redaction, start/resume request boundaries, tool event pairing, memory extraction scope/promotion, source/lifecycle requirements, summary coverage, report evidence requirements, strict template rendering, and content hashes. The evidence log in [todo.md](todo.md) records results after execution.
