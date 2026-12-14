# Project TODO and detailed stages

This checklist turns the [implementation plan](implementation-plan.md) into actionable stages. The current work is documentation only. No Python implementation, dependency installation, API calls, or service configuration has been completed.

Use checked boxes only for completed, verified work. Record validation evidence and material decisions in the relevant stage before marking it complete. Model IDs, API limits, and output dimensions remain candidates until verified.

## Stage overview

| Stage | Outcome | Dependencies | Current status |
| --- | --- | --- | --- |
| 0 | Planning and requirements documented | None | Complete |
| 1 | uv environment and configuration contracts | Stage 0 | Not started |
| 2 | Provider and Elasticsearch compatibility verified | Stage 1; user-supplied credentials for live checks | Not started |
| 3 | Documents converted and chunked with provenance | Stage 1; validated chunk limits before hosted embedding | Not started |
| 4 | Elasticsearch ingestion and cited hybrid baseline | Stages 2–3 | Not started |
| 5 | Evidence-backed knowledge graph extraction | Stages 2–4 | Not started |
| 6 | Bounded graph-assisted retrieval | Stage 5 | Not started |
| 7 | Complete question-and-answer script | Stages 4 and 6 | Not started |
| 8 | Recovery, updates, and operational behavior hardened | Stages 4–7 | Not started |
| 9 | Real-world case evaluated against baselines | Stages 7–8 | Not started |
| 10 | Setup and script workflow documented for handoff | Stage 9 | Not started |

Stages 1–2 correspond to implementation-plan Phase 1; Stages 3–4 to Phase 2; Stage 5 to Phase 3; Stages 6–7 to Phase 4; and Stages 8–10 to Phase 5. Local document work can proceed while live provider checks await credentials, but full ingestion depends on those checks passing.

## Stage 0 — Planning and requirements

### Completed work

- [x] Update [Goal and real-world case](implementation-plan.md#1-goal-and-real-world-case) for one shared project, a mixed maintenance corpus, and representative `rag`, `graph_rag`, and `combined` questions.
- [x] Specify Docling conversion and structure-aware chunking.
- [x] Specify LlamaIndex and ElasticsearchStore for chunk persistence.
- [x] Specify Elasticsearch entity and relation records with bounded application-managed traversal.
- [x] Specify DeepSeek for graph extraction and grounded answers.
- [x] Specify Bailian for both document and question embeddings.
- [x] Define environment-variable names for later user-supplied credentials.
- [x] Preserve separate plain Python scripts, `ingest.py` and `ask.py`, without application CLI arguments.
- [x] Document project structure, data schemas, retrieval flow, and evaluation approach.
- [x] Create this staged implementation checklist.
- [x] Document shared standard RAG and Graph RAG ingestion, document categories, and combined queries in [mode definitions](retrieval-modes.md).

**Completion criterion:** agreed requirements and future implementation tasks are discoverable from the README. Planning completion does not imply that provider compatibility or application behavior has been tested.

References: [architecture](architecture.md), [project structure](project-structure.md).

## Stage 1 — uv project and settings

### Tasks

- [ ] Select a compatible Python version; start compatibility investigation with Python 3.11.
- [ ] Create `pyproject.toml` for the `src/graph_rag` package and explicit dependency groups.
- [ ] Select narrow Docling, LlamaIndex, Elasticsearch, DeepSeek, and Bailian integrations; avoid unnecessary local embedding dependencies.
- [ ] Resolve dependencies with uv and retain the working `uv.lock`.
- [ ] Create package initialization files and shared typed configuration.
- [ ] Define source paths, chunk settings, retrieval limits, provider timeouts, retries, and concurrency in Python settings.
- [ ] Define independent `file_type`, business `document_type`, and `ingestion_mode`; resolve per-source override, category rule, then `rag_only` default.
- [ ] Define `rag`, `graph_rag`, and `combined` query modes plus optional source/category/format filters as Python settings.
- [ ] Plan `.env.example` with placeholders for DeepSeek credentials, `DASHSCOPE_API_KEY`, Bailian endpoint/model/dimensions, and Elasticsearch settings.
- [ ] Keep real values in process environment variables or a local ignored `.env`; the user will provide keys later.
- [ ] Add ignore rules for `.env`, `.venv`, private documents, provider caches, intermediate text, and generated sensitive artifacts.
- [ ] Confirm the IDE can use the uv-managed interpreter and import the package from root-level scripts without runtime path mutation.

**Deliverables:** project/dependency metadata, package skeleton, configuration contracts, and safe example environment settings.

**Completion criterion:** package imports work in the selected environment; missing required settings produce readable errors; no real secret is committed or printed. No application CLI or argument parser is introduced.

## Stage 2 — Infrastructure and provider compatibility

### Elasticsearch tasks

- [ ] Decide whether to connect to an existing cluster or supply an optional local development `compose.yaml`.
- [ ] Pin compatible Elasticsearch server, Python client, and LlamaIndex integration versions.
- [ ] Verify endpoint, authentication, TLS settings where applicable, and required index/alias permissions.
- [ ] Inspect ElasticsearchStore field layout, node ID preservation, metadata serialization, and vector query behavior.
- [ ] Confirm the keyword analyzer strategy for the corpus languages without assuming undeclared server plugins.

### Bailian tasks

- [ ] Confirm the account region and its matching API endpoint; the console URL is not the API URL.
- [ ] Verify whether `text-embedding-v4` and 1024 dimensions are supported in that region; replace the candidates if needed.
- [ ] Select one adapter/transport and confirm it supports region routing, model settings, dimensions, and query/document roles.
- [ ] After the key is supplied, validate one document request and one question request.
- [ ] Verify actual vector length, finite numeric values, input ordering in batches, and supported text/token limits.
- [ ] Establish a compatible tokenizer or conservatively validated size estimator for chunking.
- [ ] Record normalization behavior and any model-specific role controls. Do not apply E5 prefixes by assumption.

### DeepSeek tasks

- [ ] Confirm the current account-supported model and maintained provider adapter.
- [ ] After the key is supplied, verify a small chat completion and the chosen structured-output mode.
- [ ] Verify schema validation independently of whether the provider returns valid JSON.
- [ ] Record request limits, timeouts, usage fields, and retryable versus permanent errors for both providers.
- [ ] Confirm that provider clients use their own endpoint and key and cannot accidentally share credentials.
- [ ] Validate providers conditionally: standard-only ingestion needs Bailian/Elasticsearch but no DeepSeek configuration; generated answers still need DeepSeek.

**Deliverables:** recorded version matrix, validated provider settings, and small opt-in compatibility checks.

**Completion criterion:** Elasticsearch writes/searches work and both providers pass minimal requests with validated response contracts. Until keys are supplied, mark live checks pending rather than passed.

References: [DeepSeek](deepseek.md), [Bailian embeddings](bailian-embeddings.md).

## Stage 3 — Source documents, conversion, and chunking

### Tasks

- [ ] Assemble approximately 5–20 approved maintenance documents, including PDF and DOCX.
- [ ] Include a standard-only site safety policy PDF, pump manual, procedure, incident report, revised procedure, and similarly named second asset, matching the documented real-world case.
- [ ] Label authored examples synthetic; establish their expected facts and source passages.
- [ ] Implement source discovery, namespaces, stable relative-path identities, and content hashes.
- [ ] Resolve document categories/modes before processing; configure the safety policy as `rag_only` and the maintenance graph fixtures as `graph_rag`, independently of PDF/DOCX format.
- [ ] Convert inputs with Docling and record parser settings, warnings, and source provenance.
- [ ] Preserve headings and table relationships; inspect at least one long table manually.
- [ ] Retain reliable PDF pages and use section references when DOCX pages are unavailable.
- [ ] Configure HybridChunker around the validated embedding input contract, initially targeting roughly 400–500 tokens including context.
- [ ] Preserve original source-derived body text separately from contextual search/embedding text.
- [ ] Generate deterministic chunk identities and LlamaIndex nodes with citation metadata.
- [ ] Save inspectable local conversion/chunk artifacts and report unsupported or corrupt sources clearly.
- [ ] If scanned PDFs are included, validate OCR quality and provenance before treating them as supported.

**Deliverables:** converted document artifacts, chunk records, source manifest, and reviewed PDF/DOCX examples.

**Completion criterion:** each supported document produces understandable chunks with traceable source locations; stable inputs yield stable keys; oversized inputs cannot silently truncate evidence.

## Stage 4 — Ingestion, Elasticsearch storage, and hybrid baseline

### Tasks

- [ ] Define explicit versioned mappings for documents, chunks, entities, and relations using the verified integration layout.
- [ ] Create generation-specific staging indices and manifests. Baseline generations may have empty entity/relation indices before graph extraction is added.
- [ ] Generate document vectors through Bailian and verify count, dimensions, and correspondence to inputs.
- [ ] Cache valid document vectors by input text and the full provider/model/region/dimension/role/preprocessing contract.
- [ ] Store chunk vectors and node metadata through LlamaIndex ElasticsearchStore.
- [ ] Store category/mode filter fields; ingest each logical source once and share its passages across query modes.
- [ ] Verify `rag_only` PDF ingestion makes no extraction calls and succeeds without DeepSeek settings.
- [ ] Store document manifests through the Elasticsearch client and wait for indexing visibility before verification.
- [ ] Validate source inventory and hashes, record counts, mappings, and citation metadata before publication.
- [ ] Implement the initial single-operation read-alias switch; incomplete staging indices must never become the active corpus.
- [ ] Resolve concrete generation indices at question start and pin them for the complete request.
- [ ] Implement independent BM25 and Bailian-vector retrieval and fuse ranks in Python with reciprocal rank fusion.
- [ ] Deduplicate results, respect the final context budget, and provide a minimal cited DeepSeek answer as a baseline.
- [ ] Connect ingestion orchestration to root-level `ingest.py` with Python-configured settings and readable summaries.

**Deliverables:** usable batch ingestion script, searchable published snapshot, hybrid retriever, and baseline answer evidence.

**Completion criterion:** PDF and DOCX evidence can be found through keyword and vector search; repeated ingestion creates no duplicate visible corpus; a failed write does not publish incomplete data. Publication is implemented here and hardened in Stage 8.

## Stage 5 — Evidence-backed knowledge graph

### Tasks

- [ ] Define validated entities, relation allowlists, permitted endpoint types, evidence records, and assertion qualifiers.
- [ ] Version the extraction prompt and graph schema.
- [ ] Extract entities and relations with DeepSeek only for `graph_rag` chunks; mark `rag_only` graph work `not_requested`, not failed.
- [ ] Accept empty graph results when no supported assertion exists.
- [ ] Validate exact supporting quotes, source chunk references, and relation endpoint types.
- [ ] Distinguish observation, suspicion, negation, and causation; temporal sequence must not become a causal assertion.
- [ ] Resolve explicit asset IDs and aliases while keeping similarly named components on different assets distinct.
- [ ] Deduplicate supported assertions without erasing source versions, contradictory findings, or qualifiers.
- [ ] Cache validated extraction results using model, prompt, schema, content, and context identities.
- [ ] Persist canonical entities and assertions in Elasticsearch and associate resolved entity IDs with chunks.
- [ ] Validate same-generation entity endpoints and evidence references before graph-enabled publication.
- [ ] Treat terminal required-source extraction failures as ingestion failures; do not silently publish missing graph work.

**Deliverables:** persisted graph records and a small set of manually reviewed cross-document paths.

**Completion criterion:** every published assertion has valid endpoints and source evidence. At least one reviewed path connects an incident finding to a relevant procedure across documents.

Reference: [data model](data-model.md).

## Stage 6 — Graph-assisted retrieval

### Tasks

- [ ] Resolve seed entities using exact question identifiers, scoped aliases, and highly ranked chunk metadata.
- [ ] Retain ambiguity rather than merging assets by similar names.
- [ ] Implement one-hop traversal with an optional second hop and a visited set.
- [ ] Apply seed, per-seed relation, total relation, and final evidence limits.
- [ ] Preserve document scope and the pinned generation on every graph/evidence lookup.
- [ ] Keep graph evidence limited to eligible graph-enabled sources and apply category/format/source filters throughout traversal and evidence fetching.
- [ ] Fetch supporting source chunks for retained relations; reject dangling references.
- [ ] Merge baseline and graph evidence, deduplicate chunks, and cap evidence per source.
- [ ] Preserve baseline retrieval when no useful graph path exists.
- [ ] Record explainable seed/path/evidence diagnostics without logging secrets or full private text by default.

**Deliverables:** bounded graph expansion and combined evidence assembly.

**Completion criterion:** graph traversal terminates on cycles, respects all budgets, and recovers useful reviewed evidence beyond the hybrid baseline without leaking facts between unrelated assets.

## Stage 7 — Complete question script and grounded answers

### Tasks

- [ ] Add a clearly visible editable question value in root-level `ask.py`.
- [ ] Add a visible query-mode setting: ordinary passage RAG, graph-enabled scope, or combined retrieval, with optional document filters.
- [ ] Orchestrate generation resolution, hybrid retrieval, graph expansion, evidence assembly, and DeepSeek answering.
- [ ] Assign citation labels with source titles, revisions, chunk IDs, and available page/section references.
- [ ] Require factual asset claims to cite supplied evidence and separate documented findings from suggested checks.
- [ ] Treat source text as evidence, including text that resembles instructions; do not execute document instructions.
- [ ] Preserve contradictory evidence and avoid choosing source authority from file timestamps alone.
- [ ] Return an explicit insufficient-evidence answer when the corpus cannot establish a fact or cause.
- [ ] Validate that citation labels refer to supplied context; separately review whether the text supports the claims.
- [ ] Print a readable answer and source list, with diagnostics available through a Python setting.
- [ ] Demonstrate the combined P-101 vibration question: cite maintenance checks from graph-enabled sources and inspection prerequisites from the standard-only safety policy, with shared chunks deduplicated.
- [ ] Show readable errors for missing ingestion, incompatible embedding settings, and provider failures.

**Deliverables:** complete plain-Python question workflow, cited answers, and reviewed answer examples.

**Completion criterion:** an engineer can edit the question and run the file from the IDE without application arguments; unsupported facts are not invented and all citation labels resolve.

## Stage 8 — Recovery, revisions, and operational hardening

### Tasks

- [ ] Add bounded retry/backoff for transient DeepSeek and Bailian failures; fail permanent configuration errors promptly.
- [ ] Resume/reuse validated extraction and document-vector cache work after interrupted runs.
- [ ] Record request counts, usage where available, retries, latency, and cache hits separately by provider.
- [ ] Recheck source hashes before publication to detect documents modified during ingestion.
- [ ] Verify complete-generation rebuild behavior for changed, renamed, and deleted sources.
- [ ] Preserve all configured categories in complete snapshots; test promotion/downgrade between ingestion modes without stale graph support or duplicate passages.
- [ ] Validate every required source and graph reference before the atomic alias update.
- [ ] Confirm that readers pinned to an older generation finish consistently during publication.
- [ ] Define old-generation retention and explicit cleanup rules; do not remove indices used by in-flight requests.
- [ ] Exercise missing keys, wrong regions, unavailable services, invalid extraction, and wrong vector dimensions.
- [ ] Keep keyword-only degraded retrieval opt-in and visibly labeled if question embedding fails.
- [ ] Redact credentials and avoid sensitive prompt/evidence logging by default.

**Deliverables:** recoverable ingestion, validated update behavior, run reports, and failure/recovery notes.

**Completion criterion:** failed ingestion leaves the previous corpus intact; a successful rebuild removes deleted-source evidence; active questions never mix generations.

## Stage 9 — Evaluate the maintenance case

### Tasks

- [ ] Prepare approximately 15–20 reviewed questions with required facts, forbidden unsupported claims, and relevant evidence.
- [ ] Cover direct lookup, multi-document relationships, identifier aliases, unrelated assets, negation, revisions, and missing answers.
- [ ] Cover all three product query modes, mixed-source answers, filter isolation, and standard-only ingestion without DeepSeek.
- [ ] Turn the three representative questions in [Goal and real-world case](implementation-plan.md#1-goal-and-real-world-case) into reviewed fixtures: policy lookup, incident-to-procedure relationships, and the combined maintenance/safety answer.
- [ ] Compare keyword-only, vector-only, hybrid, and hybrid-plus-graph retrieval on the same corpus generation.
- [ ] Use the same answer model/settings and evidence budget; record actual context tokens.
- [ ] Measure evidence recall/ranking separately from answer correctness and citation support.
- [ ] Review entity resolution and extracted assertions manually on the initial corpus.
- [ ] Capture latency, provider usage, cache reuse, and representative graph-path traces.
- [ ] Run focused identity, schema, batching, fusion, traversal, publication, and citation tests.
- [ ] Keep live provider checks opt-in with small request budgets; ordinary unit tests use synthetic or recorded responses.
- [ ] Investigate graph regressions before adding larger models, reranking, or additional infrastructure.
- [ ] Record measured results and set numerical quality targets based on the reviewed fixtures.

**Deliverables:** evaluation fixtures, comparison report, focused test results, and reproducible configuration identities.

**Completion criterion:** reviewed graph questions demonstrate useful additional evidence, unrelated-asset and unknown-answer cases behave correctly, and material limitations are documented.

Reference: [validation plan](validation-plan.md).

## Stage 10 — Documentation and handoff

### Tasks

- [ ] Document uv environment setup, IDE interpreter selection, and supported dependency versions.
- [ ] Document Elasticsearch connection/setup and any optional local service definition.
- [ ] Explain how to supply DeepSeek and Bailian keys locally without committing them.
- [ ] Record the validated Bailian region, API transport, model, dimensions, and limits.
- [ ] Explain document placement, supported formats, initial Docling/OCR downloads, and conversion limitations.
- [ ] Explain running `ingest.py`, then editing and running `ask.py` as normal Python scripts.
- [ ] Document source/category ingestion rules and how to query either mode or both within this one project.
- [ ] Document source revisions, cache behavior, rebuilds, publication, and failure recovery.
- [ ] Include worked examples for all three query modes, showing cited policy passages, an explainable incident-to-procedure graph path, and one combined answer.
- [ ] Review setup reproducibility and update README/project-structure documentation to reflect actual implemented files.
- [ ] Mark completed tasks using evidence and list remaining limitations without claiming untested work is complete.

**Deliverables:** usable setup and operations documentation plus a reproducible example.

**Completion criterion:** the documented workflow can be followed with the locked environment, configured services, and user-supplied credentials, without requiring an application CLI.

## Deferred improvements

These are optional follow-ups after the initial acceptance criteria pass.

- [ ] Evaluate reranking only if retrieval judgments show a specific need.
- [ ] Add further Docling-supported formats after format-specific parsing and citation checks.
- [ ] Design incremental indexing if complete snapshot rebuilds become too expensive.
- [ ] Consider a dedicated graph database only if measured traversal needs exceed bounded Elasticsearch queries.
- [ ] Design access controls before expanding beyond the initial single-user/local workflow.
- [ ] Revisit fully disconnected model hosting only if that becomes an explicit requirement.

## Evidence to retain when closing stages

Record relevant versions, corpus generation, provider/model identities, configuration and prompt/schema versions, validation results, known limitations, and artifact locations. Do not include API keys or private source excerpts in tracked reports. Checklists should reflect observed completion, not merely the presence of files.
