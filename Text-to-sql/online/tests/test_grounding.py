from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from llama_index.core.schema import NodeWithScore, TextNode

from grounding.artifacts import PublishedCatalog, fingerprint
from grounding.bailian import BailianConfig, BailianQueryEmbedding, ProviderError
from grounding.live_access import filter_current_objects
from grounding.retrieval import expand_join_paths, ground_question, rank_hits
from settings import OnlineSettings


def make_settings():
    return OnlineSettings(
        profile="sales", query_dsn="test-dsn", deepseek_api_key="", deepseek_base_url="https://api.deepseek.com",
        deepseek_model="deepseek-flash", bailian_api_key="test-key",
        bailian_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", bailian_region="cn-beijing",
        bailian_workspace_id="", embedding_model="text-embedding-v4", embedding_dimensions=64,
    )


def edge(name, source, target):
    return {"id": name, "from_object": source, "from_columns": ["id"], "to_object": target,
            "to_columns": ["id"], "cardinality": "many_to_one"}


def object_record(name, source_fingerprint="structural-fingerprint"):
    return {"id": name, "name": name.split(".")[-1], "source_fingerprint": source_fingerprint,
            "columns": [{"name": "id"}], "business": {"synonyms": [], "metrics": {}}}


class JoinPathTests(unittest.TestCase):
    def test_bridge_and_disconnected_objects(self):
        objects = dict.fromkeys(("a", "bridge", "c", "other"), {})
        links = [edge("a-bridge", "a", "bridge"), edge("bridge-c", "bridge", "c")]
        selected, joins, disconnected, ambiguous = expand_join_paths(objects, links, ["a", "c", "other"])
        self.assertEqual({"a", "bridge", "c"}, selected)
        self.assertEqual(links, joins)
        self.assertEqual(["other"], disconnected)
        self.assertFalse(ambiguous)

    def test_competing_join_paths_require_clarification(self):
        objects = dict.fromkeys(("a", "b", "c", "d"), {})
        links = [edge("ab", "a", "b"), edge("bd", "b", "d"),
                 edge("ac", "a", "c"), edge("cd", "c", "d")]
        _, _, _, ambiguous = expand_join_paths(objects, links, ["a", "d"])
        self.assertTrue(ambiguous)

    def test_explicit_grain_exclusion_preserves_order_grain(self):
        objects = {"orders": {"id": "orders", "columns": [], "business": {"grain": "One order"}},
                   "seller_orders": {"id": "seller_orders", "columns": [], "business": {"grain": "One seller and order"}}}
        hits = [NodeWithScore(node=TextNode(id_=name, text=name, metadata={"object_id": name}), score=score)
                for name, score in (("orders", 0.51), ("seller_orders", 0.65))]
        ranked = rank_hits("Count orders. Use order grain, not seller grain.", hits,
                           {name: name for name in objects}, objects=objects)
        self.assertEqual(["orders"], [row["object"] for row in ranked])

    def test_competing_paths_between_secondary_candidates(self):
        objects = dict.fromkeys(("a", "b", "c", "d"), {})
        links = [edge("ab", "a", "b"), edge("ac", "a", "c"),
                 edge("bd", "b", "d"), edge("cd", "c", "d")]
        _, _, _, ambiguous = expand_join_paths(objects, links, ["a", "b", "c"])
        self.assertTrue(ambiguous)


class CurrentAccessTests(unittest.TestCase):
    def test_revoked_column_and_changed_schema_withhold_objects_and_joins(self):
        old = {"id": "a", "columns": ["id"]}
        old_b = {"id": "b", "columns": ["id"]}
        old_c = {"id": "c", "columns": ["id"]}
        context = {"objects": {"a": object_record("a", fingerprint(old)),
                               "b": object_record("b", fingerprint(old_b)),
                               "c": object_record("c", fingerprint(old_c))},
                   "relationships": [edge("ab", "a", "b"), edge("ac", "a", "c")],
                   "guidance": ["Global profile guidance."]}
        result = filter_current_objects(context, {"a": old, "b": old_b, "c": {"id": "changed"}}, {"a": {"id"}, "b": set(), "c": {"id"}})
        self.assertEqual({"a"}, set(result["objects"]))
        self.assertEqual(2, result["withheld_count"])
        self.assertEqual([], result["relationships"])
        self.assertEqual([], result["guidance"])


class QueryAdapterTests(unittest.TestCase):
    def test_query_only_adapter(self):
        settings = make_settings()
        config = BailianConfig.from_settings(settings)
        client = Mock()
        client.embeddings.create.return_value = SimpleNamespace(
            model=config.model, data=[SimpleNamespace(index=0, embedding=[0.1] * 64)], usage=None,
        )
        adapter = BailianQueryEmbedding(config, client=client)
        self.assertEqual([0.1] * 64, adapter.get_query_embedding("monthly item sales"))
        client.embeddings.create.assert_called_once_with(model=config.model, input=["monthly item sales"],
                                                         dimensions=64, encoding_format="float")
        with self.assertRaisesRegex(ProviderError, "offline project"):
            adapter.get_text_embedding("document text")


class RetrievalScopeTests(unittest.TestCase):
    def setUp(self):
        self.settings = make_settings()
        self.sales = "analytics.sales_items"
        self.repeat = "analytics.sales_customer_repeat_yearly"
        self.objects = {self.sales: object_record(self.sales), self.repeat: object_record(self.repeat)}
        self.context = {"profile": "sales", "objects": self.objects, "relationships": [], "guidance": []}
        self.published = PublishedCatalog("version", Path("fixture"), {
            "embedding": BailianConfig.from_settings(self.settings).index_metadata(), "source_catalog_version": "source",
            "profiles": {"sales": {"index_directory": "indexes/sales", "document_objects": {"sales": self.sales, "repeat": self.repeat}}},
        }, {"profiles": {"sales": self.context}}, datetime.now(timezone.utc))
        self.embedding = Mock()
        self.embedding.get_query_embedding.return_value = [0.1] * 64
        self.embedding.token_usage = 7
        self.index = SimpleNamespace(vector_store=SimpleNamespace(data=SimpleNamespace(
            embedding_dict={"sales": [0.1] * 64, "repeat": [0.2] * 64})))
        self.hit = NodeWithScore(node=TextNode(id_="sales", text="monthly item sales delivered",
                                              metadata={"object_id": self.sales}), score=0.8)

    def access(self, names):
        return {"objects": {name: self.objects[name] for name in names}, "relationships": [], "guidance": [],
                "withheld_count": len(self.objects) - len(names)}

    def test_vector_search_receives_only_current_permitted_node_ids(self):
        permitted = self.access([self.sales])
        with patch("grounding.retrieval.read_published_catalog", return_value=self.published), \
             patch("grounding.retrieval.authorize_profile", return_value=permitted), \
             patch("grounding.retrieval.StorageContext.from_defaults"), \
             patch("grounding.retrieval.load_index_from_storage", return_value=self.index), \
             patch("grounding.retrieval.VectorIndexRetriever") as retriever:
            retriever.return_value.retrieve.return_value = [self.hit]
            result = ground_question("monthly item sales", self.settings, Path("fixture"), embedding=self.embedding)
        self.assertEqual("ready", result["status"])
        self.assertEqual(["sales"], retriever.call_args.kwargs["node_ids"])
        self.assertEqual({self.sales}, set(result["context"]["objects"]))
        self.assertNotIn(self.repeat, str(result["context"]))

    def test_revocation_during_retrieval_prevents_context_return(self):
        with patch("grounding.retrieval.read_published_catalog", return_value=self.published), \
             patch("grounding.retrieval.authorize_profile", side_effect=[self.access([self.sales, self.repeat]), self.access([self.repeat])]), \
             patch("grounding.retrieval.StorageContext.from_defaults"), \
             patch("grounding.retrieval.load_index_from_storage", return_value=self.index), \
             patch("grounding.retrieval.VectorIndexRetriever") as retriever:
            retriever.return_value.retrieve.return_value = [self.hit]
            result = ground_question("monthly item sales", self.settings, Path("fixture"), embedding=self.embedding)
        self.assertEqual("denied", result["status"])
        self.assertIsNone(result["context"])

    def test_no_provider_call_when_access_is_denied(self):
        with patch("grounding.retrieval.read_published_catalog", return_value=self.published), \
             patch("grounding.retrieval.authorize_profile", return_value=self.access([])):
            result = ground_question("monthly item sales", self.settings, Path("fixture"), embedding=self.embedding)
        self.assertEqual("denied", result["status"])
        self.embedding.get_query_embedding.assert_not_called()

    def test_provider_failure_closes_owned_embedding_and_records_budget(self):
        self.embedding.get_query_embedding.side_effect = ProviderError("provider failed")
        budget = SimpleNamespace(remaining=Mock(return_value=10), reserve=Mock(return_value=10),
                                 embedding_tokens=0, embedding_usage_responses=0)
        with patch("grounding.retrieval.read_published_catalog", return_value=self.published), \
             patch("grounding.retrieval.authorize_profile", return_value=self.access([self.sales])) as authorize, \
             patch("grounding.retrieval.StorageContext.from_defaults"), \
             patch("grounding.retrieval.load_index_from_storage", return_value=self.index), \
             patch("grounding.retrieval.BailianQueryEmbedding", return_value=self.embedding):
            result = ground_question("monthly item sales", self.settings, Path("fixture"), budget=budget)
        self.assertEqual(("provider_failure", "embedding_failed"), (result["status"], result["reason"]))
        self.assertEqual(7, budget.embedding_tokens)
        self.assertEqual(1, budget.embedding_usage_responses)
        self.embedding.close.assert_called_once_with()
        self.assertEqual(1, authorize.call_count)

    def test_missing_eligible_documents_skips_provider_and_second_access_check(self):
        self.published.manifest["profiles"]["sales"]["document_objects"] = {"repeat": self.repeat}
        with patch("grounding.retrieval.read_published_catalog", return_value=self.published), \
             patch("grounding.retrieval.authorize_profile", return_value=self.access([self.sales])) as authorize:
            result = ground_question("monthly item sales", self.settings, Path("fixture"), embedding=self.embedding)
        self.assertEqual(("index_unavailable", "no_eligible_documents"), (result["status"], result["reason"]))
        self.embedding.get_query_embedding.assert_not_called()
        self.embedding.close.assert_not_called()
        self.assertEqual(1, authorize.call_count)


if __name__ == "__main__":
    unittest.main()
