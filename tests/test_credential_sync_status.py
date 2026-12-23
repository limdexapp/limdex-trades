"""Exercise the app-side status contract with disposable local metadata."""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import credential_sync_status
from webui import server


NOW = 1_800_000_000
MARKER = "limdex-presence-v1"
PRESENCE = "/api/extensions/presence/credentials"
STATUS = "/api/extensions/credentials"


def utc(seconds):
    return datetime.fromtimestamp(NOW + seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CredentialSyncStatusTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = root / "config.json"
        self.config.write_text("{}", encoding="utf-8")
        self.sidecar = root / "config.json.credential-sync-status.json"
        self.enterContext(patch.object(server.core_config, "config_path", return_value=self.config))
        self.enterContext(patch.object(credential_sync_status.time, "time", return_value=NOW))
        self.monotonic = self.enterContext(patch.object(server.time, "monotonic", return_value=120))
        self.client = server.create_app().test_client()
        self.headers = {"Origin": "chrome-extension://" + "a" * 32, "Sec-Fetch-Mode": "no-cors",
                        "Sec-Fetch-Site": "cross-site"}

    def status(self):
        response = self.client.get(STATUS)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.get_json()

    def record(self, **data):
        pending = self.sidecar.with_suffix(".tmp")
        pending.write_text(json.dumps({"version": 1, **data}), encoding="utf-8")
        pending.replace(self.sidecar)

    def send_beacon(self, **overrides):
        options = {"headers": self.headers, "base_url": "http://127.0.0.1:5000",
                   "data": MARKER, "content_type": "text/plain"}
        options.update(overrides)
        path = options.pop("path", PRESENCE)
        return self.client.post(path, **options)

    def test_live_browser_and_native_check_are_distinct_from_history(self):
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": {}})
        history = {"roblox": utc(-300), "rolimons": utc(-700), "routility": utc(-310),
                   "credential": "fixture-must-stay-private"}
        self.record(browser_seen_at=utc(-20), last_success=history)
        expected = {"roblox": NOW - 300, "rolimons": NOW - 700}
        self.assertEqual(self.status(), {"connection": "detected", "last_success": expected})
        self.record(browser_seen_at=utc(-20), connection_checked_at=utc(-18), last_success=history)
        self.assertEqual(self.status(), {"connection": "ready", "last_success": expected})
        self.record(browser_seen_at=utc(-20), connection_checked_at=utc(-151), last_success=history)
        self.assertEqual(self.status(), {"connection": "detected", "last_success": expected})
        self.record(browser_seen_at=utc(-151), connection_checked_at=utc(-151), last_success=history)
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": expected})

    def test_malformed_future_and_other_config_records_cannot_claim_readiness(self):
        self.record(browser_seen_at=utc(1), connection_checked_at=utc(0), last_success={"roblox": utc(1)})
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": {}})
        self.record(browser_seen_at=utc(0), connection_checked_at=utc(1), last_success={"rolimons": "invalid"})
        self.assertEqual(self.status(), {"connection": "detected", "last_success": {}})
        self.record(version=True, browser_seen_at=utc(0), connection_checked_at=utc(0))
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": {}})
        self.sidecar.write_text("[" * 20_000, encoding="utf-8")
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": {}})
        self.record(browser_seen_at=utc(0), connection_checked_at=utc(0))
        other_config = self.config.with_name("other.json")
        other_config.write_text("{}", encoding="utf-8")
        self.assertEqual(credential_sync_status.latest(other_config)["connection"], "waiting")
        self.config.unlink()
        self.assertEqual(self.status(), {"connection": "waiting", "last_success": {}})

    def test_beacon_is_write_only_short_lived_and_cannot_trigger_sync(self):
        for override in (
            {"headers": {**self.headers, "Origin": "https://example.test"}},
            {"headers": {**self.headers, "Sec-Fetch-Mode": "navigate"}},
            {"headers": {**self.headers, "Authorization": "fixture"}},
            {"path": PRESENCE + "?fixture=1"},
            {"content_type": "application/json"},
            {"data": MARKER + "-extra"},
            {"base_url": "http://localhost:5000"},
            {"environ_base": {"REMOTE_ADDR": "192.0.2.1"}},
        ):
            with self.subTest(override=override):
                response = self.send_beacon(**override)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("Access-Control-Allow-Origin", response.headers)
        self.assertEqual(self.status()["connection"], "waiting")
        with patch.object(server, "_build_context", side_effect=AssertionError("A beacon cannot sync")):
            response = self.send_beacon()
            self.assertEqual(response.status_code, 204)
            self.assertFalse(response.data)
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)
            self.assertEqual(self.status()["connection"], "detected")
            cors = self.send_beacon(headers={**self.headers, "Sec-Fetch-Mode": "cors"})
            self.assertEqual(cors.status_code, 204)
            self.assertFalse(cors.data)
            self.assertEqual(cors.headers["Access-Control-Allow-Origin"], self.headers["Origin"])
            self.assertIn("Origin", cors.headers["Vary"])
            self.assertNotIn("Access-Control-Allow-Credentials", cors.headers)
            self.assertNotIn("Access-Control-Allow-Origin", self.client.get(STATUS).headers)
        self.assertEqual(self.config.read_text(encoding="utf-8"), "{}")
        self.assertFalse(self.sidecar.exists())
        self.monotonic.return_value += credential_sync_status.FRESH_SECONDS + 1
        self.assertEqual(self.status()["connection"], "waiting")
        self.assertEqual(self.client.get(STATUS, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
