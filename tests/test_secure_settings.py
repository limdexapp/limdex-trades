"""Windows current-user storage tests. Never use real account data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from core import secure_settings as vault


class ProtectedSettings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "config.json"
        self.data = {
            "app": {"user_id": 10101, "bot_token": "fake-bot"},
            "credentials": {"opt_secret": "fake-totp", "legacy": "fake-old"},
            "rolimons": {"roli_verification": "fake-verify"},
            "poster": {"roblox_cookie": "fake-roblox", "webhook_url": "fake-hook"},
            "discord_sender": {"token": "fake-token", "profiles": [{"token": "fake-profile"}]},
            "adurite": {"cookies": {"example": "fake-cookie"}},
        }
        self.original = json.dumps(self.data).encode()
        self.path.write_bytes(self.original)

    def migrate(self):
        with vault.edit(self.path):
            return vault.read(self.path, migrate=True)

    def test_first_load_and_backup(self):
        self.assertEqual(self.migrate(), self.data)
        encoded = self.path.read_bytes()
        self.assertNotIn(b"fake-", encoded)
        self.assertEqual(json.loads(encoded)["app"]["user_id"], 10101)
        self.assertEqual(self.migrate(), self.data)
        self.assertEqual(encoded, self.path.read_bytes())
        backup = self.path.with_suffix(".bak")
        backup.write_bytes(encoded)
        self.assertEqual(vault.read(backup), self.data)

    def test_import_no_plaintext_copy(self):
        for name, data in (("config.json", self.data), ("routility-session.json", {"session": "fake-value"})):
            source = self.path.with_name(name)
            source.write_text(json.dumps(data))
            dest = self.path.with_name("staged-" + name)
            vault.import_file(source, dest)
            self.assertNotIn(b"fake-", dest.read_bytes())
            self.assertEqual(vault.read(dest, session=name.startswith("ro")), data)
            self.assertEqual(json.loads(source.read_bytes()), data)

    def test_failure_before_verification_creates_no_temp_file(self):
        with mock.patch.object(vault, "_dpapi", return_value=b"invalid"), \
                mock.patch.object(vault.tempfile, "NamedTemporaryFile") as create:
            with self.assertRaises(vault.ProtectionError):
                self.migrate()
            create.assert_not_called()
        self.assertEqual(self.original, self.path.read_bytes())

    def test_failed_replace_cleans_up_only_encrypted_temp(self):
        def fail(src, dst):
            self.assertNotIn(b"fake-", Path(src).read_bytes())
            raise OSError("no space")
        with mock.patch.object(vault.os, "replace", side_effect=fail):
            with self.assertRaises(OSError):
                self.migrate()
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_unreadable_envelope_is_not_reset(self):
        self.migrate()
        encoded = json.loads(self.path.read_bytes())
        encoded["_limdex_dpapi"] = encoded["_limdex_dpapi"][:-8] + "AAAAAAAA"
        bad = json.dumps(encoded).encode()
        self.path.write_bytes(bad)
        with self.assertRaises(vault.ProtectionError):
            self.migrate()
        with self.assertRaises(vault.ProtectionError):
            vault.write(self.path, {})
        self.assertEqual(self.path.read_bytes(), bad)

    def test_mixed_mask_and_invalid_clear_rejected(self):
        for body in ({"app": {"bot_token": vault.MASK + "x"}},
                     {"adurite": {"cookies": {"a": vault.MASK, "b": "fake-new"}}}):
            with self.assertRaises(ValueError):
                vault.validate_replacements(body)
        with self.assertRaises(ValueError):
            vault.clear_requested(self.data, {"clear_secrets": ["app.bot_token", "app.user_id"]})
        self.assertEqual(self.data["app"]["bot_token"], "fake-bot")

    def test_optional_session_cannot_be_used_as_settings(self):
        vault.write(self.path, {"session": "fake-cookie"}, session=True)
        with self.assertRaises(vault.ProtectionError):
            vault.read(self.path)
        vault.write(self.path, {}, session=True)
        self.assertEqual(vault.read(self.path, session=True), {})
