# Standard RAG and Graph RAG in one project

## Decision

Use one project, one uv environment, one ingestion script, one question script, and one Elasticsearch-backed corpus. Every document receives passage indexing; graph extraction is an optional enrichment step selected per document. Users can query standard passages, graph-enabled documents, or both in one answer.

This shares parsing, chunking, Bailian embeddings, source tracking, citations, and generation management. It also avoids paying for graph extraction on documents that only need passage search. Graph extraction and evaluation remain additional work for graph-enabled sources.

## Distinguish three document properties

| Property | Meaning | Examples |
| --- | --- | --- |
| `file_type` | Physical input format | `pdf`, `docx` |
| `document_type` | Business category used for organization and optional routing rules | `manual`, `procedure`, `incident_report`, `policy`, `general` |
| `ingestion_mode` | Processing selected for a source | `rag_only`, `graph_rag` |

PDF does not inherently mean standard RAG, and Word does not inherently mean Graph RAG. Both formats can use either ingestion mode. Start with explicit Python configuration for document categories and routing; no automatic model-based classifier is required.

## Ingestion modes

| Mode | Required processing | Graph records | Provider requirements |
| --- | --- | --- | --- |
| `rag_only` | Docling conversion/chunking, Bailian document embeddings, LlamaIndex chunk indexing | None; graph status is `not_requested` | Bailian and Elasticsearch; no DeepSeek key or extraction call required for ingestion |
| `graph_rag` | All standard processing plus evidence-backed extraction and entity resolution | Supported entities and assertions | Bailian, Elasticsearch, and DeepSeek when new extraction is needed |

The same document is not ingested twice to support both query styles. A graph-enabled document already has ordinary searchable chunks. A valid graph-enabled document can have zero relationships; record `completed_empty` rather than classifying it as standard-only.

Resolve ingestion mode using explicit per-source override, then an explicitly configured document-category rule, then a default of `rag_only`. Reject unknown modes and ambiguous category assignments. Do not infer business categories from file extension alone. For the maintenance graph example, explicitly configure the relevant manuals, procedures, and incidents as `graph_rag`.

Resolve category and mode before provider validation. A batch containing only `rag_only` documents must not require or call DeepSeek. In a mixed batch, extraction failure on a required graph-enabled source retains the previous active generation; standard-only sources do not bypass that publication policy.

## Query modes

Set the question, `retrieval_mode`, and optional document filters directly in `ask.py` or its Python settings. Use `combined` as the intended default once both paths are implemented.

| Mode | Passage scope | Graph expansion | Expected use |
| --- | --- | --- | --- |
| `rag` | All eligible chunks within the selected filters, including graph-enabled documents | Disabled | Ordinary document search and cited answers |
| `graph_rag` | Only eligible `graph_rag` documents | Enabled within the same filtered scope | Relationship-focused answers from graph-enabled sources |
| `combined` | Both ingestion modes within the selected filters | Enabled only over graph-enabled sources in that scope | One answer combining ordinary passages and graph evidence |

Optional filters include `document_type`, `file_type`, source IDs, and `ingestion_mode`. To search only standard-ingested PDFs, select `rag` with `file_type=pdf` and `ingestion_mode=rag_only`. To ask across everything, select `combined` without a narrower source filter.

“Hybrid retrieval” elsewhere in the plan means keyword plus vector rank fusion. It is separate from `combined`, which means standard passage retrieval plus graph evidence. Even `rag` mode can use keyword/vector hybrid retrieval.

All query modes use Bailian question embeddings and DeepSeek for generated answers. Standard-only ingestion can run without DeepSeek; answer generation still needs DeepSeek credentials. Retrieved evidence and citations use one shared format.

## Combined query flow

1. Resolve the query mode and document filters, then pin one concrete corpus generation.
2. Retrieve keyword and vector candidates across all eligible chunks and fuse their ranks.
3. For graph-enabled modes, resolve eligible seeds from explicit identifiers and graph-bearing chunk metadata. Any supplementary seed lookup must stay within the selected graph-enabled scope.
4. Expand bounded relationships and fetch supporting chunks from eligible graph-enabled sources only.
5. Merge graph-supporting passages with the standard passage candidates, deduplicating by chunk identity. A chunk found through both paths occupies one evidence slot.
6. Apply a shared token budget and per-source caps so graph evidence does not crowd out all ordinary passages.
7. Ask DeepSeek for one cited answer. Retain retrieval-path labels in diagnostics without presenting them as evidence quality guarantees.

When no graph sources or useful edges are available, `combined` continues with standard passages and reports the actual retrieval path in diagnostics. `graph_rag` does not silently broaden its scope to standard-only documents; if no eligible graph sources exist, report that limitation. If eligible graph sources exist but have no useful edges, their passages can still support an answer.

## Shared storage and updates

Keep the four planned index families. Documents and chunks carry file type, business document type, and ingestion mode. Graph records reference only graph-enabled source evidence. Standard-only chunks have empty entity associations and no extraction failure status.

Publish a complete snapshot containing both ingestion modes. A run configured to enrich one category must not accidentally treat every other category as deleted: rebuild from the full configured source inventory, or explicitly defer targeted-update support. The initial implementation remains a complete rebuild.

If a source changes from `rag_only` to `graph_rag`, reuse valid parse/chunk/vector artifacts and add validated graph evidence in a new generation. If it changes back, retain its passages and omit its graph assertions/support in the new generation. Rebuild entity support from remaining graph-enabled sources so shared entities are preserved only where still supported.

Record routing configuration identity and the resolved per-source mode/category in manifests. Do not include ingestion mode in document identity or duplicate vectors solely to distinguish modes. Cache reuse must still respect parser, chunker, model, and preprocessing identities.

## Required validation

- A standard-only PDF can be ingested while DeepSeek is unconfigured and no extraction request occurs.
- The same PDF format works in either ingestion mode according to explicit configuration.
- A combined answer can cite one standard-only document and one graph-supported document.
- Standard RAG over all eligible chunks includes graph-enabled documents without requiring graph traversal.
- Graph-only scope excludes standard-only evidence; category/format/source filters apply to both graph traversal and supporting passages.
- A chunk retrieved through both paths is deduplicated.
- Mode changes remove obsolete graph support while retaining passage search and other supported entities.
- Complete rebuilds preserve documents outside the category being enriched.

Implementation tasks are tracked in [the staged TODO](todo.md). Data fields are defined in [the data model](data-model.md).
