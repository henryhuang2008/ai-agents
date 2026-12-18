"""Build, validate, and publish a complete corpus generation."""

import json
import math
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from elasticsearch.helpers import async_bulk

from graph_rag.config import Settings
from graph_rag.ingestion.chunking import to_node
from graph_rag.ingestion.documents import discover_sources
from graph_rag.ingestion.extraction import GRAPH_VERSION, extract_graph, identifiers, normalized
from graph_rag.llm.deepseek import DeepSeekClient
from graph_rag.llm.embeddings import BailianEmbedding, estimated_embedding_tokens
from graph_rag.storage.cache import ResultCache, fingerprint, write_record
from graph_rag.storage.elasticsearch import create_chunk_store, create_elasticsearch_client
from graph_rag.storage.generations import (
    CONTROL_ID,
    SCHEMA_VERSION,
    CorpusError,
    Snapshot,
    create_staging,
    embedding_identity,
    publish,
    resolve_snapshot,
    validate_staging,
)


def load_prepared(path: Path) -> tuple[dict, list[dict]]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest["status"] != "prepared" or manifest["failures"] or not manifest["documents"]:
        raise CorpusError("Preparation did not finish successfully. Check its manifest.")
    documents = set()
    chunk_ids = set()
    chunks = []
    for record in manifest["documents"]:
        document_id = record["document_id"]
        if document_id in documents:
            raise CorpusError("Duplicate document ID in preparation manifest")
        documents.add(document_id)
        chunk_path = (path.parent / record["chunks_path"]).resolve()
        if not chunk_path.is_relative_to(path.parent.resolve()):
            raise CorpusError("Prepared chunk path points outside the batch directory")
        items = json.loads(chunk_path.read_text(encoding="utf-8"))
        if not items or len(items) != record["chunk_count"]:
            raise CorpusError("Prepared chunk count does not match its manifest")
        for item in items:
            meta = item["metadata"]
            if item["chunk_key"] in chunk_ids or not item["body_text"].strip():
                raise CorpusError("Prepared chunks contain a duplicate ID or empty text")
            chunk_ids.add(item["chunk_key"])
            checks = {
                "document_id": document_id,
                "content_hash": record["content_hash"],
                "source_namespace": record["namespace"],
                "source_path": record["relative_path"],
                "file_type": record["file_type"],
                "document_type": record["document_type"],
                "ingestion_mode": record["ingestion_mode"],
            }
            if any(meta[key] != value for key, value in checks.items()):
                raise CorpusError("Chunk metadata does not match its source manifest")
            if not meta["source_item_refs"] or not meta["section"]:
                raise CorpusError("Chunk lacks source references")
            if meta["token_count"] != estimated_embedding_tokens(item["search_text"]):
                raise CorpusError("Prepared chunk text size does not match its metadata")
        chunks.extend(items)
    return manifest, chunks


def verify_source_inventory(settings: Settings, source_root: Path, manifest: dict) -> None:
    sources, skipped = discover_sources(source_root, manifest["namespace"], settings.ingestion)
    manifest_records = {item["document_id"]: item for item in manifest["documents"]}
    if set(manifest_records) != {source.document_id for source in sources}:
        raise CorpusError("Source inventory changed during preparation. Prepare the corpus again.")
    if any(item["reason"] != "Unsupported file format" for item in skipped):
        raise CorpusError("A supported source is outside the configured input directory")
    for source in sources:
        record = manifest_records[source.document_id]
        if (
            record["content_hash"] != sha256(source.path.read_bytes()).hexdigest()
            or record["ingestion_mode"] != source.ingestion_mode
            or record["document_type"] != source.document_type
        ):
            raise CorpusError(f"Source content or routing changed: {source.relative_path}")


def check_vector(value: object, dimensions: int) -> list[float]:
    if (
        not isinstance(value, list)
        or len(value) != dimensions
        or any(type(item) not in (int, float) or not math.isfinite(item) for item in value)
        or not any(value)
    ):
        raise ValueError("Invalid embedding dimensions or values")
    return value


def document_vectors(embedder, cache, identity, chunks, batch_size):
    vectors = {}
    missing = defaultdict(list)
    for chunk in chunks:
        text = chunk["search_text"]
        cache_key = fingerprint([identity, "document", text])
        value = cache.get(cache_key, lambda item: check_vector(item, identity["dimensions"]))
        if value is None:
            missing[cache_key].append(chunk)
        else:
            vectors[chunk["chunk_key"]] = value
    keys = list(missing)
    for start in range(0, len(keys), batch_size):
        batch = keys[start : start + batch_size]
        texts = [missing[key][0]["search_text"] for key in batch]
        result = embedder.get_text_embedding_batch(texts)
        if len(batch) != len(result):
            raise CorpusError("Bailian returned the wrong number of vectors")
        for key, raw in zip(batch, result, strict=True):
            vector = check_vector(raw, identity["dimensions"])
            cache.put(key, vector)
            for chunk in missing[key]:
                vectors[chunk["chunk_key"]] = vector
    return vectors


def prepare_standard_rag(settings: Settings, chunks: list[dict], cache: ResultCache):
    """Embed every chunk, including chunks that will also have graph evidence."""
    identity = embedding_identity(settings)
    with BailianEmbedding(settings) as embedder:
        vectors = document_vectors(embedder, cache, identity, chunks, settings.embedding_batch_size)
        usage = embedder.usage
    return identity, vectors, usage


def prepare_graph_rag(settings: Settings, chunks: list[dict], modes: list[str], cache: ResultCache):
    """Extract graph evidence only for graph-enabled sources."""
    contract = {
        "endpoint": str(settings.deepseek_base_url).rstrip("/"),
        "model": settings.deepseek_model,
        "schema": GRAPH_VERSION,
        "max_output_tokens": settings.deepseek_max_output_tokens,
    }
    if "graph_rag" not in modes:
        return contract, {}, {}, {"requests": 0, "status": "not_requested"}

    graph_chunks = [chunk for chunk in chunks if chunk["metadata"]["ingestion_mode"] == "graph_rag"]
    with DeepSeekClient(settings) as deepseek:
        entities, relations = extract_graph(
            deepseek,
            cache,
            contract,
            graph_chunks,
            settings.ingestion.extraction_context_chunks,
        )
        usage = deepseek.usage
    return contract, entities, relations, usage


def associate_graph(chunks: list[dict], entities: dict, relations: dict) -> None:
    by_id = {chunk["chunk_key"]: chunk for chunk in chunks}
    related = defaultdict(set)
    for key, entity in entities.items():
        for chunk_key in entity["evidence_chunks"]:
            if by_id[chunk_key]["metadata"]["ingestion_mode"] != "graph_rag":
                raise CorpusError("Entity references standard-only evidence")
            related[chunk_key].add(key)
    for edge in relations.values():
        chunk = by_id[edge["chunk_key"]]
        endpoint_ids = {edge["source_id"], edge["target_id"]}
        if (
            not endpoint_ids.issubset(related[edge["chunk_key"]])
            or chunk["metadata"]["document_id"] != edge["document_id"]
            or normalized(edge["quote"]) not in normalized(chunk["body_text"])
        ):
            raise CorpusError("Relation endpoints or evidence are inconsistent")
    for chunk in chunks:
        chunk["metadata"]["entity_ids"] = sorted(related[chunk["chunk_key"]])


def add_source_metadata(chunks, documents):
    assets = defaultdict(set)
    revisions = {}
    for chunk in chunks:
        metadata = chunk["metadata"]
        assets[metadata["document_id"]].update(identifiers(chunk["body_text"], "equipment"))
    for chunk in chunks:
        metadata = chunk["metadata"]
        # Citation labels may display an explicit document revision. Authority is assessed
        # only from source passages, never from this label or the file modification time.
        title = " ".join(metadata["heading_path"])
        match = re.search(r"\brevision\s+(\d+)\b", title, re.I)
        if match:
            revisions.setdefault(metadata["document_id"], match[1])
    for item in [*chunks, *documents]:
        metadata = item.get("metadata", item)
        metadata["revision"] = revisions.get(metadata["document_id"], "")
        metadata["equipment_ids"] = sorted(assets[metadata["document_id"]])


async def index_records(client, snapshot, family, records):
    if records:
        await async_bulk(
            client,
            (
                {
                    "_op_type": "create",
                    "_index": snapshot.index(family),
                    "_id": key,
                    "_source": {**record, "generation_id": snapshot.generation},
                }
                for key, record in records.items()
            ),
            raise_on_error=True,
        )


def build_document_records(
    manifest, chunks, entities, relations, source_root, identity, graph_contract
):
    """Enrich evidence and build source records plus the snapshot control record."""
    associate_graph(chunks, entities, relations)
    add_source_metadata(chunks, manifest["documents"])
    documents_by_id = {record["document_id"]: record for record in manifest["documents"]}
    for relation in relations.values():
        relation["equipment_ids"] = documents_by_id[relation["document_id"]]["equipment_ids"]
    relation_counts = Counter(edge["document_id"] for edge in relations.values())
    documents = {}
    now = datetime.now(UTC).isoformat()
    for record in manifest["documents"]:
        doc_id = record["document_id"]
        uses_graph = record["ingestion_mode"] == "graph_rag"
        graph_status = "not_requested"
        if uses_graph:
            graph_status = "completed" if relation_counts[doc_id] else "completed_empty"
        documents[doc_id] = {
            **record,
            "kind": "source",
            "title": Path(record["relative_path"]).stem,
            "file_size": (source_root / record["relative_path"]).stat().st_size,
            "prepared_status": "prepared",
            "published_at": now,
            "embedding": identity,
            "chunking": manifest["chunking"],
            "routing": fingerprint([record["document_type"], record["ingestion_mode"]]),
            "graph_status": graph_status,
            "graph_extraction": graph_contract if uses_graph else None,
        }
    counts = {
        "documents": len(documents) + 1,
        "chunks": len(chunks),
        "entities": len(entities),
        "relations": len(relations),
    }
    documents[CONTROL_ID] = {
        "kind": "snapshot",
        "schema_version": SCHEMA_VERSION,
        "embedding": identity,
        "counts": counts,
        "namespace": manifest["namespace"],
        "published_at": now,
    }
    return documents, counts


async def index_chunks(client, snapshot, chunks, vectors):
    """Index prepared chunks with their vectors and verify their IDs."""
    nodes = []
    for chunk in chunks:
        chunk["metadata"]["generation_id"] = snapshot.generation
        node = to_node(chunk)
        node.embedding = vectors[chunk["chunk_key"]]
        nodes.append(node)
    store = create_chunk_store(snapshot.index("chunks"), client)
    ids = await store.async_add(nodes, create_index_if_not_exists=False)
    if set(ids) != set(vectors) or len(ids) != len(vectors):
        raise CorpusError("ElasticsearchStore did not preserve the prepared chunk IDs")


async def ingest_prepared(
    settings: Settings, manifest_path: Path, source_root: Path, *, prefix: str = "rag"
) -> dict:
    """Validate, build and publish a new generation, recording the outcome."""
    started = perf_counter()
    run_path = settings.resolve_path(settings.state_dir) / f"ingest-{uuid4().hex}.json"
    cache_root = settings.resolve_path(settings.state_dir) / "cache"
    vectors_cache = ResultCache(cache_root, "vectors")
    graph_cache = ResultCache(cache_root, "graph")
    report = {"status": "failed", "prefix": prefix, "report_path": str(run_path)}
    client = None
    try:
        manifest, chunks = load_prepared(manifest_path)
        verify_source_inventory(settings, source_root, manifest)
        modes = [record["ingestion_mode"] for record in manifest["documents"]]
        settings.validate_for_ingestion(modes)
        snapshot = Snapshot.new(prefix)
        client = create_elasticsearch_client(settings)
        previous = await resolve_snapshot(client, prefix, required=False)
        report.update(
            generation=snapshot.generation, previous=previous.generation if previous else None
        )

        identity, vectors, report["bailian"] = prepare_standard_rag(settings, chunks, vectors_cache)
        graph_contract, entities, relations, report["deepseek"] = prepare_graph_rag(
            settings, chunks, modes, graph_cache
        )

        documents, counts = build_document_records(
            manifest, chunks, entities, relations, source_root, identity, graph_contract
        )
        await create_staging(client, snapshot, settings.embedding_dimensions)
        for family, records in (
            ("documents", documents),
            ("entities", entities),
            ("relations", relations),
        ):
            await index_records(client, snapshot, family, records)
        await index_chunks(client, snapshot, chunks, vectors)
        await validate_staging(client, snapshot, counts, settings.embedding_dimensions)
        verify_source_inventory(settings, source_root, manifest)

        try:
            await publish(client, snapshot, previous)
        except Exception:
            report["status"] = "publication_unconfirmed"
            raise
        report.update(status="published", counts={**counts, "documents": len(documents) - 1})
        return report
    except Exception as exc:
        report["error_type"] = type(exc).__name__
        raise
    finally:
        if client:
            await client.close()
        report["elapsed_seconds"] = round(perf_counter() - started, 3)
        report["cache"] = {
            "vectors": {"hits": vectors_cache.hits, "misses": vectors_cache.misses},
            "graph": {"hits": graph_cache.hits, "misses": graph_cache.misses},
        }
        write_record(run_path, report)
