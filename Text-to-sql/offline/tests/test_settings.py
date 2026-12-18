import os
import unittest
from unittest.mock import patch

from settings import OfflineSettings


class OfflineSettingsTests(unittest.TestCase):
    def test_separate_credentials_and_embedding_settings(self):
        environment = {
            "OFFLINE_INGEST_DSN": "postgresql://loader:loader-secret@localhost/commerce_analytics",
            "OFFLINE_CATALOG_DSN": "postgresql://catalog:catalog-secret@localhost/commerce_analytics",
            "DASHSCOPE_API_KEY": "embedding-secret",
            "BAILIAN_EMBEDDING_MODEL": "example-model",
            "BAILIAN_EMBEDDING_DIMENSIONS": "256",
        }
        with patch.dict(os.environ, environment, clear=True):
            settings = OfflineSettings.from_environment()

        self.assertEqual(settings.ingestion_dsn, environment["OFFLINE_INGEST_DSN"])
        self.assertEqual(settings.catalog_dsn, environment["OFFLINE_CATALOG_DSN"])
        self.assertEqual(settings.embedding_model, "example-model")
        self.assertEqual(settings.embedding_dimensions, 256)
        self.assertNotIn("loader-secret", repr(settings))
        self.assertNotIn("catalog-secret", repr(settings))
        self.assertNotIn("embedding-secret", repr(settings))

    def test_invalid_embedding_dimensions(self):
        for value in ("0", "-1", "bad"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"BAILIAN_EMBEDDING_DIMENSIONS": value}
            ):
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    OfflineSettings.from_environment()


if __name__ == "__main__":
    unittest.main()
