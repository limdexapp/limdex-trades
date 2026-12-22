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
        self.page.route("**/api/config?full=1", lambda route: route.fulfill(json=self.config))
        self.page.route("**/api/config", self.save_config)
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

    def test_saved_placeholders_are_never_revealed_or_submitted_by_the_eye(self):
        page = self.page
        requests = []
        page.on("request", lambda req: requests.append(req))
        for field, label in (("set_credentials_roblox_cookie", "Roblox Cookie"),
                             ("set_rolimons_roli_data", "Rolimons _RoliData")):
            eye = page.get_by_role("button", name="Show " + label, exact=True)
            eye.click()
            expect(eye).to_have_attribute("aria-pressed", "false")
            expect(page.locator("#" + field)).to_have_attribute("type", "password")
            expect(page.locator("#settingsSecretStatus")).to_contain_text("Saved values stay masked.")
        self.assertNotIn("/api/config", [urlsplit(req.url).path for req in requests])
        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("No changes to save.")
        self.assertEqual(self.saved_patches, [])

    def test_cancel_clear_and_close_keep_the_saved_placeholder_and_draft_masked(self):
        page = self.page
        requests = []
        page.on("request", lambda req: requests.append(req))
        saved = page.locator("#set_credentials_roblox_cookie")
        saved_eye = page.get_by_role("button", name="Show Roblox Cookie", exact=True)
        clear = page.get_by_role("button", name="Clear saved Roblox Cookie", exact=True)
        clear.click()
        expect(saved_eye).to_be_disabled()
        clear.click()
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
        key_eye.click()
        clear = page.get_by_role("button", name="Clear saved Roblox Cloud API Key", exact=True)
        clear.click()
        expect(key_eye).to_be_disabled()
        expect(key).to_have_attribute("type", "password")
        clear.click()
        expect(key).to_have_value("123456789")

        page.get_by_role("button", name="Save changes", exact=True).click()
        expect(page.locator("#settingsStatus")).to_have_text("Saved.")
        self.assertEqual(self.saved_patches, [{
            "app": {"user_id": "1234"},
            "credentials": {"roblox_cloud_api_key": "123456789"},
            "rolimons": {"roli_verification": "fictional-verification"},
        }])
        expect(key).to_have_value("•" * 8)
        expect(roli).to_have_value("•" * 8)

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
