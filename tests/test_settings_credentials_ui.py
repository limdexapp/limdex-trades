"""Exercise credential controls without opening a real profile or connecting to providers."""
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect

from tests import test_startup_ui as fixtures


class CredentialSettingsTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.StartupUITests.setUpClass.__func__)
    tearDownClass = classmethod(fixtures.StartupUITests.tearDownClass.__func__)

    def setUp(self):
        startup = fixtures.StartupUITests()
        startup.browser = self.browser
        startup.setUp()
        self.page = startup.page
        self.addCleanup(self.page.close)
        self.addCleanup(self.assertEqual, startup.errors, [])
        self.config = startup.client.get("/api/config").get_json()
        self.config["credentials"]["roblox_cookie"] = "•" * 8
        self.config["credentials"]["roblox_cloud_api_key"] = None
        self.config["rolimons"]["roli_data"] = "•" * 8
        self.saved_patches = []
        self.hold_save = False
        self.pending_save = None
        self.sync_state = {"connection": "waiting", "last_success": {}}
        self.page.route("**/api/config?full=1", lambda route: route.fulfill(json=self.config))
        self.page.route("**/api/config", self.save_config)
        self.page.route("**/api/extensions/credentials", lambda route: route.fulfill(json=self.sync_state))
        self.page.clock.install()
        self.page.goto("http://startup.test/")
        self.page.get_by_role("button", name="Start fresh", exact=True).click()
        self.open_credentials()

    def save_config(self, route):
        if route.request.method != "POST":
            return route.fallback()
        self.saved_patches.append(route.request.post_data_json)
        if self.hold_save:
            self.pending_save = route
        else:
            route.fulfill(json={"ok": True})

    def open_credentials(self):
        self.page.get_by_role("button", name="Settings", exact=True).click()
        self.page.get_by_text("Credentials", exact=True).click()

    def test_browser_without_desktop_bridge_keeps_saved_placeholders_masked(self):
        page = self.page
        requests = []
        page.on("request", lambda req: requests.append(req))
        for field, label in (("set_credentials_roblox_cookie", "Roblox Cookie"),
                             ("set_rolimons_roli_data", "Rolimons _RoliData")):
            eye = page.get_by_role("button", name="Show " + label, exact=True)
            eye.click()
            expect(eye).to_have_attribute("aria-pressed", "false")
            expect(page.locator("#" + field)).to_have_attribute("type", "password")
            expect(page.locator("#settingsSecretStatus")).to_contain_text("Open the Trades desktop window")
        self.assertNotIn("/api/config", [urlsplit(req.url).path for req in requests])
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("No changes to save.")
        self.assertEqual(self.saved_patches, [])

    def test_saved_reveal_is_field_scoped_and_never_changes_the_settings_input(self):
        page = self.page
        page.evaluate("""() => {
          window.revealCalls = [];
          window.pywebview = {api: {reveal_saved_credential(path) {
            window.revealCalls.push(path);
            return Promise.resolve("fixture-saved-" + path);
          }}};
        }""")
        page.clock.install()
        roblox = page.get_by_role("button", name="Show Roblox Cookie", exact=True)
        rolimons = page.get_by_role("button", name="Show Rolimons _RoliData", exact=True)
        visible = page.locator("[data-saved-credential]")
        roblox.press("Space")
        expect(roblox).to_have_attribute("aria-pressed", "true")
        expect(visible).to_have_value("fixture-saved-credentials.roblox_cookie")
        expect(page.locator("#set_credentials_roblox_cookie")).to_have_value("•" * 8)
        expect(page.locator("#set_rolimons_roli_data")).to_be_visible()
        rolimons.click()
        expect(roblox).to_have_attribute("aria-pressed", "false")
        expect(visible).to_have_count(1)
        expect(visible).to_have_value("fixture-saved-rolimons.roli_data")
        rolimons.click()
        expect(visible).to_have_count(0)
        self.assertEqual(page.evaluate("window.revealCalls"), ["credentials.roblox_cookie", "rolimons.roli_data"])
        roblox.click()
        expect(visible).to_be_visible()
        page.clock.fast_forward(15_001)
        expect(visible).to_have_count(0)
        roblox.click()
        expect(visible).to_be_visible()
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(visible).to_have_count(0)

        roblox.click()
        expect(visible).to_be_visible()
        page.get_by_role("button", name="Close", exact=True).click()
        expect(visible).to_have_count(0)
        self.open_credentials()
        roblox.click()
        expect(visible).to_be_visible()
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(visible).to_have_count(0)
        expect(page.locator("#settingsStatus")).to_have_text("No changes to save.")
        self.assertEqual(self.saved_patches, [])

    def test_close_cancels_a_pending_saved_reveal_and_keeps_the_draft(self):
        page = self.page
        page.evaluate("""() => {
          window.pywebview = {api: {reveal_saved_credential() {
            return new Promise(resolve => {window.finishReveal = resolve;});
          }}};
        }""")
        draft = page.locator("#set_credentials_roblox_cloud_api_key")
        draft.fill("fixture-unsaved")
        eye = page.get_by_role("button", name="Show Roblox Cookie", exact=True)
        eye.click()
        page.wait_for_function("window.finishReveal !== undefined")
        page.keyboard.press("Escape")
        page.evaluate("window.finishReveal('fixture-late-saved-value')")
        self.open_credentials()
        expect(eye).to_have_attribute("aria-pressed", "false")
        expect(page.locator("[data-saved-credential]")).to_have_count(0)
        expect(draft).to_have_value("fixture-unsaved")

    def test_sync_status_focus_and_recovery_preserve_draft(self):
        page = self.page
        draft = page.locator("#set_credentials_roblox_cloud_api_key")
        draft.fill("fixture-draft")
        expect(page.locator(".sync-actions a")).to_have_count(0)
        action = page.locator("[data-sync-settings]")
        action.focus()
        expect(draft).to_have_value("fixture-draft")
        action.press("Enter")
        card = page.locator("#extension-credential-sync")
        expect(card.locator(".extension-toggle")).to_be_focused()
        expect(card.get_by_role("status")).to_contain_text("Waiting for Chrome")
        expect(card.locator("[data-sync-latest]")).to_be_hidden()
        expect(card.get_by_role("link", name="Watch guide for Credential Sync")).to_have_count(0)
        expect(card.get_by_role("link", name="Repair installation")).to_have_attribute(
            "href", "https://limdex.app/docs-credential-sync#credential-sync-repair")

        expect(page.locator("#extensionsDialog").get_by_role("button", name="Check connection")).to_have_count(0)
        self.sync_state = {"connection": "detected", "last_success": {"roblox": 1797902400}}
        page.clock.fast_forward(15_001)
        expect(card.get_by_role("status")).to_contain_text("Detected")
        expect(action).to_have_text("Set up Credential Sync")
        self.sync_state["connection"] = "ready"
        page.clock.fast_forward(15_001)
        expect(card.get_by_role("status")).to_contain_text("Ready")
        expect(action).to_be_hidden()
        expect(draft).to_have_value("fixture-draft")
        self.sync_state["connection"] = "waiting"
        page.clock.fast_forward(15_001)
        expect(card.get_by_role("status")).to_contain_text("Waiting for Chrome")
        page.keyboard.press("Escape")
        expect(action).to_be_focused()
        expect(draft).to_have_value("fixture-draft")
        self.assertEqual(self.saved_patches, [])

    def test_toolbar_refreshes_both_indicators_until_closed(self):
        page = self.page
        page.keyboard.press("Escape")
        expect(page.locator("#settingsOverlay")).to_be_hidden()
        catalog = {"connection": "waiting", "snapshot": None}
        page.route("**/api/extensions/catalog", lambda route: route.fulfill(json=catalog))
        page.locator("#extensionsShortcut").click()
        for selector in ("[data-catalog-connection]", "[data-sync-connection]"):
            expect(page.locator(selector)).to_have_text("Waiting for Chrome")
        catalog["connection"] = self.sync_state["connection"] = "ready"
        page.clock.fast_forward(15_001)
        for selector in ("[data-catalog-connection]", "[data-sync-connection]"):
            expect(page.locator(selector)).to_have_text("Ready")
        page.keyboard.press("Escape")
        expect(page.locator("#extensionsDialog")).to_be_hidden()
        page.clock.fast_forward(100)
        requests = []
        page.on("request", lambda req: requests.append(req.url))
        page.clock.fast_forward(30_001)
        self.assertFalse(any("/api/extensions/" in url for url in requests))

    def test_dismiss_sync_setup_keeps_connections_available(self):
        p = self.page
        p.get_by_label("Dismiss Credential Sync setup").click()
        expect(p.locator(".sync-actions")).to_be_hidden()
        p.keyboard.press("Escape")
        self.open_credentials()
        expect(p.locator(".sync-actions")).to_be_hidden()
        self.sync_state = {"connection":"ready","last_success":{}}
        p.evaluate("TradesExtensions.reveal('extensions-credential-sync')")
        expect(p.locator("#extension-credential-sync [role=status]")).to_have_text("Ready")
        p.keyboard.press("Escape")
        expect(p.locator("[data-sync-settings]")).to_be_hidden()

    def test_close_keeps_the_saved_placeholder_and_draft_masked(self):
        page = self.page
        requests = []
        page.on("request", lambda req: requests.append(req))
        saved = page.locator("#set_credentials_roblox_cookie")
        saved_eye = page.get_by_role("button", name="Show Roblox Cookie", exact=True)
        expect(page.get_by_role("button", name="Clear saved Roblox Cookie", exact=True)).to_have_count(0)
        expect(saved_eye).to_be_enabled()
        expect(saved).to_have_value("•" * 8)
        expect(saved).to_have_attribute("type", "password")

        key = page.locator("#set_credentials_roblox_cloud_api_key")
        eye = page.get_by_role("button", name="Show Roblox Cloud API Key", exact=True)
        draft = "fixture-trades-unsaved-private"
        key.fill(draft)
        eye.click()
        expect(key).to_have_attribute("type", "text")
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(key).to_have_attribute("type", "password")
        eye.click()
        page.locator("#settingsOverlay").dispatch_event("mousedown")
        expect(page.locator("#settingsOverlay")).to_be_hidden()
        expect(key).to_have_attribute("type", "password")
        expect(key).to_have_value(draft)
        self.assertNotIn("/api/config", [urlsplit(req.url).path for req in requests])
        self.assertFalse(any(draft in (req.post_data or "") for req in requests))

    def test_single_draft_timeout_close_reopen_and_save(self):
        page = self.page
        page.clock.install()
        key = page.locator("#set_credentials_roblox_cloud_api_key")
        key_eye = page.get_by_role("button", name="Show Roblox Cloud API Key", exact=True)
        roli = page.locator("#set_rolimons_roli_verification")
        roli_eye = page.get_by_role("button", name="Show Rolimons _RoliVerification", exact=True)
        player_id = page.locator("#set_app_user_id")
        key.fill("123456789")
        roli.fill("fictional-verification")
        player_id.fill("1234")

        key_eye.press("Space")
        expect(key_eye).to_have_attribute("aria-pressed", "true")
        expect(key).to_have_attribute("type", "text")
        roli_eye.click()
        expect(key).to_have_attribute("type", "password")
        expect(roli).to_have_attribute("type", "text")
        roli_eye.click()
        expect(roli).to_have_attribute("type", "password")
        roli_eye.click()
        page.clock.fast_forward(15_001)
        expect(roli).to_have_attribute("type", "password")
        expect(roli_eye).to_have_attribute("aria-pressed", "false")

        key_eye.click()
        page.keyboard.press("Escape")
        expect(page.locator("#settingsOverlay")).to_be_hidden()
        expect(key).to_have_attribute("type", "password")
        self.open_credentials()
        expect(key).to_have_value("123456789")
        expect(roli).to_have_value("fictional-verification")
        expect(player_id).to_have_value("1234")
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("Saved.")
        self.assertEqual(self.saved_patches, [{
            "app": {"user_id": "1234"},
            "credentials": {"roblox_cloud_api_key": "123456789"},
            "rolimons": {"roli_verification": "fictional-verification"},
        }])
        expect(key).to_have_value("•" * 8)
        expect(roli).to_have_value("•" * 8)

    def test_deleting_saved_field_clears_only_that_credential_on_save(self):
        page = self.page
        cookie = page.locator("#set_credentials_roblox_cookie")
        cookie.fill("")
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("Saved.")
        self.assertEqual(self.saved_patches, [{"clear_secrets": ["credentials.roblox_cookie"]}])
        expect(cookie).to_have_value("")
        expect(page.locator("#set_rolimons_roli_data")).to_have_value("•" * 8)

    def test_blank_unsaved_field_does_not_clear_another_credential(self):
        page = self.page
        draft = page.locator("#set_credentials_roblox_cloud_api_key")
        draft.fill("draft")
        draft.fill("")
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("No changes to save.")
        self.assertEqual(self.saved_patches, [])

    def test_draft_after_clearing_during_save_is_preserved(self):
        self.hold_save = True
        page = self.page
        cookie = page.locator("#set_credentials_roblox_cookie")
        cookie.fill("")
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/config")):
            page.get_by_role("button", name="Save changes", exact=True).click()
        cookie.fill("new-draft")
        self.pending_save.fulfill(json={"ok": True})
        expect(page.locator("#settingsStatus")).to_have_text("Saved.")
        expect(cookie).to_have_value("new-draft")
        page.get_by_role("button", name="Close", exact=True).click()
        self.open_credentials()
        expect(cookie).to_have_value("new-draft")
        self.assertEqual(self.saved_patches, [{"clear_secrets": ["credentials.roblox_cookie"]}])

    def test_close_during_save_keeps_a_newer_draft(self):
        self.hold_save = True
        page = self.page
        key = page.locator("#set_credentials_roblox_cloud_api_key")
        key.fill("fixture-first-draft")
        with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/config")):
            page.get_by_role("button", name="Save changes", exact=True).click()
        key.fill("fixture-newer-draft")
        page.get_by_role("button", name="Close", exact=True).click()
        self.pending_save.fulfill(json={"ok": True})
        self.open_credentials()
        expect(key).to_have_attribute("type", "password")
        expect(key).to_have_value("fixture-newer-draft")
        expect(page.locator("#settingsStatus")).to_have_text("Saved.")
        self.assertEqual(self.saved_patches, [{
            "credentials": {"roblox_cloud_api_key": "fixture-first-draft"},
        }])
