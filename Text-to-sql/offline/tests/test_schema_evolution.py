"""Run a disposable schema evolution scenario through both independent projects."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from uuid import uuid4

from llama_index.core.embeddings import MockEmbedding
import psycopg
from psycopg import sql
import yaml

from catalog.refresh import refresh_catalog
from indexing.bailian import BailianConfig
from indexing.publication import build_indexes, read_active_indexes
from settings import OfflineSettings


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("OLIST_EVOLUTION_INTEGRATION") == "1", "Requires local Olist PostgreSQL and both environments")
class SchemaEvolutionTests(unittest.TestCase):
    def test_synthetic_targets_and_atomic_index_refresh(self):
        settings = OfflineSettings.from_environment()
        schema = "olist_evo_" + uuid4().hex[:10]
        namespace = sql.Identifier(schema)
        report, directory = (f"{schema}.seller_target_report", f"{schema}.seller_directory_report")
        config = BailianConfig("fixture", "https://dashscope.aliyuncs.com/compatible-mode/v1", "cn-beijing", "", "fixture-embedding", 3)
        with TemporaryDirectory(dir=ROOT / "data", prefix="evo-") as temporary, psycopg.connect(
            host="127.0.0.1", port=os.environ.get("OFFLINE_POSTGRES_PORT", "15432"), dbname="commerce_analytics",
            user="olist_admin", password=os.environ["OFFLINE_ADMIN_PASSWORD"], autocommit=True,
        ) as admin:
            root = Path(temporary)
            shared, private = root / "shared", root / "private"
            policy_path, business_path = root / "policy.yaml", root / "business.yaml"
            policy = {"version": 1, "schemas": [schema],
                      "exposure": {report: ["seller_id", "target_month", "late_delivery_target"]},
                      "profiles": {"delivery": {"database_role": "olist_delivery", "objects": [report]}}}
            business = {"version": 1, "objects": {
                report: {"description": "Synthetic seller targets and target rates", "grain": "One seller and target month",
                         "synonyms": ["seller targets", "target rates"]},
                directory: {"description": "Synthetic seller labels", "grain": "One seller", "synonyms": ["seller directory"]},
            }, "relationships": [{"id": "seller_target_directory", "from_object": report, "from_columns": ["seller_id"],
                                 "to_object": directory, "to_columns": ["seller_id"], "cardinality": "many_to_one",
                                 "guidance": "Join on seller ID."}]}
            business_path.write_text(yaml.safe_dump(business), encoding="utf-8")

            def refresh():
                policy_path.write_text(yaml.safe_dump(policy), encoding="utf-8")
                return refresh_catalog(settings.catalog_dsn, policy_path, business_path, private, shared)

            def probe(expected, embedding_config):
                from os import environ
                env = environ.copy()
                for secret_name in ("OFFLINE_ADMIN_PASSWORD", "OFFLINE_INGEST_DSN", "OFFLINE_CATALOG_DSN"):
                    env.pop(secret_name, None)
                env.update(STAGE8_CATALOG_DIR=str(shared), STAGE8_CONTEXT_PATH=str(root / "grounded.json"),
                           STAGE8_TARGET_REPORT=report, STAGE8_DIRECTORY_REPORT=directory, STAGE8_EXPECTED=expected,
                           DASHSCOPE_API_KEY="fixture", BAILIAN_BASE_URL=embedding_config.base_url,
                           BAILIAN_REGION=embedding_config.region, BAILIAN_WORKSPACE_ID="",
                           BAILIAN_EMBEDDING_MODEL=embedding_config.model,
                           BAILIAN_EMBEDDING_DIMENSIONS=str(embedding_config.dimensions),
                           BAILIAN_MAX_INPUT_BYTES=str(embedding_config.max_input_bytes))
                online = ROOT.parent / "online"
                subprocess.run([str(online / ".venv/Scripts/python.exe"), "-c",
                                "import runpy; runpy.run_path('tests/stage8_probe.py', run_name='__main__')"],
                               cwd=online, env=env, check=True, timeout=45)

            with admin.transaction():
                admin.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
                fixture = (ROOT / "migrations/fixtures/synthetic_seller_targets.sql").read_text(encoding="utf-8")
                admin.execute(sql.SQL(fixture).format(schema=namespace))
            target_view = sql.Identifier(schema, "seller_target_report")
            directory_view = sql.Identifier(schema, "seller_directory_report")
            targets = sql.Identifier(schema, "seller_targets")
            try:
                first = refresh()
                self.assertEqual(4, first["objects"])
                self.assertEqual([], first["eligible_objects"]["delivery"])
                admin.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO olist_delivery").format(namespace))
                admin.execute(sql.SQL("GRANT SELECT ON {}, {} TO olist_delivery").format(target_view, directory_view))
                self.assertEqual([report], refresh()["eligible_objects"]["delivery"])
                policy["version"] = 2
                policy["exposure"][directory] = ["seller_id", "seller_label"]
                policy["profiles"]["delivery"]["objects"].append(directory)
                approved = refresh()
                self.assertEqual(sorted((report, directory)), approved["eligible_objects"]["delivery"])
                first_index = build_indexes(settings.catalog_dsn, shared, config, MockEmbedding(embed_dim=3))
                probe("allowed", config)

                changed = replace(config, dimensions=4)
                started, release = Event(), Event()
                from indexing.publication import _build_index as real_build

                def pause_build(*args, **kwargs):
                    started.set()
                    if not release.wait(45):
                        raise TimeoutError("The test did not release the index build.")
                    return real_build(*args, **kwargs)

                with patch("indexing.publication._build_index", side_effect=pause_build), ThreadPoolExecutor(max_workers=2) as workers:
                    future = workers.submit(build_indexes, settings.catalog_dsn, shared, changed, MockEmbedding(embed_dim=4))
                    try:
                        self.assertTrue(started.wait(10))
                        self.assertEqual(first_index["catalog_version"], read_active_indexes(shared)[0]["catalog_version"])
                        probe("allowed", config)
                        second = workers.submit(build_indexes, settings.catalog_dsn, shared, changed, MockEmbedding(embed_dim=4))
                        self.assertFalse(second.done())
                    finally:
                        release.set()
                    updated_index = future.result(timeout=30)
                    self.assertTrue(second.result(timeout=30)["reused"])
                self.assertNotEqual(first_index["catalog_version"], updated_index["catalog_version"])
                self.assertEqual(first_index["catalog_version"], updated_index["previous_version"])

                with patch("indexing.publication._build_index", side_effect=RuntimeError("simulated index failure")):
                    with self.assertRaisesRegex(RuntimeError, "simulated index failure"):
                        build_indexes(settings.catalog_dsn, shared, replace(config, dimensions=5), MockEmbedding(embed_dim=5))
                self.assertEqual(updated_index["catalog_version"], read_active_indexes(shared)[0]["catalog_version"])
                probe("allowed", changed)
                admin.execute(sql.SQL("REVOKE SELECT ON {} FROM olist_delivery").format(target_view))
                probe("denied", changed)
                revoked = refresh()
                self.assertEqual([directory], revoked["eligible_objects"]["delivery"])

                admin.execute(sql.SQL("GRANT SELECT ON {} TO olist_delivery").format(target_view))
                admin.execute(sql.SQL("ALTER VIEW {} RENAME COLUMN target_month TO cohort_month").format(target_view))
                admin.execute(sql.SQL("ALTER TABLE {} ADD COLUMN private_note text").format(targets))
                admin.execute(sql.SQL("ALTER TABLE {} DROP CONSTRAINT seller_targets_seller_id_fkey").format(targets))
                probe("denied", changed)
                altered = refresh()
                self.assertIn(report, altered["changes"]["changed"])
                self.assertNotIn(report, altered["eligible_objects"]["delivery"])
                self.assertEqual(1, altered["relationships"])

                admin.execute(sql.SQL("DROP VIEW {}").format(target_view))
                removed = refresh()
                self.assertIn(report, removed["changes"]["removed"])
                self.assertEqual(0, removed["relationships"])
            finally:
                admin.execute(sql.SQL("DROP VIEW IF EXISTS {}, {}").format(target_view, directory_view))
                admin.execute(sql.SQL("DROP TABLE IF EXISTS {}, {}").format(targets, sql.Identifier(schema, "seller_directory")))
                admin.execute(sql.SQL("DROP SCHEMA {}").format(namespace))
