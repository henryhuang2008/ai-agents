"""Publish immutable metadata versions and keep the RAG active pointer separate."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from .snapshot import FORMAT_VERSION, compare, fingerprint, project_catalog


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object.")
    return value


def write_json_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _read_candidate(directory: Path, version: str) -> tuple[dict, dict]:
    manifest = _read_json(directory / "manifest.json")
    catalog_bytes = (directory / "catalog.json").read_bytes()
    catalog = json.loads(catalog_bytes)
    files = manifest.get("files")
    if (manifest.get("artifact_format_version") != FORMAT_VERSION
            or manifest.get("catalog_version") != version
            or manifest.get("index_state") != "metadata_only"
            or not isinstance(catalog, dict)
            or catalog.get("artifact_format_version") != FORMAT_VERSION
            or catalog.get("catalog_version") != version
            or not isinstance(catalog.get("profiles"), dict)
            or not isinstance(files, dict)
            or files.get("catalog.json") != sha256(catalog_bytes)):
        raise ValueError(f"Invalid metadata catalog version {version}.")
    return manifest, catalog


def read_prepared_catalog(directory: Path) -> tuple[dict, dict, dict]:
    """Read and verify the metadata candidate consumed by the offline index builder."""
    pointer = _read_json(directory / "prepared.json")
    version = pointer.get("catalog_version")
    if not isinstance(version, str) or re.fullmatch(r"[0-9a-f]{64}", version) is None:
        raise ValueError("Invalid version in prepared.json.")
    candidate = directory / "prepared" / version
    manifest, catalog = _read_candidate(candidate, version)
    if pointer.get("manifest_sha256") != sha256((candidate / "manifest.json").read_bytes()):
        raise ValueError("Prepared catalog manifest checksum does not match the pointer.")
    return pointer, manifest, catalog


def _read_private_snapshot(path: Path, version: str) -> dict:
    snapshot = _read_json(path)
    if snapshot.get("catalog_version") != version or fingerprint(snapshot.get("content")) != version:
        raise ValueError(f"Inconsistent internal catalog snapshot {version}.")
    return snapshot


def publish_prepared(private_dir: Path, shared_dir: Path, content: dict) -> dict:
    """Publish a metadata candidate, called while holding the offline refresh lock."""
    version = fingerprint(content)
    now = datetime.now(timezone.utc).isoformat()
    previous = {}
    before = {}
    if (shared_dir / "prepared.json").is_file():
        previous, _, _ = read_prepared_catalog(shared_dir)
        previous_version = previous["catalog_version"]
        before = _read_private_snapshot(private_dir / "versions" / f"{previous_version}.json", previous_version)["content"]

    changes = compare(before, content)
    private_path = private_dir / "versions" / f"{version}.json"
    if private_path.exists():
        private_record = _read_private_snapshot(private_path, version)
    else:
        private_record = {
            "catalog_version": version,
            "created_at": now,
            "previous_version": previous.get("catalog_version"),
            "changes": changes,
            "content": content,
        }
        write_json_atomic(private_path, private_record)

    prepared_root = shared_dir / "prepared"
    prepared_root.mkdir(parents=True, exist_ok=True)
    candidate = prepared_root / version
    projected = project_catalog(content, version)
    if candidate.exists():
        _, saved = _read_candidate(candidate, version)
        if saved != projected:
            raise ValueError(f"Metadata contents changed for immutable version {version}.")
    else:
        manifest = {
            "artifact_format_version": FORMAT_VERSION,
            "catalog_version": version,
            "created_at": private_record["created_at"],
            "source_database": content["database"],
            "source_fingerprint": version,
            "policy_version": content["policy_version"],
            "business_version": content["business_version"],
            "settings_fingerprint": content["settings_fingerprint"],
            "index_state": "metadata_only",
            "files": {"catalog.json": sha256(json_bytes(projected))},
        }
        with tempfile.TemporaryDirectory(dir=prepared_root, prefix=".build-") as temporary:
            stage = Path(temporary)
            write_json_atomic(stage / "catalog.json", projected)
            write_json_atomic(stage / "manifest.json", manifest)
            _read_candidate(stage, version)
            stage.rename(candidate)

    unchanged = previous.get("catalog_version") == version
    pointer = {
        "catalog_version": version,
        "checked_at": now,
        "previous_version": previous.get("previous_version") if unchanged else previous.get("catalog_version"),
        "manifest_sha256": sha256((candidate / "manifest.json").read_bytes()),
    }
    write_json_atomic(shared_dir / "prepared.json", pointer)
    return {
        **pointer,
        "objects": len(content["objects"]),
        "relationships": len(content["relationships"]),
        "eligible_objects": {profile: sorted(objects) for profile, objects in content["eligible"].items()},
        "changes": changes,
        "diagnostics": content["diagnostics"],
    }
