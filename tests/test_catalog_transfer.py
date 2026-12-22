import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from core import catalog_transfer
from webui.server import create_app


class CatalogTransferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"LOCALAPPDATA": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.folder = Path(self.temp.name) / "Limdex" / "Catalog"
        self.folder.mkdir(parents=True)
        self.client = create_app().test_client()

    def write(self, name, data):
        (self.folder / name).write_text(json.dumps(data), encoding="utf-8")

    def test_routes_read_shared_export_without_consuming_it(self):
        client = self.client
        url = "/api/extensions/catalog"
        self.assertEqual(client.get(url).json["connection"], "waiting")
        self.assertIsNone(client.get(url).json["snapshot"])
        now = int(time.time())
        self.write("connection.json", {"checked_at": now, "protocol": 1})
        first = {"ids": [10, 10, 22, False, -3], "revision":"a" * 32, "saved_at": now}
        self.write("export.json", first)
        exposed = client.get(url)
        self.assertEqual(exposed.headers["Cache-Control"], "no-store")
        self.assertEqual(exposed.json, client.get(url).json)
        self.assertEqual(exposed.json["snapshot"]["ids"], [10, 22])
        self.assertEqual(exposed.json["snapshot"]["invalid"], 2)
        self.assertEqual(exposed.json["connection"], "ready")
        self.write("attempt.json", {"revision":"a" * 32, "code": "SAVE_FAILED"})
        self.assertEqual(client.get(url).json["error"], "SAVE_FAILED")
        self.write("export.json", {**first, "ids": [19], "revision":"b" * 32})
        self.assertEqual(client.get(url).json["snapshot"]["ids"], [19])
        self.assertIsNone(client.get(url).json["error"])

    def test_diagnostics_allowlist_drops_distinctive_fixture_values(self):
        secret = "FIXTURE_ACCOUNT_0397_FAKE_SESSION"
        self.write("attempt.json", {"code": secret, "rawLog": secret})
        self.write("connection.json", {"checked_at": int(time.time()), "protocol": secret, "path": secret})
        reply = self.client.get("/api/extensions/diagnostics")
        self.assertEqual(reply.status_code, 200)
        self.assertNotIn(secret, reply.get_data(as_text=True))
        self.assertEqual(set(reply.json), {"product", "version", "architecture",
                                          "catalog_connection", "catalog_export", "catalog_error"})

    def test_bad_files_do_not_supply_an_import(self):
        (self.folder / "export.json").write_bytes(b"x" * (catalog_transfer.MAX_BYTES + 1))
        self.assertIsNone(catalog_transfer.latest()["snapshot"])
