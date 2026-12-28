"""Verify Quick Start fresh-install auto-open, migration suppression, persistence, and replay."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from core import config as core_config
from tests.offline_badge_ui import app


class QuickStartConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.enterContext(patch.object(core_config, "data_dir", lambda: self._tmp.name))

    def test_fresh_install_defaults_false_and_existing_install_defaults_true(self):
        fresh = core_config.ensure_ready()
        self.assertIs(fresh["app"]["quickstart_seen"], False)
        path = Path(core_config.config_path())
        path.write_text(json.dumps({"schema_version": 1, "app": {"user_id": 123}}), encoding="utf-8")
        migrated = core_config.ensure_ready()
        self.assertIs(migrated["app"]["quickstart_seen"], True)
        path.write_text(json.dumps({"schema_version": 1, "app": {"user_id": 123, "quickstart_seen": False}}),
                        encoding="utf-8")
        still_false = core_config.ensure_ready()
        self.assertIs(still_false["app"]["quickstart_seen"], False)


class QuickStartUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
        self.page.set_default_timeout(4000)
        self.client = app.test_client()
        self.cfg = self.client.get("/api/config").get_json()
        self.cfg["app"]["quickstart_seen"] = False
        self.posts = []
        self.errors = []
        self.page.on("pageerror", lambda err: self.errors.append(str(err)))

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != "quickstart.test":
                return route.abort()
            if url.path == "/api/config":
                if route.request.method == "POST":
                    payload = route.request.post_data_json
                    self.posts.append(payload)
                    if "app" in payload:
                        self.cfg["app"].update(payload["app"])
                    return route.fulfill(json={"ok": True})
                return route.fulfill(json=self.cfg)
            if url.path == "/api/workspace":
                return route.fulfill(json={"workspace": None, "summary": {"has_work": False},
                                           "active": False, "queue": {"queue": [], "contributions": [], "revision": 0}})
            resp = self.client.open(url.path + ("?" + url.query if url.query else ""),
                                    method=route.request.method, data=route.request.post_data_buffer,
                                    content_type=route.request.headers.get("content-type"))
            route.fulfill(status=resp.status_code, body=resp.data, content_type=resp.content_type)
            resp.close()

        self.page.route("**/*", serve)

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def open_app(self):
        self.page.goto("http://quickstart.test/")
        self.page.wait_for_selector("[data-booting]", state="detached")

    def test_fresh_install_auto_opens_walks_steps_and_persists_done(self):
        self.open_app()
        card = self.page.locator("#quickStart")
        expect(card).to_be_visible()
        expect(card).to_have_attribute("aria-modal", "false")
        expect(card.locator("#quickStartStep")).to_have_text("Step 1 of 3")
        expect(card.locator("#quickStartTitle")).to_have_text("Add your account")
        expect(card.locator("#quickStartTitle")).not_to_be_focused()
        style = card.locator("#quickStartTitle").evaluate("el => ({outline: getComputedStyle(el).outlineStyle, shadow: getComputedStyle(el).boxShadow})")
        self.assertEqual(style, {"outline": "none", "shadow": "none"})
        expect(card.locator("#quickStartBack")).to_be_hidden()

        card.locator("#quickStartNext").click()
        expect(card.locator("#quickStartStep")).to_have_text("Step 2 of 3")
        expect(card.locator("#quickStartTitle")).to_have_text("Generate offers")
        card.locator("#quickStartBack").click()
        expect(card.locator("#quickStartStep")).to_have_text("Step 1 of 3")
        card.locator("#quickStartNext").click()
        card.locator("#quickStartNext").click()
        expect(card.locator("#quickStartStep")).to_have_text("Step 3 of 3")
        expect(card.locator("#quickStartTitle")).to_have_text("Review and send")
        expect(card.locator("#quickStartNext")).to_have_text("Done")
        card.locator("#quickStartNext").click()
        expect(card).to_be_hidden()
        self.assertEqual(self.cfg["app"]["quickstart_seen"], True)
        self.assertIn({"app": {"quickstart_seen": True}}, self.posts)

        self.page.reload()
        self.page.wait_for_selector("[data-booting]", state="detached")
        expect(card).to_be_hidden()

    def test_skip_and_escape_persist_across_reload(self):
        self.open_app()
        card = self.page.locator("#quickStart")
        expect(card).to_be_visible()
        card.locator("#quickStartSkip").click()
        expect(card).to_be_hidden()
        self.assertTrue(self.cfg["app"]["quickstart_seen"])
        self.page.reload()
        self.page.wait_for_selector("[data-booting]", state="detached")
        expect(card).to_be_hidden()

        self.cfg["app"]["quickstart_seen"] = False
        self.page.evaluate("localStorage.clear()")
        self.page.reload()
        self.page.wait_for_selector("[data-booting]", state="detached")
        expect(card).to_be_visible()
        self.page.keyboard.press("Escape")
        expect(card).to_be_hidden()
        self.assertTrue(self.cfg["app"]["quickstart_seen"])

    def test_existing_install_suppresses_auto_open_and_settings_replays(self):
        self.cfg["app"]["quickstart_seen"] = True
        self.open_app()
        card = self.page.locator("#quickStart")
        expect(card).to_be_hidden()

        self.page.get_by_role("button", name="Settings", exact=True).click()
        expect(self.page.locator("#settingsOverlay")).to_be_visible()
        self.page.locator("#quickStartBtn").click()
        expect(self.page.locator("#settingsOverlay")).to_be_hidden()
        expect(card).to_be_visible()
        expect(card.locator("#quickStartStep")).to_have_text("Step 1 of 3")
        expect(card.locator("#quickStartTitle")).to_have_text("Add your account")
        expect(card.locator("#quickStartTitle")).to_be_focused()
        style = card.locator("#quickStartTitle").evaluate("el => ({outline: getComputedStyle(el).outlineStyle, shadow: getComputedStyle(el).boxShadow})")
        self.assertEqual(style, {"outline": "none", "shadow": "none"})
