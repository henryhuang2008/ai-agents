from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qdrant
from qdrant_client.conversions.common_types import PointId
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from devops_rag.lib.sparse import SPARSE_ENCODER_VERSION, lexical_terms
from devops_rag.lib.vector_store import (
    DENSE_VECTOR_NAME,
    SPARSE_VECTOR_NAME,
    create_vector_store,
)
from devops_rag.models.documents import EmbeddedChunk
from devops_rag.models.retrieval import RetrievedChunk, StoredChunkMetadata

if TYPE_CHECKING:
    from llama_index.core.schema import BaseNode
    from llama_index.core.vector_stores.types import (
        VectorStoreQuery,
        VectorStoreQueryResult,
    )


class VectorStorageError(RuntimeError):
    pass


def _version_filter(version: str | None) -> qdrant.Filter | None:
    if version is None:
        return None
    return qdrant.Filter(
        should=[
            qdrant.FieldCondition(
                key="kubernetes_version", match=qdrant.MatchValue(value=version)
            ),
            qdrant.Filter(
                must=[
                    qdrant.FieldCondition(
                        key="source_type", match=qdrant.MatchValue(value="runbook")
                    ),
                    qdrant.IsEmptyCondition(
                        is_empty=qdrant.PayloadField(key="kubernetes_version")
                    ),
                ]
            ),
        ]
    )


def _retrieved_chunk(node: BaseNode, score: float) -> RetrievedChunk:
    try:
        metadata = StoredChunkMetadata.model_validate(node.metadata)
    except ValidationError as error:
        raise VectorStorageError(
            f"Invalid source metadata for chunk {node.node_id}."
        ) from error
    if metadata.chunk_id != node.node_id:
        raise VectorStorageError(f"Stored chunk ID does not match {node.node_id}.")
    return RetrievedChunk(metadata=metadata, text=node.get_content(), score=score)


def _parse_search_result(result: VectorStoreQueryResult) -> list[RetrievedChunk]:
    nodes, scores = result.nodes or [], result.similarities or []
    if len(nodes) != len(scores):
        raise VectorStorageError("Qdrant returned incomplete similarity results.")
    return [
        _retrieved_chunk(node, score) for node, score in zip(nodes, scores, strict=True)
    ]


def _node_metadata(embedded: EmbeddedChunk) -> dict[str, object]:
    meta = embedded.chunk.metadata
    payload = meta.source.model_dump(mode="json", exclude={"path"})
    payload.update(
        chunk_id=meta.chunk_id,
        content_hash=meta.content_hash,
        index_hash=meta.index_hash,
        embedding_model=meta.embedding_model,
        chunk_index=meta.chunk_index,
        indexed_at=meta.indexed_at.isoformat(),
    )
    return payload


def _to_node(embedded: EmbeddedChunk) -> BaseNode:
    from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode

    chunk = embedded.chunk
    meta = chunk.metadata
    metadata = _node_metadata(embedded)
    return TextNode(
        id_=meta.chunk_id,
        text=chunk.text,
        metadata=metadata,
        excluded_embed_metadata_keys=list(metadata),
        embedding=embedded.embedding,
        relationships={
            NodeRelationship.SOURCE: RelatedNodeInfo(node_id=meta.source.document_id)
        },
    )


class VectorRepository:
    def __init__(self, client: AsyncQdrantClient, collection_name: str) -> None:
        self._client = client
        self._collection = collection_name

    async def is_ready(self) -> bool:
        try:
            await self._client.get_collections()
        except (ResponseHandlingException, UnexpectedResponse):
            return False
        return True

    async def ensure_collection(
        self,
        dimensions: int,
        embedding_model: str,
        *,
        hybrid: bool = False,
    ) -> None:
        if not await self._collection_exists():
            await self._create_collection(dimensions, embedding_model, hybrid=hybrid)
        info = await self._get_collection()
        self._validate_collection(info, dimensions, embedding_model)
        if hybrid:
            self._validate_sparse_collection(info)
        elif SPARSE_VECTOR_NAME in (info.config.params.sparse_vectors or {}):
            raise VectorStorageError(
                "Select hybrid mode when ingesting into a hybrid collection."
            )
        if "document_id" not in info.payload_schema:
            await self._create_document_index()

    async def document_point_ids(self, document_id: str) -> set[str]:
        result: set[str] = set()
        offset: PointId | None = None
        while True:
            points, offset = await self._scroll_document(document_id, offset)
            result.update(str(point.id) for point in points)
            if offset is None:
                return result

    async def upsert_chunks(
        self, chunks: list[EmbeddedChunk], *, hybrid: bool = False
    ) -> None:
        store = create_vector_store(self._client, self._collection, hybrid=hybrid)
        nodes = [_to_node(chunk) for chunk in chunks]
        try:
            await store.async_add(nodes)
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(f"Qdrant upsert failed: {error}") from error

    async def search(
        self,
        vector: list[float],
        top_k: int,
        *,
        embedding_model: str,
        kubernetes_version: str | None = None,
        query_text: str | None = None,
    ) -> list[RetrievedChunk]:
        info = await self._get_collection()
        self._validate_collection(info, len(vector), embedding_model)
        if query_text is not None:
            self._validate_sparse_collection(info)
        query = self._build_query(vector, top_k, query_text)
        return await self._execute_search(query, kubernetes_version)

    def _build_query(
        self, vector: list[float], top_k: int, text: str | None
    ) -> VectorStoreQuery:
        from llama_index.core.vector_stores.types import (
            VectorStoreQuery,
            VectorStoreQueryMode,
        )

        hybrid = bool(text and lexical_terms(text))
        return VectorStoreQuery(
            query_embedding=vector,
            query_str=text,
            similarity_top_k=top_k,
            sparse_top_k=top_k,
            hybrid_top_k=top_k,
            mode=VectorStoreQueryMode.HYBRID
            if hybrid
            else VectorStoreQueryMode.DEFAULT,
        )

    async def _execute_search(
        self,
        query: VectorStoreQuery,
        kubernetes_version: str | None,
    ) -> list[RetrievedChunk]:
        from llama_index.core.vector_stores.types import VectorStoreQueryMode

        store = create_vector_store(
            self._client,
            self._collection,
            hybrid=query.mode == VectorStoreQueryMode.HYBRID,
        )
        try:
            result = await store.aquery(
                query, qdrant_filters=_version_filter(kubernetes_version)
            )
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Qdrant similarity search failed: {error}"
            ) from error
        return _parse_search_result(result)

    async def delete_points(self, ids: set[str]) -> None:
        if not ids:
            return
        try:
            await self._client.delete(
                collection_name=self._collection,
                points_selector=qdrant.PointIdsList(points=sorted(ids)),
                wait=True,
            )
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Qdrant point deletion failed: {error}"
            ) from error

    async def _collection_exists(self) -> bool:
        try:
            return await self._client.collection_exists(self._collection)
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Cannot reach Qdrant collection: {error}"
            ) from error

    async def _get_collection(self) -> qdrant.CollectionInfo:
        try:
            return await self._client.get_collection(self._collection)
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Cannot inspect Qdrant collection: {error}"
            ) from error

    async def _create_collection(
        self, dimensions: int, embedding_model: str, *, hybrid: bool
    ) -> None:
        dense = qdrant.VectorParams(size=dimensions, distance=qdrant.Distance.COSINE)
        sparse = qdrant.SparseVectorParams(modifier=qdrant.Modifier.IDF)
        metadata = {"embedding_model": embedding_model}
        if hybrid:
            metadata["sparse_encoder"] = SPARSE_ENCODER_VERSION
        try:
            await self._client.create_collection(
                collection_name=self._collection,
                vectors_config={DENSE_VECTOR_NAME: dense},
                sparse_vectors_config={SPARSE_VECTOR_NAME: sparse} if hybrid else None,
                metadata=metadata,
            )
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Cannot create Qdrant collection: {error}"
            ) from error

    async def _create_document_index(self) -> None:
        try:
            await self._client.create_payload_index(
                collection_name=self._collection,
                field_name="document_id",
                field_schema=qdrant.PayloadSchemaType.KEYWORD,
                wait=True,
            )
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(f"Cannot index document IDs: {error}") from error

    def _validate_collection(
        self,
        info: qdrant.CollectionInfo,
        dimensions: int,
        embedding_model: str,
    ) -> None:
        vectors = info.config.params.vectors
        dense = vectors.get(DENSE_VECTOR_NAME) if isinstance(vectors, dict) else vectors
        if dense is None or dense.size != dimensions:
            raise VectorStorageError(
                f"Collection {self._collection} has incompatible vector dimensions; "
                f"expected {dimensions}. Select a new collection."
            )
        if dense.distance != qdrant.Distance.COSINE:
            raise VectorStorageError("Collection must use cosine distance.")
        metadata = info.config.metadata or {}
        if metadata.get("embedding_model") != embedding_model:
            raise VectorStorageError(
                f"Collection {self._collection} has an incompatible embedding model. "
                "Select a new collection."
            )

    def _validate_sparse_collection(self, info: qdrant.CollectionInfo) -> None:
        sparse = (info.config.params.sparse_vectors or {}).get(SPARSE_VECTOR_NAME)
        if sparse is None or sparse.modifier != qdrant.Modifier.IDF:
            raise VectorStorageError(
                "Missing lexical sparse vector. Select a hybrid collection."
            )
        if (info.config.metadata or {}).get("sparse_encoder") != SPARSE_ENCODER_VERSION:
            raise VectorStorageError("Collection has an incompatible sparse encoder.")

    async def _scroll_document(
        self,
        document_id: str,
        offset: PointId | None,
    ) -> tuple[list[qdrant.Record], PointId | None]:
        condition = qdrant.FieldCondition(
            key="document_id",
            match=qdrant.MatchValue(value=document_id),
        )
        try:
            return await self._client.scroll(
                collection_name=self._collection,
                limit=256,
                scroll_filter=qdrant.Filter(must=[condition]),
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
        except (ResponseHandlingException, UnexpectedResponse) as error:
            raise VectorStorageError(
                f"Cannot read document {document_id}: {error}"
            ) from error
