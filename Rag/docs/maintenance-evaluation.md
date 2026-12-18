# Maintenance corpus evaluation

The final evaluation used generation `20261214142811-2c045eff59fb`, containing six synthetic sources, 25 chunks, 11 entities, and 12 quoted assertions. Evaluation used Bailian `text-embedding-v4` at 1024 dimensions and DeepSeek `deepseek-flash`.

The [16 question fixture](../evaluation/fixtures/maintenance.json) includes direct policy and table lookup, two-hop maintenance questions, exact and compact asset IDs, asset separation, revision supersession, uncertain causes, and missing or out-of-scope evidence. Each retrieval method received the same question, scope, input vector, and budget of six passages and 6000 estimated UTF-8 bytes. Graph-enabled cases allowed two hops. The local evaluation report preserves the evidence, graph paths, measured DeepSeek prompt tokens, and separate answer checks.

## Results

| Retrieval method | Evidence recall at 6 | Mean reciprocal rank | Answer checks passed | Mean evidence assembly |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 88.5% | 0.862 | 4/4 | 33 ms |
| Vector | 96.2% | 0.910 | 3/4 | 37 ms |
| Hybrid | 100% | 0.865 | 4/4 | 45 ms |
| Hybrid plus graph | 100% | 0.872 | 16/16 | 162 ms |

Recall and ranking cover the 13 questions with expected passages. The three missing or excluded cases were judged by answer status. Answer checks use required and prohibited terms plus citation validity. The last column measures evidence assembly after the shared keyword/vector search, excluding provider calls. The answer checks use all methods on four cases and the product workflow on the remaining 12. The report records 16 Bailian requests (270 tokens) and 27 DeepSeek requests (27,575 prompt and 2,067 completion tokens).

The first benchmark exposed cross-asset P-102 passages and lost policy evidence in the mixed question. The final pipeline filters candidates against the explicit P-101 or P-102 scope, keeps general documents eligible, and reserves space for a relevant standard-only passage when combined retrieval expands the graph. The first graph run had 92.3% evidence recall and passed 14/16 answer checks. The final graph run reached 100% and passed 16/16. In the final comparison the two hybrid variants had equal recall at six. Graph expansion moved the MP-017 revision 2 applicability passage from fifth to third for the incident question and the IR-042 finding from fourth to third for the compact-ID question. Combined retrieval moved SS-01 from fifth to fourth.

## Evidence review

- Ordinary RAG cited the SS-01 PDF at page 1 for the equipment identifier and signed authorization.
- Graph RAG followed IR-042’s documented recommendation to MP-017 and linked MP-017 to coupling misalignment in revision 2. The cited incident report describes misalignment and explicitly leaves the vibration cause undetermined.
- The combined answer cited P-101 manual page 2 for the alignment record, IR-042 for the finding, and SS-01 page 1 for inspection prerequisites.
- The revision answer cited the explicit supersession statement. The unknown serial number, unknown discharge pressure, and graph-only policy query returned insufficient evidence.
- Reviewed all 12 published edges. Each had an exact quote in the referenced chunk. P-101 and P-102 component entities stayed separate. The initial extraction had treated a generic “inspection” as an incident. The final extraction requires explicit P, IR, or MP identifiers for those entity types.

For this fixture set, the regression targets are at least 95% evidence recall at six for hybrid and combined retrieval, no unresolved citation labels, and abstention on all three missing or excluded questions. Track graph ranking and latency separately because adding graph expansion trades extra Elasticsearch work for earlier access to some evidence. These small synthetic results do not estimate accuracy on a new corpus. More substantial tests should include real approved documents and additional entity naming conventions.

## Publication and recovery checks

The lifecycle test used a real disposable Elasticsearch namespace with synthetic provider output. It checked source rename, content change, removal, graph promotion and downgrade, validation failure before switching aliases, and readers pinned to the previous generation. The separate live standard-only PDF check used a single Bailian batch with DeepSeek configuration cleared and persisted three chunks with zero graph records. It removed only its own disposable indices.

A repeated mixed rebuild reused all 25 cached vectors and all 22 graph-enabled chunk results and made zero hosted requests. The local test suite passed 53 tests with the Elasticsearch lifecycle test enabled. Ruff and the locked uv environment checks passed.

To reproduce, run [the workflow](operations.md), then open the plain Python `scripts/evaluation.py` script with the same index prefix. Detailed results from this run are in the ignored `evaluation/results/20261214142811-2c045eff59fb.json` file.
