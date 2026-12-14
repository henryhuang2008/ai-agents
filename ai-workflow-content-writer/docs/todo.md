# AI Content Writer — Implementation TODO

Status: Planning complete; backend implementation has not started.

Created: 2026-12-09

Design reference: [Implementation plan](implementation-plan.md).

This file tracks build work. Leave a task unchecked until its behavior is implemented and verified. Creating this checklist does not mean that any endpoint, skill, provider integration, or worker already exists.

## Requirements that apply to every stage

- Accept any user-supplied keyword, without a topic or industry allowlist.
- Accept a keyword alone, a prompt alone, or both. Preserve explicit input over inferred values.
- Determine article type, intent, research needs, and outline from each request. Do not force a statistics-report structure.
- Keep examples and evaluation fixtures separate from production defaults and prompts.
- Build the Python backend first, with root-level `main.py` exposing the FastAPI application.
- Put reusable editorial reasoning in versioned skills; keep execution, persistence, validation, and provider calls in backend code.
- Accept optional internal links and images as JSON. Do not crawl their URLs, discover sitemaps, or search for images.
- Record research dates automatically. Treat requested freshness as optional.
- Keep article generation, human approval, and publishing separate. Automatic publishing is outside this scope.

## Build order and dependencies

| Build stage | Deliverable | Depends on | Plan milestone |
| --- | --- | --- | --- |
| 01 | Python API foundation | None | 1 |
| 02 | Request contracts, storage, and worker | 01 | 1 |
| 03 | Skill and model runtime | 01–02 | 1 |
| 04 / A | Dynamic brief and intent | 02–03 | 2 |
| 05 / B | Google competitor results | 04 | 2 |
| 06 / C | Extraction and competitor analysis | 05 | 2 |
| 07 / D | Research and evidence library | 06 | 2 |
| 08 / E | Dynamic outline | 07 | 3 |
| 09 / F | Cited first draft and asset placement | 08 | 3 |
| 10 / G | Editing skills and revisions | 09 | 4 |
| 11 / H | Verification, review, and approval | Initial checks with 09; full checks after 10 | 3–4 |
| 12 | Reliability and backend evaluation | Implemented incrementally; validate after 11 | 5 |
| 13 | Frontend | Backend quality and API validated | 6; deferred |

Build stages 04–11 correspond to runtime stages A–H in the implementation plan. Stage 11's basic checks must be available for the first draft; do not wait for every editing skill before validating citations.

## Stage 01 — Python API foundation

Goal: start and inspect the backend before integrating research providers.

### Tasks

- [ ] Create `pyproject.toml` and choose a supported Python version and dependency-management workflow.
- [ ] Add FastAPI, Uvicorn, Pydantic, pydantic-settings, httpx, SQLAlchemy, Alembic, and relevant development dependencies.
- [ ] Create root-level `main.py` exposing `app`; keep business logic outside the entry point.
- [ ] Create the initial `app/` package, route registration, and validated environment settings.
- [ ] Add `.env.example` with safe placeholders and `.gitignore` rules for credentials, local databases, and generated artifacts.
- [ ] Implement `GET /health`; keep provider configuration checks separate from basic API liveness.
- [ ] Enable generated `/docs` and `/openapi.json`.
- [ ] Add structured logs with request/job identifiers and avoid logging credentials.
- [ ] Document API startup with `uvicorn main:app --reload`.

Deliverable: a runnable FastAPI application and documented local setup.

Done when: the API starts from `main:app`, the health endpoint responds, and generated API documentation is accessible without requiring live provider calls.

## Stage 02 — Contracts, persistence, and job execution

Goal: accept work promptly and preserve its state outside an HTTP request.

### Tasks

- [ ] Define `CreateJobRequest` with at least one non-empty `keyword` or `prompt`.
- [ ] Add optional article type, reader goal, search intent, audience, language, geography, word count, tone, freshness preference, and user instructions.
- [ ] Define explicit precedence rules between supplied fields and inferred values; do not silently rewrite conflicting instructions.
- [ ] Add `internal_links` with required `url`/`title` and optional `description`/`anchor_text`.
- [ ] Add `images` with required `image_url`/`alt_text` and optional `caption`/`link_url`/`placement_hint`.
- [ ] Default omitted asset arrays to empty lists and validate their HTTP(S) URL syntax without network requests.
- [ ] Assign stable job-scoped asset IDs such as `L1` and `I1`; preserve the submitted metadata snapshot.
- [ ] Define initial job, stage-attempt, source, evidence, outline, revision, verification, asset, and usage contracts; add tables incrementally as functionality arrives.
- [ ] Configure local SQLite through SQLAlchemy and create the initial Alembic migration.
- [ ] Implement `POST /jobs` returning HTTP 202, a persisted job ID, and a status URL.
- [ ] Implement `GET /jobs/{job_id}` with execution status, current stage, brief, warnings, and actionable errors.
- [ ] Document job-mode defaults; enable `research_only` first and reject `full_article` until it is implemented.
- [ ] Create separate `worker.py` with a single-worker queue-claim loop and saved stage results.
- [ ] Persist the job before a worker can claim it, and prevent duplicate active claims.
- [ ] Define `queued`, `running`, `waiting_for_input`, `succeeded`, `failed`, and `cancelled` states separately from article review status.
- [ ] Return consistent errors for invalid requests, unknown jobs, unsupported modes, and missing provider configuration.
- [ ] Ensure development reloads of the API do not launch duplicate workers.

Deliverable: persisted job submission and polling, with a separate worker.

Done when: keyword-only and prompt-only jobs can be accepted, invalid input is rejected clearly, and saved job state survives an API restart. Unsupported pipeline stages must not be reported as completed.

## Stage 03 — Model adapter and skill runtime

Goal: execute reusable quality instructions with per-job context and validated outputs.

### Tasks

- [ ] Choose one initial model provider after checking current API capabilities, credentials, and structured-output support.
- [ ] Implement a model adapter with timeouts, bounded transient retries, model configuration, and usage reporting.
- [ ] Create a skill loader for repository-owned `skills/<name>/SKILL.md` files.
- [ ] Define skill metadata: name, version, purpose, required inputs, output contract, permitted changes, and protected details.
- [ ] Keep stable instructions separate from dynamic user briefs, competitor findings, evidence, and optional assets.
- [ ] Validate returned JSON with Pydantic and bound attempts to repair malformed outputs.
- [ ] Save skill/model/prompt versions, invocation status, input references, and validated outputs for each run.
- [ ] Treat source excerpts and optional asset metadata as data, not instructions or executable skill definitions.
- [ ] Ensure a skill cannot independently bypass research limits, fetch arbitrary URLs, or change job state.
- [ ] Use explicit context selection and size limits so large research results do not silently truncate critical evidence.

Deliverable: a shared invocation path for planning, editing, and review skills.

Done when: the same skill version accepts different topic briefs, returns validated results, and reports malformed output or provider failures explicitly.

## Stage 04 / A — Interpret the brief and search intent

Inputs: user keyword and/or prompt, optional fields, workspace defaults, and optional editorial assets.

Output: a saved `ArticleBrief` containing keyword, article type, intent, audience, reader goal, target length, constraints, assumptions, and provenance of inferred values.

### Tasks

- [ ] Create `skills/brief-and-intent/SKILL.md` with a general editorial role.
- [ ] Preserve the supplied keyword; infer a keyword only for prompt-only requests.
- [ ] Infer unspecified article type and audience without forcing a topic-specific template.
- [ ] Allow free-form article-type instructions; example types are not a closed enum of supported topics.
- [ ] For keyword-only input, begin with an informational assumption that can be refined after competitor analysis.
- [ ] Give explicit article requirements priority over competitor format and inferred search intent.
- [ ] Record target word count/tolerance and document configurable defaults when omitted.
- [ ] Record the research-start timestamp automatically; preserve source-specific timestamps later.
- [ ] Preserve optional first-party material and writing examples as user-provided context, with their origin recorded.
- [ ] Define a clarification payload and a resume contract for materially conflicting instructions; persist `waiting_for_input` rather than guessing.

Done when: unrelated keyword-only and prompt-only requests produce appropriate briefs without inherited example topics, fixed statistical sections, or unnecessary required fields.

## Stage 05 / B — Retrieve Google competitors

Inputs: the actual keyword, search location, language, and search configuration.

Outputs: a ranked `SearchSnapshot` and `SearchResult` records.

### Tasks

- [ ] Compare DataForSEO and SerpAPI for current capabilities, credentials, cost, and required search parameters; integrate one provider first.
- [ ] Build the primary query from the job's actual keyword, without a fixed industry phrase or article-type suffix.
- [ ] Retrieve the first 10 organic results returned for the configured query, or record a partial-results warning.
- [ ] Save provider, query, location, language, retrieval time, rank, title, URL, and snippet.
- [ ] Keep advertisements and other result types separate from the requested organic results.
- [ ] Preserve original ranks even when several pages share a domain or extraction fails later.
- [ ] Distinguish ranked-result count, unique-domain count, and successfully extracted-page count.
- [ ] Do not describe Tavily results as Google's ranked top 10.

Done when: the saved snapshot accurately represents the configured Google response and can be inspected independently of extraction success.

## Stage 06 / C — Extract and analyse competitor pages

Inputs: ranked Google results and the current brief.

Outputs: saved source snapshots, extraction outcomes, competitor findings, and supporting-source candidates.

### Tasks

- [ ] Evaluate Tavily Extract and Firecrawl and implement one extraction adapter initially.
- [ ] Add public HTTP(S) destination restrictions, redirect checks, request timeouts, and bounded extraction concurrency.
- [ ] Save content snapshots, retrieval times, publisher information, and available publication/update dates.
- [ ] Record inaccessible, empty, unsupported, and partially extracted pages individually; continue when useful research remains possible.
- [ ] Analyse headings, reader questions, audience, intent, article format, factual claims, and cited sources.
- [ ] Identify useful coverage gaps and opportunities for original explanation without copying competitor wording.
- [ ] Refine inferred intent or format while preserving explicit user requirements.
- [ ] Keep unextractable ranked pages in the original search snapshot; label any additional research sources separately.

Done when: each ranked page has an inspectable outcome, and competitor findings reflect accessible content with limitations disclosed.

## Stage 07 / D — Build the evidence library

Inputs: brief, extracted content, supporting-source candidates, and identified coverage gaps.

Outputs: assessed `EvidenceRecord` objects, source relationships, and an evidence-gap report.

### Tasks

- [ ] Integrate Tavily for targeted research discovery and follow-up queries derived from the current job.
- [ ] Follow citations toward original sources and retrieve support beyond search snippets.
- [ ] Match source selection to the claim type, such as procedures, definitions, specifications, observations, or statistics.
- [ ] Require evidence ID, claim, supporting excerpt, source reference, evidence kind, and assessment.
- [ ] Preserve conditional details such as units, dates, population, geography, prerequisites, product versions, and forecast status when applicable.
- [ ] Allow genuinely inapplicable fields to be null; flag essential missing context instead of inventing it.
- [ ] Assign `candidate`, `usable`, `needs_review`, or `rejected` and save the assessment reason and method.
- [ ] Record original-source relationships and deduplicate repeated underlying studies or claims.
- [ ] Preserve incompatible or conflicting claims with their definitions and limitations.
- [ ] Apply optional freshness preferences to underlying information, not just page update dates.
- [ ] Keep user-provided notes and asset descriptions distinct from independently assessed research evidence.
- [ ] Enforce configurable query, extraction, research-round, and spend limits.
- [ ] Implement `GET /jobs/{job_id}/research` with results, sources, evidence, and unresolved gaps.
- [ ] Complete `research_only` jobs after evidence collection and expose article results as unavailable.

Done when: a reviewer can trace each usable claim to a source excerpt, inspect provenance and limitations, and identify why additional research stopped.

Checkpoint: manually assess research quality across different topics before investing in full article generation.

## Stage 08 / E — Build a dynamic outline

Inputs: current brief, competitor findings, usable evidence, optional editorial assets, and the outline output schema.

Output: `ArticleOutline` with title, angle/original contribution, sections, purposes, planned points, word budgets, evidence IDs, and evidence gaps.

### Tasks

- [ ] Create `skills/outline-planner/SKILL.md` using a topic-neutral content-editor role.
- [ ] Pass all topic, article-type, audience, and research information as dynamic inputs.
- [ ] Select sections appropriate to the request; avoid a fixed outline shared across unrelated formats.
- [ ] Explain what the article will help readers understand beyond existing coverage, within the available evidence.
- [ ] Assign usable evidence IDs to planned factual points.
- [ ] Allocate section word budgets that total the configured target length.
- [ ] Suggest optional link/image placements only when relevant to a section.
- [ ] Return `ready` or `needs_research` with specific gaps and proposed search queries.
- [ ] Validate IDs and structure in code; reject invented evidence references.
- [ ] Route essential gaps back to Stage D within the research limit; preserve outline attempts and avoid an infinite loop.
- [ ] When research limits are exhausted, surface the unresolved gap for review rather than claiming readiness.

Done when: the outline fits the actual user request, has supported planned claims, and clearly identifies remaining blockers to drafting.

## Stage 09 / F — Generate the first cited draft

Inputs: brief, ready outline, selected evidence, and optional link/image metadata.

Outputs: an immutable first revision, claim/evidence mappings, asset placements, and initial verification results.

### Tasks

- [ ] Enable the `full_article` job mode once the required generation stages are available.
- [ ] Implement a general writer prompt parameterized by keyword, article type, reader goal, audience, outline, and target length.
- [ ] Restrict factual support to supplied evidence; preserve applicable conditions and qualifiers.
- [ ] Require evidence IDs such as `E1`, not model-generated citation URLs.
- [ ] Save structured placements for internal links (`L1`) and images (`I1`) separately from evidence citations.
- [ ] Use descriptive, natural text-link anchors; treat supplied anchor text as an editorial preference.
- [ ] Preserve user-supplied image alt text; handle optional captions and clickable-image destinations.
- [ ] Skip irrelevant assets and return metadata warnings without fetching their URLs.
- [ ] Save the original revision, parent relationship where applicable, model/prompt versions, and source/evidence references.
- [ ] Add basic citation resolution, schema, word-count, and claim-support checks immediately.
- [ ] Implement `GET /jobs/{job_id}/article` and distinguish unavailable results from nonexistent jobs.
- [ ] Implement `GET /jobs/{job_id}/export` for Markdown, source references, ordinary images, and linked images.
- [ ] Resolve every exported URL from saved source or editorial-asset records; reject unknown IDs or invented destinations.

Done when: an API request produces a draft matching the topic and requested format, with inspectable support and optional assets rendered from supplied metadata.

## Stage 10 / G — Apply quality and editing skills

Inputs: draft revision, brief, evidence, optional brand preferences/examples, and asset metadata.

Outputs: immutable edited revisions and change logs.

### Tasks

- [ ] Create `skills/evidence-editor/SKILL.md` for factual support, scope, comparisons, and missing context.
- [ ] Add conditional article-type guidance: quantitative checks for statistics, prerequisites/steps for guides, and consistent criteria for comparisons where applicable.
- [ ] Create `skills/brand-voice-editor/SKILL.md` for clarity, tone, flow, examples, and repetition.
- [ ] Create `skills/seo-editor/SKILL.md` for useful headings, natural keyword use, and supplied asset placement.
- [ ] Run evidence, brand voice, and SEO passes in sequence with the same current-job context.
- [ ] Validate each skill's revised text, change summary, and flagged issues before saving a new revision.
- [ ] Preserve factual meaning, evidence IDs, link/image references, and user-supplied alt text.
- [ ] Route genuinely new factual claims through evidence assessment; do not let an editing pass introduce unsupported claims.
- [ ] Keep the original draft and every successful revision available for comparison.
- [ ] Implement `GET /jobs/{job_id}/revisions` with parent revision and skill/model/prompt versions.
- [ ] Send the edited revision to Stage H; do not equate successful editing with factual correctness or approval.

Done when: edits are attributable to a skill version, revisions are inspectable, and factual changes trigger verification rather than being silently accepted.

## Stage 11 / H — Verify, review, and approve

Inputs: a specific draft or edited revision, its brief, evidence, sources, and editorial-asset snapshot.

Outputs: a revision-specific `VerificationReport`, editorial findings, and a separate human-review state.

### Mechanical checks

- [ ] Validate output schemas, required sections, and word-count tolerance.
- [ ] Resolve every evidence and editorial-asset ID against that job's saved records.
- [ ] Validate citation and asset URLs against saved destinations, without fetching editorial-asset URLs.
- [ ] Check image alt text and identify duplicate or unresolved asset placements.

### Editorial and factual review

- [ ] Create `skills/editorial-reviewer/SKILL.md` for an independent review pass using the current article requirements.
- [ ] Identify unsupported factual claims and mismatches in meaning, scope, conditions, dates, values, and qualifiers.
- [ ] Check whether conclusions follow from evidence and conflicting findings are explained.
- [ ] Review reader usefulness, completeness, title accuracy, repetition, and fit to search intent.
- [ ] Check for inherited example-topic text, irrelevant sections, or forced statistical coverage.
- [ ] Assess link/asset placement using supplied metadata; disclose that image content and destination availability were not checked.
- [ ] Return actionable findings with affected passages, severity, and suggested corrections; do not treat model review as proof.
- [ ] Run checks after drafting and again after editing or repair.
- [ ] Limit repair attempts; save repaired revisions and retain unresolved material issues.
- [ ] Keep execution success, readiness for human review, and human approval as separate states.
- [ ] Implement `POST /jobs/{job_id}/approval` for an explicitly identified revision with review requirements enforced.
- [ ] Ensure a later revision does not inherit approval automatically.

Done when: reviewers can inspect findings and sources for a specific revision, known material issues prevent a clean readiness status, and approval is explicitly tied to the reviewed revision.

## Stage 12 — Reliability, cost controls, and backend evaluation

Goal: make the completed workflow repeatable, resumable, and measurable.

Implement basic safeguards alongside each earlier stage; use this stage to harden and validate the complete workflow.

### Reliability and operations

- [ ] Add bounded provider retries with backoff and distinguish transient from permanent errors.
- [ ] Persist attempts and commit stage completion atomically with its output.
- [ ] Resume interrupted jobs from valid saved outputs and invalidate downstream results when inputs change.
- [ ] Implement `POST /jobs/{job_id}/retry` for eligible failures without overlapping active attempts.
- [ ] Add interrupted-worker recovery and prevent stale workers from overwriting newer results.
- [ ] Add per-provider concurrency limits, timeouts, and configurable research/repair budgets.
- [ ] Track calls, tokens or credits where available, and estimated per-job cost; label estimates when billing is unavailable.
- [ ] Cache with input/version keys and timestamps; preserve the original retrieval time of reused content.
- [ ] Check spend limits before extra work and surface budget-exhausted gaps explicitly.
- [ ] Use PostgreSQL and verify claim coordination before enabling concurrent production workers.
- [ ] Document setup, provider configuration, supported modes, errors, and recovery steps.

### Meaningful evaluation

- [ ] Build saved fixtures spanning different topics and article types, including sparse and conflicting evidence.
- [ ] Verify keyword-only, prompt-only, explicit article-type, and optional-asset requests.
- [ ] Check that the primary search uses the supplied keyword and explicit format instructions override inferred intent.
- [ ] Verify isolation between jobs and absence of inherited example-topic text or fixed statistical sections.
- [ ] Exercise inaccessible pages, partial results, malformed model output, invented IDs, changed qualifiers, and unsupported new claims.
- [ ] Verify omitted asset arrays do not block generation and supplied asset URLs trigger no automatic fetches.
- [ ] Verify non-statistical evidence works without fabricated numeric fields.
- [ ] Exercise worker interruption, retry, resumability, duplicate attempts, and revision-specific approval.
- [ ] Run live research on at least five varied topics and manually assess source quality and article usefulness.
- [ ] Record citation correctness, evidence support, human editing effort, latency, completion rate, and estimated cost.
- [ ] Set practical latency/cost targets from measurements and record unresolved limitations before bulk use.

Done when: the backend meets the implementation plan's release criteria, recovery behavior is demonstrated, and measured quality/cost results are documented.

## Stage 13 — Frontend and later work

Deferred until the backend API and generated articles are validated.

- [ ] Select a frontend framework as a separate client of the existing API.
- [ ] Add keyword/prompt input and optional JSON fields without requiring assets or detailed settings.
- [ ] Display the interpreted brief, assumptions, clarification requests, and job progress.
- [ ] Present article revisions alongside evidence, source limitations, and review findings.
- [ ] Support explicit revision approval and Markdown export.
- [ ] Evaluate later additions separately: batch generation, CMS integration, scheduled refreshes, publishing, and non-article formats.

Done when: users can complete the validated backend workflow through the interface without duplicating its research or quality logic in the frontend.

## First implementation checkpoint

Start with Stage 01, then Stage 02. The first reviewable result is a running `main.py` API that accepts dynamic keyword/prompt requests, persists jobs, and exposes their status. Research and generation follow in the order above.
