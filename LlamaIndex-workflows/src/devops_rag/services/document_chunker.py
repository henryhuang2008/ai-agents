from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from llama_index.core.node_parser import SentenceSplitter

from devops_rag.config import Settings
from devops_rag.models.documents import ChunkMetadata, DocumentChunk, SourceDocument
from devops_rag.utils.hashing import sha256_text


class DocumentChunker:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._splitter = SentenceSplitter(
            chunk_size=settings.chunk_size_tokens,
            chunk_overlap=settings.chunk_overlap_tokens,
        )

    def split(self, document: SourceDocument) -> list[DocumentChunk]:
        index_hash = self._index_hash(document)
        indexed_at = datetime.now(UTC)
        return [
            DocumentChunk(
                metadata=ChunkMetadata(
                    source=document.source,
                    chunk_id=str(uuid5(NAMESPACE_URL, f"{index_hash}:{index}")),
                    content_hash=document.content_hash,
                    index_hash=index_hash,
                    embedding_model=self._settings.bailian_embedding_model,
                    chunk_index=index,
                    indexed_at=indexed_at,
                ),
                text=text,
            )
            for index, text in enumerate(self._splitter.split_text(document.text))
        ]

    def _index_hash(self, document: SourceDocument) -> str:
        settings = self._settings
        identity = (
            document.source.model_dump_json(),
            document.content_hash,
            settings.bailian_embedding_model,
            str(settings.embedding_dimensions),
            str(settings.chunk_size_tokens),
            str(settings.chunk_overlap_tokens),
            "sentence-splitter-v1",
        )
        return sha256_text("\n".join(identity))
