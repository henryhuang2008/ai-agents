from __future__ import annotations

from typing import TYPE_CHECKING

from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qdrant

from devops_rag.lib.sparse import encode_documents, encode_queries

if TYPE_CHECKING:
    from llama_index.core.schema import BaseNode
    from llama_index.core.vector_stores.types import VectorStoreQueryResult
    from llama_index.vector_stores.qdrant import QdrantVectorStore

DENSE_VECTOR_NAME = "text-dense"
SPARSE_VECTOR_NAME = "text-sparse-lexical"
RRF_RANK_CONSTANT = 60


def reciprocal_rank_fusion(
    dense_result: VectorStoreQueryResult,
    sparse_result: VectorStoreQueryResult,
    *,
    top_k: int,
    **kwargs: object,
) -> VectorStoreQueryResult:
    from llama_index.core.vector_stores.types import VectorStoreQueryResult

    nodes: dict[str, BaseNode] = {}
    scores: dict[str, float] = {}
    for result in (dense_result, sparse_result):
        for rank, node in enumerate(result.nodes or [], start=1):
            nodes[node.node_id] = node
            scores[node.node_id] = scores.get(node.node_id, 0.0) + 1 / (
                RRF_RANK_CONSTANT + rank
            )
    selected = sorted(scores, key=lambda key: (-scores[key], key))[:top_k]
    return VectorStoreQueryResult(
        nodes=[nodes[key] for key in selected],
        similarities=[scores[key] for key in selected],
        ids=selected,
    )


def create_vector_store(
    client: AsyncQdrantClient,
    collection: str,
    *,
    hybrid: bool = False,
) -> QdrantVectorStore:
    from llama_index.vector_stores.qdrant import QdrantVectorStore

    return QdrantVectorStore(
        collection_name=collection,
        aclient=client,
        dense_vector_name=DENSE_VECTOR_NAME,
        enable_hybrid=hybrid,
        sparse_vector_name=SPARSE_VECTOR_NAME,
        sparse_config=qdrant.SparseVectorParams(modifier=qdrant.Modifier.IDF)
        if hybrid
        else None,
        sparse_doc_fn=encode_documents if hybrid else None,
        sparse_query_fn=encode_queries if hybrid else None,
        hybrid_fusion_fn=reciprocal_rank_fusion if hybrid else None,
    )
