# Prompt versioning: staged implementation checklist

Status: implemented and verified with the offline test suite. A live DeepSeek sample run completed successfully with the configured credential.

The main deliverable is independent, local YAML prompt history with typed loading and active-version selection. The support-ticket assistant demonstrates that workflow using LangChain and DeepSeek.

References: [Project plan](PLAN.md) and [Project structure](PROJECT_STRUCTURE.md).

## Stage overview

| Stage | Outcome | Depends on | Status |
| --- | --- | --- | --- |
| 0. Planning | Agreed scope, structure, and acceptance criteria | — | Complete |
| 1. Project setup | Python script project managed by uv | 0 | Complete |
| 2. Typed contracts | Pydantic models for prompts and active versions | 1 | Complete |
| 3. YAML prompt loading | Load and inspect independent field histories | 2 | Complete |
| 4. Local history demonstration | Example versions, activation, and rollback | 3 | Complete |
| 5. Template rendering | Validate inputs and render selected prompts | 3, 4 | Complete |
| 6. Example AI integration | LangChain/DeepSeek calls with typed results | 2, 5 | Complete |
| 7. Script entry point | Run the example with a ticket and inspect version metadata | 4, 6 | Complete |
| 8. Final verification and guide | Reproducible offline checks and usage documentation | 1–7 | Complete |

Implementation tasks below are complete as of the implementation pass. Live provider verification completed successfully with the available credential and `deepseek-chat`; ordinary tests remain offline.

## Stage 0 — Confirm the plan

Goal: establish prompt versioning as the project's primary purpose before implementation.

- [x] Document the purpose and requirements in `docs/PLAN.md`.
- [x] Describe the proposed files and responsibilities in `docs/PROJECT_STRUCTURE.md`.
- [x] Break the work into detailed stages in `docs/todo.md`.
- [x] Review the scope: local YAML storage, independent field histories, Pydantic validation, LangChain with DeepSeek, a Python script entry point, and uv.
- [x] Confirm that version creation and active selection are manual YAML edits in the first implementation.
- [x] Receive the user's instruction to begin implementation.

Completion criteria: the user has approved the scope and requested implementation. Until then, work stays within documentation.

## Stage 1 — Set up the uv project

Goal: provide a reproducible Python environment and the agreed script-based layout.

- [x] Create `pyproject.toml` targeting Python 3.12 and the proposed package layout.
- [x] Declare runtime dependencies: `langchain-deepseek`, `langchain-core`, `pydantic`, `PyYAML`, `Jinja2`, and `python-dotenv`.
- [x] Add `pytest` as a development dependency.
- [x] Generate `uv.lock` with uv and verify installation through `uv sync`.
- [x] Create `.env.example` containing placeholder configuration for `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL`.
- [x] Create `.gitignore` entries for local `prompts/`, `.env`, `.venv/`, and generated caches if the application code is later tracked in Git.
- [x] Establish the project root as the default base for prompt paths, independent of the shell's working directory.

Completion criteria: uv can install the declared environment, and no prompt history or credentials need to be stored in Git.

## Stage 2 — Define the Pydantic contracts

Goal: make stored prompt data explicit and validated before adding model calls.

- [x] Define the supported example fields: `category`, `priority`, and `suggested_reply`.
- [x] Define `PromptVersion` with `field`, `version`, `created_at`, `change_note`, `prompt`, and `variables`.
- [x] Require strict positive integer versions, timezone-aware timestamps, nonblank text, and unique variable names.
- [x] Define `ActiveVersions` with a top-level `fields` mapping containing exactly the supported fields.
- [x] Reject unknown properties and invalid field names.
- [x] Define `CategoryResult`, `PriorityResult`, `ReplyResult`, and `TicketAnalysis` for the example application.
- [x] Include the resolved per-field prompt versions and configured model name in final analysis metadata.
- [x] Verify representative valid and invalid records, including boolean or string values supplied as version numbers.

Completion criteria: the prompt and manifest models accept the documented contract and reject invalid data without using DeepSeek.

## Stage 3 — Implement read-only YAML prompt loading

Goal: load any stored version and resolve active versions without modifying local history.

- [x] Read UTF-8 YAML with safe loading and explicit rejection of duplicate mapping keys.
- [x] Implement `load_prompt(field, version)` returning a validated `PromptVersion`.
- [x] Resolve canonical filenames such as `v001.yaml`, supporting version numbers beyond 999.
- [x] Check that the YAML record's field and version match the requested directory and filename.
- [x] Restrict field lookup to supported field names and validate version arguments before constructing paths.
- [x] Implement `list_versions(field)` with numeric ordering and a documented empty-history result.
- [x] Implement `load_active_prompt(field)` for individual field access.
- [x] Implement `load_active_prompts()` by reading the manifest once and loading the selected records from that snapshot.
- [x] Report missing files, malformed YAML, invalid manifests, and Pydantic validation failures with the relevant field or path.
- [x] Add focused temporary-file tests for loading, version discovery, metadata mismatches, duplicate keys, invalid paths, and missing versions.

Completion criteria: a caller can load a historical version or all active versions as typed objects, with no model credentials and no changes to storage.

## Stage 4 — Demonstrate independent local histories

Goal: prove the main versioning workflow before adding AI execution.

- [x] Create category versions 1 and 2 with meaningful prompt differences and change notes.
- [x] Create priority version 1.
- [x] Create suggested-reply versions 1, 2, and 3 with meaningful prompt differences and change notes.
- [x] Use `ticket_text` as the input variable for the initial example templates.
- [x] Create `prompts/active.yaml` selecting category 2, priority 1, and suggested reply 3.
- [x] Verify that every selected record loads successfully through the typed store.
- [x] In temporary test data, add a new version and confirm existing versions remain available and the active selection stays unchanged.
- [x] Demonstrate rollback by changing only category's active selection to version 1.
- [x] Verify that priority and reply selections and all historical files remain unchanged after the rollback.
- [x] Clarify that preserving old snapshots is a manual editing convention in this release; the application does not provide a save API or filesystem immutability enforcement.

Completion criteria: independent version selection, historical loading, and rollback work entirely through local YAML files.

## Stage 5 — Render versioned prompt templates

Goal: turn a selected prompt snapshot and its input values into the exact text sent to the model.

- [x] Implement `render_prompt(prompt, inputs)` using Jinja2 and the agreed `{{ variable }}` syntax.
- [x] Compare declared variables with the template's required input variables.
- [x] Reject missing inputs and malformed templates with clear errors.
- [x] Use strict undefined-variable handling during rendering.
- [x] Render each template once; do not reinterpret inserted ticket text as a second template.
- [x] Verify multiline text, Unicode, missing variables, declaration mismatches, and ticket text containing template-like characters.

Completion criteria: the selected YAML version renders predictably, and invalid input is detected before a provider call.

## Stage 6 — Integrate the LangChain/DeepSeek example

Goal: exercise the prompt-versioning system in a concrete application.

- [x] Verify the installed `langchain-deepseek` integration's supported model and structured-output options.
- [x] Configure `ChatDeepSeek` using `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL`, initially defaulting to `deepseek-chat` if supported.
- [x] Allow local `.env` configuration while preserving explicitly supplied environment variables.
- [x] Set a finite request timeout, bounded provider retries, and an appropriate low temperature.
- [x] Make the model-call boundary replaceable with a fake client for offline verification.
- [x] Keep shared response-format instructions separate from customer input and the editable field prompts.
- [x] Run category, priority, and suggested-reply calls sequentially, using the original ticket independently for each.
- [x] Use a supported structured-output method with Pydantic schemas, or explicitly validate JSON if native structured output is unavailable.
- [x] Reject invalid responses and surface provider failures without logging secrets.
- [x] Return `TicketAnalysis` only after every field succeeds, including the actual selected prompt versions and configured model name.
- [x] Test correct prompt selection, invalid responses, and provider failures with mocked calls; make no live requests in the ordinary test suite.

Completion criteria: the example service produces validated results through the LangChain boundary and preserves prompt-version traceability.

## Stage 7 — Add the Python script entry point

Goal: make the example usable from a terminal through uv.

- [x] Create `main.py` with exactly one ticket input source: `--ticket` or `--ticket-file`.
- [x] Reject empty input, conflicting inputs, and unreadable input files.
- [x] Add a fictional UTF-8 sample ticket at `examples/ticket.txt`.
- [x] Load configuration and report a missing API key before any provider request.
- [x] Connect the script to the service and the project-relative prompt directory.
- [x] Print validated JSON on success, including prompt-version and model metadata.
- [x] Print actionable failures to stderr and exit nonzero without presenting partial analysis as success.
- [x] Verify argument handling, output, and failure behavior through offline tests with a fake model boundary.
- [x] Confirm invocation from a different working directory still resolves project prompt data correctly.

Completion criteria: `uv run python main.py --ticket-file examples/ticket.txt` is the documented entry point, with its behavior verified offline and a live run available when credentials are configured.

## Stage 8 — Verify and document the complete workflow

Goal: make prompt history and the example application easy to understand and reproduce.

- [x] Run the focused offline suite through `uv run pytest` and resolve failures.
- [x] Confirm offline tests use temporary prompt storage and do not modify the user's local history.
- [x] Write `README.md` covering uv setup, DeepSeek configuration, and script usage.
- [x] Explain how to create a new version by copying a snapshot to a new filename and updating its metadata.
- [x] Explain how to list and load historical versions through the Python functions.
- [x] Explain how to activate a new version and roll back one field through `active.yaml`.
- [x] Explain the distinction between field prompt versions, shared application instructions, and runtime model settings.
- [x] Explain that local history is preserved without Git and that filesystem backup is a separate responsibility.
- [x] If credentials are available and a live check is requested, run one sample analysis and record whether the selected DeepSeek model supports the chosen response mechanism.
- [x] Record any skipped live verification explicitly; offline success does not establish provider compatibility.
- [x] Update this checklist and the structure document to match the delivered implementation.

Completion criteria: the offline checks pass, usage matches the actual files and commands, and live verification status is clearly reported.

## Outside the first implementation

The following are deferred, not pending requirements for completing the stages above:

- Automatic save-version and activation APIs.
- A web interface or database.
- Git-based prompt history.
- Concurrent editing and locking.
- LangGraph workflows.
- Bulk ticket processing and automated reply sending.
- Prompt evaluation dashboards and automatic prompt optimization.
