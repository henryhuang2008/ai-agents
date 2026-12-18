# Architecture

## Component responsibilities

| Component | Owns | Does not own |
| --- | --- | --- |
| Docling | Format conversion, structural document representation, chunk boundaries | Entity extraction or graph traversal |
| LlamaIndex | Text nodes, embedding orchestration, ElasticsearchStore chunk writes and dense retrieval | Automatic Elasticsearch graph storage |
| Bailian embedding API | Hosted question and passage vectors through a LlamaIndex embedding adapter | Relation extraction or prose answers |
| DeepSeek | Structured entity/relation extraction and answers grounded in supplied evidence | Embeddings or persistent state |
| Elasticsearch | Source manifests, chunks/vectors, entities, relation assertions | Native arbitrary graph traversal |
| Application retrieval layer | Keyword search, fusion, entity resolution, bounded graph expansion, evidence assembly | Unrestricted agentic exploration |

The initial design uses a custom graph expansion layer alongside LlamaIndex retrieval. Do not introduce PropertyGraphIndex on the assumption that ElasticsearchStore implements a property graph store.

## Ingestion flow

The shared pipeline supports `rag_only` and `graph_rag` sources. Resolve business document type and processing mode before checking provider requirements. See [RAG and Graph RAG modes](retrieval-modes.md) for routing precedence, query scopes, and mixed-corpus behavior.

In `ingest_prepared`, `prepare_standard_rag` embeds every chunk. `prepare_graph_rag`
then extracts graph evidence only from graph-enabled chunks; standard-only batches do
not open a DeepSeek client. Both paths contribute to the same validated generation.

1. `scripts/ingest.py` loads typed application settings and ingestion options from Python configuration and environment variables.
2. Resolve each source's business document type and ingestion mode, then validate the source directory, Elasticsearch connection, Bailian credentials/region/model/dimensions, and schema compatibility. Validate DeepSeek only when graph extraction is needed. Keep each provider's client configuration separate.
3. Allocate a generation ID and record the run manifest. Snapshot source identities and content hashes so the run has a stable inventory.
4. Convert PDF and DOCX files with Docling. Preserve headings, tables, page provenance when provided, and conversion warnings. Recheck source hashes before publication to detect files edited during ingestion.
5. Use HybridChunker with a tokenizer verified against Bailian's selected embedding model, or a conservatively validated token estimator where the exact tokenizer is unavailable. Account for contextual headings and model-specific preprocessing in input limits. Do not reuse E5-specific prefixes. Keep a mapping from the original chunk body to the contextual text used for search/embedding.
6. Create stable chunk keys and LlamaIndex nodes. Store source references in node metadata. Do not assume serialized metadata has the same shape across integration versions; verify it in the compatibility phase.
7. For `graph_rag` sources only, extract structured assertions with DeepSeek per chunk, optionally using section context, and reuse valid extraction caches. Evidence must identify the supporting chunk. For `rag_only` sources, skip extraction entirely and record `not_requested`.
8. For extracted graph evidence, normalize entities, resolve safe aliases, and reject assertions with missing evidence or invalid endpoints. Preserve multiple supported assertions when documents disagree.
9. Generate document embeddings through Bailian, reusing valid cached document vectors. Validate response cardinality, vector dimensions, and correspondence to the original input order. Write chunks with ElasticsearchStore to the generation's chunk index. Write manifests, entities, and relations using the Elasticsearch client and explicit mappings.
10. Validate counts, mappings, referential integrity, extraction status, and retrieval smoke cases. Wait for indexing visibility before evaluating the generation.
11. Publish the complete generation by switching all read aliases in one Elasticsearch alias operation.
12. Save a run report including document counts, chunk counts, graph counts, warnings, provider/model identities, separate extraction and embedding usage/cache hits, timings, and published generation.

A graph-enabled document with no supported relationship is valid. A standard-only document does not require extraction. A document whose required parsing, embedding, or requested extraction failed is not silently treated as successfully processed. Retain the previous generation when any required source fails. Full snapshots include both modes from the complete configured source inventory.

## Question flow

1. `scripts/ask.py` contains a clearly visible editable question, `retrieval_mode` (`rag`, `graph_rag`, or `combined`), and optional category/format/source filters. Running the file invokes the workflow directly. `rag` skips graph steps; `graph_rag` restricts all evidence to graph-enabled sources; `combined` searches both ingestion modes and adds eligible graph evidence.
2. Validate the question, then resolve read aliases once and pin their concrete index names for this request. Ensure all four indices belong to the same generation.
3. Run keyword retrieval over searchable chunk text and dense retrieval using a Bailian question embedding. Validate the same provider, region, model, dimensions, normalization, and preprocessing contract recorded during ingestion, allowing documented query-versus-document role differences. Never use the DeepSeek endpoint or API key for Bailian requests.
4. Fuse ranked results in Python using reciprocal rank fusion. Keep the retrieval scores and source ranks for diagnostics; scores from different methods are not directly comparable.
5. Identify graph seeds using exact equipment identifiers, normalized labels, scoped aliases, and entity IDs associated with highly ranked chunks. Ambiguous candidates may remain separate or be excluded; do not merge them by assumption.
6. For graph-enabled query modes, query relation documents whose endpoints match selected seeds. Apply relationship filters, the same selected document scope to every supporting evidence record, and hard per-seed and total expansion limits. Never introduce standard-only documents as graph evidence.
7. Optionally follow a second hop. Track visited entities and relations to prevent repeated cycles. Prioritize evidence connected to the question and high-ranking seeds.
8. Fetch supporting chunks for retained assertions. Reject dangling, inactive-generation, or scope-incompatible references.
9. Merge graph evidence with baseline evidence, deduplicate by chunk ID, and cap chunks per source so one long document cannot consume the answer context.
10. Build labeled evidence records with text, source title, source version, page/section details, and chunk IDs. Evidence text is untrusted source content, not a source of system instructions.
11. Ask DeepSeek for an answer grounded in the evidence. Require citations, distinguish findings from suggestions, and allow an insufficient-evidence result.
12. Validate that cited labels exist in the assembled context. Print the answer and source list; preserve a diagnostic record when enabled. Citation-label validation alone does not establish that a claim is supported, so groundedness is separately evaluated.

## Publication and consistency

Use four physical indices for each complete corpus generation and four stable read aliases. An ingestion run writes exclusively to new physical indices. Publication updates all read aliases together after validation.

Although publication is atomic, a question performs multiple requests. It must resolve and pin concrete physical index names at its start, rather than resolve aliases independently on each search. Retain older generations long enough for in-flight questions to finish. Cleanup is explicit and never runs before successful publication and a retention period.

The first implementation rebuilds the complete corpus generation when source documents change or disappear. Extraction and document-embedding caches reduce remote work; indexing costs remain. Incremental updates can be designed later if measured corpus size justifies the complexity.

## Failure behavior

| Failure | Behavior |
| --- | --- |
| DeepSeek extraction timeout or throttling | Bounded retry, then fail the unpublished generation with recoverable cached work |
| Bailian embedding timeout or throttling | Bounded retry with cached completed batches; fail an incomplete generation without publishing it |
| Missing/invalid Bailian key or wrong region | Fail clearly without retrying permanent configuration errors or silently substituting another embedding model |
| Question embedding unavailable | Report the failure; keyword-only fallback is allowed only as an explicit setting with a visible degraded-mode notice |
| Invalid extraction structure | Validate, attempt one bounded correction, then record failure |
| Unsupported or corrupt source | Report the exact source and conversion failure; do not publish an incomplete required corpus |
| Embedding identity mismatch | Stop before search or writes; require compatible configuration or rebuild |
| Elasticsearch unavailable | Report the connection or authorization failure clearly |
| No active generation | Explain that ingestion must complete before questions can be answered |
| No relevant graph edges | Continue with baseline passages and record that no graph evidence was added |
| No eligible graph-enabled documents | `graph_rag` reports no eligible sources; `combined` uses eligible ordinary passages without broadening filters |
| Insufficient passage evidence | Return an explicit limitation without inventing equipment facts |
| Answer provider unavailable | Return a readable failure; optionally show retrieved source references, without presenting them as a generated answer |

## Observability

Persist local run summaries rather than sensitive full prompts by default. Record source and chunk counts, extraction and embedding cache hit rates, separate DeepSeek/Bailian usage and request counts, graph expansion size, retrieval latency, and cited sources. Make full evidence traces an explicit local debugging setting. API keys must never appear in logs.
