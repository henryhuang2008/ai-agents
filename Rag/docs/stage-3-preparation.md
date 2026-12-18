# Stage 3 document preparation

Open `scripts/prepare_documents.py` with the project's uv environment and run it as a Python file. It defaults to the six synthetic maintenance fixtures in `data/examples/maintenance/`. Set `USE_MAINTENANCE_EXAMPLE` to `False` to use `DOCUMENTS_DIR` and your own Python routing rules in `IngestionOptions`.

Install the document dependencies alongside the existing integrations with `uv sync --locked --all-extras`. The first PDF conversion may download Docling's public PDF layout and table models. The script defaults to `.cache/huggingface` if `HF_HOME` is unset. Set `PDF_MODEL_ARTIFACTS` to a compatible local artifact directory when supplying the models yourself. Conversion uses local model inference. The preparation script makes no requests to Bailian, DeepSeek, or Elasticsearch.

## Output and source locations

Each run creates a separate directory in `data/processed/` with a `manifest.json`. The manifest lists sources, categories, ingestion modes, hashes, parser and chunking settings, warnings, skipped files, and failed conversions. For each successful source, the directory contains Docling's structured export and its chunk records. A required source failure yields a failed manifest and a nonzero script exit. An interrupted run may leave an incomplete directory. Use a manifest with `prepared` status to identify a complete batch.

The source namespace and relative path identify the document. The source hash is computed from the same bytes sent to Docling. Chunk keys incorporate the document ID, content hash, parser and chunker settings, and chunk position. Each record has a body for citations and contextual text for embeddings. The LlamaIndex node factory retains the source relationship and citation metadata, and keeps those metadata fields out of the embedding input.

PDF citations carry the page numbers reported by Docling. DOCX citations use heading paths where available and retain Docling item references. Image-only PDFs require OCR and are outside this run. PDF pages without text or table provenance are recorded as warnings.

The HybridChunker targets 450 estimated tokens by default using the same UTF-8 byte estimate as the Bailian adapter. A final check applies the configured hard byte budget to the full contextual text. The table serializer preserves Markdown rows and repeats column headers when splitting the inspection register. The estimate is conservative and counts bytes, so multilingual text can produce shorter chunks.

## Synthetic corpus and expected evidence

The fixtures use fictional asset IDs, procedures, and inspection records. Use them to exercise retrieval and provenance.

| Source | Mode | Expected evidence |
| --- | --- | --- |
| `site-safety-policy.pdf` | `rag_only` | Page 1, **Inspection prerequisites**. Record the asset ID and obtain signed authorization from the site lead. |
| `p101-manual.pdf` | `graph_rag` | Page 1 describes the mechanical seal and coupling. Page 2, **Vibration review**, references the alignment record and MP-017. |
| `p102-manual.pdf` | `graph_rag` | Page 1 identifies MP-021 for a separate asset. |
| `ir042.docx` | `graph_rag` | **Recorded finding**. Coupling misalignment was recorded for P-101 and MP-017 was recommended. The cause remained undetermined. |
| `mp017-rev1.docx` | `graph_rag` | **Inspection record**. Revision 1 describes a single post-service reading. |
| `mp017-rev2.docx` | `graph_rag` | **Revision history**. Revision 2 supersedes revision 1 and records readings before and after review. In the 14-row **Inspection register**, CK-14 links Archive with Record location. |

The combined example can use IR-042 and MP-017 for maintenance evidence and SS-01 for inspection prerequisites. Keep P-102's procedure separate from P-101.

## Verification

The offline run with cached Docling models produced 25 chunks from all six fixtures with zero conversion warnings. Verified PDF page numbers, DOCX heading paths, size limits, file hashes, and all 14 inspection rows. The register occupied five chunks, each with repeated column headers. All 47 tests, Ruff checks, and uv dependency checks passed.

Rendered and inspected all four PDF pages. The packaged Word renderer requires LibreOffice, which is unavailable on this Windows host. DOCX verification covered its structured content and the converted table rather than page rendering.

The verified run is recorded locally in `data/processed/prepare-1f3aa0dde1b941d0b8734874e4dcde04/manifest.json`.
