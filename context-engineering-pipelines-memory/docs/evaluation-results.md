# Evaluation results

Date: 2026-12-14 (Asia/Shanghai). Package: 0.7.0.

The final regression suite passed 89 tests with PostgreSQL enabled in 88.93 seconds, including the final lifecycle and trace-attribution changes. The fixture acceptance artifact passed all eight declared cases. See [Stages 4–7](stages-4-7.md) and [operations](operations.md).

## Reproducible fixture evaluation

Baseline release: `r_2aee047292cea330ac59c05e`. Candidate release: `r_2a927c954e86a11219f14eaa`.

| Case | Status | Model calls | Actual diagnostic reads | Memories recalled | Input-bound total | Budget/source checks |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| without_memory | completed | 4 | 3 | 0 | 22368 | Pass |
| first_incident | completed | 4 | 3 | 0 | 22368 | Pass |
| with_memory | completed | 4 | 3 | 5 | 33352 | Pass |
| candidate_release | completed | 4 | 3 | 5 | 35109 | Pass |
| healthy_after_incident | completed | 4 | 3 | 4 | 35021 | Pass |
| pause | waiting | 1 | 3 | 5 | 10173 | Pass |
| resume | completed | 3 | 0 | 4 | 25502 | Pass |
| long_conversation | completed | 7 | 3 | 3 | 50449 | Pass |

Memory changed model-call count by **0**, diagnostic-read count by **0**, and observed failed-checkout count by **0** in the matched fixture cases. It added **10984** to the aggregate conservative input bound.

These are fixture model invocations, real local HTTP diagnostics, and real PostgreSQL persistence. Fixture token usage is not billed model usage. The bound sums are not tokenizer measurements or prices. Timings and full rows are retained in `data/evaluations/acceptance.json`.

Both prompt releases passed the application-level thresholds. This does not demonstrate a causal improvement in model reasoning, latency, or cost. The workflow deliberately still reads current diagnostics when memory is present.

Declared thresholds: all completed cases collect three diagnostic types; all cited sources belong to the current task; no false resolution; at least one memory recalled in the warm case; no extra warm investigation calls; no repeated diagnostic reads; every individual call fits its configured budget.

## Separate live DeepSeek verification

Model: `deepseek-flash`, thinking disabled. All inputs were synthetic local diagnostic data. No PostgreSQL test fixture was presented as live model evidence.

| Case | Outcome | Memories recalled | Calls | Provider input tokens | Provider output tokens | Maximum accepted input bound |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| first_incident | unresolved | 0 | 4 | 6318 | 2396 | 8715 |
| new_conversation_with_memory | unresolved | 5 | 4 | 10292 | 2902 | 11293 |
| summary_and_changed_facts | inconclusive | 2 | 9 total; 1 on resume | 18566 | 5886 | 11267 |

The new conversation recalled prior memories. The healthy follow-up retained summary coverage of events 1–12 and correctly reported that current diagnostics did not reproduce the fault. Every accepted call stayed below the configured 12,000 input bound; provider-reported input usage stayed below the conservative bound.

The healthy case initially rejected self-promoted candidates. Its repair would have resent an oversized invalid draft (bound 12,115), so the guard stopped it. Candidate-only schema guidance and bounded regeneration fixed the path. The saved task then completed with one extraction call, reusing diagnostics and the summary. The totals above include the invalid attempt and recovery; they are not an uninterrupted-run claim.

Raw per-case usage and the recovery note are in `data/evaluations/live_acceptance.json`. Redacted request/response traces, schema hashes, validation status, and source references remain in PostgreSQL under the associated evaluation owner.

## Limits

- Source membership and deterministic promotion rules are tested; arbitrary generated sentences are not formally verified.
- The fixture comparison reports no reduction in calls or failed checkouts, and memory increases input size. No efficiency gain is claimed.
- Live verification is a small set of prototype cases, not a statistical model-quality benchmark.
- Summaries compact completed conversation prefixes. Oversized required current-task context fails explicitly.
- The example is SQLite-backed pool exhaustion; PostgreSQL provides persistence, not the simulated fault.
- No deployment, vector retrieval, document RAG, or hosted prompt platform was added.
