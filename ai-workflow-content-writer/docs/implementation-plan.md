# AI Content Writer — Implementation Plan

Status: Proposed; implementation has not started.

Created: 2026-12-09

Execution checklist: [Detailed stages and TODO](todo.md).

Implementation direction: Python backend first, with a root-level `main.py` entry point. Build and validate the API and workflow before creating a frontend.

Core requirement: support any user-supplied keyword. Determine the topic, article type, research queries, outline, and applicable editing instructions from each request. Documentation examples must never become runtime topic defaults, keyword allowlists, or fixed query suffixes.

## 1. Objective

Build an AI content writer that turns a short user request into a researched, cited article, then improves the draft through reusable editing skills.

Input pattern:

> Write {target_word_count} words about {user_keyword}, following {user_instructions}.

Accept a keyword alone or a fuller prompt. Infer unspecified article requirements from the request and search intent, and record assumptions in the brief.

The first release should produce a reviewable article, supporting evidence, and explicit warnings. Publishing remains a separate action.

The main quality requirement is traceability: a reviewer must be able to follow a factual claim from the article to the evidence that supports it.

## 2. MVP scope

### Included

- Any user-supplied keyword, with one keyword and one article per job.
- Dynamic article types such as explainers, guides, comparisons, and statistics reports. These examples are not a closed list or a requirement to produce statistics content.
- English output initially, with configurable target geography.
- A structured brief derived from the user prompt and workspace defaults.
- Optional user-supplied JSON for internal links and images, without sitemap discovery, website crawling for link suggestions, or image discovery.
- The first 10 Google organic results returned for the configured search location and language, or an explicit partial-results warning.
- Competitor analysis and bounded follow-up research.
- An evidence library with citations and source excerpts.
- An outline and draft tailored to the request, with target length taken from the input or a documented configurable default.
- Versioned editing skills and saved article revisions.
- Verification after drafting and after editing.
- Human review, Markdown export, and a source report.
- Saved job progress, resumable stages, and usage tracking.
- A Python API that can be exercised through generated API documentation, HTTP requests, and automated checks before a frontend exists.

### Deferred

- A custom frontend and review dashboard until the backend workflow is validated.
- Batch article generation, scheduling, and automatic publishing.
- CMS integrations and multi-user collaboration.
- Automatic sitemap indexing, internal-link discovery, image search, generation, downloading, and hosting.
- Multiple languages beyond the initial English output, and non-article formats such as slide decks and video scripts. Different text-article types are included in scope.
- Exhaustive PDF, scanned-document, and chart extraction.
- Custom model training, vector databases, and a general-purpose autonomous agent framework.
- Promises about search rankings or ranking improvements.

## 3. Product flow

1. The client submits a keyword and/or prompt plus optional internal-link/image JSON to the backend API and can inspect the interpreted brief. During backend development, use FastAPI's generated API documentation or HTTP requests as the client.
2. The system searches the supplied keyword in Google and analyses accessible competitor pages, including search intent and article format.
3. The system follows citations and searches for additional supporting research.
4. Evidence is extracted, deduplicated, and assessed for use in the article.
5. The system builds an outline around the available evidence.
6. The writer generates a draft with evidence IDs attached to factual claims.
7. Editing skills improve the draft in a defined sequence.
8. Verification identifies unsupported claims, citation problems, and changes in meaning.
9. The backend exposes the article, sources, revisions, and warnings for human review. A dedicated review interface follows after backend validation.

The workflow should allow a user to inspect intermediate results and retry a failed stage without restarting the whole job.

Long-running work executes outside the HTTP request. Creating a job returns its ID promptly; the client polls for progress and retrieves saved results.

## 4. Workflow stages

### Stage A: Interpret the brief

Convert the request into validated structured data:

- Main keyword, article type, reader goal, and provisional search intent.
- Target word count and permitted tolerance.
- Audience, language, geography, and search location.
- Tone, brand instructions, and required sections.
- An optional freshness preference, defaulting to “prefer the latest available data.”
- Explicit user constraints, including preferred or excluded sources.
- Optional internal-link candidates and image assets supplied directly as JSON.

Use visible defaults where possible. Require clarification when an ambiguity materially changes the research, such as a US-only report versus a global report.

Accept at least one non-empty `keyword` or `prompt`. Preserve an explicitly supplied keyword; infer it from the prompt only when absent. Explicit article instructions take precedence over inferred search intent. For a keyword-only request, start with an informational-article assumption and refine it from competitor findings. Do not append “market statistics report,” impose an industry, or replace the user's keyword with an example. Resolve materially conflicting explicit instructions through clarification.

Record the research date automatically when a research run starts; users do not need to supply it. Preserve per-source retrieval timestamps, including timestamps for reused cached content. Google ranking does not establish how recent the underlying statistics are. Older evidence may be useful when its measurement year is clear; keep publication dates, measurement periods, and forecast horizons separate.

Output: `ArticleBrief`.

#### Optional internal-link and image inputs

Accept `internal_links` and `images` as optional JSON arrays in the create-job request. Omitted arrays default to empty lists, and the workflow skips the corresponding placement work. Do not require a website URL or sitemap and do not fetch these URLs to enrich their metadata or check availability. Google competitor retrieval and research extraction remain separate workflow operations.

Internal-link candidates:

- Required: `url` and `title`.
- Optional: `description` to explain relevance, and `anchor_text` as a preferred text-link label.
- The backend assigns stable IDs such as `L1`; users do not need to supply IDs.
- Use only relevant candidates. A supplied candidate does not mandate placement.

Image assets:

- Required: `image_url` and `alt_text` for editorial images.
- Optional: `caption`, `link_url` for a clickable image, and `placement_hint` describing a suitable section.
- The backend assigns stable IDs such as `I1`.
- Alt text describes the image for accessibility. Anchor text labels a text link; it is not a replacement for image alt text. An optional caption is visible explanatory text below the image.
- For a clickable image, alt text should communicate its content or destination/function as appropriate. The backend must not invent a visual description from the filename or pretend to have inspected an image it has not retrieved.
- Use the supplied metadata to select placement. If the metadata is insufficient or unsuitable, skip the image and return a warning.

Validate JSON structure, required fields, and absolute HTTP(S) URL syntax locally. Return useful field-level validation errors. These checks do not establish that a destination is reachable, that a page belongs to the user's website, or that an image matches its description; no remote availability or visual-content checks are performed in this input path.

### Stage B: Retrieve Google competitors

Use a Google SERP API, initially evaluating DataForSEO and SerpAPI. Select one provider before implementation based on access, supported parameters, response format, and cost.

Build the primary query from the actual user keyword. Generate follow-up queries from the current brief and evidence gaps; never use a hardcoded example keyword or topic-specific suffix.

Save the query, search configuration, retrieval time, rank, title, URL, and snippet for each organic result. Keep the original result order even when a page is inaccessible.

Distinguish the number of ranked results from the number of unique domains and successfully extracted pages. Do not silently replace failed pages and still describe the replacement set as the original top 10.

Tavily supports research discovery; do not assume its search results reproduce Google's rankings.

Output: `SearchSnapshot` and ranked `SearchResult` records.

### Stage C: Extract and analyse competitor content

Evaluate Tavily Extract or Firecrawl for page extraction. Use one initially rather than integrating several interchangeable services.

For each accessible page, identify:

- Main headings, topics, questions, intended audience, search intent, and article format.
- Relevant claims, procedures, examples, comparisons, statistics where applicable, and links to supporting sources.
- Publication and update dates where available.
- Coverage gaps and potential opportunities for useful original synthesis.

Use competitor analysis to inform coverage and structure. Generate original prose and avoid imitating one competitor's wording or outline too closely.

Output: `CompetitorAnalysis`, extracted content, and source candidates.

### Stage D: Collect and assess evidence

Follow competitor citations toward original sources and run targeted follow-up searches with Tavily. Select sources appropriate to the request: original studies and datasets for statistics, official documentation for procedures, authoritative explanations for definitions, and current specifications for comparisons. These examples describe evidence needs, not hardcoded keyword branches.

Extract one structured evidence record per claim. Preserve the original wording alongside normalized fields.

Evidence fields:

| Field | Purpose |
| --- | --- |
| Evidence ID | Stable reference used by writers and editors |
| Claim and supporting excerpt | Explain the finding and preserve its support |
| Evidence kind | Identify a definition, procedure, specification, statistic, observation, or other claim type |
| Value, unit, and qualifier, where applicable | Preserve percentages, currencies, ranges, and approximations |
| Geography, population, or scope, where applicable | Define who or what the finding describes |
| Definitions and conditions, where applicable | Preserve market boundaries, prerequisites, versions, and comparison criteria |
| Measurement period, where applicable | Record when measured activity occurred |
| Publication date, when available | Distinguish publication freshness from underlying information freshness |
| Forecast status and horizon, where applicable | Separate projections from observed results |
| Source ID and URL | Connect the evidence to the retrieved source |
| Original source relationship | Identify repeated claims originating in one study |
| Assessment and warnings | State whether the evidence is usable and why |

Require the stable ID, claim, supporting excerpt, source reference, evidence kind, and assessment. Conditional fields may be null or omitted when genuinely inapplicable. Do not fabricate numerical or market-specific fields for a non-statistical claim. Missing context essential to interpreting a claim must produce a review issue.

Assessment rules:

- Treat search snippets as discovery leads, not sufficient support.
- Count articles repeating one underlying study or source as one evidence origin.
- Preserve conflicting estimates with their definitions; do not automatically average them.
- Flag missing context, inaccessible sources, and uncertain source lineage.
- Retain an accessible secondary source when necessary, with its limitations disclosed.
- Treat automatic assessment as a fallible check, not a guarantee of truth.

Use evidence states such as `candidate`, `usable`, `needs_review`, and `rejected`. Record whether an assessment was made by code, a model, or a human.

Output: `EvidenceRecord` collection and an evidence-gap report.

### Stage E: Build the outline

Create a section outline using the dynamic brief, competitor findings, and usable evidence. Assign evidence IDs and an approximate word budget to each section. Choose sections appropriate to the keyword, reader goal, and article type; do not force market size, adoption, forecasts, or any fixed section set onto unrelated topics.

Use a topic-neutral system prompt with per-job data supplied separately:

```text
You are an experienced content editor planning a researched article.

Create an original outline tailored to the supplied keyword, article type,
reader goal, audience, search intent, instructions, and target word count.
Use competitor findings to identify reader expectations and coverage gaps.
Plan factual claims using only usable evidence and valid evidence IDs.
Choose sections that fit this assignment; do not impose a fixed topic,
industry, or article format. Flag essential evidence gaps instead of
inventing support. Return the required structured outline.
```

Dynamic inputs:

```text
ARTICLE BRIEF: {article_brief_json}
COMPETITOR FINDINGS: {competitor_analysis_json}
USABLE EVIDENCE: {evidence_records_json}
OPTIONAL EDITORIAL ASSETS: {editorial_assets_json}
OUTPUT CONTRACT: {article_outline_schema_json}
```

Keep versioned templates separate from request data. Reusable article-type guidance may refine the instructions without restricting supported keywords.

When supplied metadata is relevant, suggest optional section placements for internal-link IDs and image IDs. Do not create unnecessary sections just to fit these assets.

If an essential section lacks support, perform a bounded research pass, narrow the section, or flag the gap. Do not instruct the writer to fill gaps with plausible facts, procedures, comparisons, or statistics.

Output: `ArticleOutline`.

### Stage F: Write the first draft

Give the writer the brief, outline, selected evidence records, and any user-supplied internal-link/image metadata. Keep raw research responses out of the writing context unless needed to interpret a source.

Core instructions:

> Write to the supplied keyword, article type, reader goal, brief, and outline. Support factual claims with the provided evidence IDs. Preserve applicable definitions, prerequisites, versions, dates, units, geography, populations, qualifiers, and forecast labels. Do not invent facts, quotations, or source URLs. Flag evidence gaps. Explain the findings in original prose.

Use citations such as `[E12]`. Resolve them into source links in application code, rather than allowing the model to construct URLs.

Keep research evidence, internal-link candidates, and image assets in separate ID namespaces. Require structured placement records referencing `L1` or `I1`, rather than model-generated URLs. Render selected text links and images from the saved input metadata. Support ordinary Markdown images and linked images in export; a linked image has both an image source and a destination URL. Never treat an internal-link description or image caption as verified factual evidence merely because the user supplied it.

Internal links should have natural, descriptive anchor text. A supplied `anchor_text` is a preference, and the writer may adjust it to fit the sentence while preserving its meaning. Avoid forced links, duplicate placements, and invented assets. No minimum number of links or images is required.

Output: an immutable first `ArticleRevision` and claim-to-evidence mappings.

### Stage G: Apply editing skills

Run reusable quality skills with the current job's brief and evidence. Select applicable specialist guidance by article requirements, not by a hardcoded keyword. Initial editing order:

1. Evidence editor: flag unsupported claims, misleading comparisons, and missing context across article types. Apply statistics-specific checks only when applicable.
2. Brand voice editor: improve clarity, flow, tone, and repetition using the supplied audience and optional writing examples.
3. SEO editor: refine the title, headings, introduction, natural use of the actual user keyword, and relevant placement of supplied links and images.

After these editing passes, Stage H invokes the independent editorial reviewer to assess reader usefulness, completeness, repetition, title accuracy, and fit to the brief. The reviewer returns findings without silently rewriting the article; any repair creates a new revision and is verified again.

A skill is a versioned instruction package loaded by the application. A Markdown file does not execute automatically in the deployed product.

Each skill should define:

- Name, version, purpose, and required inputs.
- Permitted changes and protected factual details.
- Examples of acceptable and unacceptable edits.
- Structured output: revised text, change summary, and flagged issues.

Skills must preserve evidence IDs and factual meaning. New factual claims require supporting evidence and another verification pass.

Preserve valid link/image references and user-supplied alt text. Flag inadequate metadata for review instead of guessing what an image depicts. Optional images and links must not delay the research pipeline by triggering discovery or crawling.

Save each output as a new revision, with its parent revision, skill version, model, and prompt version. Keep the original draft available for comparison.

Output: edited revisions and change logs.

#### Quality responsibilities implemented as skills

The following quality improvements belong in versioned, topic-neutral skills rather than topic-specific application code:

| Skill | Inputs and output | Pipeline placement |
| --- | --- | --- |
| Brief and intent | Infer audience, reader goal, and article type; record assumptions without overriding explicit instructions | Stage A, refined after competitor analysis |
| Outline and original contribution | Propose an evidence-backed structure and explain what the article adds for the reader | Stage E |
| Evidence editor | Review claim support, definitions, comparisons, and applicable numerical details | Stage G |
| Brand voice editor | Apply user preferences and optional approved writing examples | Stage G |
| SEO and asset placement | Improve headings, keyword use, and supplied link/image placement | Stage G |
| Independent editorial reviewer | Return actionable quality findings using criteria appropriate to the article type | Stage H, after editing |

Optional first-party information may be passed to these skills when supplied, with provenance preserved. Treat it as user-provided material, not automatically verified research. Never invent firsthand experience or an expert endorsement.

The backend loads skill files, supplies per-job context, validates structured outputs, and saves versions and results. Skills can recommend research or repairs; the backend enforces execution limits and performs provider calls. Input validation, persistence, job execution, citation-ID resolution, URL restrictions, and mechanical checks remain application responsibilities. A skill's review does not replace those checks or establish factual truth by itself.

### Stage H: Verify and prepare for review

Run checks after the first draft and again after editing.

Mechanical checks:

- Citation IDs resolve to saved evidence and source records.
- Research citation URLs come from saved source records.
- Internal-link and image references resolve to saved user inputs, including any clickable-image destinations.
- Selected images have alt text, and duplicate or unresolved asset references are flagged.
- Word count falls within the configured tolerance.
- Required sections and output fields are present.
- Output validates against its schema.

Model-assisted checks:

- Factual claims have appropriate supporting evidence.
- Claims match the evidence's meaning, scope, values, and qualifiers.
- Applicable definitions, prerequisites, versions, dates, units, geography, populations, and forecast labels remain accurate.
- Conflicting estimates are explained rather than presented as one consistent series.
- Editing has not introduced unsupported claims or stronger conclusions.
- The article addresses the actual user keyword, reader goal, and requested format without unrelated example-topic content or forced statistical sections.
- Internal-link anchor text and asset placement fit the surrounding section based on supplied metadata. Image content and remote destination availability remain unchecked in this workflow.

Allow at most a configured number of repair attempts. Unresolved material issues must remain visible and prevent a clean readiness status. Repair failure must not be hidden by marking the article complete.

Output: `VerificationReport` with claim-level issues and review status.

## 5. Proposed architecture

Start with a Python backend using FastAPI. The root-level `main.py` creates the application, registers routes, and exposes the ASGI application as `app`. Keep research, writing, editing, and provider logic in importable modules rather than growing `main.py` into the entire application.

Use a separate Python worker process for the pipeline. Persist the job before returning its ID, and have the worker claim queued jobs and save stage results. Begin with one worker; multi-worker coordination is a later hardening task. Do not rely on an in-memory task alone for jobs that must survive API restarts.

| Component | Proposed choice | Reason |
| --- | --- | --- |
| Language | Python | Implement the backend and research workflow first |
| Backend entry point | Root-level `main.py` | Expose the FastAPI application as `main:app` |
| API framework | FastAPI with Uvicorn | Serve validated endpoints and generated API documentation |
| Validation and settings | Pydantic and pydantic-settings | Validate requests, evidence, model outputs, and environment configuration |
| HTTP client | httpx | Apply async provider requests and explicit timeouts |
| Persistence | SQLAlchemy with SQLite for local development; PostgreSQL before concurrent production workers | Store research, revisions, job state, and usage |
| Schema migrations | Alembic | Version database changes as the data model evolves |
| Job execution | Separate Python worker with persisted jobs and stage outputs | Keep requests short and support resumable work |
| Google search | DataForSEO or SerpAPI; choose one | Retrieve configured Google organic results |
| Research discovery | Tavily | Find supporting research and fill evidence gaps |
| Extraction | Tavily Extract or Firecrawl; choose one | Retrieve page content for analysis |
| Model integration | One provider behind an adapter | Keep model selection configurable |
| Skill storage | Versioned repository files | Make editing behavior reviewable and repeatable |
| Verification tools | pytest and HTTP API checks | Exercise meaningful workflow and API failure cases |
| Frontend | Deferred; framework undecided | Validate backend quality before investing in a dashboard |

Provider choices are proposals. Verify current API capabilities, limits, pricing, and account access before implementing integrations.

A vector database is unnecessary for the initial per-article evidence library. Add one only if later retrieval requirements justify it.

### Initial API contract

These endpoints are planned, not implemented. Add them incrementally alongside the relevant milestone.

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Check that the backend is running |
| `POST /jobs` | Validate a request, persist a job, and return HTTP 202 with its ID and status URL |
| `GET /jobs/{job_id}` | Read the interpreted brief, execution status, current stage, warnings, and any actionable error |
| `GET /jobs/{job_id}/research` | Inspect ranked competitors, sources, evidence, and research gaps |
| `GET /jobs/{job_id}/article` | Retrieve the current article revision, citations, and verification report |
| `GET /jobs/{job_id}/revisions` | Inspect original and edited revisions with their change logs |
| `GET /jobs/{job_id}/export` | Download the article as Markdown with a source list |
| `POST /jobs/{job_id}/retry` | Retry an eligible failed job from saved progress without overlapping an active attempt |
| `POST /jobs/{job_id}/approval` | Record human approval of an explicitly identified revision, subject to review requirements |

The create-job request requires at least one non-empty `keyword` or `prompt`; either may be supplied alone. Optional fields include `article_type`, `reader_goal`, `search_intent`, `target_word_count`, `audience`, `geography`, `language`, `freshness_preference`, `internal_links`, and `images`. Explicit fields override inferred values. Accept free-form article-type descriptions rather than restricting requests to statistics reports or a keyword-specific type list. Return validation errors for invalid explicit values rather than silently replacing them.

Minimal keyword-only request pattern:

```json
{
  "keyword": "{user_keyword}"
}
```

Example request with optional editorial assets:

```json
{
  "keyword": "{user_keyword}",
  "prompt": "{user_instructions}",
  "article_type": "{requested_article_type}",
  "internal_links": [
    {
      "url": "https://example.com/related-guide",
      "title": "{related_page_title}",
      "description": "{related_page_description}",
      "anchor_text": "{preferred_anchor_text}"
    }
  ],
  "images": [
    {
      "image_url": "https://example.com/images/article-image.png",
      "alt_text": "{user_supplied_image_description}",
      "caption": "{optional_image_caption}",
      "link_url": "https://example.com/related-guide",
      "placement_hint": "{optional_placement_instruction}"
    }
  ]
}
```

Replace brace-delimited values with actual user input; they are documentation placeholders, not runtime defaults. To request an article without editorial assets, omit both arrays. To include an image without making it clickable, omit its `link_url`. JSON is submitted as structured request data, not as a JSON-encoded string inside the prompt. Example URLs are placeholders, not verified assets.

Support `research_only` and `full_article` job modes. Initially implement `research_only`; add `full_article` when drafting is available. Reject unsupported modes explicitly during early milestones. Never report an article result as available before that stage has completed.

Use generated `/docs` and `/openapi.json` to exercise and document the API during backend development. Start the API with `uvicorn main:app --reload` and the separate worker with `python worker.py` once these entry points are implemented. The API process must not start duplicate workers during development reloads.

## 6. Data model

| Entity | Main responsibility |
| --- | --- |
| Article | User request, structured brief, current revision, and approval state |
| Job | Pipeline status, stage attempts, budget, and error information |
| SearchSnapshot / SearchResult | Ranked search evidence with configuration and timestamps |
| Source | URL, publisher, retrieval status, dates, and content snapshot |
| CompetitorAnalysis | Coverage findings tied to ranked pages |
| EvidenceRecord | Structured claim and its supporting source material |
| ArticleOutline | Section plan, word budgets, and evidence assignments |
| EditorialAsset | User-supplied internal-link or image metadata, stable ID, and job association |
| ArticleRevision | Immutable text, citations, parent revision, and generation metadata |
| VerificationReport | Findings tied to a specific revision |
| UsageEvent | Provider calls, tokens or credits where available, and estimated cost |

Article approval must apply to a specific revision. Editing an approved article creates a new revision that requires review again.

Save the editorial-asset input snapshot with the job and selected placements with each revision. Export uses that revision's saved metadata so later changes cannot silently alter an approved article.

## 7. Execution and operational rules

- Use explicit stages: `brief`, `search`, `extract`, `research`, `outline`, `draft`, `edit`, and `verify`.
- Track execution status separately: `queued`, `running`, `waiting_for_input`, `succeeded`, `failed`, or `cancelled`.
- Track article review status separately from job success. A finished job can still produce an article needing review.
- Persist stage inputs, outputs, configuration, and version information.
- Reuse successful stage outputs when their inputs are unchanged. Invalidate dependent stages when inputs change.
- Make retryable operations idempotent and prevent duplicate workers from committing the same stage twice.
- Retry transient failures with bounded backoff. Surface permanent errors, including invalid credentials and inaccessible sources.
- Apply provider timeouts and separate concurrency limits for search, extraction, and model calls.
- Keep API keys on the server. Treat retrieved text as untrusted source material, not executable workflow instructions.
- Restrict URL fetching to permitted public HTTP(S) destinations and block private-network destinations and redirects.
- Cache research with retrieval timestamps and a freshness policy; do not present cached results as newly retrieved.
- Retain source excerpts and retrieval metadata so reviewers can understand support if a live page changes.

Suggested starting limits, to tune during evaluation:

- 10 ranked competitor results.
- Up to 10 follow-up search queries and 20 additional source extractions per job.
- One evidence-gap research round.
- Up to two repair attempts for a failed verification stage.
- A configurable per-job spend ceiling checked before starting additional provider work.

If a limit is reached, report the remaining evidence gaps instead of continuing indefinitely.

## 8. Planned repository structure

The following structure is a proposal; this plan does not create implementation files.

```text
main.py                 # FastAPI application entry point
worker.py               # Separate pipeline worker entry point
pyproject.toml          # Python dependencies and tool configuration
.env.example            # Environment variable names and safe placeholders
.gitignore              # Exclude credentials, local databases, and generated files
docs/
  implementation-plan.md
app/
  __init__.py
  api/                  # Health, jobs, results, revisions, and export routes
  schemas/              # Pydantic request, response, and model-output contracts
  pipeline/             # Stage orchestration and resume behavior
  providers/            # Search, extraction, and model adapters
  research/             # Source assessment and evidence processing
  writing/              # Outline and draft generation
  editing/              # Skill loading and application
  verification/         # Mechanical and semantic checks
  persistence/          # SQLAlchemy models, sessions, and database operations
  config.py             # Validated environment settings
alembic/                # Database migration scripts
skills/
  brief-and-intent/
    SKILL.md
  outline-planner/
    SKILL.md
  evidence-editor/
    SKILL.md
  brand-voice-editor/
    SKILL.md
  seo-editor/
    SKILL.md
  editorial-reviewer/
    SKILL.md
evals/
  fixtures/             # Saved research examples and known edge cases
  reports/              # Evaluation results
tests/                  # API, evidence, citation, and resume checks
```

Create modules as their functionality is implemented; the initial backend does not need every directory immediately. Any frontend can be added later as a separate client of this API.

## 9. Build milestones

### Milestone 1: Python backend foundation

- Create `main.py`, Python dependency configuration, environment settings, and the FastAPI application.
- Implement `GET /health` and generated API documentation.
- Define the initial request, job-status, search, source, and evidence schemas with Pydantic.
- Accept keyword-only, prompt-only, or combined input without a keyword whitelist or a fixed article type.
- Add a minimal versioned skill loader and structured-output validation for use by later workflow stages.
- Include optional `internal_links` and `images` schemas with empty-list defaults and local validation only.
- Add the database models and initial migration for persisted jobs and stage results.
- Implement create-job and status endpoints, plus a separate worker that can claim queued jobs.
- Define explicit behavior for invalid input, missing jobs, and missing provider configuration.

Acceptance: the API starts through `main:app`; a valid research request returns a persisted job ID; invalid requests return useful errors; job state survives an API restart. Foundation checks must not imply that research or article generation already works.

### Milestone 2: Research workflow

- Select providers and configure server-side credentials.
- Connect the worker to brief interpretation, Google search, extraction, competitor analysis, and evidence collection.
- Load the brief/intent skill with per-job context, and adapt research to the actual keyword and article requirements.
- Implement the `research_only` job mode and research-result endpoint.
- Save Google results, extracted pages, competitor findings, and evidence records.
- Record research timestamps automatically and apply optional freshness preferences.
- Inspect evidence quality manually before adding article generation.

Acceptance: a research job submitted through the API completes with inspectable ranked results and evidence. A reviewer can identify extraction failures and trace each usable statistic to a supporting excerpt and source.

### Milestone 3: First cited article

- Enable `full_article` jobs.
- Generate an evidence-backed outline and draft.
- Load a topic-neutral outline skill and pass the current brief, evidence, competitor findings, and output schema as dynamic inputs.
- Resolve evidence IDs into source links.
- Add mechanical checks and an initial claim-support review.
- Export Markdown, evidence records, and a verification report.
- Expose article results and export through the API.
- Select relevant supplied internal links and images, save their placements, and render them in Markdown export without fetching their URLs.

Acceptance: one request produces an article matching its requested topic, format, and target length, whose factual claims have inspectable support or explicit review issues. Different topics produce appropriate structures without inherited example-topic text. Optional asset inputs are supported without being required; output uses only supplied destinations and metadata.

### Milestone 4: Editing skills and revisions

- Extend the skill loader with editing/review contracts and revision tracking.
- Add the evidence, brand voice, SEO, and independent editorial-review skills, with applicable article-type guidance.
- Save immutable revisions and change logs.
- Re-run verification after editing and flag changes in factual meaning.
- Expose revisions and revision-specific approval through the API.

Acceptance: the user can compare the original and edited article, identify which skill made each revision, and inspect unresolved factual issues.

### Milestone 5: Backend reliability and evaluation

- Harden the existing persisted jobs and stage attempts with interruption recovery and safe retries.
- Add provider backoff, concurrency limits, caching, and spend controls.
- Track provider usage and expose actionable errors.
- Evaluate representative topics and document source quality, cost, completion time, and review effort.
- Move to PostgreSQL and verify job-claim coordination before enabling concurrent production workers.

Acceptance: an interrupted job can resume from saved progress without losing revisions or unnecessarily repeating completed provider work. API-level checks cover status transitions, partial research failures, invalid citations, and retry behavior.

### Milestone 6: Frontend and review interface — deferred until backend validation

- Choose the frontend framework after the backend API and output quality are stable.
- Add prompt input and brief review.
- Show stage progress and failures.
- Display the article beside evidence and verification issues.
- Support revision comparison, regeneration, approval, and export.

Acceptance: a user can create and approve a specific article revision through the frontend, using the existing backend API.

### Later milestones

Consider batch generation, non-article content formats, reusable brand profiles, scheduled refreshes, CMS integration, and publishing only after research quality and cost are understood. Dynamic article types and arbitrary user keywords are already part of the initial scope.

## 10. Evaluation and release criteria

Evaluate at least five varied topics and article types, covering an explainer, a how-to guide, a comparison, a statistics report, and a niche topic with limited evidence. Include conflicting claims, regional requirements, and older or inaccessible sources across the cases. Check keyword-only, prompt-only, and explicit article-type inputs.

Use saved fixtures for repeatable checks and live research runs to assess provider behavior. Tests should cover meaningful failures, such as unresolved citation IDs, duplicate underlying studies, changed qualifiers after editing, and recovery from extraction failure. Verify that supplied editorial assets do not trigger network requests, missing arrays do not block generation, and unknown or altered link/image references cannot introduce new URLs into export.

Check that the submitted keyword drives primary search, explicit article instructions take precedence over inferred intent, and unrelated topics never inherit another job's terminology or fixed statistical sections. Non-statistical evidence must validate without fabricated numeric fields. Reuse the same skill versions across distinct topics to evaluate whether the instructions generalize.

Measure:

- Citation correctness and factual support, assessed by human review.
- Original-source coverage and evidence freshness.
- Unsupported or misleading claims before and after editing.
- Completeness of competitor extraction and evidence-gap reporting.
- Human editing time required to approve the article.
- Job completion rate, latency, provider usage, and estimated cost per article.

Release requirements:

- No unresolved citation references in an article marked ready for approval.
- No known material unsupported claim or misleading statistic in an article marked ready for approval.
- Unavailable sources and unresolved evidence gaps remain visible.
- No hardcoded example keyword, topic, industry, or statistics-report structure appears in runtime defaults or unrelated outputs.
- Original drafts, edited revisions, and verification reports remain inspectable.
- Failed jobs can be retried or resumed with clear status.
- Observed cost and completion time are documented before enabling bulk generation.

Set numerical cost and latency targets after the prototype provides measurements rather than inventing estimates in advance.

## 11. Decisions to confirm during implementation

These decisions do not block the research prototype:

- Initial target audience and search geography.
- Preferred model provider and available API accounts.
- Google SERP and extraction providers after capability checks.
- Brand voice examples and prohibited wording.
- Word-count tolerance and source-freshness preferences.
- Per-article budget and acceptable processing time.
- Hosting environment, worker deployment, and data-retention policy.

The first implementation task is Milestone 1: create the Python backend foundation with `main.py`. Then validate that one API request can produce a useful, traceable evidence library before adding article generation or a frontend.
