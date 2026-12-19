import json
from hashlib import sha256
from pathlib import Path

import pytest

from devops_rag.repositories.source_repository import SourceError, SourceRepository


def test_load_real_source(real_source_manifest: Path) -> None:
    repository = SourceRepository()
    source = repository.load_manifest(real_source_manifest).sources[0]
    document = repository.load_document(real_source_manifest.parent, source)
    assert source.document_id == "k8s-resource-management"
    assert "out of memory (OOM) kills" in document.text
    content = (real_source_manifest.parent / source.path).read_text(encoding="utf-8")
    assert document.content_hash == sha256(content.encode()).hexdigest()


def test_reject_source_outside_manifest(real_source_manifest: Path) -> None:
    repository = SourceRepository()
    source = repository.load_manifest(real_source_manifest).sources[0]
    source = source.model_copy(update={"path": Path("../outside.md")})
    with pytest.raises(SourceError, match="inside the manifest directory"):
        repository.load_document(real_source_manifest.parent, source)


def test_reject_missing_or_empty_document(real_source_manifest: Path) -> None:
    repository = SourceRepository()
    source = repository.load_manifest(real_source_manifest).sources[0]
    path = real_source_manifest.parent / source.path
    path.write_text("", encoding="utf-8")
    with pytest.raises(SourceError, match="empty"):
        repository.load_document(real_source_manifest.parent, source)
    path.unlink()
    with pytest.raises(SourceError, match="Cannot read"):
        repository.load_document(real_source_manifest.parent, source)


def test_reject_duplicate_manifest_ids(real_source_manifest: Path) -> None:
    manifest = json.loads(real_source_manifest.read_text(encoding="utf-8"))
    manifest["sources"].append(manifest["sources"][0])
    real_source_manifest.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SourceError, match="duplicate document IDs"):
        SourceRepository().load_manifest(real_source_manifest)


def test_remove_front_matter_from_official_document() -> None:
    manifest = Path(__file__).resolve().parents[2] / "data" / "sources.json"
    repository = SourceRepository()
    source = repository.load_manifest(manifest).sources[0]
    document = repository.load_document(manifest.parent, source)
    assert not document.text.startswith("---")
    assert "## Requests and limits" in document.text
