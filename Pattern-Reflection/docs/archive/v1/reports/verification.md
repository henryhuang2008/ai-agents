# Verification record

Recorded for the Stage 7–8 handoff on 2026-12-11.

## Automated verification

- 183 offline tests pass, including real LangGraph runs and a real LangChain adapter
  exercised against a fake completion boundary.
- Ruff lint and format checks pass; Pyright reports zero errors.
- All 12 synthetic cases match expected initial route, final status and relevant
  escalation reason. Three initial/final draft comparisons are saved separately.
- Scripted cases do not make model requests. Unknown scripted token usage is not
  replaced by zero. These are conformance checks, not production accuracy figures.
- Setup was checked with uv. Tests cover script entry points, evaluation imports, authority boundaries, dates,
  policy scope, adversarial instructions, retries, failed/rejected drafts, graph
  guards, final-review verification, and state isolation are covered by tests.

Reproduce from the project directory:

```powershell
uv sync --locked
uv run main.py
uv run evaluate.py
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

Sandbox execution used `UV_CACHE_DIR=.uv-cache` and `uv run --locked --offline` for
offline commands. Normal developer commands above use the locked environment.

## Live API check

A real `deepseek-chat` run on the fictional complex-coverage scenario completed with
an answered result: one revision, two reviews, zero retries, roughly 13.3 seconds
wall time and 21,419 provider-reported tokens over four calls. The dedicated smoke
script limited retries to zero, revisions to one, request timeout to 30 seconds,
and output tokens to 2048 per call. It was explicitly run with network access.

See [live-smoke.json](live-smoke.json) for the exact trace and per-attempt metrics.
No credentials, prompts or raw drafts are stored in that report. This verifies
the configured integration on one example; it does not establish answer quality,
general prompt-injection resistance, production suitability or reflection benefit.

## Pending and outside scope

- Human quality assessment is **pending** in
  [evaluation/human-review.json](../evaluation/human-review.json). No person has
  supplied ratings of missed benefits or unsupported promises for the comparisons.
- No representative production ticket set, independent quality benchmark, or
  statistical estimate of reflection benefit has been evaluated.
- `uv.lock` is generated but uncommitted because this folder is not a Git repository.
- Production connectors, persistent human review, actual refunds/messages, a UI,
  vector retrieval, and deployment remain outside the prototype scope.

The [demo guide](../docs/demo.md) reproduces all five routes, a successful revision,
and an exhausted-budget escalation. Documentation and reports distinguish these
remaining limitations from the implemented workflow.

## Package reorganization — 2026-12-13

The checkout is now `Pattern-Reflection`. Source modules are grouped into `core`,
`application`, `rag`, `support`, `workflow`, and `providers`; scripts and tests use
the new import paths. Checkout assets resolve through `core/paths.py` rather than
module-specific directory depths or the current working directory.

After the refactor, all 184 tests pass, Ruff lint/format and Pyright pass, `main.py`
runs successfully, and the synthetic evaluation matches 12/12 cases. The new test
checks fixture loading from another working directory. No new live model calls
were made; the original live and evaluation artifacts were preserved. See
[STRUCTURE.md](../docs/STRUCTURE.md) for the current source map.

## Runtime provider removal — 2026-12-13

The shipped scripted provider and mock/live switch were removed. DeepSeek is the
only application model provider; test doubles are isolated under `tests/fakes.py`.
All 184 tests, Ruff lint/format and Pyright pass. Import and AST checks confirm the
removed application module is unavailable and no application code imports tests.
Missing credentials fail explicitly, while tracking remains deterministic.

Reflective evaluation now uses actual DeepSeek outputs over 11 labeled cases and
two possible draft comparisons. Model-dependent final outcomes are not fixed in
advance. Existing scripted reports remain historical records; no evaluation or
smoke API requests were made for this change.
