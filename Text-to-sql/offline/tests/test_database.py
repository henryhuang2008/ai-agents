import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dotenv import dotenv_values
from psycopg.conninfo import conninfo_to_dict

from ingestion.database import prepare_local_credentials


class LocalCredentialsTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        root = Path(self.tempdir.name)
        self.offline = root / "offline"
        self.online = root / "online"
        self.offline.mkdir()
        self.online.mkdir()

    def test_provision_is_idempotent_and_preserves_provider_settings(self):
        (self.online / ".env").write_text("DEEPSEEK_MODEL=custom-model\n", encoding="utf-8")
        with patch.dict(os.environ, {}, clear=True):
            initial = prepare_local_credentials(self.offline, self.online)
            repeat = prepare_local_credentials(self.offline, self.online)

        self.assertEqual(initial, repeat)
        passwords = {conninfo_to_dict(dsn)["password"] for dsn in initial.dsns.values()}
        self.assertEqual(len(passwords), 5)

        offline_values = dotenv_values(self.offline / ".env")
        online_values = dotenv_values(self.online / ".env")
        self.assertEqual(online_values["DEEPSEEK_MODEL"], "custom-model")
        self.assertNotIn("OFFLINE_ADMIN_PASSWORD", online_values)
        self.assertNotIn("ONLINE_SALES_DSN", offline_values)
        self.assertNotIn(initial.admin_password, repr(initial))

    def test_reject_external_loader_dsn(self):
        with patch.dict(os.environ, {
            "OFFLINE_INGEST_DSN": "postgresql://olist_loader:password@db.example.com:15432/commerce_analytics",
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "dedicated local database"):
                prepare_local_credentials(self.offline, self.online)
        self.assertFalse((self.offline / ".env").exists())


if __name__ == "__main__":
    unittest.main()
