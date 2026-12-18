import copy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import uuid

import psycopg
from psycopg import sql

from catalog.postgres import inspect_database
from catalog.publication import publish_prepared, read_prepared_catalog, write_json_atomic
from catalog.refresh import refresh_catalog
from catalog.snapshot import catalog_content, compare, project_catalog
from settings import OfflineSettings


ROOT = Path(__file__).resolve().parents[1]


def fixture_content():
    object_id = "analytics.report"
    inspection = {
        "database": "fixture",
        "server_version": 170000,
        "schemas": [{"name": "analytics", "comment": None}],
        "objects": {
            object_id: {
                "id": object_id, "schema_name": "analytics", "name": "report", "oid": 1,
                "kind": "view", "comment": "internal comment", "view_definition": "SELECT private_note FROM commerce.raw",
                "columns": [
                    {"name": name, "position": position, "type": "text", "nullable": True, "comment": None}
                    for position, name in enumerate(("amount", "private_note"), 1)
                ],
                "keys": [], "foreign_keys": [],
            },
        },
        "relationships": [],
        "readable_columns": {"olist_sales": {object_id: ["amount", "private_note"]}},
    }
    policy = {
        "version": 1, "schemas": ["analytics"], "exposure": {object_id: ["amount"]},
        "profiles": {"sales": {"database_role": "olist_sales", "objects": [object_id]}},
    }
    business = {
        "version": 1,
        "objects": {object_id: {
            "description": "Approved report.", "grain": "One row.",
            "columns": {"amount": "Visible amount.", "private_note": "Private text."},
            "metrics": {
                "visible_metric": {"formula": "amount", "description": "Visible amount.", "columns": ["amount"]},
                "private_metric": {"formula": "private_note", "description": "Private text.", "columns": ["private_note"]},
            },
        }},
    }
    return catalog_content(inspection, policy, business)


class CatalogPublicationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.private = Path(directory.name) / "offline"
        self.shared = Path(directory.name) / "shared"

    def test_profile_projection_and_immutable_prepared_version(self):
        content = fixture_content()
        first = publish_prepared(self.private, self.shared, content)
        _, first_manifest, catalog = read_prepared_catalog(self.shared)
        second = publish_prepared(self.private, self.shared, content)
        _, second_manifest, _ = read_prepared_catalog(self.shared)
        self.assertEqual(first["catalog_version"], second["catalog_version"])
        self.assertEqual(first_manifest, second_manifest)
        self.assertFalse((self.shared / "active.json").exists())
        projected = catalog["profiles"]["sales"]["objects"]["analytics.report"]
        self.assertEqual(["amount"], [column["name"] for column in projected["columns"]])
        self.assertEqual({"visible_metric"}, set(projected["business"]["metrics"]))
        for private in ("private_note", "internal comment", "commerce.raw", "view_definition"):
            self.assertNotIn(private, json.dumps(catalog))

    def test_failed_pointer_publication_keeps_previous_candidate(self):
        content = fixture_content()
        publish_prepared(self.private, self.shared, content)
        previous = read_prepared_catalog(self.shared)
        changed = copy.deepcopy(content)
        changed["business_version"] = 2

        def fail_pointer(path, value):
            if path.name == "prepared.json":
                raise OSError("simulated publication failure")
            write_json_atomic(path, value)

        with patch("catalog.publication.write_json_atomic", side_effect=fail_pointer):
            with self.assertRaisesRegex(OSError, "simulated publication failure"):
                publish_prepared(self.private, self.shared, changed)
        self.assertEqual(previous, read_prepared_catalog(self.shared))

    def test_catalog_checksum_rejects_tampering(self):
        summary = publish_prepared(self.private, self.shared, fixture_content())
        catalog = self.shared / "prepared" / summary["catalog_version"] / "catalog.json"
        catalog.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid metadata catalog version"):
            read_prepared_catalog(self.shared)


@unittest.skipUnless(os.getenv("OLIST_CATALOG_INTEGRATION") == "1", "Requires the Stage 1 PostgreSQL database")
class CatalogIntegrationTests(unittest.TestCase):
    def test_live_catalog_and_profiles(self):
        settings = OfflineSettings.from_environment()
        with TemporaryDirectory() as temporary:
            private = Path(temporary) / "offline"
            shared = Path(temporary) / "shared"
            first = refresh_catalog(settings.catalog_dsn, ROOT / "config/catalog-policy.yaml",
                                    ROOT / "config/business.yaml", private, shared)
            second = refresh_catalog(settings.catalog_dsn, ROOT / "config/catalog-policy.yaml",
                                     ROOT / "config/business.yaml", private, shared)
            self.assertEqual(first["catalog_version"], second["catalog_version"])
            self.assertEqual(12, first["objects"])
            self.assertEqual(7, first["relationships"])
            self.assertEqual([], first["diagnostics"])

            snapshot = json.loads((private / "versions" / f"{first['catalog_version']}.json").read_text(encoding="utf-8"))
            objects = snapshot["content"]["objects"]
            item = objects["commerce.order_items"]
            self.assertEqual(["order_id", "order_item_id"], item["keys"][0]["columns"])
            price = next(column for column in item["columns"] if column["name"] == "price")
            self.assertEqual("numeric(12,2)", price["type"])
            self.assertFalse(price["nullable"])
            self.assertTrue(objects["analytics.sales_items"]["comment"])
            self.assertTrue(objects["analytics.sales_items"]["view_definition"])

            _, _, catalog = read_prepared_catalog(shared)
            expected = {
                "sales": {"analytics.sales_items", "analytics.sales_customer_repeat_yearly"},
                "delivery": {"analytics.delivery_orders", "analytics.seller_delivery_orders"},
            }
            for profile, views in expected.items():
                self.assertEqual(views, set(catalog["profiles"][profile]["objects"]))
                self.assertEqual([], catalog["profiles"][profile]["relationships"])
            for private_text in ("commerce.", "customer_unique_id", "order_payments", "order_reviews", "view_definition"):
                self.assertNotIn(private_text, json.dumps(catalog))

    def test_schema_changes_and_permission_revocation(self):
        OfflineSettings.from_environment()
        schema = f"catalog_fixture_{uuid.uuid4().hex[:12]}"
        namespace = sql.Identifier(schema)
        report = sql.Identifier(schema, "report")
        parent = sql.Identifier(schema, "parent")
        report_id, parent_id = f"{schema}.report", f"{schema}.parent"
        policy = {
            "version": 1, "schemas": [schema],
            "exposure": {report_id: ["id", "parent_id"], parent_id: ["id"]},
            "profiles": {"sales": {"database_role": "olist_sales", "objects": [report_id, parent_id]}},
        }
        business = {
            "version": 1,
            "objects": {report_id: {"description": "Fixture report.", "grain": "One row."},
                        parent_id: {"description": "Fixture parent.", "grain": "One row."}},
            "relationships": [{"id": "report_parent", "from_object": report_id, "from_columns": ["parent_id"],
                               "to_object": parent_id, "to_columns": ["id"], "cardinality": "many_to_one",
                               "guidance": "Use the reviewed key."}],
        }
        with psycopg.connect(host="127.0.0.1", port=os.environ.get("OFFLINE_POSTGRES_PORT", "15432"),
                             dbname="commerce_analytics", user="olist_admin",
                             password=os.environ["OFFLINE_ADMIN_PASSWORD"], connect_timeout=10) as db:
            db.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO olist_sales").format(namespace))
            db.execute(sql.SQL("CREATE TABLE {} (id integer PRIMARY KEY)").format(parent))
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT 1 AS id, 1 AS parent_id").format(report))
            db.execute(sql.SQL("GRANT SELECT ON {} TO olist_sales").format(parent))
            db.execute(sql.SQL("GRANT SELECT (id, parent_id) ON {} TO olist_sales").format(report))

            def inspect():
                return catalog_content(inspect_database(db, policy), policy, business)

            baseline = inspect()
            self.assertEqual(1, len(project_catalog(baseline, "fixture")["profiles"]["sales"]["relationships"]))
            new_table = sql.Identifier(schema, "select")
            db.execute(sql.SQL("CREATE TABLE {} (part integer, FOREIGN KEY (part) REFERENCES {})").format(new_table, parent))
            db.execute(sql.SQL("GRANT SELECT ON {} TO olist_sales").format(new_table))
            db.execute(sql.SQL("CREATE OR REPLACE VIEW {} AS SELECT 1 AS id, 1 AS parent_id, 'private'::text AS private_label").format(report))
            db.execute(sql.SQL("GRANT SELECT (private_label) ON {} TO olist_sales").format(report))
            updated = inspect()
            delta = compare(baseline, updated)
            self.assertIn(f'{schema}."select"', delta["added"])
            self.assertIn(report_id, delta["changed"])
            self.assertNotIn("private_label", json.dumps(project_catalog(updated, "fixture")))
            self.assertNotIn(f'{schema}."select"', updated["eligible"]["sales"])

            db.execute(sql.SQL("REVOKE SELECT (parent_id) ON {} FROM olist_sales").format(report))
            revoked = inspect()
            self.assertNotIn(report_id, revoked["eligible"]["sales"])
            self.assertEqual(["sales"], compare(updated, revoked)["eligibility_changed"])

            db.execute(sql.SQL("ALTER VIEW {} RENAME TO renamed_report").format(report))
            db.execute(sql.SQL("DROP TABLE {}").format(new_table))
            final = inspect()
            delta = compare(updated, final)
            self.assertIn(f'{schema}."select"', delta["removed"])
            self.assertIn({"from": report_id, "to": f"{schema}.renamed_report"}, delta["possible_renames"])
            self.assertNotIn(f"{schema}.renamed_report", final["eligible"]["sales"])
            db.rollback()


if __name__ == "__main__":
    unittest.main()
