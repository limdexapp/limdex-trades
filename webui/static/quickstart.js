/* Compact, non-blocking 3-step Quick Start card shown on fresh installs. */
window.QuickStart = (() => {
  "use strict";
  const STORAGE_KEY = "limdex_trades_quickstart_seen";
  const STEPS = [
    {
      title: "Add your account",
      body: "Open Settings to enter your Roblox ID or set up Credential Sync.",
    },
    {
      title: "Generate offers",
      body: "Pick items in Downgrade or Upgrade to build trade ideas.",
    },
    {
      title: "Review and send",
      body: "Check offers in Review, protect copies in Inventory, then Send.",
    },
  ];
  const get = id => document.getElementById(id);
  let index = 0;

  function seenLocally() {
    try { return localStorage.getItem(STORAGE_KEY) === "1"; } catch { return false; }
  }

  function persistSeen() {
    try { localStorage.setItem(STORAGE_KEY, "1"); } catch {}
    if (typeof quickCfg === "object" && quickCfg?.app) quickCfg.app.quickstart_seen = true;
    void fetch("/api/config", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({app: {quickstart_seen: true}}),
    }).catch(() => {});
  }

  function render() {
    const step = STEPS[index];
    get("quickStartStep").textContent = `Step ${index + 1} of ${STEPS.length}`;
    get("quickStartTitle").textContent = step.title;
    get("quickStartBody").textContent = step.body;
    get("quickStartBack").hidden = index === 0;
    get("quickStartNext").textContent = index === STEPS.length - 1 ? "Done" : "Next";
  }

  function open(start = 0, {focus = false} = {}) {
    index = Math.max(0, Math.min(STEPS.length - 1, start));
    render();
    const card = get("quickStart");
    card.hidden = false;
    if (focus) get("quickStartTitle").focus({preventScroll: true});
  }

  function dismiss() {
    const card = get("quickStart");
    if (!card || card.hidden) return;
    card.hidden = true;
    persistSeen();
  }

  function maybeAutoOpen(cfg) {
    if (document.querySelector(".startup-dialog")) return;
    if (cfg?.app?.quickstart_seen === false && !seenLocally()) open(0);
  }

  get("quickStartClose").addEventListener("click", dismiss);
  get("quickStartSkip").addEventListener("click", dismiss);
  get("quickStartBack").addEventListener("click", () => {
    if (index > 0) { index--; render(); }
  });
  get("quickStartNext").addEventListener("click", () => {
    if (index < STEPS.length - 1) { index++; render(); }
    else dismiss();
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    const card = get("quickStart");
    if (!card || card.hidden) return;
    if (document.querySelector(".modal-back.open, dialog[open]")) return;
    event.preventDefault();
    dismiss();
  });

  return {open, dismiss, maybeAutoOpen};
})();
