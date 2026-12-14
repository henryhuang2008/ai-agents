import json
import shutil
from pathlib import Path

import pytest

from react_support.config import PROJECT_ROOT
from react_support.rag.documents import (
    PolicyDocumentError,
    estimate_tokens,
    load_policy_corpus,
    split_policy_corpus,
)
from react_support.rag.schemas import ChunkingConfig


def write_policy(
    directory: Path, *, body: str = "## Scope\n\nA synthetic policy clause.\n", **metadata
) -> Path:
    values = {
        "policy_id": "demo",
        "version": "1",
        "title": "Demo policy",
        "regions": ["CN"],
        "product_categories": ["audio"],
        "date_basis": "purchase_date",
        "effective_from": "2026-01-01",
        **metadata,
    }
    directory.mkdir(exist_ok=True, parents=True)
    path = directory / "demo.md"
    path.write_text("---\n" + json.dumps(values) + "\n---\n# Demo\n\n" + body, encoding="utf-8")
    return path


def test_real_corpus_has_scopes_versions_and_resolvable_exception_links() -> None:
    corpus = load_policy_corpus(PROJECT_ROOT / "data/policies")
    by_key = {document.metadata.document_key: document for document in corpus.documents}
    assert len(by_key) == 6
    assert by_key["general-returns@1"].metadata.effective_to.isoformat() == "2026-06-30"
    assert by_key["general-returns@2"].metadata.effective_from.isoformat() == "2026-07-01"
    assert by_key["singapore-audio@2"].metadata.regions == ("SG",)
    assert "defective-audio@2" in by_key["singapore-audio@2"].metadata.overrides
    assert by_key["replacement-process@1"].metadata.date_basis == "request_date"


def test_splitting_is_stable_bounded_verbatim_and_keeps_section_context(tmp_path: Path) -> None:
    body = "## Long clause\n\n" + (
        "A defect exception applies only to identified items. 中文政策证据。\n\n" * 100
    )
    write_policy(tmp_path, body=body)
    corpus = load_policy_corpus(tmp_path)
    config = ChunkingConfig(chunk_size=80, chunk_overlap=15)
    chunks = split_policy_corpus(corpus, config)
    assert len(chunks) > 2
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert chunks == split_policy_corpus(load_policy_corpus(tmp_path), config)
    section = corpus.documents[0].sections[0]
    assert all(chunk.text in section.text for chunk in chunks)
    assert all(estimate_tokens(chunk.text) <= 80 for chunk in chunks)
    assert all(
        chunk.heading == "Long clause" and chunk.section_id == "long-clause" for chunk in chunks
    )
    assert all(chunk.metadata.document_key == "demo@1" for chunk in chunks)


def test_text_change_changes_chunk_id_and_source_hash(tmp_path: Path) -> None:
    path = write_policy(tmp_path)
    first = load_policy_corpus(tmp_path)
    initial = split_policy_corpus(first, ChunkingConfig())[0]
    path.write_text(
        path.read_text(encoding="utf-8") + "\nAn additional exception applies.\n", encoding="utf-8"
    )
    changed = load_policy_corpus(tmp_path)
    assert first.hashes != changed.hashes
    assert initial.chunk_id != split_policy_corpus(changed, ChunkingConfig())[0].chunk_id


@pytest.mark.parametrize(
    "metadata",
    [
        {"effective_to": "2025-12-31"},
        {"date_basis": "unknown"},
        {"regions": []},
        {"regions": ["*", "CN"]},
        {"product_categories": ["audio", "audio"]},
        {"policy_id": "bad@id"},
        {"related_sections": {"missing-local": []}},
        {"overrides": ["missing@1"]},
        {"related_sections": {"scope": ["missing@1#scope"]}},
    ],
)
def test_invalid_metadata_and_references_are_rejected(tmp_path: Path, metadata: dict) -> None:
    write_policy(tmp_path, **metadata)
    with pytest.raises(PolicyDocumentError):
        load_policy_corpus(tmp_path)


@pytest.mark.parametrize(
    "body",
    [
        "No section headings here.",
        "## Scope\n\n",
        "Unscoped clause.\n\n## Scope\nText.",
        "## Same heading\nOne.\n\n## Same heading\nTwo.\n",
    ],
)
def test_unscoped_empty_or_ambiguous_sections_are_rejected(tmp_path: Path, body: str) -> None:
    write_policy(tmp_path, body=body)
    with pytest.raises(PolicyDocumentError):
        load_policy_corpus(tmp_path)


def test_duplicate_policy_versions_are_rejected(tmp_path: Path) -> None:
    path = write_policy(tmp_path)
    shutil.copyfile(path, tmp_path / "duplicate.md")
    with pytest.raises(PolicyDocumentError, match="unique"):
        load_policy_corpus(tmp_path)


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    path = write_policy(tmp_path)
    text = path.read_text(encoding="utf-8").replace(
        '"version": "1"', '"version": "1", "version": "2"'
    )
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PolicyDocumentError):
        load_policy_corpus(tmp_path)


def test_override_cycles_are_rejected(tmp_path: Path) -> None:
    source = tmp_path / "policies"
    shutil.copytree(PROJECT_ROOT / "data/policies", source)
    path = source / "defective_audio_v2.md"
    text = path.read_text(encoding="utf-8").replace(
        '"overrides": ["general-returns@2"]', '"overrides": ["singapore-audio@2"]'
    )
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PolicyDocumentError, match="cycles"):
        load_policy_corpus(source)


def test_empty_corpus_has_clear_error(tmp_path: Path) -> None:
    with pytest.raises(PolicyDocumentError, match="No Markdown"):
        load_policy_corpus(tmp_path)


def test_empty_conflict_metadata_preserves_serialization_compatibility(tmp_path: Path) -> None:
    write_policy(tmp_path)
    chunk = split_policy_corpus(load_policy_corpus(tmp_path), ChunkingConfig())[0]
    assert "conflicts_with" not in chunk.model_dump()["metadata"]


def test_declared_conflict_must_resolve_to_another_version(tmp_path: Path) -> None:
    write_policy(tmp_path, conflicts_with=["missing@1"])
    with pytest.raises(PolicyDocumentError, match="Declared conflicts"):
        load_policy_corpus(tmp_path)
