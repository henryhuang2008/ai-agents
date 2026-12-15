"""Catalog acceptance checks for the dedicated Stage 1 PostgreSQL database."""

import copy
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import psycopg
from dotenv import load_dotenv
from psycopg import sql

from text_to_sql.catalog.__main__ import connect_catalog, load_current_content
from text_to_sql.catalog.postgres import inspect_database
from text_to_sql.catalog.snapshot import (
    authorized_context,
    catalog_content,
    publish,
    read_snapshot,
    write_json,
)

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("OLIST_CATALOG_INTEGRATION") == "1", "Requires Stage 1 PostgreSQL")
class CatalogIntegrationTest(unittest.TestCase):
    def setUp(self):
        load_dotenv(ROOT / ".env")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def test_olist_matches_catalog_role_and_access_profiles(self):
        with connect_catalog() as db:
            content = load_current_content(db, ROOT)
        snapshot = publish(self.directory, content)
        self.assertEqual(snapshot, read_snapshot(self.directory))
        objects = content["objects"]
        self.assertEqual(objects["commerce.order_items"]["keys"][0]["columns"], ["order_id", "order_item_id"])
        price = next(column for column in objects["commerce.order_items"]["columns"] if column["name"] == "price")
        self.assertEqual(price["type"], "numeric(12,2)")
        self.assertFalse(price["nullable"])
        self.assertTrue(objects["analytics.sales_items"]["comment"])
        self.assertTrue(objects["analytics.sales_items"]["view_definition"])
        self.assertTrue(any(edge["source"] == "foreign_key" for edge in content["relationships"]))
        self.assertTrue(any(edge["source"] == "curated" for edge in content["relationships"]))
        self.assertEqual([], content["diagnostics"])

        expected = {
            "sales": {"analytics.sales_items", "analytics.sales_customer_repeat_yearly"},
            "delivery": {"analytics.delivery_orders", "analytics.seller_delivery_orders"},
        }
        for profile, names in expected.items():
            with self.subTest(profile=profile):
                authorized = authorized_context(snapshot, content, profile)
                self.assertEqual(names, set(authorized["objects"]))
                self.assertEqual([], authorized["relationships"])
                serialized = json.dumps(authorized)
                for private in ("commerce.", "customer_unique_id", "view_definition", "order_reviews"):
                    self.assertNotIn(private, serialized)
        sales = authorized_context(snapshot, content, "sales")["objects"]
        self.assertIn("item_sales", sales["analytics.sales_items"]["business"]["metrics"])

    def test_change_detection_and_live_permission_filtering(self):
        schema = "catalog_fixture_" + uuid.uuid4().hex[:12]
        namespace = sql.Identifier(schema)
        parent = sql.Identifier(schema, "parent")
        report = sql.Identifier(schema, "report")
        parent_id, report_id = f"{schema}.parent", f"{schema}.report"
        policy = {
            "version": 1,
            "schemas": [schema],
            "exposure": {report_id: ["id", "parent_id"], parent_id: ["id"]},
            "profiles": {"sales": {"database_role": "olist_sales", "objects": [report_id, parent_id]}},
        }
        business = {
            "version": 1,
            "objects": {report_id: {"grain": "One fixture row.", "columns": {"parent_id": "Approved link."}}},
            "relationships": [{
                "id": "report_parent", "from_object": report_id, "from_columns": ["parent_id"],
                "to_object": parent_id, "to_columns": ["id"], "cardinality": "many_to_one",
                "guidance": "Join using the reviewed key.",
            }],
        }
        with psycopg.connect(
            host="127.0.0.1", port=os.environ.get("OLIST_POSTGRES_PORT", "15432"),
            dbname="commerce_analytics", user="olist_admin",
            password=os.environ["OLIST_ADMIN_PASSWORD"], connect_timeout=5,
        ) as db:
            db.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO olist_sales").format(namespace))
            db.execute(sql.SQL("CREATE TABLE {} (id integer PRIMARY KEY)").format(parent))
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT 1 AS id, 1 AS parent_id").format(report))
            db.execute(sql.SQL("GRANT SELECT ON {} TO olist_sales").format(parent))
            db.execute(sql.SQL("GRANT SELECT (id, parent_id) ON {} TO olist_sales").format(report))

            def inspect():
                return catalog_content(inspect_database(db, policy), policy, business)

            baseline = inspect()
            first = publish(self.directory, baseline)
            same = publish(self.directory, inspect())
            self.assertEqual(first["version"], same["version"])
            self.assertEqual(first["published_at"], same["published_at"])
            self.assertEqual(1, len(authorized_context(first, baseline, "sales")["relationships"]))

            new_table = sql.Identifier(schema, "new_table")
            db.execute(sql.SQL("CREATE TABLE {} (part integer, FOREIGN KEY (part) REFERENCES {})")
                       .format(new_table, parent))
            db.execute(sql.SQL("GRANT SELECT ON {} TO olist_sales").format(new_table))
            db.execute(sql.SQL("CREATE OR REPLACE VIEW {} AS SELECT 1 AS id, 1 AS parent_id, "
                               "'new field'::text AS private_label").format(report))
            db.execute(sql.SQL("GRANT SELECT (private_label) ON {} TO olist_sales").format(report))
            db.execute(sql.SQL("COMMENT ON COLUMN {}.private_label IS 'internal comment'").format(report))
            changed = inspect()
            stale = authorized_context(first, changed, "sales")
            self.assertNotIn(report_id, stale["objects"])
            self.assertEqual([], stale["relationships"])
            second = publish(self.directory, changed)
            self.assertIn(f"{schema}.new_table", second["changes"]["added"])
            self.assertIn(report_id, second["changes"]["changed"])
            projected = authorized_context(second, changed, "sales")
            self.assertEqual({report_id, parent_id}, set(projected["objects"]))
            self.assertNotIn("private_label", json.dumps(projected))
            self.assertEqual("One fixture row.", projected["objects"][report_id]["business"]["grain"])

            db.execute(sql.SQL("REVOKE SELECT (parent_id) ON {} FROM olist_sales").format(report))
            revoked = inspect()
            self.assertNotIn(report_id, authorized_context(second, revoked, "sales")["objects"])
            third = publish(self.directory, revoked)
            self.assertEqual(["sales"], third["changes"]["eligibility_changed"])

            db.execute(sql.SQL("ALTER VIEW {} RENAME TO renamed_report").format(report))
            db.execute(sql.SQL("DROP TABLE {}").format(new_table))
            final = publish(self.directory, inspect())
            self.assertIn(f"{schema}.new_table", final["changes"]["removed"])
            self.assertIn({"from": report_id, "to": f"{schema}.renamed_report"},
                          final["changes"]["possible_renames"])
            self.assertTrue(any(item["kind"] == "missing_business_object" and item["object"] == report_id
                                for item in final["content"]["diagnostics"]))
            self.assertNotIn(f"{schema}.renamed_report", final["content"]["eligible"]["sales"])
            db.rollback()  # No fixture DDL or grants survive.

    def test_failed_publication_keeps_previous_snapshot(self):
        with connect_catalog() as db:
            content = load_current_content(db, ROOT)
        baseline = publish(self.directory, content)
        change = copy.deepcopy(content)
        change["business_version"] += 1

        def fail_current_file(path, value):
            if path.name == "current.json":
                raise OSError("simulated local publication failure")
            write_json(path, value)

        with patch("text_to_sql.catalog.snapshot.write_json", side_effect=fail_current_file):
            with self.assertRaisesRegex(OSError, "simulated local publication failure"):
                publish(self.directory, change)
        self.assertEqual(baseline, read_snapshot(self.directory))
