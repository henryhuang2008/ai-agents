from pathlib import Path

from pydantic import ValidationError

from devops_rag.models.documents import SourceDocument, SourceManifest, SourceSpec
from devops_rag.utils.hashing import sha256_text


class SourceError(ValueError):
    pass


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise SourceError(f"Cannot read {path}: {error}") from error


def _normalize(text: str) -> str:
    if text.startswith("---\n"):
        _, separator, body = text[4:].partition("\n---\n")
        if separator:
            return body.strip()
    return text.strip()


class SourceRepository:
    def load_manifest(self, path: Path) -> SourceManifest:
        text = _read_text(path)
        try:
            return SourceManifest.model_validate_json(text)
        except ValidationError as error:
            raise SourceError(f"Invalid manifest {path}: {error}") from error

    def load_document(self, base_dir: Path, source: SourceSpec) -> SourceDocument:
        path = self._resolve_source(base_dir, source.path)
        content = _read_text(path)
        text = _normalize(content)
        if not text:
            raise SourceError(f"Document is empty: {source.path}")
        return SourceDocument(source, text, sha256_text(content))

    def _resolve_source(self, base_dir: Path, path: Path) -> Path:
        if path.is_absolute() or path.suffix.lower() not in {".md", ".txt"}:
            raise SourceError(f"Expected a relative Markdown or text source: {path}")
        resolved = (base_dir / path).resolve()
        if not resolved.is_relative_to(base_dir.resolve()):
            raise SourceError(
                f"Source must remain inside the manifest directory: {path}"
            )
        return resolved
