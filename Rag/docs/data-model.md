# Elasticsearch and graph data model

## Index layout

| Read alias | Physical index pattern | Purpose |
| --- | --- | --- |
| `rag_documents` | `rag_documents_<generation>` | Source manifest and document version metadata |
| `rag_chunks` | `rag_chunks_<generation>` | Chunk text, embeddings, and citation metadata |
| `rag_entities` | `rag_entities_<generation>` | Canonical entities and scoped aliases |
| `rag_relations` | `rag_relations_<generation>` | Evidence-backed relationship assertions |

Mappings are explicit and versioned. Exact identifiers use keyword fields, prose uses text fields, and embeddings use a dense vector field with fixed dimensions and a declared similarity configuration. ElasticsearchStore writes `content` and `embedding`, using the stable chunk key as `_id`. Filterable fields are nested in `metadata`. Corpus mapping version 2 adds normalized equipment IDs for scope filtering.

Vectors come from Alibaba Cloud Bailian. Before creating a chunk index, validate a small response against the configured dimensions. A change to provider/region, model, dimensions, preprocessing, or normalization requires a new compatible generation; do not mix vector spaces within an index.

For Chinese and English retrieval, test a supported analyzer configuration against the sample corpus. Any optional analyzer plugin must be declared as an environment dependency. The baseline must remain usable without undocumented server plugins.

## Identifiers

| Identifier | Definition |
| --- | --- |
| `document_id` | Stable logical source identity based on the configured source namespace and normalized relative path |
| `content_hash` | Hash of source file bytes, distinguishing revisions of a source |
| `generation_id` | Unique immutable identity for a complete published corpus snapshot |
| `chunk_key` | Deterministic hash of document identity, content hash, parser/chunker version and settings, and chunk position |
| `entity_id` | Deterministic identity from entity type, explicit domain identifier where available, and the namespace needed to disambiguate it |
| `relation_id` | Deterministic identity for an assertion including its endpoints, type, qualifiers, and evidence identity |

A relative-path rename is a source identity change in the first version. Content hashes can still enable safe extraction cache reuse. Display names alone are insufficient entity identifiers: a “mechanical seal” component belonging to P-101 should not automatically become the same physical component as one belonging to P-102.

The generation-specific chunk index may use `chunk_key` as its Elasticsearch document ID if the integration reliably preserves explicit node IDs. Verify this behavior before adopting it. Store generation identity as metadata even when a deterministic key is reused across physical generations.

## Document record

Required logical fields:

- Document ID, generation ID, source namespace, relative source path, title, and file type.
- Business `document_type`, resolved `ingestion_mode` (`rag_only` or `graph_rag`), routing configuration identity, and graph extraction status (`not_requested`, `completed`, or `completed_empty` for published sources).
- Content hash, file size, source version/revision if known, and explicitly sourced effective date if present.
- Conversion status, parser version/settings identity, chunk count, and ingestion timestamps.
- Embedding provider, endpoint/region, model ID, output dimensions, query/document role policy, preprocessing/normalization identity, and chunker configuration identity; graph schema and extraction model/prompt identities only where applicable. Store no API keys.
- Warnings, including missing page provenance or OCR quality concerns.

Source modification time is useful operational metadata; it is not automatically the document's effective date or authority.

## Chunk record

| Logical field | Purpose |
| --- | --- |
| Chunk key, document ID, generation ID | Identity and snapshot membership |
| File type, business document type, ingestion mode | Independent format/category filters and query-scope enforcement |
| `body_text` | Readable source-derived chunk text |
| `search_text` | Contextual text with useful document/heading information |
| `embedding` | Vector generated from the declared embedding input |
| Heading path and chunk ordinal | Document position |
| Source title, relative path, and revision | Human-readable citation |
| Page numbers when available | PDF page-level provenance |
| Section or structural reference | Citation when pages are unavailable, including typical DOCX inputs |
| Source item references | Link from a chunk back to Docling provenance items |
| Resolved entity IDs | Seed selection from baseline retrieval |
| Token count and embedding identity | Budgeting and compatibility |

Record whether token counts are exact or estimated when the hosted model's tokenizer is unavailable. Embedding cache keys include actual contextual input text and the full embedding identity, including input role. Document-vector caches must not be reused for question vectors unless the provider contract explicitly makes the inputs equivalent.

Standard-only sources have searchable chunks and empty resolved entity IDs, not failed extraction. Graph records may reference only graph-enabled supporting documents. Mode/category changes update manifests and filter metadata in a new generation without creating another logical source or duplicate chunk vectors. Downgrading a source to `rag_only` removes its graph support; retain shared entities only if supported by other graph-enabled sources. See [mode semantics](retrieval-modes.md).

Tables should retain useful row/column context. Avoid flattening a table into text that loses the association between a measurement and its equipment or unit. Long tables need a specific chunking check during validation.

Do not fabricate page numbers. DOCX pagination is often renderer-dependent; cite the source title and section instead when reliable pages are unavailable.

## Entity record

Required fields include entity ID, generation ID, entity type, canonical label, normalized label, scoped aliases, optional explicit asset identifier, and supporting document/chunk references.

Initial entity types:

| Type | Example |
| --- | --- |
| Equipment | Pump P-101 |
| Component | P-101 mechanical seal |
| Symptom | High vibration |
| Condition | Shaft misalignment |
| Procedure | MP-017 alignment inspection |
| Incident | IR-042 |

Prefer exact identifiers and explicit alias statements. Normalize case and harmless formatting for identifiers only where the domain supports it. Keep source labels and aliases for auditability. Similar wording is a candidate match, not sufficient proof of identity.

## Relation record

Each relation is an assertion with source evidence, not an unqualified universal fact.

Required fields:

- Relation ID and generation ID.
- Source entity ID, relation type, and target entity ID.
- One or more evidence records containing chunk key and an exact supporting quote.
- Source document IDs and source version references.
- Qualifiers such as negation, conditional applicability, event date, or reported status when supported by the text.
- Extraction model ID, prompt version, schema version, and extraction timestamp.

Optional model-generated confidence may be retained for review but must not be treated as a calibrated probability or the sole acceptance condition.

Initial relation vocabulary:

| Relation | Allowed direction | Evidence requirement |
| --- | --- | --- |
| `HAS_COMPONENT` | Equipment → Component | The source associates the component with the equipment |
| `AFFECTED_EQUIPMENT` | Incident → Equipment | The incident identifies the affected asset |
| `OBSERVED_SYMPTOM` | Incident → Symptom | The report records the observed symptom |
| `FOUND_CONDITION` | Incident → Condition | The finding is explicitly documented |
| `APPLIES_TO` | Procedure → Equipment or Component | The source states applicability |
| `ADDRESSES` | Procedure → Symptom or Condition | The procedure explicitly covers that symptom or condition |
| `RECOMMENDS_PROCEDURE` | Incident → Procedure | The incident explicitly recommends that procedure |

Keep temporal association separate from causation. “Vibration occurred after seal replacement” does not establish that seal replacement caused vibration. A procedure for a condition does not prove that condition exists in the current asset.

## Provenance and validation

Before publication, validate that every relation endpoint exists, every evidence chunk exists in the same generation, and every referenced source exists. Evidence quotes must be found in the corresponding source-derived text after a documented whitespace normalization policy. Citation context added by the application cannot serve as source evidence for a fact.

If documents conflict, preserve the supported assertions with their versions and qualifiers. Prefer an explicitly superseding document only when the source or configured authority rules establish that relationship; a later file timestamp alone is insufficient.

All queries and graph lookups must stay within the request's pinned generation and source scope. Any future access-control design must apply the same filters to baseline chunks, graph records, supporting evidence, and citations.
