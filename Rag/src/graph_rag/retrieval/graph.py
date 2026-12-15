"""Bounded traversal across graph assertions with eligible source evidence."""

from dataclasses import dataclass, field

from graph_rag.ingestion.extraction import identifiers, normalized
from graph_rag.retrieval.hybrid import fetch_chunks, scope_filters


@dataclass
class Expansion:
    seeds: list[str] = field(default_factory=list)
    paths: list[dict] = field(default_factory=list)
    chunks: dict = field(default_factory=dict)

    @property
    def chunk_ids(self) -> list[str]:
        return list(dict.fromkeys(path["chunk_key"] for path in self.paths))


async def fetch_entities(client, snapshot, ids: set[str]) -> dict:
    if not ids:
        return {}
    response = await client.mget(index=snapshot.index("entities"), ids=sorted(ids))
    return {
        hit["_id"]: hit["_source"]
        for hit in response["docs"]
        if hit["found"] and hit["_source"]["generation_id"] == snapshot.generation
    }


def graph_query_ids(question: str) -> set[str]:
    return set().union(
        *(identifiers(question, kind) for kind in ("equipment", "incident", "procedure"))
    )


async def seed_entities(client, snapshot, question, baseline, options) -> list[str]:
    explicit = graph_query_ids(question)
    response = await client.search(
        index=snapshot.index("entities"),
        query={"terms": {"identifier": sorted(explicit)}}
        if explicit
        else {"terms": {"aliases": [normalized(question).casefold()]}},
        size=options.graph_seed_limit * 4,
        sort=[{"entity_id": "asc"}],
    )
    selected = {}
    for hit in response["hits"]["hits"]:
        entity = hit["_source"]
        if entity["generation_id"] != snapshot.generation:
            continue
        support = await fetch_chunks(
            client, snapshot, entity["evidence_chunks"], options, graph=True
        )
        if support:
            selected[hit["_id"]] = entity
    ranked = list(selected)
    # When explicit seeds exist, leave remaining expansion capacity for their neighbors.
    if not ranked:
        asset_ids = identifiers(question, "equipment")
        ids = [
            key
            for chunk in list(baseline.values())[: options.graph_seed_limit]
            if chunk["metadata"]["ingestion_mode"] == "graph_rag"
            for key in chunk["metadata"].get("entity_ids", [])
        ]
        entities = await fetch_entities(client, snapshot, set(ids))
        ranked.extend(
            key for key in ids if key in entities and in_asset_scope(entities[key], asset_ids)
        )
    return list(dict.fromkeys(ranked))[: options.graph_seed_limit]


def in_asset_scope(entity: dict, assets: set[str]) -> bool:
    if not assets:
        return True
    if entity["kind"] == "equipment" and entity["identifier"]:
        return entity["identifier"] in assets
    scope = entity["scope"]
    return not scope or scope in assets or len(scope) == 64  # document-scoped hash


async def expand_graph(client, snapshot, question, baseline, options) -> Expansion:
    if scope_filters(options, graph=True) == [{"match_none": {}}]:
        return Expansion()
    seeds = await seed_entities(client, snapshot, question, baseline, options)
    expansion = Expansion(seeds=seeds)
    assets = identifiers(question, "equipment")
    visited = set(seeds)
    used_relations = set()
    frontier = seeds
    for distance in range(1, options.graph_hops + 1):
        next_frontier = []
        for seed in frontier:
            remaining = options.graph_relation_limit - len(expansion.paths)
            if remaining <= 0:
                return expansion
            response = await client.search(
                index=snapshot.index("relations"),
                size=min(remaining, options.graph_relations_per_seed),
                sort=[{"relation_type": "asc"}, {"relation_id": "asc"}],
                query={
                    "bool": {
                        "filter": [
                            *scope_filters(options, graph=True, prefix=""),
                            {
                                "bool": {
                                    "should": [
                                        {"term": {"source_id": seed}},
                                        {"term": {"target_id": seed}},
                                    ],
                                    "minimum_should_match": 1,
                                }
                            },
                        ],
                        "must_not": [{"ids": {"values": sorted(used_relations)}}]
                        if used_relations
                        else [],
                    }
                },
            )
            edges = [hit["_source"] for hit in response["hits"]["hits"]]
            support = await fetch_chunks(
                client, snapshot, [edge["chunk_key"] for edge in edges], options, graph=True
            )
            neighbors = await fetch_entities(
                client,
                snapshot,
                {key for edge in edges for key in (edge["source_id"], edge["target_id"])},
            )
            for edge in edges:
                source, target = edge["source_id"], edge["target_id"]
                chunk = support.get(edge["chunk_key"])
                valid_asset = all(
                    key in neighbors and in_asset_scope(neighbors[key], assets)
                    for key in (source, target)
                )
                if (
                    edge["relation_id"] in used_relations
                    or not chunk
                    or not valid_asset
                    or edge["generation_id"] != snapshot.generation
                    or chunk["metadata"]["document_id"] != edge["document_id"]
                    or normalized(edge["quote"]) not in normalized(chunk["body_text"])
                ):
                    continue
                used_relations.add(edge["relation_id"])
                expansion.chunks[edge["chunk_key"]] = chunk
                expansion.paths.append(
                    {
                        "hop": distance,
                        "seed": seed,
                        "chunk_key": edge["chunk_key"],
                        "relation_id": edge["relation_id"],
                        "relation": edge["relation_type"],
                        "source": neighbors[source]["label"],
                        "target": neighbors[target]["label"],
                        "polarity": edge["polarity"],
                    }
                )
                neighbor = target if source == seed else source
                if neighbor not in visited and edge["polarity"] == "affirmed":
                    next_frontier.append(neighbor)
                    visited.add(neighbor)
        if not next_frontier:
            break
        frontier = next_frontier
    return expansion
