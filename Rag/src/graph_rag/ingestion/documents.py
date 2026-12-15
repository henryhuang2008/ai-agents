"""Discover local sources and convert byte snapshots with Docling."""

import json
import logging
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from pathlib import Path

from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import DoclingDocument

from graph_rag.config import IngestionOptions
from graph_rag.models import FileType, IngestionMode

log = logging.getLogger(__name__)
_FORMATS = {".pdf": FileType.PDF, ".docx": FileType.DOCX}


class SourceError(ValueError):
    """A source could not be prepared."""


def stable_id(*parts: str | int) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Source:
    path: Path
    relative_path: str
    namespace: str
    file_type: FileType
    document_type: str
    ingestion_mode: IngestionMode

    @property
    def document_id(self) -> str:
        return stable_id(self.namespace, self.relative_path)


@dataclass
class ConvertedSource:
    source: Source
    content_hash: str
    document: DoclingDocument
    parser: dict
    warnings: list[str]

    def manifest_fields(self) -> dict:
        fields = asdict(self.source)
        fields.pop("path")
        return {
            **fields,
            "document_id": self.source.document_id,
            "content_hash": self.content_hash,
            "parser": self.parser,
            "warnings": self.warnings,
        }


def discover_sources(
    root: Path, namespace: str, options: IngestionOptions
) -> tuple[list[Source], list[dict]]:
    if not root.is_dir() or not namespace.strip():
        raise SourceError("A document directory and nonblank source namespace are required")
    root = root.resolve()
    sources = []
    skipped = []
    identities = set()
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        file_type = _FORMATS.get(path.suffix.lower())
        if not file_type:
            skipped.append({"relative_path": relative, "reason": "Unsupported file format"})
            continue
        if not path.resolve().is_relative_to(root):
            skipped.append({"relative_path": relative, "reason": "Source resolves outside input"})
            continue
        if relative.casefold() in identities:
            raise SourceError(f"Ambiguous source paths for {relative}")
        identities.add(relative.casefold())
        category, mode = options.policy_for(relative)
        sources.append(Source(path, relative, namespace, file_type, category, mode))
    return sources, skipped


class SourceConverter:
    def __init__(self, artifacts_path: Path | None = None):
        self.pdf_options = PdfPipelineOptions(
            do_ocr=False, do_table_structure=True, artifacts_path=artifacts_path
        )
        self._converter = DocumentConverter(
            allowed_formats=[InputFormat.PDF, InputFormat.DOCX],
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=self.pdf_options)},
        )

    def convert(self, source: Source) -> ConvertedSource:
        try:
            content = source.path.read_bytes()
            stream = DocumentStream(name=source.path.name, stream=BytesIO(content))
            result = self._converter.convert(stream, raises_on_error=False)
        except Exception as exc:
            raise SourceError(f"Docling conversion error ({type(exc).__name__}): {exc}") from exc
        warnings = [error.error_message for error in result.errors]
        if result.status != ConversionStatus.SUCCESS:
            details = "; ".join(warnings) or "No further detail from Docling"
            raise SourceError(f"Docling status {result.status.value}: {details}")
        document = result.document
        if not any(item.text.strip() for item in document.texts) and not any(
            cell.text.strip() for table in document.tables for cell in table.data.table_cells
        ):
            raise SourceError("No extractable text. Scanned PDFs require an OCR workflow.")
        if source.file_type == FileType.PDF:
            text_pages = {
                provenance.page_no
                for item in [*document.texts, *document.tables]
                for provenance in item.prov
            }
            missing = sorted(set(document.pages) - text_pages)
            if missing:
                warnings.append(
                    f"No text or table provenance on PDF pages {missing}. OCR disabled."
                )
        parser = {"docling": version("docling"), "docling_core": version("docling-core")}
        if source.file_type == FileType.PDF:
            parser.update(
                ocr=False,
                table_structure=True,
                table_mode=self.pdf_options.table_structure_options.mode.value,
            )
        log.info("Converted %s", source.relative_path)
        return ConvertedSource(source, sha256(content).hexdigest(), document, parser, warnings)
