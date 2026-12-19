from pathlib import Path

from devops_rag.config import Settings
from devops_rag.repositories.source_repository import SourceRepository
from devops_rag.services.document_chunker import DocumentChunker


def test_chunk_ids_are_stable_for_real_source(real_source_manifest: Path) -> None:
    repository = SourceRepository()
    source = repository.load_manifest(real_source_manifest).sources[0]
    document = repository.load_document(real_source_manifest.parent, source)
    chunker = DocumentChunker(Settings(chunk_size_tokens=64, chunk_overlap_tokens=8))
    first = chunker.split(document)
    second = chunker.split(document)
    assert len(first) > 1
    assert [chunk.metadata.chunk_id for chunk in first] == [
        chunk.metadata.chunk_id for chunk in second
    ]
    assert all(chunk.metadata.content_hash == document.content_hash for chunk in first)
    assert all(
        chunk.metadata.source.document_id == source.document_id for chunk in first
    )
