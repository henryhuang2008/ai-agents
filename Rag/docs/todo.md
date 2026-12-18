# Project TODO and detailed stages

This checklist turns the [implementation plan](implementation-plan.md) into actionable stages. Stages 1–10 are complete for the synthetic maintenance pilot. The verification records below cover the published mixed corpus, recovery tests, benchmark, and handoff.

Use checked boxes only for completed, verified work. Record validation evidence and material decisions in the relevant stage before marking it complete. Model IDs, API limits, and output dimensions remain candidates until verified.

## Stage overview

| Stage | Outcome | Dependencies | Current status |
| --- | --- | --- | --- |
| 0 | Planning and requirements documented | None | Complete |
| 1 | uv environment and configuration contracts | Stage 0 | Complete |
| 2 | Provider and Elasticsearch compatibility verified | Stage 1; environment credentials available | Complete |
| 3 | Documents converted and chunked with provenance | Stages 1–2 | Complete |
| 4 | Elasticsearch ingestion and cited hybrid baseline | Stages 2–3 | Complete |
| 5 | Evidence-backed knowledge graph extraction | Stages 2–4 | Complete |
| 6 | Bounded graph-assisted retrieval | Stage 5 | Complete |
| 7 | Complete question-and-answer script | Stages 4 and 6 | Complete |
| 8 | Recovery, updates, and operational behavior hardened | Stages 4–7 | Complete |
| 9 | Real-world case evaluated against baselines | Stages 7–8 | Complete |
| 10 | Setup and script workflow documented for handoff | Stage 9 | Complete |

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
- [x] Preserve separate plain Python scripts, `scripts/ingest.py` and `scripts/ask.py`, without application CLI arguments.
- [x] Document project structure, data schemas, retrieval flow, and evaluation approach.
- [x] Create this staged implementation checklist.
- [x] Document shared standard RAG and Graph RAG ingestion, document categories, and combined queries in [mode definitions](retrieval-modes.md).

**Completion criterion:** agreed requirements and future implementation tasks are discoverable from the README. Planning completion does not imply that provider compatibility or application behavior has been tested.

References: [architecture](architecture.md), [project structure](project-structure.md).

## Stage 1 — uv project and settings

### Tasks

- [x] Select a compatible Python version; start compatibility investigation with Python 3.11.
- [x] Create `pyproject.toml` for the `src/graph_rag` package and explicit dependency groups.
- [x] Select narrow Docling, LlamaIndex, Elasticsearch, DeepSeek, and Bailian integrations; avoid unnecessary local embedding dependencies.
- [x] Resolve dependencies with uv and retain the working `uv.lock`.
- [x] Create package initialization files and shared typed configuration.
- [x] Define source paths, chunk settings, retrieval limits, provider timeouts, retries, and concurrency in Python settings.
- [x] Define independent `file_type`, business `document_type`, and `ingestion_mode`; resolve per-source override, category rule, then `rag_only` default.
- [x] Define `rag`, `graph_rag`, and `combined` query modes plus optional source/category/format filters as Python settings.
- [x] Plan `.env.example` with placeholders for DeepSeek credentials, `DASHSCOPE_API_KEY`, Bailian endpoint/model/dimensions, and Elasticsearch settings.
- [x] Keep real values in process environment variables or a local ignored `.env`; the user will provide keys later.
- [x] Add ignore rules for `.env`, `.venv`, private documents, provider caches, intermediate text, and generated sensitive artifacts.
- [x] Confirm the IDE can use the uv-managed interpreter and import the package from scripts in `scripts/` without runtime path mutation.

**Deliverables:** project/dependency metadata, package skeleton, configuration contracts, and safe example environment settings.

**Completion criterion:** package imports work in the selected environment; missing required settings produce readable errors; no real secret is committed or printed. No application CLI or argument parser is introduced.

Verification evidence: see [Stage 1 setup](stage-1-setup.md) for the installed environment, selected dependency versions, and local checks. Live provider and server checks remain Stage 2 tasks.

## Stage 2 — Infrastructure and provider compatibility

### Elasticsearch tasks

- [x] Decide whether to connect to an existing cluster or supply an optional local development `compose.yaml`.
- [x] Pin compatible Elasticsearch server, Python client, and LlamaIndex integration versions.
- [x] Verify endpoint, authentication, TLS settings where applicable, and required index/alias permissions.
- [x] Inspect ElasticsearchStore field layout, node ID preservation, metadata serialization, and vector query behavior.
- [x] Confirm the keyword analyzer strategy for the corpus languages without assuming undeclared server plugins.

### Bailian tasks

- [x] Confirm the account region and its matching API endpoint; the console URL is not the API URL.
- [x] Verify whether `text-embedding-v4` and 1024 dimensions are supported in that region; replace the candidates if needed.
- [x] Select one adapter/transport and confirm it supports region routing, model settings, dimensions, and query/document roles.
- [x] After the key is supplied, validate one document request and one question request.
- [x] Verify actual vector length, finite numeric values, input ordering in batches, and supported text/token limits.
- [x] Establish a compatible tokenizer or conservatively validated size estimator for chunking.
- [x] Record normalization behavior and any model-specific role controls. Do not apply E5 prefixes by assumption.

### DeepSeek tasks

- [x] Confirm the current account-supported model and maintained provider adapter.
- [x] After the key is supplied, verify a small chat completion and the chosen structured-output mode.
- [x] Verify schema validation independently of whether the provider returns valid JSON.
- [x] Record request limits, timeouts, usage fields, and retryable versus permanent errors for both providers.
- [x] Confirm that provider clients use their own endpoint and key and cannot accidentally share credentials.
- [x] Validate providers conditionally: standard-only ingestion needs Bailian/Elasticsearch but no DeepSeek configuration; generated answers still need DeepSeek.

**Deliverables:** recorded version matrix, validated provider settings, and small opt-in compatibility checks.

**Completion criterion:** Elasticsearch writes/searches work and both providers pass minimal requests with validated response contracts. Until keys are supplied, mark live checks pending rather than passed.

References: [DeepSeek](deepseek.md), [Bailian embeddings](bailian-embeddings.md).

Verification evidence: see [Stage 2 compatibility](stage-2-compatibility.md). Elasticsearch 8.19.3, Bailian native roles/1024-dimensional vectors, and DeepSeek Flash chat/JSON all passed live synthetic checks. Remote authenticated/TLS Elasticsearch and maximum-length stress tests were not part of the local development scope.

## Stage 3 — Source documents, conversion, and chunking

### Tasks

- [x] Assemble a maintenance pilot corpus. The six bundled PDF and DOCX documents are labeled synthetic fixtures.
- [x] Include a standard-only site safety policy PDF, pump manual, procedure, incident report, revised procedure, and similarly named second asset, matching the documented real-world case.
- [x] Label authored examples synthetic; establish their expected facts and source passages.
- [x] Implement source discovery, namespaces, stable relative-path identities, and content hashes.
- [x] Resolve document categories/modes before processing; configure the safety policy as `rag_only` and the maintenance graph fixtures as `graph_rag`, independently of PDF/DOCX format.
- [x] Convert inputs with Docling and record parser settings, warnings, and source provenance.
- [x] Preserve headings and table relationships; inspect at least one long table manually.
- [x] Retain reliable PDF pages and use section references when DOCX pages are unavailable.
- [x] Configure HybridChunker around the validated embedding input contract, initially targeting roughly 400–500 tokens including context.
- [x] Preserve original source-derived body text separately from contextual search/embedding text.
- [x] Generate deterministic chunk identities and LlamaIndex nodes with citation metadata.
- [x] Save inspectable local conversion/chunk artifacts and report unsupported or corrupt sources clearly.
- [x] Limit this pilot to text PDFs and DOCX. OCR validation applies when scanned fixtures are introduced.

**Deliverables:** converted document artifacts, chunk records, source manifest, and reviewed PDF/DOCX examples.

**Completion criterion:** each supported document produces understandable chunks with traceable source locations; stable inputs yield stable keys; oversized inputs cannot silently truncate evidence.

Verification evidence: the cached offline run prepared 25 chunks across six documents. PDF page citations and DOCX heading paths resolved. The 14-row register retained its headers and row values across five chunks. All 47 tests passed. See [Stage 3 preparation](stage-3-preparation.md).

## Stage 4 — Ingestion, Elasticsearch storage, and hybrid baseline

### Tasks

- [x] Define explicit versioned mappings for documents, chunks, entities, and relations using the verified integration layout.
- [x] Create generation-specific staging indices and manifests. Baseline generations may have empty entity/relation indices before graph extraction is added.
- [x] Generate document vectors through Bailian and verify count, dimensions, and correspondence to inputs.
- [x] Cache valid document vectors by input text and the full provider/model/region/dimension/role/preprocessing contract.
- [x] Store chunk vectors and node metadata through LlamaIndex ElasticsearchStore.
- [x] Store category/mode filter fields; ingest each logical source once and share its passages across query modes.
- [x] Verify `rag_only` PDF ingestion makes no extraction calls and succeeds without DeepSeek settings.
- [x] Store document manifests through the Elasticsearch client and wait for indexing visibility before verification.
- [x] Validate source inventory and hashes, record counts, mappings, and citation metadata before publication.
- [x] Implement the initial single-operation read-alias switch; incomplete staging indices must never become the active corpus.
- [x] Resolve concrete generation indices at question start and pin them for the complete request.
- [x] Implement independent BM25 and Bailian-vector retrieval and fuse ranks in Python with reciprocal rank fusion.
- [x] Deduplicate results, respect the final context budget, and provide a minimal cited DeepSeek answer as a baseline.
- [x] Connect ingestion orchestration to `scripts/ingest.py` with Python-configured settings and readable summaries.

**Deliverables:** usable batch ingestion script, searchable published snapshot, hybrid retriever, and baseline answer evidence.

**Completion criterion:** PDF and DOCX evidence can be found through keyword and vector search; repeated ingestion creates no duplicate visible corpus; a failed write does not publish incomplete data. Publication is implemented here and hardened in Stage 8.

The six-document mixed snapshot published 25 chunks. A separate live standard-only PDF passed with one Bailian request and no DeepSeek configuration or requests. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 5 — Evidence-backed knowledge graph

### Tasks

- [x] Define validated entities, relation allowlists, permitted endpoint types, evidence records, and assertion qualifiers.
- [x] Version the extraction prompt and graph schema.
- [x] Extract entities and relations with DeepSeek only for `graph_rag` chunks; mark `rag_only` graph work `not_requested`, not failed.
- [x] Accept empty graph results when no supported assertion exists.
- [x] Validate exact supporting quotes, source chunk references, and relation endpoint types.
- [x] Distinguish observation, suspicion, negation, and causation; temporal sequence must not become a causal assertion.
- [x] Resolve explicit asset IDs and aliases while keeping similarly named components on different assets distinct.
- [x] Deduplicate supported assertions without erasing source versions, contradictory findings, or qualifiers.
- [x] Cache validated extraction results using model, prompt, schema, content, and context identities.
- [x] Persist canonical entities and assertions in Elasticsearch and associate resolved entity IDs with chunks.
- [x] Validate same-generation entity endpoints and evidence references before graph-enabled publication.
- [x] Treat terminal required-source extraction failures as ingestion failures; do not silently publish missing graph work.

**Deliverables:** persisted graph records and a small set of manually reviewed cross-document paths.

**Completion criterion:** every published assertion has valid endpoints and source evidence. At least one reviewed path connects an incident finding to a relevant procedure across documents.

Reference: [data model](data-model.md).

Reviewed 12 published assertions and 11 entities. IR-042 recommends MP-017, and the revision 2 procedure addresses the recorded misalignment. Each assertion resolves to its exact quote. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 6 — Graph-assisted retrieval

### Tasks

- [x] Resolve seed entities using exact question identifiers, scoped aliases, and highly ranked chunk metadata.
- [x] Retain ambiguity rather than merging assets by similar names.
- [x] Implement one-hop traversal with an optional second hop and a visited set.
- [x] Apply seed, per-seed relation, total relation, and final evidence limits.
- [x] Preserve document scope and the pinned generation on every graph/evidence lookup.
- [x] Keep graph evidence limited to eligible graph-enabled sources and apply category/format/source filters throughout traversal and evidence fetching.
- [x] Fetch supporting source chunks for retained relations; reject dangling references.
- [x] Merge baseline and graph evidence, deduplicate chunks, and cap evidence per source.
- [x] Preserve baseline retrieval when no useful graph path exists.
- [x] Record explainable seed/path/evidence diagnostics without logging secrets or full private text by default.

**Deliverables:** bounded graph expansion and combined evidence assembly.

**Completion criterion:** graph traversal terminates on cycles, respects all budgets, and recovers useful reviewed evidence beyond the hybrid baseline without leaking facts between unrelated assets.

Scoped graph traversal and two-hop diagnostics passed. The procedure evidence moved from rank 5 to rank 3 in the incident question. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 7 — Complete question script and grounded answers

### Tasks

- [x] Add a clearly visible editable question value in `scripts/ask.py`.
- [x] Add a visible query-mode setting: ordinary passage RAG, graph-enabled scope, or combined retrieval, with optional document filters.
- [x] Orchestrate generation resolution, hybrid retrieval, graph expansion, evidence assembly, and DeepSeek answering.
- [x] Assign citation labels with source titles, revisions, chunk IDs, and available page/section references.
- [x] Require factual asset claims to cite supplied evidence and separate documented findings from suggested checks.
- [x] Treat source text as evidence, including text that resembles instructions; do not execute document instructions.
- [x] Preserve contradictory evidence and avoid choosing source authority from file timestamps alone.
- [x] Return an explicit insufficient-evidence answer when the corpus cannot establish a fact or cause.
- [x] Validate that citation labels refer to supplied context; separately review whether the text supports the claims.
- [x] Print a readable answer and source list, with diagnostics available through a Python setting.
- [x] Demonstrate the combined P-101 vibration question: cite maintenance checks from graph-enabled sources and inspection prerequisites from the standard-only safety policy, with shared chunks deduplicated.
- [x] Show readable errors for missing ingestion, incompatible embedding settings, and provider failures.

**Deliverables:** complete plain-Python question workflow, cited answers, and reviewed answer examples.

**Completion criterion:** an engineer can edit the question and run the file from the IDE without application arguments; unsupported facts are not invented and all citation labels resolve.

Ran all three modes. The combined answer cited P-101 maintenance evidence and page 1 of the standard-only safety policy. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 8 — Recovery, revisions, and operational hardening

### Tasks

- [x] Add bounded retry/backoff for transient DeepSeek and Bailian failures; fail permanent configuration errors promptly.
- [x] Resume/reuse validated extraction and document-vector cache work after interrupted runs.
- [x] Record request counts, usage where available, retries, latency, and cache hits separately by provider.
- [x] Recheck source hashes before publication to detect documents modified during ingestion.
- [x] Verify complete-generation rebuild behavior for changed, renamed, and deleted sources.
- [x] Preserve all configured categories in complete snapshots; test promotion/downgrade between ingestion modes without stale graph support or duplicate passages.
- [x] Validate every required source and graph reference before the atomic alias update.
- [x] Confirm that readers pinned to an older generation finish consistently during publication.
- [x] Define old-generation retention and explicit cleanup rules; do not remove indices used by in-flight requests.
- [x] Exercise missing keys, wrong regions, unavailable services, invalid extraction, and wrong vector dimensions.
- [x] Keep keyword-only degraded retrieval opt-in and visibly labeled if question embedding fails.
- [x] Redact credentials and avoid sensitive prompt/evidence logging by default.

**Deliverables:** recoverable ingestion, validated update behavior, run reports, and failure/recovery notes.

**Completion criterion:** failed ingestion leaves the previous corpus intact; a successful rebuild removes deleted-source evidence; active questions never mix generations.

The Elasticsearch lifecycle test verified rename, edit, deletion, routing changes, failed publication, and pinned reader consistency. A repeat rebuild reused 25 vectors and 22 extraction results with no provider calls. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 9 — Evaluate the maintenance case

### Tasks

- [x] Prepare approximately 15–20 reviewed questions with required facts, forbidden unsupported claims, and relevant evidence.
- [x] Cover direct lookup, multi-document relationships, identifier aliases, unrelated assets, negation, revisions, and missing answers.
- [x] Cover all three product query modes, mixed-source answers, filter isolation, and standard-only ingestion without DeepSeek.
- [x] Turn the three representative questions in [Goal and real-world case](implementation-plan.md#1-goal-and-real-world-case) into reviewed fixtures: policy lookup, incident-to-procedure relationships, and the combined maintenance/safety answer.
- [x] Compare keyword-only, vector-only, hybrid, and hybrid-plus-graph retrieval on the same corpus generation.
- [x] Use the same answer model/settings and evidence budget; record actual context tokens.
- [x] Measure evidence recall/ranking separately from answer correctness and citation support.
- [x] Review entity resolution and extracted assertions manually on the initial corpus.
- [x] Capture latency, provider usage, cache reuse, and representative graph-path traces.
- [x] Run focused identity, schema, batching, fusion, traversal, publication, and citation tests.
- [x] Keep live provider checks opt-in with small request budgets; ordinary unit tests use synthetic or recorded responses.
- [x] Investigate graph regressions before adding larger models, reranking, or additional infrastructure.
- [x] Record measured results and set numerical quality targets based on the reviewed fixtures.

**Deliverables:** evaluation fixtures, comparison report, focused test results, and reproducible configuration identities.

**Completion criterion:** reviewed graph questions demonstrate useful additional evidence, unrelated-asset and unknown-answer cases behave correctly, and material limitations are documented.

Reference: [validation plan](validation-plan.md).

Evaluated 16 questions and four retrieval methods. Hybrid and combined evidence recall were both 100% at six passages. Combined passed all 16 fixture answer checks. [Maintenance evaluation](maintenance-evaluation.md)

## Stage 10 — Documentation and handoff

### Tasks

- [x] Document uv environment setup, IDE interpreter selection, and supported dependency versions.
- [x] Document Elasticsearch connection/setup and any optional local service definition.
- [x] Explain how to supply DeepSeek and Bailian keys locally without committing them.
- [x] Record the validated Bailian region, API transport, model, dimensions, and limits.
- [x] Explain document placement, supported formats, initial Docling/OCR downloads, and conversion limitations.
- [x] Explain running `scripts/ingest.py`, then editing and running `scripts/ask.py` as normal Python scripts.
- [x] Document source/category ingestion rules and how to query either mode or both within this one project.
- [x] Document source revisions, cache behavior, rebuilds, publication, and failure recovery.
- [x] Include worked examples for all three query modes, showing cited policy passages, an explainable incident-to-procedure graph path, and one combined answer.
- [x] Review setup reproducibility and update README/project-structure documentation to reflect actual implemented files.
- [x] Mark completed tasks using evidence and list remaining limitations without claiming untested work is complete.

**Deliverables:** usable setup and operations documentation plus a reproducible example.

**Completion criterion:** the documented workflow can be followed with the locked environment, configured services, and user-supplied credentials, without requiring an application CLI.

Published setup, configuration, revision, retention, and recovery instructions with worked examples. [Operations guide](operations.md)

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
