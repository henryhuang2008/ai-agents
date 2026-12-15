"""Build bounded Docling chunks and LlamaIndex nodes with source locations."""

import json
from collections.abc import Callable, Iterator
from typing import TypedDict

from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
)
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.transforms.serializer.markdown import MarkdownTableSerializer
from docling_core.types.doc import DoclingDocument
from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode
from pydantic import PositiveInt

from graph_rag.ingestion.documents import ConvertedSource, SourceError, stable_id
from graph_rag.llm.embeddings import estimated_embedding_tokens
from graph_rag.models import FileType


class ByteTokenizer(BaseTokenizer):
    """Use the same conservative size estimate as the embedding adapter."""

    max_tokens: PositiveInt

    def count_tokens(self, text: str) -> int:
        return estimated_embedding_tokens(text)

    def get_max_tokens(self) -> int:
        return self.max_tokens

    def get_tokenizer(self) -> Callable[[str], int]:
        return estimated_embedding_tokens


class PreparedChunk(TypedDict):
    chunk_key: str
    body_text: str
    search_text: str
    metadata: dict


class RowPreservingSerializerProvider(ChunkingSerializerProvider):
    """Give HybridChunker complete Markdown table rows to split between."""

    def get_serializer(self, doc: DoclingDocument) -> ChunkingDocSerializer:
        return ChunkingDocSerializer(doc=doc, table_serializer=MarkdownTableSerializer())


class DocumentChunker:
    def __init__(self, target: int, request_limit: int):
        self.request_limit = request_limit
        self.target = min(target, request_limit)
        self.chunker = HybridChunker(
            tokenizer=ByteTokenizer(max_tokens=self.target),
            merge_peers=True,
            repeat_table_header=True,
            omit_header_on_overflow=False,
            serializer_provider=RowPreservingSerializerProvider(),
        )

    @property
    def settings(self) -> dict:
        return {
            "implementation": "docling-hybrid-utf8-markdown-v1",
            "target_estimated_tokens": self.target,
            "max_input_bytes": self.request_limit,
            "repeat_table_header": True,
        }

    def chunks(self, converted: ConvertedSource) -> Iterator[PreparedChunk]:
        source = converted.source
        document = converted.document
        for position, chunk in enumerate(self.chunker.chunk(dl_doc=document), 1):
            body = chunk.text
            if not body.strip():
                continue
            search = self.chunker.contextualize(chunk=chunk)
            estimated = estimated_embedding_tokens(search)
            if estimated > self.request_limit:
                raise SourceError(
                    f"Chunk {position} is {estimated} UTF-8 bytes after adding context. "
                    f"Request limit is {self.request_limit}. Reduce section or table size."
                )
            refs = list(dict.fromkeys(item.self_ref for item in chunk.meta.doc_items))
            pages = (
                sorted({prov.page_no for item in chunk.meta.doc_items for prov in item.prov})
                if source.file_type == FileType.PDF
                else []
            )
            headings = list(chunk.meta.headings or [])
            if source.file_type == FileType.PDF and not pages:
                converted.warnings.append(f"Chunk {position} has no PDF page provenance")
            key = stable_id(
                source.document_id,
                converted.content_hash,
                json.dumps(converted.parser, sort_keys=True),
                json.dumps(self.settings, sort_keys=True),
                position,
            )
            yield {
                "chunk_key": key,
                "body_text": body,
                "search_text": search,
                "metadata": {
                    "document_id": source.document_id,
                    "source_namespace": source.namespace,
                    "source_path": source.relative_path,
                    "title": source.path.stem,
                    "file_type": source.file_type.value,
                    "document_type": source.document_type,
                    "ingestion_mode": source.ingestion_mode.value,
                    "content_hash": converted.content_hash,
                    "chunk_ordinal": position,
                    "pages": pages,
                    "heading_path": headings,
                    "section": " > ".join(headings) or f"Document chunk {position}",
                    "source_item_refs": refs,
                    "token_count": estimated,
                    "token_count_method": "utf8_bytes_estimate",
                },
            }


def to_node(chunk: PreparedChunk) -> TextNode:
    """Keep the evidence body available and prevent implicit metadata injection."""
    metadata = {**chunk["metadata"], "body_text": chunk["body_text"]}
    return TextNode(
        id_=chunk["chunk_key"],
        text=chunk["search_text"],
        metadata=metadata,
        excluded_embed_metadata_keys=list(metadata),
        excluded_llm_metadata_keys=list(metadata),
        relationships={NodeRelationship.SOURCE: RelatedNodeInfo(node_id=metadata["document_id"])},
    )
