# Research agent acceptance record

Verified on 2026-12-12 for version 0.2.0. The implementation is a plain Python Plan-and-Execute research agent. This record distinguishes runtime tests, real model execution over synthetic sources, and actual public-web verification.

## Implemented and checked

- **92 offline tests pass.** The suite isolates environment variables and blocks sockets. It covers role selection and SDK payloads, schema repair/retry admission, dependency validation, task-driven scheduling, multiple actions per task, tool-free analysis, correction feedback, cached observations, review/replanning, explicit supersession, provenance, execution limits, artifact output, and script startup.
- Ruff lint and formatting checks pass. Mypy passes for all 28 application/script modules with the Pydantic plugin and checks inside untyped functions.
- The 0.2.0 wheel builds, includes the frozen research corpus, excludes `.env` and retired graph modules, and loads its resources from an extracted wheel outside the repository.
- LangGraph and LangChain packages are absent from the runtime imports, lockfile, and installed environment. The old graph nodes, support tools, order fixtures, and domain tests have been retired.
- `.env` stayed byte-for-byte unchanged during migration. All new configuration is documented in `.env.example`; DeepSeek remains the default, OpenAI is optional, and role models can differ at the same provider.
- `uv run python main.py` completes a real DeepSeek run with four generated tasks, 25 model attempts, nine tool calls, six task attempts including local retries, and no revision. The synthesis task submits from dependency evidence with no tool call. The output contains accepted task statuses, attempted outputs, source provenance, citations, gaps, and reported usage.

The original pre-migration baseline was 203 passing support-agent tests on Python 3.12.10. That count does not describe research coverage. Old support results remain in the version-one archive.

## Evidence that the plan controls execution

The [three live initial plans](examples/initial-plans.json) have different objectives and dependency structures for comparison, migration, and TLS-guide analysis. They are model outputs, not application task templates. Offline tests also change supplied plans and verify that the runtime dispatches the changed work.

A research task performs multiple source actions before submitting its result. A dependent task can submit an analysis without a tool action; both offline traces and the real main-script run demonstrate this. Accepted results cannot be silently rewritten by the executor.

The [controlled live revision](examples/controlled-replanning.json) starts from a clearly labeled seeded plan whose pending recommendation assumes blanket automatic backups. Actual execution retrieves the current tier-specific policy. Live review/replanning replaces or supersedes the invalid pending work, preserves the successful finding, and completes with one revision. Only the initial plan is seeded; subsequent model calls are real. The [controlled manifest](examples/controlled-manifest.json) and [brief](examples/controlled-brief.md) make the boundaries inspectable.

The runner also retains failed/blocked attempts, rejects stale evidence, validates dependency paths, and stops on bounded tasks, actions, tool/model requests, revisions, runtime, or lack of progress. A writer cannot upgrade an incomplete run to complete. When writing fails, a deterministic partial brief retains accepted evidence.

## Evaluation observations

The [offline report](research-evaluation-offline.json) contains ten completed scripted runs: three goal cases with scripted plans, a fixed baseline, and scripted role assignments, plus one controlled contradiction case. These results establish runtime contracts, not LLM planning quality or actual differences between model prices/speeds.

The [live report](research-evaluation-live.json) contains the following successful observations. All research sources in these rows are synthetic frozen fixtures; the model calls use live DeepSeek. Tokens are provider-reported totals across roles, including retries/repairs where reported.

| Case | Tasks in final plan | Model attempts | Tool calls | Revisions | Reported tokens | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Generated comparison | 4 | 32 | 9 | 0 | 118,239 | 42.77 |
| Generated migration assessment | 3 | 17 | 7 | 0 | 64,942 | 29.11 |
| Generated TLS-guide analysis | 3 | 9 | 1 | 0 | 32,175 | 21.72 |
| Fixed two-task comparison baseline | 2 | 14 | 3 | 0 | 40,846 | 16.81 |
| Controlled live replanning | 4 | 9 | 1 | 1 | 23,940 | 13.55 |

These are single observations with variable generated scope and local retries. The explicit planner used more calls and reported tokens than the simple baseline in the recorded comparison. We have not established better answer quality, reliability rates, or cost savings. The richer comparison used more source collection; equal goals and corpus do not guarantee equal evidence coverage or equivalent judgments. Reported coverage and source counts are provenance/rubric inputs, not an independent semantic score.

The [example main-script brief](examples/research-brief.md) covers operations, data control, and qualitative cost drivers, and gives a conditional recommendation under stated assumptions. It flags absent dollar prices, unavailable benchmarks, unknown at-rest/compliance posture, and unverified compatibility. A spot review found those core dimensions and source references present; this is not independent factual verification. All documents are synthetic, and semantic LLM review can miss overstatement even when citation locations are valid.

Earlier failures and fixes remain visible in [initial observations](research-evaluation-live-initial.json), [review recheck](research-evaluation-live-recheck.json), [pre-catalog-fix observations](research-evaluation-live-before-catalog-fix.json), and the latest report's `previous_attempts`. Failures included fragmentary citations, invalid result references, repeated observations, overly broad tasks, mismatched catalog admission, and invalid revision handling. Focused regressions cover the deterministic fixes; stochastic model quality remains a limitation.

## External verification still pending

| Check | Status and reason |
| --- | --- |
| DeepSeek provider | Passed SDK structured-output smoke check and full research execution |
| OpenAI provider | Offline route/configuration checks pass; live key/model are unconfigured |
| Brave discovery | Adapter and mocked HTTP checks pass; live search key is unconfigured |
| Public-web source retrieval | Mocked fetch/address/redirect checks pass. Live documentation-host preflight resolved to a non-public address and was blocked; live source compatibility remains unverified |
| Actual stronger-planner/faster-executor comparison | Per-role resolution, scripted comparison, and conditional paired live evaluation are implemented. Current planner/executor use the same model; select distinct configured models before measuring quality, latency, usage, and cost |
| Monetary cost | No verified price table configured. Report tokens, not invented dollar estimates |

Public-address checks remain enabled. The project does not bypass network policy to turn an unavailable source into a passing result. Fixture mode is labeled in every brief and does not imply current web research. System DNS resolution and synchronous callbacks cannot be forcibly preempted by the Python deadline check.

## Reproduce the checks

```powershell
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run python scripts/evaluate.py
uv run python main.py
```

The offline evaluation does not contact providers. `main.py` and `scripts/verify_live.py` make real configured model requests. Distinct role assignments enable the optional paired live model comparison; OpenAI and Brave checks require their own configured credentials. Rerunning live evaluation replaces its latest report, so preserve previous evidence when comparing experiments.

The final project structure is in [STRUCTURE.md](STRUCTURE.md). Remaining configuration/access checks are unchecked in [todo.md](todo.md); completed implementation items are backed by the evidence above.


## Agent package reorganization - 2026-12-13

The five role implementations now live under `agent/roles/`, while state and budgets live under `agent/runtime/`. `agent/runner.py` remains the entry point and `agent/prompts.py` keeps shared instructions. All 92 offline tests, Ruff lint/format, mypy, and wheel imports outside the repository pass after the move. Existing live observations above remain the 2026-12-12 evidence; no live requests were needed for this module-path refactor.
