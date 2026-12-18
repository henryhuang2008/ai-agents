"""Recovery, API authorization, catalog evolution, and held-out comparison checks."""

import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import psycopg
import yaml
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg import sql

from test_stage3_grounding import FakeEmbeddings, settings
from text_to_sql.api.app import create_app
from text_to_sql.catalog.refresh import refresh_catalog
from text_to_sql.catalog.snapshot import read_snapshot
from text_to_sql.evaluation import comparable
from text_to_sql.execution.policy import QueryDenied
from text_to_sql.execution.runner import ExecutionError, execute_proposal
from text_to_sql.generation.contract import SQLProposal
from text_to_sql.grounding.__main__ import get_context
from text_to_sql.grounding.providers import BailianEmbedding
from text_to_sql.grounding.retrieval import Grounder, IndexNotReady
from text_to_sql.workflow import RecoveryLimits, intersect_context, run_query

ROOT = Path(__file__).resolve().parents[2]
ITEMS = "analytics.sales_items"
CONTEXT = {
    "profile": "sales", "catalog_version": "fixture", "context_fingerprint": "fixture",
    "objects": {ITEMS: {"id": ITEMS}}, "relationships": [],
}
APPROVED = {
    "status": "proposal", "sql": "SELECT COUNT(*) FROM analytics.sales_items", "parameters": [],
    "assumptions": [], "referenced_objects": [ITEMS], "trace": {"selected_objects": [ITEMS]},
}


class RecoveryTest(unittest.TestCase):
    def test_repair_scope_excludes_revoked_and_newly_granted_objects(self):
        second = "analytics.sales_customer_repeat_yearly"
        newly_granted = "analytics.other"
        initial = {**CONTEXT, "objects": {ITEMS: {"id": ITEMS}, second: {"id": second}}}
        fresh = {**CONTEXT, "objects": {second: {"id": second}, newly_granted: {"id": newly_granted}}}
        self.assertEqual({second: {"id": second}}, intersect_context(initial, fresh)["objects"])

    def run_case(self, replies, executions, repairs=1):
        with patch("text_to_sql.workflow.get_context", return_value=CONTEXT), patch(
            "text_to_sql.workflow.reporting_coverage", return_value=None
        ), patch("text_to_sql.workflow.generate_proposal", side_effect=replies) as chat, patch(
            "text_to_sql.workflow.execute_proposal", side_effect=executions
        ) as execute:
            result = run_query("Count delivered items in June 2018", "sales", root=ROOT,
                               catalog_only=True, limits=RecoveryLimits(repairs=repairs))
        return result, chat, execute

    def test_reference_repair_revalidates_and_empty_success_stops(self):
        empty = {"status": "success", "catalog_version": "fixture", "rows": [], "columns": ["count"]}
        result, chat, execute = self.run_case(
            [APPROVED, APPROVED], [ExecutionError("reference_error", "private-unavailable-name"), empty],
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(1, result["trace"]["repairs"])
        self.assertIn("empty", result["trace"]["phases"])
        self.assertEqual(2, execute.call_count)
        self.assertNotIn("private-unavailable-name", chat.call_args.kwargs["repair"])

    def test_policy_denials_are_terminal_and_malformed_repairs_are_bounded(self):
        result, chat, execute = self.run_case([APPROVED], [QueryDenied("private denial")])
        self.assertEqual("denied", result["status"])
        self.assertEqual(1, chat.call_count)
        self.assertEqual(1, execute.call_count)
        bad = {"status": "failure", "failure_code": "invalid_proposal", "trace": {"selected_objects": []}}
        result, chat, execute = self.run_case([bad, bad, bad], [], repairs=2)
        self.assertEqual("repair_exhausted", result["status"])
        self.assertEqual(3, chat.call_count)
        execute.assert_not_called()

    def test_provider_budget_stops_before_another_transport_call(self):
        from types import SimpleNamespace

        provider = SimpleNamespace(chat=lambda *_args, **_kwargs: SimpleNamespace(
            message=SimpleNamespace(content="not-json"), raw=None,
        ))
        from text_to_sql.grounding.providers import DeepSeekSettings
        config = DeepSeekSettings("fake", "https://api.deepseek.com", "deepseek-flash", 4, 1, 64)
        with patch("text_to_sql.workflow.get_context", return_value=CONTEXT), patch(
            "text_to_sql.workflow.reporting_coverage", return_value=None
        ), patch("text_to_sql.workflow.DeepSeekSettings.from_env", return_value=config), patch(
            "text_to_sql.workflow.deepseek_model", return_value=provider
        ) as client:
            result = run_query("Count June items", "sales", root=ROOT, catalog_only=True,
                               limits=RecoveryLimits(repairs=2, provider_requests=1))
        self.assertEqual("budget_exhausted", result["status"])
        self.assertEqual(1, client.call_count)
        self.assertEqual(0, client.call_args.args[0].retries)


class ApiTest(unittest.TestCase):
    def test_identity_clarification_concurrency_and_redacted_audit(self):
        tokens = {role: (role * 24) for role in ("sales", "delivery", "admin")}
        header = lambda role: {"Authorization": "Bearer " + tokens[role]}

        def workflow(question, role, **options):
            if question.startswith("Clarify") and not options["clarification"]:
                return {"status": "clarification", "message": "Which month?", "trace": {}}
            return {"status": "success", "rows": [[role]], "sql": "private-query-text",
                    "trace": {"repairs": 0, "selected_objects": ["private-table"], "model": "fixture"}}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("text_to_sql.api.app.run_query", side_effect=workflow), patch(
                "text_to_sql.api.app.refresh_catalog", return_value={"version": "fixture", "indexes": {}}
            ):
                with TestClient(create_app(root, tokens=tokens, catalog_only=True, refresh_interval=0)) as api:
                    self.assertEqual(401, api.post("/query", json={"question": "public"}).status_code)
                    self.assertEqual(403, api.post("/catalog/refresh", headers=header("sales")).status_code)
                    self.assertEqual(200, api.post("/catalog/refresh", headers=header("admin")).status_code)
                    self.assertEqual(422, api.post("/query", json={"question": "public", "profile": "delivery"},
                                                   headers=header("sales")).status_code)
                    requested = api.post("/query", json={"question": "Clarify private-question"}, headers=header("sales"))
                    clarify = {"clarification_id": requested.json()["clarification_id"], "answer": "private-answer"}
                    self.assertEqual(404, api.post("/clarifications", json=clarify, headers=header("delivery")).status_code)
                    self.assertEqual("success", api.post("/clarifications", json=clarify, headers=header("sales")).json()["status"])
                    self.assertEqual(404, api.post("/clarifications", json=clarify, headers=header("sales")).status_code)

                    with ThreadPoolExecutor(max_workers=2) as pool:
                        jobs = [pool.submit(api.post, "/query", json={"question": "private-question"},
                                            headers=header(role)) for role in ("sales", "delivery")]
                        payloads = [job.result().json() for job in jobs]
                    self.assertEqual([[["sales"]], [["delivery"]]], [item["rows"] for item in payloads])
                    self.assertEqual(2, len({item["request_id"] for item in payloads}))
                    self.assertNotIn("sql", payloads[0])
                    self.assertEqual(403, api.get("/metrics", headers=header("delivery")).status_code)
                    self.assertTrue(api.get("/metrics", headers=header("admin")).json()["events"])
            with closing(sqlite3.connect(root / "reports" / "api-audit.sqlite3")) as database:
                data = json.dumps(database.execute("SELECT * FROM events").fetchall())
            for private in ("private-question", "private-answer", "private-query-text", "private-table", tokens["sales"]):
                self.assertNotIn(private, data)

    def test_comparison_handles_order_nulls_money_and_dates(self):
        value = {"truncated": False, "columns": ["month", "money"], "rows": [
            ["2018-01-01T00:00:00", "1.2300"], ["2018-02-01", None],
        ]}
        other = {**value, "rows": [["2018-02-01", None], ["2018-01-01", "1.23"]]}
        self.assertEqual(comparable(value, ["date", "money"], False), comparable(other, ["date", "money"], False))
        self.assertNotEqual(comparable(value, ["date", "money"], True), comparable(other, ["date", "money"], True))


@unittest.skipUnless(os.environ.get("OLIST_EXECUTION_INTEGRATION") == "1", "Requires local Olist PostgreSQL")
class SchemaEvolutionTest(unittest.TestCase):
    def test_synthetic_targets_refresh_reindex_and_revocation(self):
        from types import SimpleNamespace

        load_dotenv(ROOT / ".env")
        schema = "olist_stage8_" + uuid4().hex[:12]
        namespace = sql.Identifier(schema)
        report = sql.Identifier(schema, "seller_target_report")
        targets = sql.Identifier(schema, "seller_targets")
        object_name = f"{schema}.seller_target_report"

        with tempfile.TemporaryDirectory() as directory, psycopg.connect(
            host="127.0.0.1", port=os.environ.get("OLIST_POSTGRES_PORT", "15432"), dbname="commerce_analytics",
            user="olist_admin", password=os.environ["OLIST_ADMIN_PASSWORD"], autocommit=True, connect_timeout=5,
        ) as db:
            root = Path(directory)
            (root / "configs" / "business").mkdir(parents=True)
            policy_file = root / "configs" / "catalog-policy.yaml"
            business_file = root / "configs" / "business" / "olist.yaml"
            policy = {"version": 1, "schemas": [schema],
                      "exposure": {object_name: ["seller_id", "target_month", "late_delivery_target"]},
                      "profiles": {"delivery": {"database_role": "olist_delivery", "objects": [object_name]}}}
            policy_file.write_text(yaml.safe_dump(policy), encoding="utf-8")
            business_file.write_text(yaml.safe_dump({"version": 1, "objects": {
                object_name: {"description": "Synthetic seller targets by month", "grain": "One seller and month",
                              "synonyms": ["seller target", "seller goal"], "columns": {"late_delivery_target": "Target rate"}},
            }}), encoding="utf-8")

            with db.transaction():
                db.execute(sql.SQL("CREATE SCHEMA {}").format(namespace))
                fixture = (ROOT / "migrations" / "fixtures" / "synthetic_seller_targets.sql").read_text(encoding="utf-8")
                db.execute(sql.SQL(fixture).format(schema=namespace))

            try:
                initial = refresh_catalog(root)
                self.assertEqual(3, initial["objects"])
                self.assertEqual([], initial["eligible_objects"]["delivery"])
                db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO olist_delivery").format(namespace))
                db.execute(sql.SQL("GRANT SELECT ON {} TO olist_delivery").format(report))

                cache = root / "data" / "catalog" / "grounding"

                def indexer(dimensions):
                    config = replace(settings(), dimensions=dimensions)
                    embedding = BailianEmbedding(config, SimpleNamespace(embeddings=FakeEmbeddings()))
                    return Grounder(embedding, config.index_metadata(), cache, [])

                first = indexer(256)
                approved = refresh_catalog(root, index_builder=first)
                self.assertEqual([object_name], approved["eligible_objects"]["delivery"])
                context = get_context(root, "delivery")
                self.assertIn(object_name, first.ground(context, "Show seller targets and target rates")["objects"])
                candidate = SQLProposal(status="proposal", sql=f"SELECT seller_id FROM {object_name} ORDER BY seller_id",
                                        parameters=[], referenced_objects=[object_name], assumptions=[])
                result = execute_proposal(candidate, "delivery", root=root)
                self.assertEqual(2, len(result["rows"]))

                second = indexer(128)
                started = Event()
                resume = Event()

                class PausedIndexer:
                    def prepare(self, context):
                        started.set()
                        if not resume.wait(5):
                            raise TimeoutError("test did not release refresh")
                        return second.prepare(context)

                with ThreadPoolExecutor(max_workers=1) as executor:
                    pending = executor.submit(refresh_catalog, root, index_builder=PausedIndexer())
                    try:
                        self.assertTrue(started.wait(5))
                        self.assertEqual(approved["indexes"], read_snapshot(root / "data" / "catalog")["indexes"])
                        self.assertEqual(2, len(execute_proposal(candidate, "delivery", root=root)["rows"]))
                    finally:
                        resume.set()
                    swapped = pending.result(timeout=10)
                self.assertNotEqual(approved["indexes"], swapped["indexes"])
                with self.assertRaises(IndexNotReady):
                    first.ground(get_context(root, "delivery"), "Show seller targets and target rates")

                db.execute(sql.SQL("COMMENT ON VIEW {} IS 'Reviewed synthetic reporting view'").format(report))
                with patch.object(second, "prepare", side_effect=RuntimeError("simulated index failure")):
                    with self.assertRaises(RuntimeError):
                        refresh_catalog(root, index_builder=second)
                self.assertEqual(swapped["version"], read_snapshot(root / "data" / "catalog")["version"])
                with self.assertRaises(QueryDenied):
                    execute_proposal(candidate, "delivery", root=root)
                refresh_catalog(root, index_builder=second)

                db.execute(sql.SQL("REVOKE SELECT ON {} FROM olist_delivery").format(report))
                with self.assertRaises(QueryDenied):
                    execute_proposal(candidate, "delivery", root=root)
                db.execute(sql.SQL("ALTER VIEW {} RENAME COLUMN target_month TO cohort_month").format(report))
                db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN note text").format(targets))
                db.execute(sql.SQL("ALTER TABLE {} DROP CONSTRAINT seller_targets_seller_id_fkey").format(targets))
                db.execute(sql.SQL("DROP VIEW {}").format(report))
                updated = refresh_catalog(root, index_builder=second)
                self.assertIn(object_name, updated["changes"]["removed"])
                self.assertEqual([], updated["eligible_objects"]["delivery"])
                self.assertEqual(0, updated["relationships"])
            finally:
                db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(namespace))
