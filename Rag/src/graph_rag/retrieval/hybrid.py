"""Independent scoped keyword/dense searches and reciprocal rank fusion."""

import asyncio
from collections import defaultdict

from llama_index.core.vector_stores.types import VectorStoreQuery

from graph_rag.config import QueryFilters, RetrievalOptions
from graph_rag.ingestion.extraction import identifiers
from graph_rag.models import IngestionMode, RetrievalMode
from graph_rag.storage.elasticsearch import TEXT_FIELD, create_chunk_store


def scoped_options(question: str, options: RetrievalOptions) -> RetrievalOptions:
    if not options.scope_equipment:
        return options
    scope = tuple(sorted(identifiers(question, "equipment")))
    return options.model_copy(update={"equipment_scope": scope})


def scope_filters(
    options: RetrievalOptions, *, graph: bool = False, prefix: str = "metadata."
) -> list[dict]:
    filters: QueryFilters = options.filters
    modes = set(filters.ingestion_modes)
    if graph or options.mode == RetrievalMode.GRAPH_RAG:
        if modes and IngestionMode.GRAPH_RAG not in modes:
            return [{"match_none": {}}]
        modes = {IngestionMode.GRAPH_RAG}
    fields = {
        "document_id": filters.document_ids,
        "file_type": filters.file_types,
        "document_type": filters.document_types,
        "ingestion_mode": sorted(modes),
    }
    result = [{"terms": {prefix + name: list(values)}} for name, values in fields.items() if values]
    if options.equipment_scope:
        field = prefix + "equipment_ids"
        result.append(
            {
                "bool": {
                    "should": [
                        {"terms": {field: list(options.equipment_scope)}},
                        {"bool": {"must_not": [{"exists": {"field": field}}]}},
                    ],
                    "minimum_should_match": 1,
                }
            }
        )
    return result


def reciprocal_rank_fusion(*rankings: list[str]) -> list[str]:
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, key in enumerate(dict.fromkeys(ranking), 1):
            scores[key] += 1 / (60 + rank)
    return sorted(scores, key=lambda key: (-scores[key], key))


async def keyword_search(client, snapshot, question: str, options: RetrievalOptions) -> list[str]:
    result = await client.search(
        index=snapshot.index("chunks"),
        size=options.keyword_candidates,
        source=False,
        query={
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": question,
                            "fields": [TEXT_FIELD, TEXT_FIELD + ".cjk"],
                        }
                    }
                ],
                "filter": scope_filters(options),
            }
        },
    )
    return [hit["_id"] for hit in result["hits"]["hits"]]


async def dense_search(
    client, snapshot, vector: list[float], options: RetrievalOptions
) -> list[str]:
    store = create_chunk_store(snapshot.index("chunks"), client)
    result = await store.aquery(
        VectorStoreQuery(query_embedding=vector, similarity_top_k=options.vector_candidates),
        es_filter=scope_filters(options),
    )
    return list(result.ids or [])


async def search_passages(client, snapshot, question, vector, options):
    options = scoped_options(question, options)
    if vector is None:
        return await keyword_search(client, snapshot, question, options), []
    return await asyncio.gather(
        keyword_search(client, snapshot, question, options),
        dense_search(client, snapshot, vector, options),
    )


async def fetch_chunks(client, snapshot, ids: list[str], options: RetrievalOptions, *, graph=False):
    if not ids:
        return {}
    query = {"bool": {"filter": [{"ids": {"values": ids}}, *scope_filters(options, graph=graph)]}}
    result = await client.search(
        index=snapshot.index("chunks"),
        query=query,
        size=len(set(ids)),
        source_includes=["content", "metadata"],
    )
    chunks = {}
    for hit in result["hits"]["hits"]:
        source = hit["_source"]
        metadata = source["metadata"]
        if metadata["generation_id"] != snapshot.generation:
            continue
        chunks[hit["_id"]] = {
            "chunk_key": hit["_id"],
            "body_text": metadata["body_text"],
            "search_text": source["content"],
            "metadata": metadata,
        }
    return chunks
