"""Use Windows protection on fictional settings data and verify the reveal boundary."""
from copy import deepcopy
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from core import config, secure_settings
from main import WindowApi
from webui import server


class SavedCredentialRevealTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "requires Windows DPAPI")
    def test_desktop_reveal_reads_one_current_protected_field(self):
        values = {"credentials": {"opt_secret": "fixture-only-key", "roblox_cookie": "fixture-only-session"},
                  "rolimons": {"roli_verification": "fixture-only-verification"}}
        origin = "http://127.0.0.1:5000"
        api = WindowApi(origin)
        api._window = SimpleNamespace(get_current_url=lambda: origin + "/?blankfix=1")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "config.json"
        self.enterContext(patch.object(config, "config_path", return_value=path))
        with secure_settings.edit(path):
            secure_settings.write(path, values)
        stored = path.read_bytes()
        self.assertIn(b"_limdex_dpapi", stored)
        self.assertNotIn(b"fixture-only", stored)

        self.assertEqual(api.reveal_saved_credential("credentials.opt_secret"), "fixture-only-key")
        self.assertEqual(api.reveal_saved_credential("rolimons.roli_verification"), "fixture-only-verification")
        for field in ("credentials", "app.user_id", "discord.webhook_url", "rolimons.not_a_field", {}):
            self.assertIsNone(api.reveal_saved_credential(field))
        self.assertIsNone(api.reveal_saved_credential("credentials.roblox_cloud_api_key"))
        self.assertEqual(path.read_bytes(), stored)

        with patch.object(server, "_build_context", return_value={"cfg": deepcopy(values)}):
            client = server.create_app().test_client()
            for url in ("/api/config", "/api/config?full=1"):
                response = client.get(url)
                self.assertNotIn(b"fixture-only", response.data)
                self.assertEqual(response.get_json()["credentials"]["opt_secret"], secure_settings.MASK)
            self.assertEqual(client.post("/api/config/reveal", json={"field": "credentials.opt_secret"}).status_code, 404)

        with secure_settings.edit(path):
            secure_settings.write(path, {"credentials": {"opt_secret": "fixture-newer-key"}})
        self.assertEqual(api.reveal_saved_credential("credentials.opt_secret"), "fixture-newer-key")
        path.write_text('{"_limdex_dpapi":"invalid"}', encoding="utf-8")
        self.assertIsNone(api.reveal_saved_credential("credentials.opt_secret"))

    def test_bridge_rejects_other_pages_before_reading_settings(self):
        api = WindowApi("http://127.0.0.1:5000")
        with patch.object(secure_settings, "read", side_effect=AssertionError("Untrusted window read settings")):
            for page in ("https://example.test/", "http://localhost:5000/", "http://127.0.0.1:5100/",
                         "http://127.0.0.1:5000/api/config", None):
                with self.subTest(page=page):
                    api._window = SimpleNamespace(get_current_url=lambda: page)
                    self.assertIsNone(api.reveal_saved_credential("credentials.opt_secret"))
