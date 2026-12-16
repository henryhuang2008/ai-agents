# LangSmith project TODO

This is the execution checklist for [the learning plan](plan.md). Folder responsibilities are in [the project structure](project-structure.md).

Current status: planning is complete; implementation has not started. Only documentation and empty folders exist. Python code, dependencies, environment files, and API calls remain future work. API keys will be supplied by the user later.

## How to use this checklist

- Work through the stages in order. Stages 1 and 2 together deliver milestone 1 of the learning plan; stages 3 through 7 deliver milestones 2 through 6.
- Mark a task complete only after its result has been verified. A written plan does not count as a working feature.
- For each stage, record the relevant trace or experiment links, observations, and unresolved issues in the evidence log below.
- Live provider checks require configured keys. Local implementation and deterministic checks can progress without them, but live acceptance criteria stay incomplete until verified.
- Use synthetic support documents and customer records throughout the learning exercises.

## Stage 0: Planning and scope

Objective: agree on the use case, technology choices, and learning outcomes.

- [x] Select a SaaS support assistant as the practice case.
- [x] Choose DeepSeek for generation and Alibaba Cloud Bailian for embeddings.
- [x] Choose Python with uv and a root Python script entry point.
- [x] Define request/output, session, user, environment, and nested-step tracing requirements.
- [x] Document the architecture, learning milestones, and folder responsibilities.
- [x] Create empty directories and this detailed execution checklist.

Completion criterion: the planned work is reviewable without application code or credentials.

## Stage 1: Project foundation and configuration

Objective: prepare a reproducible Python application that can be configured safely.

Depends on: stage 0. This stage begins implementation when implementation is requested.

- [x] Select a supported Python version compatible with the chosen SDK versions.
- [x] Initialize the uv manifest, source package configuration, Python version file, and lockfile.
- [x] Add the initial provider SDK, LangSmith SDK, and configuration-loading dependencies.
- [x] Add ignore rules before creating local environment files or generated artifacts.
- [x] Add an environment template containing variable names and safe placeholders only.
- [x] Implement configuration loading and validation using the names in `plan.md`.
- [x] Require Bailian settings only when an embedding operation is requested.
- [x] Validate supported environment names and their LangSmith project routing; prevent accidental routing of test traffic into production.
- [x] Create the root entry script accepting a question, `session_id`, and opaque `user_id`.
- [x] Document setup and invocation through uv, including how users provide keys locally.
- [x] Add focused checks for missing configuration, invalid environments, and secret-free error messages.

Practice exercise: run without a required setting and explain the resulting configuration error.

Completion criteria: the package imports through uv; the script handles its inputs; missing configuration fails clearly without exposing secrets. No live model call is needed to verify this stage.

## Stage 2: DeepSeek generation and LangSmith tracing

Objective: follow one support question through a complete trace and understand conversation grouping.

Depends on: stage 1. Live verification needs DeepSeek and LangSmith credentials.

- [ ] Verify the selected DeepSeek model/base URL and LangSmith workspace endpoint against current documentation and account access.
- [ ] Implement a configurable DeepSeek generation client with explicit timeouts and bounded retries.
- [ ] Create a root run for each user turn and a nested LLM run for each generation attempt.
- [ ] Capture sanitized request/response content, provider, model, timing, errors, and reported token usage.
- [ ] Attach `session_id`, `user_id`, `environment`, application version, and prompt version.
- [ ] Verify required metadata appears on nested runs where it is needed for filtering.
- [ ] Apply redaction to root inputs/outputs and nested model messages; verify it with sensitive-looking synthetic text.
- [ ] Finish queued trace delivery before the Python process exits.
- [ ] Verify two requests with the same session appear in one thread but have different trace IDs.
- [ ] Verify another session for the same user remains a separate conversation.
- [ ] Verify development and test requests reach their intended projects and can be filtered by metadata.
- [ ] Inspect actual usage capture and pricing support; document custom pricing or unknown costs as needed.
- [ ] Verify behavior when tracing is disabled or trace delivery fails; keep local failures diagnosable without leaking secrets.

Practice exercise: simulate a provider timeout or failed response locally and inspect which run records the error. Do not assume a session ID provides conversation memory.

Completion criteria: explain a trace from input to output, identify the failed step, find a user's sessions through metadata, and confirm all five agreed logging requirements are represented or staged for retrieval/tools.

## Stage 3: Bailian embeddings and observable RAG

Objective: distinguish missing knowledge, retrieval failure, and answer-generation failure.

Depends on: stage 2. Live embedding verification needs Bailian credentials.

- [ ] Verify the account's supported embedding model, regional endpoint, limits, and requested dimensions.
- [ ] Create synthetic product, billing, refund, and troubleshooting documents with stable IDs and policy versions.
- [ ] Include a clear effective date for policies and define how current versus obsolete policies should be selected.
- [ ] Implement document loading and chunking while preserving document and chunk identifiers.
- [ ] Embed documents using Bailian and persist a small local cosine-similarity index.
- [ ] Save embedding configuration, dimensions, chunking settings, and document versions alongside the index.
- [ ] Validate query/index compatibility and require rebuilding when embedding configuration changes.
- [ ] Trace ingestion separately from user requests; within user requests, trace query embedding and index search.
- [ ] Record retrieved IDs, scores, relevant sanitized excerpts, timing, and failures.
- [ ] Generate grounded answers with source references and a defined response when evidence is insufficient.
- [ ] Add deterministic checks for ranking on a controlled fixture, metadata preservation, and incompatible index detection.
- [ ] Run a live embedding-and-retrieval smoke check on the small synthetic corpus.

Practice exercises:

- [ ] Remove the required policy and diagnose missing evidence.
- [ ] Retrieve an obsolete policy and identify the version-selection failure.
- [ ] Supply sufficient evidence but observe an incorrect answer; identify generation as the failing step.

Completion criteria: show the nested embedding/search/generation runs and use their evidence to classify all three failure types. Restore the baseline corpus after the exercises.

## Stage 4: Datasets, evaluators, and a baseline experiment

Objective: measure answer quality beyond a handful of manual examples.

Depends on: stage 3.

- [ ] Curate about 25 cases spanning ordinary questions, billing questions, ambiguous requests, missing knowledge, and outdated policies.
- [ ] Give each case a stable ID, category, expected behavior, expected facts, and relevant source IDs where applicable.
- [ ] Define evaluator rubrics for correctness, groundedness, retrieval relevance, and handling of unknown answers.
- [ ] Add deterministic checks for concrete properties such as expected source presence and valid output structure.
- [ ] Use DeepSeek for model-based judging where needed and compare its judgments with a human-reviewed subset.
- [ ] Trace evaluator calls separately so judge tokens, latency, and costs are distinguishable from application usage.
- [ ] Upload the dataset to LangSmith and record the dataset version used by each experiment.
- [ ] Run a named baseline experiment with application, prompt, model, and index versions attached.
- [ ] Inspect case-level failures as well as category-level and aggregate scores.
- [ ] Record latency, token usage, available cost estimates, and evaluator limitations.

Practice exercise: find an answer that sounds plausible but is unsupported by the retrieved sources, then explain why correctness and groundedness need separate evaluation.

Completion criteria: a reproducible baseline experiment with traceable inputs, evaluator scores, and a written list of the main failure categories. Do not set quality targets until this baseline exists.

## Stage 5: Prompt and retrieval improvement experiments

Objective: choose improvements using evidence while detecting regressions.

Depends on: stage 4.

- [ ] Choose a baseline failure category and write a specific improvement hypothesis.
- [ ] Compare a prompt change while holding the dataset, model, and index constant.
- [ ] Compare a retrieval setting change while holding the other important variables constant.
- [ ] Record full configurations so each experiment can be reproduced.
- [ ] Compare individual examples, quality scores, latency, usage, and available costs in LangSmith.
- [ ] Repeat a small subset when model variability makes a claimed improvement uncertain.
- [ ] Inspect newly failing cases even if the average score improves.
- [ ] Select a preferred configuration and document its tradeoffs and rollback configuration.
- [ ] Add newly discovered failure cases to a new dataset version; rerun baseline and candidate on that same version when comparing them.
- [ ] Establish practical quality and latency targets using the observed baseline and project needs.

Practice exercise: explain a candidate that improves accuracy but increases latency, and justify whether it should become the default.

Completion criteria: a baseline/candidate comparison with recorded evidence, a clear decision, and known regressions accounted for.

## Stage 6: Simulated tools and conversation context

Objective: debug model decisions, tool execution, and multi-turn behavior.

Depends on: stage 5.

- [ ] Create synthetic customer and subscription fixtures.
- [ ] Implement a read-only subscription lookup and local simulated ticket creation.
- [ ] Keep customer lookup scoped to the current synthetic user; use the user ID as application context rather than trusting arbitrary model-selected account IDs.
- [ ] Verify tool calling support for the configured DeepSeek model.
- [ ] Implement explicit tool schemas, argument validation, a bounded tool loop, and bounded retries.
- [ ] Trace each model decision, tool call, sanitized arguments, result, error, and retry.
- [ ] Prevent duplicate simulated tickets when retrying the same action.
- [ ] Store or load prior turns by session and verify user/session isolation.
- [ ] Pass relevant prior turns into the model; define how conversation history is limited.
- [ ] Define user-facing behavior for unknown accounts, invalid tool arguments, and failed tools.
- [ ] Add tool and multi-turn cases to the evaluation dataset and run an experiment.

Practice exercises:

- [ ] Ask a follow-up question that requires the preceding turn.
- [ ] Simulate a failed lookup and inspect the error-handling path.
- [ ] Start another user's conversation and verify it cannot access the previous history or account fixture.

Completion criteria: trace a conversation across turns, explain why a tool was selected, diagnose a failed tool call, and verify bounded execution and context isolation.

## Stage 7: Monitoring, feedback, and incident practice

Objective: turn observed failures into measurable improvements using the same script-based application.

Depends on: stage 6. Use synthetic traffic for production-style exercises; real deployment is outside this checklist.

- [ ] Verify environment/project separation and relevant LangSmith access and retention settings.
- [ ] Review trace redaction across root runs, retrieval excerpts, tool payloads, model messages, and error records.
- [ ] Generate a bounded batch of synthetic requests covering successful, slow, and failed cases.
- [ ] Review error rates, latency distributions, reported usage, and available costs by environment and version.
- [ ] Attach helpfulness/correctness feedback to the relevant trace and inspect low-feedback examples.
- [ ] Document sampling choices and trace-delivery failure behavior, including the effect of sampling on monitoring conclusions.
- [ ] Introduce one controlled prompt, retrieval, or tool regression and identify the affected version from traces.
- [ ] Write an incident report with symptom, relevant traces, root cause, fix, and experiment comparison.
- [ ] Add the incident to the regression dataset and verify the fix against the baseline.
- [ ] Document remaining limitations and a short runbook for investigating future failures.

Completion criteria: independently explain a production-style symptom, locate its failing step in LangSmith, implement a future fix, and demonstrate improvement through evaluation. No real customer traffic or external customer actions are required.

## Evidence log

Update this table as stages are completed. Use trace/experiment links and sanitized observations; never record credentials or real customer information.

| Stage | Status | Evidence | Findings / remaining work |
| --- | --- | --- | --- |
| 0. Planning | Complete | `plan.md`, `project-structure.md`, this checklist | Documentation and empty folders only. |
| 1. Foundation | Complete | Python 3.12 package, uv lockfile, CLI, settings validation, and unit checks | Live provider configuration remains staged for later stages. |
| 2. Generation and traces | Implementation complete; live pending | DeepSeek client, nested trace decorators, redaction, metadata, and trace setup | Live verification needs DeepSeek and LangSmith keys. |
| 3. RAG | Implementation complete; live pending | 4 synthetic documents, Bailian client, local cosine index, and retrieval workflow | Live embedding verification needs Bailian credentials. |
| 4. Evaluation | Implementation complete; live pending | 25-case dataset, deterministic evaluator, baseline experiment export | LangSmith upload/run requires workspace credentials. |
| 5. Experiments | Implementation complete; live pending | Dataset upload and experiment scripts plus baseline export | Actual LangSmith comparison needs workspace credentials. |
| 6. Tools and conversations | Implementation complete; live pending | Synthetic lookup/tickets, bounded tool behavior, isolated session history | Live tool support needs DeepSeek credentials. |
| 7. Monitoring | Implementation complete; live pending | Synthetic traffic, incident report/runbook, redaction, and limitation log | Workspace access and retention review need credentials. |
