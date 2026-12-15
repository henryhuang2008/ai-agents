"""Prepare inspectable conversion artifacts in a separate local batch."""

import json
from pathlib import Path
from uuid import uuid4

from graph_rag.config import Settings
from graph_rag.ingestion.chunking import DocumentChunker
from graph_rag.ingestion.documents import SourceConverter, SourceError, discover_sources


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare_documents(
    settings: Settings, *, source_root: Path, namespace: str, artifacts_path: Path | None = None
) -> tuple[Path, dict]:
    sources, skipped = discover_sources(source_root, namespace, settings.ingestion)
    output = settings.resolve_path(settings.processed_dir) / f"prepare-{uuid4().hex}"
    if output.is_relative_to(source_root.resolve()):
        raise SourceError("The processed output directory must be outside the source directory")
    output.mkdir(parents=True)
    manifest = {
        "namespace": namespace,
        "status": "failed",
        "documents": [],
        "skipped": skipped,
        "failures": [],
    }
    if not sources:
        manifest["failures"].append({"reason": "No supported PDF or DOCX sources found"})
    else:
        converter = SourceConverter(artifacts_path)
        chunker = DocumentChunker(
            settings.ingestion.chunk_target_tokens, settings.embedding_max_request_bytes
        )
        manifest["chunking"] = chunker.settings
        for source in sources:
            try:
                converted = converter.convert(source)
                chunks = list(chunker.chunks(converted))
                if not chunks:
                    raise SourceError("No searchable chunks were produced")
            except (SourceError, ValueError) as exc:
                manifest["failures"].append(
                    {"relative_path": source.relative_path, "reason": str(exc)}
                )
                continue
            document_dir = output / source.document_id
            document_dir.mkdir()
            write_json(document_dir / "docling.json", converted.document.export_to_dict())
            write_json(document_dir / "chunks.json", chunks)
            manifest["documents"].append(
                {
                    **converted.manifest_fields(),
                    "chunk_count": len(chunks),
                    "docling_path": f"{source.document_id}/docling.json",
                    "chunks_path": f"{source.document_id}/chunks.json",
                }
            )
    if not manifest["failures"]:
        manifest["status"] = "prepared"
    write_json(output / "manifest.json", manifest)
    return output, manifest
