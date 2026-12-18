import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from openai import OpenAIError

from execution.runner import ExecutionError
from settings import OnlineSettings
from workflow.budget import RecoveryLimits
from workflow.query import run_query
from validation.policy import MetricScopeError


SALES = "analytics.sales_items"
DELIVERY = "analytics.delivery_orders"


def response(content):
    return SimpleNamespace(message=SimpleNamespace(content=content), raw=None)


def proposal_sql(relation=SALES):
    return json.dumps({"status": "proposal", "sql": f"SELECT COUNT(*) FROM {relation}",
                       "referenced_objects": [relation], "parameters": [], "assumptions": []})


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.settings = OnlineSettings(profile="sales", query_dsn="fixture", deepseek_api_key="test-key",
                                       deepseek_base_url="https://api.deepseek.com", deepseek_model="deepseek-flash",
                                       bailian_api_key="test-key", bailian_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                                       bailian_region="cn-beijing", bailian_workspace_id="", embedding_model="text-embedding-v4",
                                       embedding_dimensions=1024)
        self.objects = {SALES: {"id": SALES, "kind": "view", "columns": [], "source_fingerprint": "internal-hash"}}
        self.context = {"profile": "sales", "catalog_version": "version", "source_catalog_version": "source",
                        "objects": self.objects, "relationships": [], "guidance": []}
        self.grounding = {"status": "ready", "catalog_version": "version", "context": self.context}
        self.live = {"objects": self.objects, "relationships": [], "guidance": [], "withheld_count": 0}
        self.success = {"status": "success", "columns": ["count"], "rows": [[5]], "data_bytes": 30,
                        "truncated": False, "truncation_reason": None}

    def run_mocked(self, replies, *, limits=RecoveryLimits(), executions=None, audit_path=None):
        chat = Mock(side_effect=[response(content) for content in replies])
        with patch("workflow.query.ground_question", return_value=self.grounding), \
             patch("workflow.query._live_profile", return_value=self.live), \
             patch("workflow.query.execute_proposal", side_effect=executions or [self.success]) as execute:
            result = run_query("private reference question", self.settings, Path("fixture"),
                               limits=limits, chat=chat, audit_path=audit_path)
        return result, chat, execute

    def test_repairs_malformed_proposal_and_redacts_audit(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "audit.jsonl"
            result, chat, execute = self.run_mocked(["invalid JSON", proposal_sql()], audit_path=path)
            audit = path.read_text(encoding="utf-8")
        self.assertEqual("success", result["status"])
        self.assertEqual(1, result["trace"]["repairs"])
        self.assertEqual(2, chat.call_count)
        self.assertEqual(1, execute.call_count)
        self.assertNotIn("private reference question", audit)
        self.assertNotIn("SELECT COUNT", audit)
        self.assertNotIn("test-key", audit)
        self.assertNotIn("internal-hash", str(chat.call_args_list))

    def test_policy_denial_is_terminal(self):
        result, chat, execute = self.run_mocked([proposal_sql(DELIVERY)])
        self.assertEqual("denied", result["status"])
        self.assertEqual(1, chat.call_count)
        execute.assert_not_called()

    def test_reference_error_repairs_and_empty_result_is_success(self):
        empty = {**self.success, "rows": []}
        result, chat, execute = self.run_mocked([proposal_sql(), proposal_sql()],
                                               executions=[ExecutionError("reference_error", "unavailable reference"), empty])
        self.assertEqual("success", result["status"])
        self.assertEqual([], result["rows"])
        self.assertEqual(2, execute.call_count)
        self.assertEqual(2, chat.call_count)

    def test_insufficient_context_can_expand_to_another_authorized_object(self):
        repeat = "analytics.sales_customer_repeat_yearly"
        self.live = {**self.live, "objects": {**self.objects, repeat: {"id": repeat, "kind": "view", "columns": []}}}
        unsupported = json.dumps({"status": "unsupported", "message": "Selected view lacks this metric."})
        result, chat, execute = self.run_mocked([unsupported, proposal_sql(repeat)])
        self.assertEqual("success", result["status"])
        self.assertEqual(1, result["trace"]["repairs"])
        self.assertIn(repeat, result["trace"]["generation_objects"])
        self.assertEqual(2, chat.call_count)
        self.assertEqual(1, execute.call_count)

    def test_shared_budget_stops_repair(self):
        result, chat, execute = self.run_mocked(["invalid JSON"], limits=RecoveryLimits(provider_requests=1))
        self.assertEqual("budget_exhausted", result["status"])
        self.assertEqual(1, chat.call_count)
        execute.assert_not_called()

    def test_clarification_does_not_execute(self):
        result, chat, execute = self.run_mocked([json.dumps({"status": "clarification", "message": "Which year?"})])
        self.assertEqual("clarification", result["status"])
        execute.assert_not_called()

    def test_provider_failure_is_sanitized_and_terminal(self):
        chat = Mock(side_effect=OpenAIError("private provider response"))
        with patch("workflow.query.ground_question", return_value=self.grounding), \
             patch("workflow.query._live_profile", return_value=self.live), \
             patch("workflow.query.execute_proposal") as execute:
            result = run_query("fixture question", self.settings, Path("fixture"), chat=chat)
        self.assertEqual("provider_failure", result["status"])
        self.assertNotIn("private provider response", result["message"])
        self.assertEqual(1, chat.call_count)
        execute.assert_not_called()

    def test_metric_scope_error_can_repair(self):
        result, chat, execute = self.run_mocked([proposal_sql(), proposal_sql()],
                                               executions=[MetricScopeError("Wrong eligible cohort"), self.success])
        self.assertEqual("success", result["status"])
        self.assertEqual(1, result["trace"]["repairs"])
        self.assertEqual(2, chat.call_count)
        self.assertEqual(2, execute.call_count)
