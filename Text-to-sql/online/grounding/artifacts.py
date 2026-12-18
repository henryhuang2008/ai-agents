from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version as package_version
import json
from pathlib import Path
import re


class CatalogArtifactError(ValueError):
    """The published catalog metadata cannot be opened."""


@dataclass(frozen=True)
class PublishedCatalog:
    version: str
    directory: Path
    manifest: dict
    catalog: dict
    checked_at: datetime


IDENTITY_FIELDS = (
    "source_catalog_version", "source_manifest_sha256", "embedding", "preprocessing_version",
    "llama_index_core_version", "profiles",
)


def fingerprint(value) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise CatalogArtifactError(f"Unable to read {path.name}") from exc


def _checksums(directory: Path) -> dict[str, str]:
    checksums = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise CatalogArtifactError("Indexed catalog contains a symbolic link")
        if path.is_file() and path != directory / "manifest.json":
            checksums[path.relative_to(directory).as_posix()] = _file_hash(path)
    return checksums


def _read_object(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogArtifactError(f"Unable to read {path.name}") from exc
    if not isinstance(value, dict):
        raise CatalogArtifactError(f"{path.name} must contain a JSON object")
    return value


def read_published_catalog(catalog_dir: Path, *, max_age_seconds: int = 86400) -> PublishedCatalog:
    """Pin and validate the complete version selected by the offline project."""
    active = _read_object(catalog_dir / "active.json")
    version = active.get("catalog_version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9a-f]{64}", version):
        raise CatalogArtifactError("Invalid catalog version in active.json")

    try:
        checked_at = datetime.fromisoformat(active["checked_at"])
        age = (datetime.now(timezone.utc) - checked_at).total_seconds()
    except (KeyError, TypeError, ValueError) as exc:
        raise CatalogArtifactError("Invalid catalog freshness timestamp") from exc
    if not 0 <= age <= max_age_seconds:
        raise CatalogArtifactError("Catalog freshness expired or invalid. Rerun offline/main.py.")

    directory = catalog_dir / "versions" / version
    if directory.is_symlink():
        raise CatalogArtifactError("Indexed catalog directory must be a local directory")
    manifest = _read_object(directory / "manifest.json")
    if manifest.get("artifact_format_version") != 1:
        raise CatalogArtifactError("Unsupported catalog artifact format")
    if manifest.get("catalog_version") != version:
        raise CatalogArtifactError("Manifest version does not match the active catalog")
    if manifest.get("index_state") != "ready":
        raise CatalogArtifactError("Catalog indexes are not ready. Rerun offline/main.py.")
    if active.get("manifest_sha256") != _file_hash(directory / "manifest.json"):
        raise CatalogArtifactError("Active manifest checksum does not match the pointer")
    if fingerprint({field: manifest.get(field) for field in IDENTITY_FIELDS}) != version:
        raise CatalogArtifactError("Indexed catalog identity does not match its version")
    if manifest.get("preprocessing_version") != 1 or manifest.get("llama_index_core_version") != package_version("llama-index-core"):
        raise CatalogArtifactError("Incompatible index format. Rerun offline/main.py with matching project dependencies.")
    if manifest.get("files") != _checksums(directory):
        raise CatalogArtifactError("Indexed catalog files failed integrity checks")

    catalog = _read_object(directory / "catalog.json")
    source_version = manifest.get("source_catalog_version")
    if (catalog.get("artifact_format_version") != 1 or catalog.get("catalog_version") != version
            or catalog.get("source_catalog_version") != source_version
            or active.get("source_catalog_version") != source_version):
        raise CatalogArtifactError("Catalog and manifest version identities do not match")

    profiles = catalog.get("profiles")
    profile_manifests = manifest.get("profiles")
    if not isinstance(profiles, dict) or not isinstance(profile_manifests, dict) or set(profiles) != set(profile_manifests):
        raise CatalogArtifactError("Catalog profile manifest is inconsistent")
    for profile, context in profiles.items():
        details = profile_manifests[profile]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", profile) or not isinstance(context, dict) or not isinstance(details, dict):
            raise CatalogArtifactError("Invalid catalog profile")
        objects = context.get("objects")
        document_objects = details.get("document_objects")
        context_hash = fingerprint({key: value for key, value in context.items() if key != "context_fingerprint"})
        if (context.get("profile") != profile or context.get("catalog_version") != source_version
                or context.get("context_fingerprint") != context_hash or details.get("context_fingerprint") != context_hash
                or not isinstance(objects, dict) or not isinstance(document_objects, dict)
                or not all(isinstance(name, str) and isinstance(value, str) for name, value in document_objects.items())
                or details.get("document_count") != len(document_objects) or details.get("object_count") != len(objects)
                or set(document_objects.values()) != set(objects)
                or details.get("index_directory") != f"indexes/{profile}"
                or not (directory / "indexes" / profile).is_dir()):
            raise CatalogArtifactError("Indexed profile metadata is inconsistent")
    return PublishedCatalog(version, directory, manifest, catalog, checked_at)
