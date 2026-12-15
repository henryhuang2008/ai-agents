# Validation plan

See [the completed maintenance evaluation](maintenance-evaluation.md) for the benchmark results and reviewed evidence.

## Example corpus and questions

Use approved real documents when available. Otherwise author a small labeled synthetic maintenance corpus during implementation; do not present synthetic facts as manufacturer guidance.

Prepare approximately 15–20 reviewed questions. Expected answers and supporting passages must come from the actual example documents, not from the model's general knowledge.

| Category | Example question | What it checks |
| --- | --- | --- |
| Direct lookup | Which components belong to P-101? | Basic passage retrieval and component evidence |
| Cross-document | Which procedure applies to the condition recorded in IR-042? | Incident-to-condition-to-procedure evidence |
| Contextual troubleshooting | What should be inspected for P-101 vibration after seal replacement? | Combines evidence without inventing causation |
| Identifier resolution | Does the alignment procedure apply to asset P101? | Explicitly supported identifier aliases |
| Asset separation | Does the finding for P-102 establish the condition of P-101? | Prevents accidental entity merges |
| Revision conflict | Which instruction applies when two procedure revisions disagree? | Preserves conflict and established authority rules |
| Missing evidence | What is P-101's documented remaining useful life? | Returns insufficient evidence when absent |
| Negation | Was misalignment confirmed in IR-042? | Distinguishes absent, suspected, and confirmed findings |
| Provenance | Where is this inspection step documented? | Correct source title and page/section references |
| Document update | What changes after the revised procedure replaces the old source? | Current-generation consistency |

## Retrieval comparison

First validate product modes: `rag` searches eligible passages without graph traversal; `graph_rag` limits all evidence to graph-enabled sources; `combined` searches both ingestion modes and adds eligible graph evidence. This is separate from keyword/vector fusion. See [mode definitions](retrieval-modes.md).

Compare four modes on identical corpus generations and reviewed questions:

1. Keyword-only search.
2. Vector-only search.
3. Hybrid retrieval with reciprocal rank fusion.
4. Hybrid retrieval plus graph expansion.

Use the same final evidence budget and answer model/settings for answer comparisons. Log actual tokens so additional graph context does not receive an unreported budget advantage. Evaluate retrieval separately from answer generation to distinguish missing evidence from model interpretation errors.

## Metrics

| Metric | Definition |
| --- | --- |
| Evidence recall at budget | Fraction of reviewed relevant evidence items present within the final context budget |
| Ranking quality | Position of relevant passages; use reciprocal rank or nDCG where judgments permit |
| Entity resolution correctness | Correctly matched versus incorrectly merged or missed reviewed entities |
| Graph assertion correctness | Whether reviewed endpoints, relation types, qualifiers, and quotes are supported |
| Citation validity | Whether all citation labels resolve to supplied evidence |
| Citation support | Whether the cited text actually supports the associated claim |
| Answer correctness | Reviewed required facts, forbidden unsupported claims, and appropriate uncertainty |
| Abstention quality | Whether absent-evidence questions avoid fabricated answers |
| Operational behavior | Ingestion duration, query latency, extraction requests/tokens, cache reuse, and memory observations |

Do not interpret uncalibrated extraction confidence as accuracy. Keep manual judgments for the small first corpus. A model-based evaluator can supplement review later but should not be the only correctness signal.

## Focused implementation tests

Write tests for meaningful behavior rather than testing the wording of prompts or mirroring library internals.

| Area | Required check |
| --- | --- |
| Source and chunk identity | Stable inputs yield stable keys; revisions and relevant chunk settings change keys |
| Schema and evidence | Invalid endpoints, unknown relationships, and unsupported quotes are rejected |
| Entity resolution | Explicit aliases resolve; similar component names on different assets remain separate |
| Embeddings | Bailian provider/region/model, query/document role handling, preprocessing, and dimensions match the stored generation contract |
| Embedding batching | Returned vectors correspond to input texts; count, dimensions, and numeric values are valid; partial failures cannot publish incomplete data |
| Embedding cache | Identical text/configuration reuses document vectors; changed model, dimensions, region, role, or preprocessing does not |
| Rank fusion | Duplicate chunks are combined deterministically and result budgets are respected |
| Graph traversal | Hop, per-seed, and total limits hold; cycles terminate; scope is preserved |
| Publication | Failed validation leaves previous aliases intact; successful publication exposes one complete generation |
| Request consistency | Searches use pinned concrete indices even if aliases change mid-question |
| Source deletion | Removed documents and their assertions disappear from the next active generation |
| Citation assembly | Available PDF pages are retained; missing DOCX pages use section references |
| Provider failures | Transient failures retry within limits; invalid credentials/model IDs fail clearly |
| Credential isolation | Bailian requests use `DASHSCOPE_API_KEY` and the selected regional endpoint; DeepSeek settings are never substituted |
| Standard-only ingestion | A `rag_only` PDF ingests without DeepSeek configuration and produces no extraction requests |
| Routing and formats | PDF and DOCX each support either mode; business category rules do not confuse format with ingestion policy |
| Combined evidence | One answer can cite standard-only passages and graph-supported passages without duplicate chunks |
| Query scope | Mode/category/format/source filters constrain baseline retrieval, graph evidence, traversal, and citations |
| Mode changes | Promotion adds graph support; downgrade removes obsolete assertions and retains passage search and other valid entity support |
| Mixed-corpus rebuild | Enriching one category does not delete other configured sources from the new generation |

Provider unit tests should use recorded or synthetic responses. Live DeepSeek and Bailian checks should be opt-in integration checks with a tiny corpus and explicit separate request budgets. Validate both a Bailian document embedding and a question embedding before full ingestion, including model-specific role settings. Avoid costly live calls in ordinary unit runs. Keys will be supplied through environment variables later; no live credentialed checks are part of this documentation update.

## Initial acceptance gates

- PDF and DOCX inputs both produce searchable chunks and usable citations.
- Standard-only PDFs ingest without DeepSeek, and combined queries can cite both ingestion modes in one answer.
- `graph_rag` query scope never silently includes standard-only evidence; `rag` can search graph-enabled chunks without traversal.
- Bailian produces document and question vectors with the configured dimensions; Elasticsearch mappings and the published embedding contract agree.
- Every published relation has valid same-generation endpoints and supporting chunks.
- Every emitted citation label resolves to a supplied evidence record.
- Reviewed graph-path questions show at least one useful evidence recovery beyond hybrid retrieval alone.
- Unrelated-asset and unknown-answer cases avoid invented equipment facts.
- A failed ingestion does not replace the active corpus.
- Changed or removed input files are reflected after a successful rebuild.
- Both application workflows run as ordinary Python scripts from the uv-managed environment without application command-line arguments.

Set numeric quality targets after the initial corpus and judgments exist. If graph expansion does not improve the intended multi-document questions, inspect extraction precision, entity resolution, and evidence ranking before expanding the architecture.

## Review artifacts

Save a concise ingestion report, the reviewed question set, a retrieval comparison table, and a small number of explainable graph-path traces. Include model identities, prompt/schema versions, embedding settings, corpus generation, and relevant latency/usage measurements so results can be reproduced.
