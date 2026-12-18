from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from llama_index.core.embeddings import MockEmbedding
from openai import OpenAIError

from catalog.publication import publish_prepared, read_prepared_catalog, write_json_atomic
from indexing.bailian import BailianConfig, BailianEmbedding, ProviderError
from indexing.documents import byte_chunks, profile_documents
from indexing.publication import publish_indexes, read_active_indexes, verify_published_indexes
from test_catalog import fixture_content


CONFIG = BailianConfig("test-key", "https://dashscope.aliyuncs.com/compatible-mode/v1", "cn-beijing", "", "test-model", 3)


def make_adapter(items):
    client = Mock()
    client.embeddings.create.return_value = SimpleNamespace(model=CONFIG.model, data=items, usage=None)
    return BailianEmbedding(CONFIG, client=client), client


def item(position, vector):
    return SimpleNamespace(index=position, embedding=vector)


class BailianAdapterTests(unittest.TestCase):
    def test_orders_batch_by_response_position(self):
        adapter, client = make_adapter([item(1, [2.0, 2.0, 2.0]), item(0, [1.0, 1.0, 1.0])])
        result = adapter.get_text_embedding_batch(["first", "second"])
        self.assertEqual([[1.0, 1.0, 1.0], [2.0, 2.0, 2.0]], result)
        client.embeddings.create.assert_called_once_with(
            model=CONFIG.model, input=["first", "second"], dimensions=3, encoding_format="float",
        )

    def test_rejects_malformed_batches(self):
        bad_batches = (
            [item(0, [1, 1, 1])],
            [item(0, [1, 1, 1]), item(0, [2, 2, 2])],
            [item(0, [1, 1]), item(1, [2, 2, 2])],
            [item(0, [float("nan"), 1, 1]), item(1, [2, 2, 2])],
            [item(0, [0, 0, 0]), item(1, [2, 2, 2])],
        )
        for batch in bad_batches:
            with self.subTest(batch=batch):
                adapter, _ = make_adapter(batch)
                with self.assertRaises(ProviderError):
                    adapter.get_text_embedding_batch(["first", "second"])

    def test_provider_error_is_sanitized_and_input_limit_enforced(self):
        adapter, client = make_adapter([])
        client.embeddings.create.side_effect = OpenAIError("private provider response")
        with self.assertRaisesRegex(ProviderError, "Bailian embedding request failed") as caught:
            adapter.get_query_embedding("query")
        self.assertNotIn("private provider response", str(caught.exception))
        client.reset_mock()
        with self.assertRaisesRegex(ValueError, "UTF-8 byte limit"):
            adapter.get_query_embedding("x" * (CONFIG.max_input_bytes + 1))
        client.embeddings.create.assert_not_called()


class IndexPublicationTests(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parents[1] / "data"
        test_root.mkdir(exist_ok=True)
        temporary = TemporaryDirectory(dir=test_root, prefix="idx-")
        self.addCleanup(temporary.cleanup)
        self.shared = Path(temporary.name) / "shared"
        self.private = Path(temporary.name) / "private"
        publish_prepared(self.private, self.shared, fixture_content())

    def test_documents_use_only_approved_content_and_stable_unicode_chunks(self):
        _, _, catalog = read_prepared_catalog(self.shared)
        context = catalog["profiles"]["sales"]
        first = profile_documents(context, CONFIG.max_input_bytes)
        second = profile_documents(context, CONFIG.max_input_bytes)
        self.assertEqual([node.node_id for node in first], [node.node_id for node in second])
        self.assertEqual([node.text for node in first], [node.text for node in second])
        self.assertNotIn("private_note", first[0].text)
        self.assertIn("visible_metric", first[0].text)
        chunks = list(byte_chunks("中文" * 20, 10))
        self.assertEqual("中文" * 20, "".join(chunks))
        self.assertTrue(all(len(chunk.encode("utf-8")) <= 10 for chunk in chunks))

    def test_build_reopen_reuse_and_rebuild_on_configuration_change(self):
        first = publish_indexes(self.shared, CONFIG, MockEmbedding(embed_dim=3))
        self.assertFalse(first["reused"])
        result = verify_published_indexes(self.shared, CONFIG, MockEmbedding(embed_dim=3))
        self.assertEqual(1, result["profiles"]["sales"]["documents"])

        repeat = publish_indexes(self.shared, CONFIG, MockEmbedding(embed_dim=3))
        self.assertTrue(repeat["reused"])
        self.assertEqual(first["catalog_version"], repeat["catalog_version"])

        changed = replace(CONFIG, dimensions=4)
        next_version = publish_indexes(self.shared, changed, MockEmbedding(embed_dim=4))
        self.assertNotEqual(first["catalog_version"], next_version["catalog_version"])
        self.assertEqual(first["catalog_version"], next_version["previous_version"])
        self.assertTrue((self.shared / "versions" / first["catalog_version"]).is_dir())
        with self.assertRaisesRegex(ValueError, "incompatible"):
            verify_published_indexes(self.shared, CONFIG, MockEmbedding(embed_dim=3))

    def test_failed_publication_preserves_active_index(self):
        first = publish_indexes(self.shared, CONFIG, MockEmbedding(embed_dim=3))

        def fail_pointer(path, value):
            if path.name == "active.json":
                raise OSError("simulated active pointer failure")
            write_json_atomic(path, value)

        with patch("indexing.publication.write_json_atomic", side_effect=fail_pointer):
            with self.assertRaisesRegex(OSError, "simulated active pointer failure"):
                publish_indexes(self.shared, replace(CONFIG, dimensions=4), MockEmbedding(embed_dim=4))
        pointer, _, _, _ = read_active_indexes(self.shared)
        self.assertEqual(first["catalog_version"], pointer["catalog_version"])


if __name__ == "__main__":
    unittest.main()
