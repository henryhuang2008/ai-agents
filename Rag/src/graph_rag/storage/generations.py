"""Versioned corpus indices and one atomic switch for all read aliases."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from elasticsearch import AsyncElasticsearch, NotFoundError

from graph_rag.config import Settings
from graph_rag.storage.elasticsearch import VECTOR_FIELD, chunk_index_definition

SCHEMA_VERSION = 2
FAMILIES = ("documents", "chunks", "entities", "relations")
CONTROL_ID = "_snapshot"


class CorpusError(RuntimeError):
    """The corpus is absent, incompatible, or failed a consistency check."""


def embedding_identity(settings: Settings) -> dict:
    return {
        "provider": "bailian-native",
        "endpoint": str(settings.embedding_base_url).rstrip("/"),
        "model": settings.embedding_model,
        "dimensions": settings.embedding_dimensions,
        "roles": ["document", "query"],
        "normalization": "provider values, cosine",
        "preprocessing": "docling contextual text, no prefixes",
    }


@dataclass(frozen=True)
class Snapshot:
    prefix: str
    generation: str

    def index(self, family: str) -> str:
        return f"{self.alias(family)}_{self.generation}"

    def alias(self, family: str) -> str:
        return f"{self.prefix}_{family}"

    @classmethod
    def new(cls, prefix: str) -> "Snapshot":
        validate_prefix(prefix)
        when = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        return cls(prefix, f"{when}-{uuid4().hex[:12]}")


def validate_prefix(prefix: str) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", prefix):
        raise CorpusError("Index prefix must use lowercase letters, digits, and underscores")


def mappings(dimensions: int) -> dict[str, dict]:
    def keyword(fields: str) -> dict:
        return {key: {"type": "keyword"} for key in fields.split()}

    chunks = chunk_index_definition(dimensions)
    metadata = chunks["mappings"]["properties"]["metadata"]["properties"]
    metadata.update(
        keyword("entity_ids equipment_ids source_namespace source_path content_hash revision")
    )
    metadata["pages"] = {"type": "integer"}
    for name in ("_node_content", "body_text"):
        metadata[name] = {"type": "text", "index": False}
    definitions = {"chunks": chunks}
    for family, fields in {
        "documents": "generation_id document_id relative_path namespace ingestion_mode "
        "document_type file_type content_hash graph_status revision kind",
        "entities": "generation_id entity_id kind identifier scope aliases evidence_chunks",
        "relations": "generation_id relation_id source_id target_id relation_type polarity "
        "chunk_key document_id content_hash ingestion_mode document_type file_type equipment_ids",
    }.items():
        definitions[family] = {
            "settings": {"number_of_shards": 1, "number_of_replicas": 0},
            "mappings": {"dynamic": False, "properties": keyword(fields)},
        }
    for definition in definitions.values():
        definition["mappings"]["_meta"] = {"rag_schema_version": SCHEMA_VERSION}
    return definitions


async def resolve_snapshot(
    client: AsyncElasticsearch, prefix: str, *, required: bool = True
) -> Snapshot | None:
    validate_prefix(prefix)
    aliases = {f"{prefix}_{family}": family for family in FAMILIES}
    try:
        response = await client.indices.get_alias(name=f"{prefix}_*")
    except NotFoundError:
        response = {}
    resolved = {}
    for concrete, entry in response.items():
        for alias in entry["aliases"].keys() & aliases.keys():
            if alias in resolved or not concrete.startswith(alias + "_"):
                raise CorpusError("Read aliases do not identify one complete generation")
            resolved[alias] = concrete.removeprefix(alias + "_")
    if not resolved:
        if required:
            raise CorpusError("No active corpus. Run scripts/ingest.py first.")
        return None
    generations = set(resolved.values())
    if resolved.keys() != aliases.keys() or len(generations) != 1:
        raise CorpusError("Read aliases refer to an incomplete or mixed generation")
    return Snapshot(prefix, generations.pop())


async def create_staging(client, snapshot: Snapshot, dimensions: int) -> None:
    for family, definition in mappings(dimensions).items():
        await client.indices.create(index=snapshot.index(family), **definition)


async def publish(client, snapshot: Snapshot, previous: Snapshot | None) -> None:
    actions = []
    for family in FAMILIES:
        alias = snapshot.alias(family)
        if previous:
            actions.append(
                {"remove": {"index": previous.index(family), "alias": alias, "must_exist": True}}
            )
        # A unique write-index marker also prevents two initial publishers from sharing an alias.
        # The application writes only to explicit staging indices.
        actions.append(
            {"add": {"index": snapshot.index(family), "alias": alias, "is_write_index": True}}
        )
    result = await client.indices.update_aliases(actions=actions)
    if not result["acknowledged"] or result.get("errors"):
        raise CorpusError("Alias publication was not acknowledged. Inspect the active aliases.")


async def snapshot_control(client, snapshot: Snapshot, settings: Settings) -> dict:
    record = (await client.get(index=snapshot.index("documents"), id=CONTROL_ID))["_source"]
    if record["generation_id"] != snapshot.generation or record["schema_version"] != SCHEMA_VERSION:
        raise CorpusError("Corpus schema is incompatible. Rebuild it with scripts/ingest.py.")
    if record["embedding"] != embedding_identity(settings):
        raise CorpusError(
            "Bailian settings differ from the active corpus. Restore them or reingest."
        )
    return record


async def validate_staging(client, snapshot: Snapshot, expected: dict, dimensions: int) -> None:
    for family, count in expected.items():
        index = snapshot.index(family)
        await client.indices.refresh(index=index)
        actual = (await client.count(index=index))["count"]
        if actual != count:
            raise CorpusError(f"{family} staging count differs from manifest ({actual}/{count})")
        mapping = (await client.indices.get_mapping(index=index))[index]["mappings"]
        if mapping["_meta"]["rag_schema_version"] != SCHEMA_VERSION:
            raise CorpusError("Staging index mapping has the wrong schema version")
        if family == "chunks" and mapping["properties"][VECTOR_FIELD]["dims"] != dimensions:
            raise CorpusError("Staging vector mapping has the wrong dimension")
