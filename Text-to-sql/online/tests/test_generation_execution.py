import json
import os
from pathlib import Path
from threading import Event
from concurrent.futures import ThreadPoolExecutor
from time import sleep
import unittest

import psycopg

from execution.runner import ExecutionError, QueryLimits, acquire_slot, connect_analyst, execute_proposal, GLOBAL_SLOTS, LOCK_NAMESPACE
from generation.contract import SQLProposal, ProposalError, ProposalPolicyError, parse_response
from grounding.artifacts import read_published_catalog
from settings import OnlineSettings
from validation.policy import MetricScopeError, QueryDenied, compile_query


ROOT = Path(__file__).resolve().parents[1]
CATALOG_DIR = ROOT.parent / "data" / "catalog"
SALES = "analytics.sales_items"
DELIVERY = "analytics.delivery_orders"


def proposal(sql, *relations, parameters=None):
    return SQLProposal.model_validate({"status": "proposal", "sql": sql, "referenced_objects": list(relations or (SALES,)),
                                      "parameters": parameters or [], "assumptions": []})


def published_context(profile, catalog_dir=CATALOG_DIR):
    published = read_published_catalog(catalog_dir)
    return {**published.catalog["profiles"][profile], "catalog_version": published.version}


class ProposalAndPolicyTests(unittest.TestCase):
    def setUp(self):
        self.context = {"objects": {SALES: {"id": SALES, "kind": "view", "columns": [
            {"name": "price", "type": "numeric"}, {"name": "purchased_at", "type": "timestamp"},
            {"name": "category", "type": "text"}, {"name": "order_status", "type": "text"},
        ]}}, "relationships": []}

    def test_typed_proposal_and_cte_scope(self):
        value = proposal("WITH totals AS (SELECT category, SUM(price) AS total FROM analytics.sales_items "
                         "WHERE purchased_at >= $1::date GROUP BY category) SELECT category,total FROM totals ORDER BY total DESC",
                         parameters=[{"type": "date", "value": "2018-01-01"}])
        decoded = parse_response(value.model_dump_json(), {SALES})
        self.assertEqual(value, decoded)
        self.assertIn("CAST($1 AS DATE)", compile_query(value, self.context))

    def test_malformed_and_unauthorized_model_responses(self):
        for content in ("not JSON", '{"status":"unsupported","status":"clarification","message":"x"}',
                        '{"status":"proposal","sql":"SELECT 1","parameters":[],"referenced_objects":[],"assumptions":[]}'):
            with self.subTest(content=content), self.assertRaises(ProposalError):
                parse_response(content, {SALES})
        with self.assertRaises(ProposalPolicyError):
            parse_response(proposal("SELECT COUNT(*) FROM analytics.delivery_orders", DELIVERY).model_dump_json(), {SALES})
        with self.assertRaises(ProposalError):
            parse_response(proposal("SELECT price FROM analytics.sales_items WHERE price > $2::integer",
                                    parameters=[{"type": "integer", "value": 2}]).model_dump_json(), {SALES})

    def test_rejects_writes_exfiltration_and_unapproved_sql(self):
        rejected = [
            proposal("UPDATE analytics.sales_items SET price = 0"),
            proposal("SELECT price INTO TEMP copy_of_sales FROM analytics.sales_items"),
            proposal("SELECT price FROM analytics.sales_items FOR UPDATE"),
            proposal("SELECT price FROM analytics.sales_items; SELECT 1"),
            proposal("SELECT price, current_setting('search_path') FROM analytics.sales_items"),
            proposal("SELECT price FROM analytics.sales_items, pg_catalog.pg_class", SALES, "pg_catalog.pg_class"),
            proposal("SELECT * FROM analytics.sales_items"),
            proposal("SELECT s.unknown FROM analytics.sales_items s"),
            proposal("SELECT price FROM analytics.sales_items -- comment"),
            proposal("WITH RECURSIVE s AS (SELECT price FROM analytics.sales_items) SELECT price FROM s"),
            proposal("SELECT price FROM analytics.sales_items WHERE price > $1", parameters=[{"type": "numeric", "value": "25"}]),
            proposal("SELECT price FROM analytics.sales_items WHERE category = $1::text", parameters=[{"type": "date", "value": "2018-01-01"}]),
        ]
        for candidate in rejected:
            with self.subTest(sql=candidate.sql), self.assertRaises(QueryDenied):
                compile_query(candidate, self.context)

    def test_approved_join_requires_exact_relationship_columns(self):
        a, b = "analytics.a", "analytics.b"
        context = {"objects": {name: {"id": name, "kind": "view", "columns": [{"name": "id", "type": "integer"},
                                                                               {"name": "other", "type": "integer"}]}
                               for name in (a, b)},
                   "relationships": [{"from_object": a, "to_object": b, "from_columns": ["id"], "to_columns": ["id"]}]}
        allowed = proposal("SELECT a.id FROM analytics.a a JOIN analytics.b b ON a.id = b.id", a, b)
        self.assertIn("JOIN", compile_query(allowed, context))
        with self.assertRaises(QueryDenied):
            compile_query(proposal("SELECT a.id FROM analytics.a a JOIN analytics.b b ON a.other = b.other", a, b), context)
        with self.assertRaises(QueryDenied):
            compile_query(allowed, {**context, "relationships": []})

    def test_item_sales_group_requires_eligible_cohort(self):
        self.context["objects"][SALES]["business"] = {"metrics": {"item_sales": {}}}
        wrong = proposal("SELECT date_trunc('month', purchased_at), SUM(price) FILTER (WHERE order_status='delivered') "
                         "FROM analytics.sales_items GROUP BY 1")
        with self.assertRaises(MetricScopeError):
            compile_query(wrong, self.context, question="What were monthly item sales in 2018?")
        correct = proposal("SELECT date_trunc('month', purchased_at), SUM(price) FROM analytics.sales_items "
                           "WHERE order_status='delivered' GROUP BY 1")
        self.assertIn("WHERE", compile_query(correct, self.context, question="What were monthly item sales in 2018?"))


@unittest.skipUnless(os.getenv("OLIST_EXECUTION_INTEGRATION") == "1", "Requires local Olist PostgreSQL")
class RestrictedExecutionTests(unittest.TestCase):
    def run_proposal(self, value, profile="sales", **options):
        return execute_proposal(value, OnlineSettings.from_environment(profile), CATALOG_DIR,
                                published_context(profile), **options)

    def test_bindings_truncation_empty_result_and_read_only_access(self):
        value = proposal("SELECT DATE_TRUNC('month', purchased_at)::date, SUM(price) FROM analytics.sales_items "
                         "WHERE order_status='delivered' AND purchased_at >= $1::date AND purchased_at < $2::date GROUP BY 1 ORDER BY 1",
                         parameters=[{"type": "date", "value": "2018-01-01"}, {"type": "date", "value": "2019-01-01"}])
        full = self.run_proposal(value)
        partial = self.run_proposal(value, limits=QueryLimits(max_rows=2))
        self.assertEqual(full["rows"][:2], partial["rows"])
        self.assertEqual("row_limit", partial["truncation_reason"])
        small = self.run_proposal(proposal("SELECT category, price FROM analytics.sales_items ORDER BY price DESC LIMIT 10"),
                                  limits=QueryLimits(max_bytes=128))
        self.assertEqual("byte_limit", small["truncation_reason"])
        self.assertLessEqual(small["data_bytes"], 128)
        empty = self.run_proposal(proposal("SELECT price FROM analytics.sales_items WHERE category=$1::text",
                                           parameters=[{"type": "text", "value": "absent category"}]))
        self.assertEqual([], empty["rows"])
        with self.assertRaises(QueryDenied):
            self.run_proposal(value, "delivery")

    def test_concurrency_and_fresh_sessions(self):
        value = proposal("SELECT COUNT(*) FROM analytics.sales_items")
        delivery = proposal("SELECT COUNT(*) FROM analytics.delivery_orders", DELIVERY)
        settings = OnlineSettings.from_environment("sales")
        with connect_analyst(settings, QueryLimits()) as holder, holder.transaction():
            holder.execute("SET LOCAL application_name = 'isolated_fixture'")
            acquire_slot(holder, "olist_sales")
            with self.assertRaises(ExecutionError) as error:
                self.run_proposal(value)
            self.assertEqual("busy", error.exception.status)
            self.assertGreater(self.run_proposal(delivery, "delivery")["rows"][0][0], 0)
            with connect_analyst(settings, QueryLimits()) as second:
                self.assertNotEqual(holder.info.backend_pid, second.info.backend_pid)
                self.assertNotEqual("isolated_fixture", second.execute("SHOW application_name").fetchone()[0])
            for slot in GLOBAL_SLOTS:
                holder.execute("SELECT pg_catalog.pg_advisory_xact_lock(%s,%s)", (LOCK_NAMESPACE, slot))
            with self.assertRaises(ExecutionError) as global_error:
                self.run_proposal(delivery, "delivery")
            self.assertEqual("busy", global_error.exception.status)

    @unittest.skipUnless(os.getenv("TEST_POSTGRES_ADMIN_DSN"), "Requires dedicated local fixture administrator")
    def test_timeout_and_cancellation(self):
        value = proposal("SELECT COUNT(*) FROM analytics.sales_items")
        with psycopg.connect(os.environ["TEST_POSTGRES_ADMIN_DSN"], autocommit=True) as blocker, blocker.transaction():
            blocker.execute("LOCK TABLE commerce.order_items IN ACCESS EXCLUSIVE MODE NOWAIT")
            for limits in (QueryLimits(lock_ms=50), QueryLimits(statement_ms=100)):
                with self.assertRaises(ExecutionError) as error:
                    self.run_proposal(value, limits=limits)
                self.assertEqual("timeout", error.exception.status)
            event = Event()
            with ThreadPoolExecutor(max_workers=1) as worker:
                pending = worker.submit(self.run_proposal, value, cancel_event=event)
                sleep(0.15)
                event.set()
                with self.assertRaises(ExecutionError) as cancelled:
                    pending.result(timeout=5)
                self.assertEqual("cancelled", cancelled.exception.status)
        self.assertGreater(self.run_proposal(value)["rows"][0][0], 0)
