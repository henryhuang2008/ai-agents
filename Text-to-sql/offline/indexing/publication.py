"""Build, verify, and atomically activate complete LlamaIndex profile indexes."""

from datetime import datetime, timezone
from importlib.metadata import version as package_version
import json
from pathlib import Path
import re
import tempfile

import psycopg
from llama_index.core import StorageContext, VectorStoreIndex, load_index_from_storage

from catalog.publication import read_prepared_catalog, sha256, write_json_atomic
from catalog.refresh import REFRESH_LOCK
from catalog.snapshot import FORMAT_VERSION, fingerprint
from .bailian import BailianConfig, BailianEmbedding, valid_vector
from .documents import PREPROCESSING_VERSION, profile_documents


IDENTITY_FIELDS = (
    "source_catalog_version", "source_manifest_sha256", "embedding", "preprocessing_version",
    "llama_index_core_version", "profiles",
)


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object.")
    return value


def _version_id(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid indexed catalog version.")
    return value


def _checksums(directory: Path) -> dict[str, str]:
    checksums = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError("Indexed artifacts must be ordinary local files and directories.")
        if path.is_file():
            relative = path.relative_to(directory).as_posix()
            if relative != "manifest.json":
                checksums[relative] = sha256(path.read_bytes())
    return checksums


def _profile_identity(context: dict, nodes: list) -> dict:
    documents = [{"id": node.node_id, "text": node.text, "metadata": node.metadata} for node in nodes]
    return {
        "context_fingerprint": context["context_fingerprint"],
        "document_fingerprint": fingerprint(documents),
        "document_count": len(nodes),
        "object_count": len(context["objects"]),
        "document_objects": {node.node_id: node.metadata["object_id"] for node in nodes},
        "index_directory": f"indexes/{context['profile']}",
    }


def _read_version(directory: Path, expected_version: str) -> tuple[dict, dict]:
    manifest = _read_json(directory / "manifest.json")
    catalog = _read_json(directory / "catalog.json")
    identity = {field: manifest.get(field) for field in IDENTITY_FIELDS}
    if (manifest.get("artifact_format_version") != FORMAT_VERSION
            or manifest.get("index_state") != "ready"
            or manifest.get("catalog_version") != expected_version
            or fingerprint(identity) != expected_version
            or catalog.get("catalog_version") != expected_version
            or catalog.get("source_catalog_version") != manifest.get("source_catalog_version")
            or manifest.get("files") != _checksums(directory)
            or not isinstance(manifest.get("profiles"), dict)
            or not isinstance(catalog.get("profiles"), dict)
            or set(manifest["profiles"]) != set(catalog["profiles"])):
        raise ValueError("Indexed catalog is incomplete, incompatible, or failed integrity checks.")
    return manifest, catalog


def read_active_indexes(shared_dir: Path) -> tuple[dict, dict, dict, Path]:
    pointer = _read_json(shared_dir / "active.json")
    version = _version_id(pointer.get("catalog_version"))
    directory = shared_dir / "versions" / version
    manifest, catalog = _read_version(directory, version)
    if pointer.get("manifest_sha256") != sha256((directory / "manifest.json").read_bytes()):
        raise ValueError("Active indexed catalog manifest checksum does not match the pointer.")
    return pointer, manifest, catalog, directory


def _reopen(path: Path, nodes: list, embedding, dimensions: int):
    storage = StorageContext.from_defaults(persist_dir=str(path))
    index = load_index_from_storage(storage, embed_model=embedding)
    vectors = index.vector_store.data.embedding_dict
    if set(vectors) != {node.node_id for node in nodes}:
        raise ValueError("Persisted index document identifiers do not match the prepared profile.")
    for node in nodes:
        stored = index.docstore.get_document(node.node_id)
        if (not valid_vector(vectors[node.node_id], dimensions)
                or stored.text != node.text or stored.metadata != node.metadata):
            raise ValueError("Persisted index document or embedding does not match the prepared profile.")
    return index


def _build_index(path: Path, nodes: list, embedding, dimensions: int) -> None:
    vectors = embedding.get_text_embedding_batch([node.text for node in nodes]) if nodes else []
    if len(vectors) != len(nodes) or not all(valid_vector(vector, dimensions) for vector in vectors):
        raise ValueError("Embedding index received an incomplete or invalid vector batch.")
    for node, vector in zip(nodes, vectors, strict=True):
        node.embedding = vector
    index = VectorStoreIndex(nodes, embed_model=embedding, show_progress=False)
    index.storage_context.persist(persist_dir=str(path))
    _reopen(path, nodes, embedding, dimensions)


def publish_indexes(shared_dir: Path, config: BailianConfig, embedding) -> dict:
    """Build the current prepared candidate while holding the catalog refresh lock."""
    prepared, source_manifest, source_catalog = read_prepared_catalog(shared_dir)
    nodes_by_profile = {}
    profiles = {}
    for profile, context in sorted(source_catalog["profiles"].items()):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", profile) or context["profile"] != profile:
            raise ValueError("Invalid prepared catalog profile identifier.")
        if fingerprint({key: value for key, value in context.items() if key != "context_fingerprint"}) != context["context_fingerprint"]:
            raise ValueError("Prepared profile context fingerprint does not match its contents.")
        nodes = profile_documents(context, config.max_input_bytes)
        nodes_by_profile[profile] = nodes
        profiles[profile] = _profile_identity(context, nodes)

    identity = {
        "source_catalog_version": prepared["catalog_version"],
        "source_manifest_sha256": prepared["manifest_sha256"],
        "embedding": config.index_metadata(),
        "preprocessing_version": PREPROCESSING_VERSION,
        "llama_index_core_version": package_version("llama-index-core"),
        "profiles": profiles,
    }
    version = fingerprint(identity)
    versions = shared_dir / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    destination = versions / version
    active_path = shared_dir / "active.json"
    previous = _read_json(active_path) if active_path.is_file() else {}
    if previous:
        _version_id(previous.get("catalog_version"))

    indexed_catalog = {**source_catalog, "catalog_version": version,
                       "source_catalog_version": prepared["catalog_version"]}
    reused = destination.exists()
    if reused:
        manifest, saved = _read_version(destination, version)
        if saved != indexed_catalog:
            raise ValueError("Existing indexed catalog does not match the prepared candidate.")
        for profile, nodes in nodes_by_profile.items():
            _reopen(destination / "indexes" / profile, nodes, embedding, config.dimensions)
    else:
        with tempfile.TemporaryDirectory(dir=versions, prefix=".build-") as temporary:
            stage = Path(temporary)
            write_json_atomic(stage / "catalog.json", indexed_catalog)
            for profile, nodes in nodes_by_profile.items():
                _build_index(stage / "indexes" / profile, nodes, embedding, config.dimensions)
            manifest = {
                **identity,
                "artifact_format_version": FORMAT_VERSION,
                "catalog_version": version,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source_database": source_manifest["source_database"],
                "policy_version": source_manifest["policy_version"],
                "business_version": source_manifest["business_version"],
                "index_state": "ready",
                "files": _checksums(stage),
            }
            write_json_atomic(stage / "manifest.json", manifest)
            _read_version(stage, version)
            stage.rename(destination)

        _read_version(destination, version)

    current, _, _ = read_prepared_catalog(shared_dir)
    if any(current[key] != prepared[key] for key in ("catalog_version", "manifest_sha256")):
        raise ValueError("Prepared metadata changed during index generation. Retry the offline build.")

    pointer = {
        "catalog_version": version,
        "source_catalog_version": prepared["catalog_version"],
        "checked_at": current["checked_at"],
        "previous_version": previous.get("previous_version") if previous.get("catalog_version") == version
        else previous.get("catalog_version"),
        "manifest_sha256": sha256((destination / "manifest.json").read_bytes()),
    }
    write_json_atomic(active_path, pointer)
    return {**pointer, "profiles": profiles, "reused": reused, "created_at": manifest["created_at"]}


def build_indexes(catalog_dsn: str, shared_dir: Path, config: BailianConfig, embedding: BailianEmbedding) -> dict:
    """Serialize index activation with offline metadata refresh."""
    if not catalog_dsn:
        raise ValueError("OFFLINE_CATALOG_DSN is missing. Complete Stage 1 first.")
    with psycopg.connect(catalog_dsn, connect_timeout=10, autocommit=True,
                         options="-c search_path=pg_catalog -c statement_timeout=10000") as db:
        if db.info.user != "olist_catalog" or db.info.dbname != "commerce_analytics":
            raise ValueError("Use the dedicated local catalog login to publish indexes.")
        db.execute("SELECT pg_catalog.pg_advisory_lock(%s)", (REFRESH_LOCK,))
        return publish_indexes(shared_dir, config, embedding)


def verify_published_indexes(shared_dir: Path, config: BailianConfig, embedding, *, queries=None) -> dict:
    """Reopen every profile's published index and optionally perform retrieval checks."""
    pointer, manifest, catalog, directory = read_active_indexes(shared_dir)
    if manifest["embedding"] != config.index_metadata() or manifest["preprocessing_version"] != PREPROCESSING_VERSION:
        raise ValueError("Active index embedding configuration is incompatible with the requested provider.")
    outcomes = {}
    for profile, context in catalog["profiles"].items():
        nodes = profile_documents(context, config.max_input_bytes)
        if _profile_identity(context, nodes) != manifest["profiles"][profile]:
            raise ValueError("Stored profile index metadata is inconsistent with the published catalog.")
        index = _reopen(directory / "indexes" / profile, nodes, embedding, config.dimensions)
        result = {"documents": len(nodes), "objects": len(context["objects"])}
        if queries and profile in queries and nodes:
            question, expected = queries[profile]
            hits = index.as_retriever(similarity_top_k=min(2, len(nodes))).retrieve(question)
            objects = [hit.node.metadata["object_id"] for hit in hits]
            if expected not in objects or not set(objects) <= set(context["objects"]):
                raise ValueError(f"Retrieval verification failed for profile {profile}.")
            result["retrieved_objects"] = objects
            result["expected_object"] = expected
        outcomes[profile] = result
    return {"catalog_version": pointer["catalog_version"], "profiles": outcomes}
