"""Check proposal contracts and the Stage 4 generation boundary."""

import json
import os
import unittest
from datetime import datetime, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from dotenv import load_dotenv

from text_to_sql.generation.__main__ import ask, ground_question
from text_to_sql.generation.contract import ProposalError, parse_response
from text_to_sql.generation.proposal import generate_proposal

ROOT = Path(__file__).resolve().parents[2]


def answer(sql, objects, parameters=None):
    return json.dumps({
        "status": "proposal", "sql": sql, "parameters": parameters or [],
        "referenced_objects": objects, "assumptions": [],
    })


class GenerationContractTest(unittest.TestCase):
    def test_cte_and_bound_parameters_are_separate(self):
        result = parse_response(answer(
            "WITH totals AS (SELECT SUM(price) AS total FROM analytics.sales_items "
            "WHERE purchased_at >= $1::date) SELECT total, '$9' FROM totals",
            ["analytics.sales_items"], [{"type": "date", "value": "2018-01-01"}],
        ), {"analytics.sales_items"})
        self.assertEqual("2018-01-01", result.parameters[0].value)
        self.assertNotIn("2018-01-01", result.sql)
        self.assertEqual(["analytics.sales_items"], result.referenced_objects)

    def test_invalid_json_parameters_and_relation_claims_are_rejected(self):
        relation = "analytics.sales_items"
        invalid = [
            '{"status":"unsupported","status":"clarification","message":"x"}',
            '{"status":"proposal","sql":"SELECT 1"}',
            answer("SELECT price FROM analytics.sales_items WHERE price > $2::numeric", [relation],
                   [{"type": "numeric", "value": "99.9"}]),
            answer("SELECT price FROM analytics.sales_items WHERE purchased_at >= $1::date", [relation],
                   [{"type": "date", "value": "2018-02-31"}]),
            answer("SELECT price FROM analytics.sales_items WHERE price > $1::numeric", [relation],
                   [{"type": "numeric", "value": "NaN"}]),
            answer("SELECT price FROM analytics.sales_items WHERE price > :price", [relation]),
            answer("SELECT price FROM analytics.other_items", [relation]),
            answer("SELECT price FROM sales_items", [relation]),
            answer("SELECT price FROM analytics.sales_items; SELECT 1", [relation]),
        ]
        for response in invalid:
            with self.subTest(response=response):
                with self.assertRaises(ProposalError):
                    parse_response(response, {relation})

    def test_multi_relation_proposal_receives_only_authorized_join_context(self):
        left, right = "analytics.items", "analytics.products"
        relationships = [{
            "from_object": left, "from_columns": ["product_id"], "to_object": right,
            "to_columns": ["product_id"], "cardinality": "many_to_one",
        }]
        grounded = {
            "status": "ready", "objects": {left: {"grain": "item"}, right: {"grain": "product"}},
            "relationships": relationships, "catalog_version": "v1", "context_fingerprint": "c1",
        }
        model = Mock()
        model.return_value = SimpleNamespace(message=SimpleNamespace(content=answer(
            "SELECT p.category, SUM(i.price) FROM analytics.items AS i "
            "JOIN analytics.products AS p ON i.product_id = p.product_id "
            "WHERE p.category = $1::text GROUP BY p.category",
            [left, right], [{"type": "text", "value": "private-test-value"}],
        )))
        result = generate_proposal("Item sales for private-test-value", grounded, chat=model,
                                   model="fixture", mode="retrieval")
        self.assertEqual("proposal", result["status"], result)
        sent = json.loads(model.call_args.args[0][1].content)
        self.assertEqual(relationships, sent["approved_joins"])
        self.assertEqual({left, right}, sent["authorized_context"].keys())
        self.assertEqual({"response_format": {"type": "json_object"}}, model.call_args.kwargs)
        self.assertNotIn("private-test-value", json.dumps(result["trace"]))

    def test_early_results_skip_chat_and_malformed_response_is_redacted(self):
        model = Mock()
        context = {
            "profile": "sales", "catalog_version": "v1", "context_fingerprint": "c1",
            "objects": {"analytics.sales_items": {}}, "relationships": [],
        }
        for question, expected in (
            ("How much did we make last quarter?", "clarification"),
            ("What was net profit in 2017?", "unsupported"),
        ):
            grounded = ground_question(ROOT, context, question, catalog_only=True)
            result = generate_proposal(question, grounded, chat=model, model="fixture", mode="catalog_only")
            self.assertEqual(expected, result["status"])
            self.assertEqual([], result["trace"]["selected_objects"])
        model.assert_not_called()

        model.return_value = SimpleNamespace(message=SimpleNamespace(content="private-test-value"))
        result = generate_proposal("monthly item sales", {**context, "status": "ready"},
                                   chat=model, model="fixture", mode="catalog_only")
        self.assertEqual("failure", result["status"])
        self.assertNotIn("private-test-value", json.dumps(result))


@unittest.skipUnless(os.environ.get("OLIST_STAGE4_LIVE") == "1", "Requires live DeepSeek and the local catalog")
class LiveGenerationTest(unittest.TestCase):
    def test_historical_olist_proposals(self):
        load_dotenv(ROOT / ".env")
        cases = [
            (
                "sales", "Show delivered item sales grouped by purchase month from January 1 through June 30, 2018.",
                "analytics.sales_items", {"2018-01-01", "2018-07-01"},
            ),
            (
                "sales", "For calendar year 2017 return the published yearly repeat customer rate.",
                "analytics.sales_customer_repeat_yearly", set(),
            ),
            (
                "delivery", "Rank sellers with at least 50 eligible orders purchased from January 1 "
                "through June 30, 2018 by highest late-delivery rate.",
                "analytics.seller_delivery_orders", {"2018-01-01", "2018-07-01"},
            ),
        ]
        for profile, question, relation, expected_dates in cases:
            with self.subTest(relation=relation):
                result = ask(question, profile, catalog_only=True, root=ROOT)
                self.assertEqual("proposal", result["status"], result)
                self.assertEqual([relation], result["referenced_objects"])
                boundaries = set()
                for parameter in result["parameters"]:
                    if parameter["type"] == "date":
                        boundaries.add(parameter["value"])
                    elif parameter["type"] == "timestamp":
                        value = datetime.fromisoformat(parameter["value"])
                        if value.time() == time.min:
                            boundaries.add(value.date().isoformat())
                self.assertTrue(expected_dates <= boundaries, result)
                if relation == "analytics.seller_delivery_orders":
                    self.assertIn({"type": "integer", "value": 50}, result["parameters"], result)
        inappropriate_join = ask(
            "Join item sales to customer repeat rate at order ID and return one row per order. "
            "This requires an order-level repeat-customer rate.",
            "sales", catalog_only=True, root=ROOT,
        )
        self.assertIn(inappropriate_join["status"], ("clarification", "unsupported"), inappropriate_join)
