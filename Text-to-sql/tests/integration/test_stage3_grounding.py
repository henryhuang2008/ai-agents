"""Check provider boundaries and retrieval with deterministic, offline embeddings."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from httpx import Request, Response
from openai import APITimeoutError, RateLimitError

from text_to_sql.catalog.snapshot import fingerprint
from text_to_sql.grounding.__main__ import get_context
from text_to_sql.grounding.providers import BailianEmbedding, BailianSettings, ProviderError
from text_to_sql.grounding.retrieval import Grounder, IndexNotReady, byte_chunks, expand_bridges, words

ROOT = Path(__file__).resolve().parents[2]


def vector(text, dimensions):
    values = [0.0] * dimensions
    for word in words(text) or {"empty"}:
        key = hashlib.sha256(word.encode("utf-8")).digest()
        values[int.from_bytes(key[:4]) % dimensions] += 1
    return values


class FakeEmbeddings:
    def __init__(self):
        self.calls = []

    def create(self, **request):
        self.calls.append(request)
        data = [
            SimpleNamespace(index=index, embedding=vector(text, request["dimensions"]))
            for index, text in enumerate(request["input"])
        ]
        return SimpleNamespace(data=data[::-1])


def settings(dimensions=256):
    return BailianSettings(
        "test-only", "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "cn-beijing", "example", "offline-test-model", dimensions, 1, 0, 10, 4096,
    )


class ProviderContractTest(unittest.TestCase):
    def test_batches_keep_order_and_reject_malformed_vectors(self):
        provider = FakeEmbeddings()
        embedding = BailianEmbedding(settings(), SimpleNamespace(embeddings=provider))
        texts = ["one order", "one item"]
        self.assertEqual([vector(text, 256) for text in texts], embedding.get_text_embedding_batch(texts))
        self.assertEqual(256, provider.calls[0]["dimensions"])
        self.assertEqual("float", provider.calls[0]["encoding_format"])
        self.assertEqual(vector("product search", 256), embedding.get_query_embedding("product search"))
        malformed = (
            [SimpleNamespace(index=0, embedding=vector("order", 256))],
            [SimpleNamespace(index=0, embedding=[1.0]), SimpleNamespace(index=1, embedding=[1.0])],
            [SimpleNamespace(index=0, embedding=[float("nan")] * 256)],
            [SimpleNamespace(index=0, embedding=vector("order", 256))] * 2,
        )
        for data in malformed:
            with self.subTest(positions=[item.index for item in data]):
                with patch.object(provider, "create", return_value=SimpleNamespace(data=data)):
                    with self.assertRaises(ProviderError):
                        embedding.get_text_embedding_batch(texts)
        with self.assertRaisesRegex(ValueError, "byte limit"):
            embedding.get_query_embedding("界" * 1400)

    def test_endpoint_requires_the_actual_workspace_api(self):
        values = {"DASHSCOPE_API_KEY": "test", "BAILIAN_BASE_URL": ""}
        with patch.dict(os.environ, values, clear=True):
            with self.assertRaisesRegex(ValueError, "BAILIAN_BASE_URL"):
                BailianSettings.from_env()
            os.environ["BAILIAN_BASE_URL"] = "https://bailian.console.aliyun.com"
            with self.assertRaises(ValueError):
                BailianSettings.from_env()
            os.environ["BAILIAN_BASE_URL"] = settings().base_url
            actual = BailianSettings.from_env()
            self.assertEqual(("cn-beijing", "example"), (actual.region, actual.workspace))
            self.assertNotIn("api_key", actual.index_metadata())
            self.assertNotIn("api_key", repr(actual))
            os.environ["BAILIAN_REGION"] = "ap-southeast-1"
            with self.assertRaisesRegex(ValueError, "BAILIAN_REGION"):
                BailianSettings.from_env()

    def test_transport_errors_omit_response_bodies(self):
        request = Request("POST", settings().base_url)
        failures = [
            (APITimeoutError(request=request), "APITimeoutError"),
            (RateLimitError("private response", response=Response(429, request=request), body={}), "HTTP 429"),
        ]
        provider = FakeEmbeddings()
        embedding = BailianEmbedding(settings(), SimpleNamespace(embeddings=provider))
        for error, label in failures:
            with patch.object(provider, "create", side_effect=error):
                with self.assertRaisesRegex(ProviderError, label) as caught:
                    embedding.get_query_embedding("Example.")
                self.assertNotIn("private response", str(caught.exception))

    def test_chunk_limits_and_bridge_expansion(self):
        chunks = list(byte_chunks("界" * 400 + "\namount price", 256))
        self.assertTrue(all(len(chunk.encode("utf-8")) <= 256 for chunk in chunks))
        self.assertEqual(400, "".join(chunks).count("界"))

        def edge(name, left, right):
            return {"id": name, "from_object": left, "to_object": right}

        views = {"objects": dict.fromkeys(("sales", "items", "products")), "relationships": [
            edge("to_items", "sales", "items"), edge("to_products", "items", "products"),
            edge("private", "sales", "internal"),
        ]}
        selected, edges, unconnected = expand_bridges(views, ["sales", "products"])
        self.assertEqual({"sales", "items", "products"}, selected)
        self.assertEqual(["to_items", "to_products"], [item["id"] for item in edges])
        self.assertFalse(unconnected)
        views["objects"]["alternate"] = None
        views["relationships"].extend([
            edge("to_alt", "sales", "alternate"), edge("alt_to_products", "alternate", "products"),
        ])
        self.assertIsNone(expand_bridges(views, ["sales", "products"]))


@unittest.skipUnless(os.environ.get("OLIST_CATALOG_INTEGRATION") == "1", "Requires Stage 2 catalog")
class GroundingIntegrationTest(unittest.TestCase):
    def test_reference_cases_and_provider_payload_isolation(self):
        config = settings()
        provider = FakeEmbeddings()
        embedder = BailianEmbedding(config, SimpleNamespace(embeddings=provider))
        rules = yaml.safe_load((ROOT / "configs" / "business" / "grounding.yaml").read_text(encoding="utf-8"))["rules"]
        cases = json.loads((ROOT / "benchmarks" / "questions" / "stage3_grounding.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as cache:
            grounder = Grounder(embedder, config.index_metadata(), Path(cache), rules)
            for profile in ("sales", "delivery"):
                context = get_context(ROOT, profile)
                if profile == "sales":
                    with self.assertRaises(IndexNotReady):
                        grounder.ground(context, "Monthly item sales in 2018")
                    self.assertEqual([], provider.calls)

                start = len(provider.calls)
                prepared = grounder.prepare(context)
                self.assertEqual(2, prepared["objects"])
                self.assertFalse(prepared["reused"])
                self.assertTrue(grounder.prepare(context)["reused"])
                self.assertEqual(1, len(provider.calls) - start)
                document_inputs = " ".join(provider.calls[start]["input"])
                for private in ("commerce.", "customer_unique_id", "view_definition", "order_reviews"):
                    self.assertNotIn(private, document_inputs)
                other = "analytics.delivery_orders" if profile == "sales" else "analytics.sales_items"
                self.assertNotIn(other, document_inputs)

                for case in [case for case in cases if case["profile"] == profile]:
                    with self.subTest(id=case["id"]):
                        before = len(provider.calls)
                        result = grounder.ground(context, case["question"])
                        self.assertEqual(case["status"], result["status"])
                        self.assertTrue(set(case["objects"]) <= result.get("objects", {}).keys(), result)
                        self.assertTrue(result.get("objects", {}).keys() <= context["objects"].keys())
                        self.assertEqual(1 if result["status"] == "ready" else 0, len(provider.calls) - before)

                changed_metadata = {**config.index_metadata(), "dimensions": 128}
                changed = Grounder(embedder, changed_metadata, Path(cache), rules)
                self.assertNotEqual(prepared["index_version"], fingerprint(changed.index_key(context)))
                with self.assertRaises(IndexNotReady):
                    changed.ground(context, "Monthly item sales" if profile == "sales" else "Orders delivered late")
