from datetime import datetime, timedelta, timezone
import hashlib
from importlib.metadata import version as package_version
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from grounding.artifacts import CatalogArtifactError, fingerprint, read_published_catalog
from settings import OnlineSettings


class CatalogHandoffTests(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parents[1] / "reports"
        test_root.mkdir(exist_ok=True)
        self.tempdir = TemporaryDirectory(dir=test_root, prefix="cat-")
        self.addCleanup(self.tempdir.cleanup)
        self.catalog_dir = Path(self.tempdir.name)
        source_version = "a" * 64
        context = {"profile": "sales", "catalog_version": source_version, "database_role": "olist_sales",
                   "objects": {"analytics.sales_items": {"id": "analytics.sales_items"}},
                   "relationships": [], "guidance": []}
        context["context_fingerprint"] = fingerprint(context)
        identity = {
            "source_catalog_version": source_version, "source_manifest_sha256": "b" * 64,
            "embedding": {}, "preprocessing_version": 1, "llama_index_core_version": package_version("llama-index-core"),
            "profiles": {"sales": {"context_fingerprint": context["context_fingerprint"], "document_count": 1,
                                    "object_count": 1, "document_objects": {"node": "analytics.sales_items"},
                                    "index_directory": "indexes/sales"}},
        }
        self.version = fingerprint(identity)
        self.version_dir = self.catalog_dir / "versions" / self.version
        (self.version_dir / "indexes" / "sales").mkdir(parents=True)
        self.catalog = {
            "artifact_format_version": 1, "catalog_version": self.version,
            "source_catalog_version": source_version, "profiles": {"sales": context},
        }
        self.write_json(self.version_dir / "catalog.json", self.catalog)
        manifest = {**identity, "artifact_format_version": 1, "catalog_version": self.version,
                    "index_state": "ready", "files": {"catalog.json": self.hash_file(self.version_dir / "catalog.json")}}
        self.write_json(self.version_dir / "manifest.json", manifest)
        self.pointer = {"catalog_version": self.version, "source_catalog_version": source_version,
                        "checked_at": datetime.now(timezone.utc).isoformat(),
                        "manifest_sha256": self.hash_file(self.version_dir / "manifest.json")}
        self.write_json(self.catalog_dir / "active.json", self.pointer)

    def write_json(self, path, payload):
        path.write_text(json.dumps(payload), encoding="utf-8")

    def hash_file(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_read_fixture(self):
        published = read_published_catalog(self.catalog_dir)
        self.assertEqual(published.version, self.version)
        self.assertEqual(published.directory, self.version_dir)
        self.assertEqual(published.catalog, self.catalog)

    def test_mismatched_manifest(self):
        self.write_json(
            self.version_dir / "manifest.json",
            {"artifact_format_version": 1, "catalog_version": "wrong-version"},
        )
        with self.assertRaisesRegex(CatalogArtifactError, "does not match"):
            read_published_catalog(self.catalog_dir)

    def test_reject_path_traversal(self):
        self.write_json(self.catalog_dir / "active.json", {"catalog_version": "../other"})
        with self.assertRaisesRegex(CatalogArtifactError, "Invalid catalog version"):
            read_published_catalog(self.catalog_dir)

    def test_reject_stale_catalog(self):
        self.pointer["checked_at"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self.write_json(self.catalog_dir / "active.json", self.pointer)
        with self.assertRaisesRegex(CatalogArtifactError, "freshness"):
            read_published_catalog(self.catalog_dir)

    def test_reject_changed_artifact(self):
        self.write_json(self.version_dir / "catalog.json", {})
        with self.assertRaisesRegex(CatalogArtifactError, "integrity"):
            read_published_catalog(self.catalog_dir)


class OnlineSettingsTests(unittest.TestCase):
    def test_profile_credential_selection_and_secret_repr(self):
        environment = {
            "ONLINE_SALES_DSN": "postgresql://sales:sales-secret@localhost/commerce_analytics",
            "ONLINE_DELIVERY_DSN": "postgresql://delivery:delivery-secret@localhost/commerce_analytics",
            "DEEPSEEK_API_KEY": "generation-secret",
            "DASHSCOPE_API_KEY": "embedding-secret",
            "BAILIAN_EMBEDDING_DIMENSIONS": "1024",
        }
        with patch.dict(os.environ, environment, clear=True):
            sales = OnlineSettings.from_environment("sales")
            delivery = OnlineSettings.from_environment("delivery")

        self.assertEqual(sales.query_dsn, environment["ONLINE_SALES_DSN"])
        self.assertEqual(delivery.query_dsn, environment["ONLINE_DELIVERY_DSN"])
        for secret in ("sales-secret", "generation-secret", "embedding-secret"):
            self.assertNotIn(secret, repr(sales))

    def test_unknown_profile(self):
        with self.assertRaisesRegex(ValueError, "Unknown access profile"):
            OnlineSettings.from_environment("administrator")

    def test_invalid_embedding_dimensions(self):
        with patch.dict(os.environ, {"BAILIAN_EMBEDDING_DIMENSIONS": "0"}):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                OnlineSettings.from_environment("sales")


if __name__ == "__main__":
    unittest.main()
