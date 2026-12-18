"""Verify current analyst permissions using the live local PostgreSQL database."""

from datetime import datetime, timezone
import os
from pathlib import Path
import unittest
import uuid

import psycopg
from psycopg import sql

from grounding.artifacts import PublishedCatalog, fingerprint, read_published_catalog
from grounding.live_access import authorize_profile, inspect_current
from settings import OnlineSettings


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("OLIST_GROUNDING_INTEGRATION") == "1", "Requires the local PostgreSQL database")
class LiveAccessTests(unittest.TestCase):
    def test_actual_analyst_permissions_match_published_profiles(self):
        published = read_published_catalog(ROOT.parent / "data" / "catalog")
        for profile in ("sales", "delivery"):
            settings = OnlineSettings.from_environment(profile)
            context = published.catalog["profiles"][profile]
            access = authorize_profile(settings, published, context)
            self.assertEqual(set(context["objects"]), set(access["objects"]))
            self.assertEqual(0, access["withheld_count"])

    @unittest.skipUnless(os.getenv("TEST_POSTGRES_ADMIN_DSN"), "Optional isolated permission fixture requires a test administrator DSN")
    def test_live_permission_revocation_withholds_previously_approved_object(self):
        settings = OnlineSettings.from_environment("sales")
        schema = f"grounding_fixture_{uuid.uuid4().hex[:12]}"
        namespace = sql.Identifier(schema)
        view = sql.Identifier(schema, "report")
        object_id = f"{schema}.report"
        with psycopg.connect(os.environ["TEST_POSTGRES_ADMIN_DSN"], connect_timeout=10) as admin:
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
            admin.execute(sql.SQL("CREATE VIEW {} AS SELECT 1 AS id").format(view))
            admin.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO olist_sales").format(namespace))
            admin.execute(sql.SQL("GRANT SELECT (id) ON {} TO olist_sales").format(view))
        try:
            with psycopg.connect(settings.query_dsn, options="-c search_path=pg_catalog", connect_timeout=10) as db:
                observed, _ = inspect_current(db, [object_id])
            context = {"database_role": "olist_sales", "objects": {object_id: {
                "id": object_id, "source_fingerprint": fingerprint(observed[object_id]),
                "columns": [{"name": "id"}],
            }}, "relationships": [], "guidance": []}
            published = PublishedCatalog("fixture", Path("fixture"), {"source_database": "commerce_analytics"}, {}, datetime.now(timezone.utc))
            self.assertEqual({object_id}, set(authorize_profile(settings, published, context)["objects"]))

            with psycopg.connect(os.environ["TEST_POSTGRES_ADMIN_DSN"], connect_timeout=10) as admin:
                admin.execute(sql.SQL("REVOKE SELECT (id) ON {} FROM olist_sales").format(view))
            revoked = authorize_profile(settings, published, context)
            self.assertEqual({}, revoked["objects"])
            self.assertEqual(1, revoked["withheld_count"])
        finally:
            with psycopg.connect(os.environ["TEST_POSTGRES_ADMIN_DSN"], connect_timeout=10) as admin:
                admin.execute(sql.SQL("DROP VIEW {}").format(view))
                admin.execute(sql.SQL("DROP SCHEMA {}").format(namespace))
