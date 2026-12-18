"""Exercise reporting SQL policy and the dedicated local PostgreSQL executor."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic, sleep

import psycopg
from dotenv import load_dotenv

from text_to_sql.execution.policy import QueryDenied, compile_query
from text_to_sql.execution.runner import (
    GLOBAL_SLOTS, LOCK_NAMESPACE, ExecutionError, QueryLimits, acquire_slot, connect_analyst,
    execute_proposal,
)
from text_to_sql.generation.contract import SQLProposal

ROOT = Path(__file__).resolve().parents[2]
SALES = "analytics.sales_items"
DELIVERY = "analytics.delivery_orders"
CONTEXT = {
    "objects": {SALES: {
        "id": SALES, "kind": "view",
        "columns": [
            {"name": "price", "type": "numeric"},
            {"name": "purchased_at", "type": "timestamp without time zone"},
            {"name": "category", "type": "text"},
        ],
    }},
}


def proposal(sql, *relations, parameters=None):
    return SQLProposal.model_validate({
        "status": "proposal", "sql": sql, "parameters": parameters or [],
        "referenced_objects": list(relations or (SALES,)), "assumptions": [],
    })


class ExecutionPolicyTest(unittest.TestCase):
    def test_qualifies_approved_columns_and_cte_outputs(self):
        candidate = proposal(
            "WITH totals AS (SELECT category, SUM(price) AS total FROM analytics.sales_items "
            "WHERE purchased_at >= $1::date GROUP BY category) "
            "SELECT t.category, t.total FROM totals t ORDER BY t.total DESC",
            parameters=[{"type": "date", "value": "2018-01-01"}],
        )
        validated = compile_query(candidate, CONTEXT)
        self.assertIn("CAST($1 AS DATE)", validated)
        self.assertIn("ORDER BY t.total DESC", validated)

    def test_denies_non_reporting_operations_and_unresolved_references(self):
        denied = [
            proposal("UPDATE analytics.sales_items SET price = 0"),
            proposal("SELECT price INTO TEMP copy_of_sales FROM analytics.sales_items"),
            proposal("SELECT price FROM analytics.sales_items FOR UPDATE"),
            proposal("SELECT price FROM analytics.sales_items; SELECT 1"),
            proposal("SELECT price, current_setting('search_path') FROM analytics.sales_items"),
            proposal("SELECT price FROM analytics.sales_items, pg_catalog.pg_class", SALES, "pg_catalog.pg_class"),
            proposal("SELECT * FROM analytics.sales_items"),
            proposal("SELECT s.unknown FROM analytics.sales_items s"),
            proposal("SELECT s.report_price FROM analytics.sales_items s(report_price)"),
            proposal("WITH s AS (SELECT price FROM analytics.sales_items) SELECT s.category FROM s"),
            proposal("SELECT price FROM analytics.sales_items WHERE price > $1",
                     parameters=[{"type": "numeric", "value": "25"}]),
            proposal("SELECT price FROM analytics.sales_items WHERE category = $1::text",
                     parameters=[{"type": "date", "value": "2018-01-01"}]),
        ]
        for candidate in denied:
            with self.subTest(sql=candidate.sql):
                with self.assertRaises(QueryDenied):
                    compile_query(candidate, CONTEXT)


@unittest.skipUnless(os.environ.get("OLIST_EXECUTION_INTEGRATION") == "1", "Requires the local Olist database")
class ExecutionIntegrationTest(unittest.TestCase):
    def setUp(self):
        load_dotenv(ROOT / ".env")

    def run_proposal(self, value, profile="sales", **options):
        return execute_proposal(value, profile, root=ROOT, **options)

    def test_actual_driver_bindings_aggregation_and_truncation(self):
        candidate = proposal(
            "SELECT DATE_TRUNC('month', purchased_at) AS month, SUM(price) AS total "
            "FROM analytics.sales_items WHERE order_status = 'delivered' "
            "AND purchased_at >= $1::date AND purchased_at < $2::date GROUP BY 1 ORDER BY 1",
            parameters=[
                {"type": "date", "value": "2018-01-01"},
                {"type": "date", "value": "2018-04-01"},
            ],
        )
        whole = self.run_proposal(candidate)
        partial = self.run_proposal(candidate, limits=QueryLimits(max_rows=2))
        self.assertEqual(3, len(whole["rows"]))
        self.assertFalse(whole["truncated"])
        self.assertEqual(whole["rows"][:2], partial["rows"])
        self.assertEqual("row_limit", partial["truncation_reason"])
        self.assertGreater(float(partial["rows"][0][1]), 0)

        small = self.run_proposal(proposal(
            "SELECT category, price FROM analytics.sales_items ORDER BY price DESC LIMIT 10"
        ), limits=QueryLimits(max_bytes=128))
        self.assertEqual("byte_limit", small["truncation_reason"])
        self.assertLessEqual(small["data_bytes"], 128)

        empty = self.run_proposal(proposal(
            "SELECT price FROM analytics.sales_items WHERE category = $1::text",
            parameters=[{"type": "text", "value": "category absent from the dataset"}],
        ))
        self.assertEqual([], empty["rows"])
        self.assertFalse(empty["truncated"])

    def test_live_roles_and_concurrency_use_separate_sessions(self):
        sales = proposal("SELECT COUNT(*) AS items FROM analytics.sales_items")
        delivery = proposal("SELECT COUNT(*) AS orders FROM analytics.delivery_orders", DELIVERY)
        self.assertGreater(self.run_proposal(sales)["rows"][0][0], 0)
        with self.assertRaises(QueryDenied):
            self.run_proposal(sales, "delivery")
        with self.assertRaises(QueryDenied):
            self.run_proposal(delivery, "sales")
        self.assertGreater(self.run_proposal(delivery, "delivery")["rows"][0][0], 0)
        with connect_analyst("olist_sales", QueryLimits()) as holder, holder.transaction():
            holder.execute("SET LOCAL application_name = 'stage5_isolation_fixture'")
            acquire_slot(holder, "olist_sales")
            with self.assertRaises(ExecutionError) as error:
                self.run_proposal(sales)
            self.assertEqual("busy", error.exception.status)
            self.assertGreater(self.run_proposal(delivery, "delivery")["rows"][0][0], 0)
            with connect_analyst("olist_sales", QueryLimits()) as second:
                self.assertNotEqual(holder.info.backend_pid, second.info.backend_pid)
                self.assertNotEqual(
                    "stage5_isolation_fixture", second.execute("SHOW application_name").fetchone()[0]
                )
            for slot in GLOBAL_SLOTS:
                holder.execute("SELECT pg_catalog.pg_advisory_xact_lock(%s, %s)", (LOCK_NAMESPACE, slot))
            with self.assertRaises(ExecutionError) as global_error:
                self.run_proposal(delivery, "delivery")
            self.assertEqual("busy", global_error.exception.status)
        self.assertGreater(self.run_proposal(sales)["rows"][0][0], 0)

    def test_postgresql_lock_timeout_statement_timeout_and_active_cancellation(self):
        query = proposal("SELECT COUNT(*) FROM analytics.sales_items")
        with psycopg.connect(
            host="127.0.0.1", port=os.environ.get("OLIST_POSTGRES_PORT", "15432"),
            dbname="commerce_analytics", user="olist_admin", password=os.environ["OLIST_ADMIN_PASSWORD"],
            connect_timeout=5, autocommit=True,
        ) as blocker, blocker.transaction():
            blocker.execute("LOCK TABLE commerce.order_items IN ACCESS EXCLUSIVE MODE NOWAIT")
            with self.assertRaisesRegex(ExecutionError, "waiting for a database lock") as lock_error:
                self.run_proposal(query, limits=QueryLimits(lock_ms=50))
            self.assertEqual("timeout", lock_error.exception.status)

            with self.assertRaisesRegex(ExecutionError, "statement timeout") as statement_error:
                self.run_proposal(query, limits=QueryLimits(statement_ms=100))
            self.assertEqual("timeout", statement_error.exception.status)

            event = Event()
            with ThreadPoolExecutor(max_workers=1) as worker:
                pending = worker.submit(self.run_proposal, query, cancel_event=event)
                observed = False
                deadline = monotonic() + 1
                while monotonic() < deadline and not pending.done():
                    blocker.execute("SELECT pg_stat_clear_snapshot()")
                    waiting = blocker.execute("""
                        SELECT EXISTS (
                            SELECT 1 FROM pg_stat_activity
                            WHERE usename = 'olist_sales' AND wait_event_type = 'Lock'
                              AND state = 'active'
                        )
                    """).fetchone()[0]
                    if waiting:
                        observed = True
                        break
                    sleep(0.01)
                event.set()
                self.assertTrue(observed, "Expected the restricted backend to wait on the fixture lock.")
                with self.assertRaises(ExecutionError) as cancelled:
                    pending.result(timeout=3)
                self.assertEqual("cancelled", cancelled.exception.status)
        self.assertGreater(self.run_proposal(query)["rows"][0][0], 0)
