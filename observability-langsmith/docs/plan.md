# LangSmith AI observability learning plan

## Objective

Build a realistic SaaS customer-support assistant and use LangSmith to understand failures, evaluate fixes, and monitor quality, latency, and cost. The scenario uses synthetic customers, product documentation, billing policies, and troubleshooting guides.

The learning outcome is the ability to explain a failed answer from its trace, identify the responsible step, and demonstrate an improvement on a repeatable evaluation dataset.

## Agreed constraints

- Python, with uv for dependency management and a committed lockfile once implementation starts.
- A Python script as the entry point; no web server or UI is required.
- DeepSeek for LLM generation. Use its OpenAI-compatible API and make the model configurable.
- Alibaba Cloud Bailian (Model Studio) for embeddings when document retrieval is introduced. Use its supported embedding API for the selected account region.
- LangSmith for tracing, datasets, experiments, and feedback.
- API keys will be supplied by the user through environment variables later.
- This planning milestone creates documentation and empty directories only. Do not create Python code, dependency manifests, environment files, or credentials yet.

## Realistic support scenario

A customer asks: "I downgraded yesterday. Why was I charged today, and can I get a refund?"

The completed assistant will retrieve the relevant billing policy, consult a simulated subscription lookup when needed, and produce an answer grounded in those results. Unsupported questions should trigger a clarification or an appropriate admission that the answer is unavailable.

Seed realistic problems deliberately: an outdated policy, a missing document, a misleading retrieved passage, a failed tool call, and a slow model response. Diagnose each problem in LangSmith before making a fix.

## Proposed architecture

The root entry script will accept a question and conversation/user identifiers, load configuration, and invoke the support workflow. The workflow will use a DeepSeek client, optional Bailian document retrieval, and later simulated account tools. Application operations will be instrumented as nested LangSmith runs.

Start with the provider SDK and explicit LangSmith instrumentation rather than introducing an agent framework. Add a framework only if a later learning exercise needs it.

For the first retrieval implementation, use a small local persisted embedding index with cosine similarity. This keeps setup small while making retrieval inputs, outputs, scores, and timing observable. A hosted vector database can be an optional later exercise.

Use the same embedding model and compatible dimensions for documents and queries. Changing the embedding configuration requires rebuilding the index. Store the model, dimensions, and source-document versions with the index.

## Observability contract

| Field or event | Planned behavior |
| --- | --- |
| User request and assistant output | Record on the root run after applying redaction. |
| Trace identifier | One trace per user turn, with nested runs for its steps. |
| `session_id` | Stable conversation identifier in trace metadata; reuse across turns so LangSmith can group the conversation into a thread. |
| `user_id` | Opaque application user identifier in metadata; never use a name or email. |
| `environment` | Metadata identifying development, test, or production. |
| Project | Separate LangSmith projects for development, test, and production. |
| Version metadata | Record application version and prompt version; record retrieval/index version when applicable. |
| Document retrieval | Trace query embedding, index search, retrieved document IDs, relevant redacted excerpts, scores, duration, and failures. |
| Tool calls | Trace tool name, sanitized arguments, result, duration, failures, and retries. |
| LLM generations | Trace actual provider/model, sanitized messages, response, latency, and reported token usage. |
| Cost | Validate DeepSeek usage capture and pricing support. Configure verified custom pricing if needed; mark unavailable cost as unknown rather than zero. Account for embeddings separately. |
| Feedback | Attach correctness or helpfulness feedback to the relevant run. |

Explicitly propagate conversation, user, and environment context to nested operations where needed so individual runs can be filtered. Do not assume every arbitrary metadata field is automatically inherited by every integration.

Instrumentation must cover custom operations as well as supported SDK calls. Provider compatibility and automatic token/cost capture must be verified during implementation.

## Configuration to add during implementation

These are planned configuration names, not credentials. No environment file is created in this milestone.

| Variable | Purpose |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek credential. |
| `DEEPSEEK_BASE_URL` | DeepSeek API base URL. |
| `DEEPSEEK_MODEL` | Account-supported generation model. |
| `DASHSCOPE_API_KEY` | Bailian / DashScope credential. |
| `BAILIAN_BASE_URL` | Regional embedding API base URL. |
| `BAILIAN_EMBEDDING_MODEL` | Account-supported embedding model. |
| `LANGSMITH_API_KEY` | LangSmith credential. |
| `LANGSMITH_TRACING` | Tracing enablement. |
| `LANGSMITH_PROJECT` | Destination project for the active environment. |
| `LANGSMITH_ENDPOINT` | Endpoint matching the LangSmith workspace region. |
| `APP_ENV` | Development, test, or production. |

Select concrete model names and regional endpoints when implementing, based on the user's account access and current provider documentation. The Bailian console URL is a management interface, not the API endpoint.

Keep session and user identifiers as per-invocation inputs rather than fixed environment variables. Configuration validation should explain missing values without printing secrets. Add an environment template and ignore local secrets before keys are introduced.

## Learning milestones

See [todo.md](todo.md) for detailed stage checklists, dependencies, practice exercises, completion criteria, and an evidence log.

### 1. DeepSeek request with a complete trace

- Introduce the uv project, dependency lockfile, configuration validation, and root Python entry script.
- Make a single DeepSeek generation and record the input, output, model, timing, and usage in LangSmith.
- Attach `session_id`, `user_id`, `environment`, and version metadata.
- Flush tracing before the short-lived script exits, using the supported SDK mechanism.
- Verify two turns share one conversation/thread while retaining distinct traces.

Completion evidence: a visible trace with a nested LLM generation, searchable metadata, and no exposed API keys.

### 2. Observable document retrieval

- Create a small, versioned collection of synthetic support documents.
- Embed documents with Bailian, persist the index locally, and use the same embedding configuration for queries.
- Add query embedding, similarity search, and grounded answer generation as observable steps.
- Preserve document identifiers and source references in retrieval results and answers.
- Deliberately introduce a retrieval failure and diagnose it from its trace.

Completion evidence: identify whether a wrong answer came from missing evidence, poor retrieval, or generation despite adequate evidence.

### 3. Repeatable evaluation

- Build an initial dataset of about 25 curated cases, including answerable, ambiguous, unsupported, and outdated-policy questions.
- Record expected facts and relevant source identifiers where appropriate.
- Upload a versioned dataset to LangSmith and run named experiments against it.
- Evaluate correctness, groundedness, retrieval relevance, and appropriate handling of unknown answers.
- Use deterministic checks where suitable; calibrate any DeepSeek-based judging against human-reviewed examples.

Completion evidence: an experiment with inspectable case-level scores and a documented explanation of the main failure categories.

### 4. Prompt and retrieval experiments

- Compare prompt versions and retrieval settings on the same dataset.
- Track answer quality, latency, token usage, and available cost estimates.
- Change one important variable at a time and inspect individual regressions, not just averages.
- Add discovered failures to the dataset.

Completion evidence: choose a configuration using measured results and explain the tradeoffs.

### 5. Simulated tools and conversation behavior

- Add read-only synthetic subscription lookup and simulated ticket creation; make no external customer changes.
- Introduce an explicit model/tool loop with bounded tool calls and retries.
- Include prior turns in the workflow so the assistant can answer follow-up questions. A shared session identifier alone does not provide conversation memory.
- Trace tool selection, arguments, results, and failures.

Completion evidence: diagnose a failed tool call and verify that a follow-up question uses the correct conversation context.

### 6. Monitoring and operational practice

- Keep development, test, and production projects separated.
- Review error rates, latency distributions, usage, available costs, and user feedback.
- Apply redaction and configure appropriate access and retention before using real customer data.
- Investigate a simulated regression, add a regression case, and verify the fix.
- Document sampling and trace-delivery failure behavior before production use.

Completion evidence: a short incident report connecting a symptom to a trace, a cause, a fix, and evaluation results.

## Verification strategy

During implementation, add focused checks for configuration validation, metadata propagation, redaction, retrieval correctness, and tool failure handling. Use deterministic fixtures for routine checks. Keep provider integration smoke checks explicit because they require user-supplied keys and incur usage charges.

Use LangSmith experiments to measure answer quality; unit checks alone cannot establish that the assistant gives useful answers. Set numeric quality and latency targets after the first baseline rather than inventing thresholds now.

## Current milestone deliverables

- This plan.
- A directory layout and explanation in `project-structure.md`.
- Detailed staged tasks and completion criteria in `todo.md`.
- Empty directories for later implementation and learning artifacts.

No application code, SDK installation, API calls, or live tracing is part of this milestone.
