# Initial Pilot Interpretation

Date: 2026-12-06  
Artifacts: [Generated report](../results/pilot-2025-v1/report.md), [summary](../results/pilot-2025-v1/summary.json), [final audit](../results/final-audit.json)

The initial frozen matrix is fully accounted for: 600 attempted runs across 10 companies, five questions, four conditions, and three repetitions. There are 596 valid answer records and four retained validation failures. All 610 provider requests, including the calculator smoke test and follow-up requests, have usage recorded. The ledger's conservative peak-rate cost estimate is US$0.2316363 against the US$1 authorization; this is not reconciled to provider billing.

## Held-out numerical results

Each condition has 54 numerical attempts: six test companies, three numerical question families, and three repetitions. The other two question families remain qualitative and are excluded from these denominators.

| Condition | Passes | Numerical pass rate |
| --- | --- | --- |
| A: direct | 32 / 54 | 59.3% |
| B: checklist | 37 / 54 | 68.5% |
| C: tools available | 39 / 54 | 72.2% |
| D: checklist and tools available | 38 / 54 | 70.4% |

The checklist improved the observed standalone baseline by 9.3 percentage points, but added no observed improvement when tools were available: D minus C is -1.9 percentage points. The descriptive company-bootstrap interval for D minus C is approximately -11.1 to +7.4 percentage points. This small pilot does not establish a general reasoning benefit or disadvantage.

## Operational findings

Tool availability is not the same as tool adoption. Eight experiment runs completed a tool-result follow-up, executing 20 calculator functions in total. Most tool-enabled runs answered without executing a tool. The study therefore mainly evaluates the effect of offering tools under these prompts, not mandatory tool execution.

Four attribution runs failed the fixed operational limits:

- `GOOGL-attribution-C-r3` requested 12 tool calls and hit the output-length limit.
- `PG-attribution-C-r1` and `PG-attribution-C-r3` each requested 11 tool calls.
- `NKE-attribution-D-r2` requested 11 tool calls.

The client accepts at most four tool calls in a round and one tool-result round per question. These bounds were in the frozen code, but the four-call bound was not stated explicitly in the model-facing instructions. Retain the failures in the primary attempt denominator. This operational limitation affects interpretation of C versus D and should be addressed in a separately versioned follow-up, not repaired by selectively rerunning failed test cases.

A development example illustrates why a polished explanation is insufficient: `MSFT-reconciliation-A-r1` reported 44,330 million in current adjustments and claimed its reconciliation residual was zero. The source-checked adjustment total is 34,330 million. The stated equation is inconsistent; it was scored as a numerical failure. The same error also appears in one checklist-plus-tools record where the model did not use a tool.

## Reference and evaluation limits

Numerical references were automatically cross-checked against original iXBRL totals and SEC facts from the exact accession. Displayed cash-flow contribution signs were parsed separately from taxonomy signs. P&G's reported-table residual of -1 million in each period was preserved; it is consistent with reporting precision rather than a reason to force the bridge to zero.

No qualified financial reviewer was available. Citation-ID validity and required-ID presence are structural checks, not independent assessment that every claim is supported. Interpretation quality, appropriate abstention, and unsupported-claim judgments remain provisional. Historical filings may be in training data, and the purposive large-company cohort is not representative of the full market.

The current numerical evaluator checks contribution amounts but does not automatically verify the named largest-driver label against the reference. Review that label manually before treating attribution answers as fully correct financial explanations.

## Follow-up choices

- State tool-call limits in the prompt and test a sufficiently large fixed call allowance for attribution tasks.
- Compare optional tool use with a separately defined mandatory-calculation workflow.
- Add expert reference review, semantic citation checks, and largest-driver label verification.
- Expand the company sample and include controlled numerical counterfactuals to probe memorization.
- Add dynamic retrieval/RAG and LangGraph only as a separately evaluated extension.

Do not change the completed experiment's prompts, scoring, or reference records to improve its reported result. Any further paid experiment still shares the existing cumulative US$1 ceiling unless the user changes it.
