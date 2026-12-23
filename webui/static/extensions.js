
(() => {
  "use strict";
  const get = id => document.getElementById(id);
  const importDialog = get("catalogImportDialog");
  const confirmDialog = get("catalogReplaceDialog");
  const notes = get("releaseNotes");
  const extensions = get("extensionsDialog");
  let settings;
  let status;
  let catalogTimer;
  let refreshToken = 0;
  let syncStatus;
  let syncTimer;
  let syncRefreshToken = 0;

  async function request(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) throw new Error("Request failed");
    return response.json();
  }

  const formatTime = stamp => new Date(stamp * 1000).toLocaleString();
  const pathFor = picker => picker.dataset.path;
  function drawFinderActions() {
    if (!settings) return;
    const available = status?.connection === "ready" || !!status?.snapshot?.ids?.length;
    for (const button of settings.querySelectorAll("[data-catalog-import]")) {
      const picker = button.closest(".drop-picker");
      const setup = picker.querySelector(".setup-actions");
      button.hidden = !available;
      if (!setup) continue;
      const key = pathFor(picker).split(".")[1] + "-catalog";
      const close = setup.querySelector("[data-dismiss-setup]");
      setup.hidden = available || SetupPrompt.dismissed(key);
      close.onclick = () => {
        SetupPrompt.dismiss(key);
        setup.hidden = true;
        picker.querySelector("input").focus();
      };
    }
  }

  function showStatus(kind, state, message, help) {
    const label = extensions.querySelector("[data-" + kind + "-connection]");
    const text = message || {ready:"Ready", detected:"Detected", waiting:"Waiting for Chrome"}[state] || "Check unavailable";
    if(label.textContent !== text) label.textContent = text;
    label.classList.toggle("connected", !message && (state === "ready" || state === "detected"));
    const hint = message ? "" : help[state];
    extensions.querySelector("[data-" + kind + "-help]").textContent =
      text === "Check unavailable" ? "Try Check connection again." : hint || "";
  }

  function displayConnection(message) {
    if (!message || !status) drawFinderActions();
    const latest = extensions.querySelector("[data-catalog-latest]");
    showStatus("catalog", status?.connection, message, {
      ready: "Import items into Upgrade or Downgrade.",
      detected: "Reconnect in Catalog settings.",
      waiting: "Open Catalog in Chrome and check the connection."
    });
    const timestamp = status?.snapshot?.saved_at;
    latest.hidden = !timestamp && !status?.error;
    latest.textContent = (status?.error ? "The last export attempt failed. " : "") +
      (timestamp ? "Last export " + formatTime(timestamp) + "." : "No successful export yet.");
    extensions.querySelector("[data-catalog-download]").textContent = status?.connection === "ready" || timestamp
      ? "Check for updates" : "Get extension";

  }

  async function refresh(interactive = false) {
    const token = ++refreshToken;
    if (interactive) displayConnection("Checking…");
    try {
      const next = await request("/api/extensions/catalog", {signal:AbortSignal.timeout(5000)});
      if (token === refreshToken) {
        status = next;
        displayConnection();
        CatalogReview.observe(next.snapshot?.revision);
      }
      return next;
    } catch {
      if (token === refreshToken) displayConnection("Check unavailable");
      return undefined;
    }
  }

  function displayCredentialSync(message) {
    const card = get("extension-credential-sync");
    const ready = syncStatus?.connection === "ready";
    const group = settings?.querySelector(".sync-actions");
    if (group && (!message || !syncStatus?.connection)) SetupPrompt.update(group, "trades-sync", ready,
      "Set up Credential Sync", "Manage sync", group.closest("details").querySelector("summary"));
    showStatus("sync", syncStatus?.connection, message, {
      ready: "Manage sync in Chrome.",
      detected: "Repair the installation and confirm the Trades folder.",
      waiting: "Open Chrome with Credential Sync enabled."
    });
    const latest = card.querySelector("[data-sync-latest]");
    const times = Object.entries(syncStatus?.last_success ?? {}).map(([provider, time]) =>
      (provider === "roblox" ? "Roblox" : "Rolimons") + " " + formatTime(time));
    latest.hidden = !times.length;
    latest.textContent = times.length ? "Last sync · " + times.join(" · ") : "";
    card.querySelector("[data-sync-download]").textContent = ready || syncStatus?.connection === "detected" || times.length
      ? "Check for updates" : "Get extension";

  }

  async function refreshCredentialSync(interactive = false) {
    const token = ++syncRefreshToken;
    if (interactive) displayCredentialSync("Checking…");
    try {
      const next = await request("/api/extensions/credentials", {signal: AbortSignal.timeout(5000)});
      if (token !== syncRefreshToken) return;
      syncStatus = next;
      displayCredentialSync();
    } catch {
      if (token !== syncRefreshToken) return;
      syncStatus = {last_success: syncStatus?.last_success};
      displayCredentialSync("Check unavailable");
    }
  }

  function open() {
    clearInterval(catalogTimer);
    clearInterval(syncTimer);
    catalogTimer = setInterval(() => { if (!document.hidden && !importDialog.open) void refresh(); }, 15000);
    syncStatus = undefined;
    void refreshCredentialSync(true);
    syncTimer = setInterval(refreshCredentialSync, 15000);
  }

  function expand(button, expanded) {
    button.setAttribute("aria-expanded", String(expanded));
    get(button.getAttribute("aria-controls")).hidden = !expanded;
    if (expanded) button.closest("article").scrollIntoView({block:"nearest"});
  }
  const toggles = extensions.querySelectorAll(".extension-toggle");
  for (const button of toggles) {
    button.onclick = () => expand(button, button.getAttribute("aria-expanded") !== "true");
  }
  function reveal(section) {
    reMaskSettings();
    if (!extensions.open) {
      for (const button of toggles) expand(button, false);
      extensions.showModal();
      extensions.scrollTop = 0;
      void refresh(true);
      void refreshCredentialSync(true);
    }
    const card = section && get(section.replace(/^extensions-/, "extension-"));
    if (!card) return get("extensionsTitle").focus();
    const button = card.querySelector(".extension-toggle");
    expand(button, true);
    button.focus({preventScroll:true});
    card.classList.add("is-highlighted");
    setTimeout(() => card.classList.remove("is-highlighted"), 2000);
  }
  extensions.querySelector("[data-close-extensions]").onclick = () => extensions.close();
  extensions.addEventListener("click", event => {
    if (event.target !== extensions) return;
    const box = extensions.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) extensions.close();
  });
  extensions.querySelector("[data-check-sync]").onclick = () => refreshCredentialSync(true);
  extensions.querySelector("[data-check-catalog]").onclick = () => refresh(true);

  function begin(picker) {
    const path = pathFor(picker);
    const mode = path.includes(".upgrade.") ? "Upgrade" : "Downgrade";
    const blacklist = path.endsWith(".blacklisted_ids");
    const label = blacklist ? "Excluded items" : "Only include";
    const otherPath = path.replace(/(blacklisted|whitelisted)_ids$/, blacklist ? "whitelisted_ids" : "blacklisted_ids");
    const opposite = settings.querySelector('[data-path="' + otherPath + '"]');
    clearInterval(previewTimer);
    previewTimer = setInterval(refresh, 3500);
    CatalogReview.open({
      title: mode + " \u00b7 " + label, label,
      other: blacklist ? "Only include" : "Excluded items",
      blocked: new Set(opposite.selectedIds()),
      read: refresh, selectedIds: picker.selectedIds, namesFor: picker.namesFor,
      replaceIds(ids) {
        picker.replaceIds(ids);
        get("settingsStatus").textContent = "Unsaved changes";
      }
    });
  }

  function mount(body) {
    settings = body;
    const credentials = body.querySelector('[data-path="credentials.roblox_cookie"]').closest("details");
    credentials.classList.add("credential-group");
    credentials.append(get("credentialSyncActions").content.cloneNode(true));
    const syncButton = credentials.querySelector("[data-sync-settings]");
    syncButton.onclick = () => reveal("extensions-credential-sync");
    for (const button of body.querySelectorAll("[data-catalog-setup]")) {
      button.onclick = () => reveal("extensions-catalog");
    }
    for (const button of body.querySelectorAll("[data-catalog-import]")) {
      button.onclick = () => begin(button.closest(".drop-picker"));
    }
    displayConnection();
    void refresh();
  }

  function close(keepDraft) {
    ++refreshToken;
    ++syncRefreshToken;
    clearInterval(syncTimer);
    clearInterval(catalogTimer);
    if (confirmDialog.open) confirmDialog.close();
    if (importDialog.open) importDialog.close();
    if (notes.closest("#settingsOverlay")) {
      notes.hidden = true;
      document.body.append(notes);
    }
    if (!keepDraft) settings = status = undefined;
  }

  let previewTimer;
  importDialog.addEventListener("close", () => {
    if (!importDialog.open) clearInterval(previewTimer);
  });

  function showNotes() {
    if (get("settingsOverlay").classList.contains("open")) get("settingsBody").before(notes);
    notes.hidden = false;
    get("releaseTitle").focus();
  }
  function dismissNotes() {
    const focused = notes.contains(document.activeElement);
    notes.hidden = true;
    if (focused) (notes.closest("#settingsOverlay")?.querySelector("[data-open-release]") ||
      (get("extensionsShortcut").getClientRects().length ? get("extensionsShortcut") : get("appMenu").querySelector("summary"))).focus();
    void request("/api/release-notes/dismiss", {method:"POST"}).catch(() => {});
  }
  for (const button of notes.querySelectorAll("[data-notes-settings]")) {
    button.onclick = () => {
      dismissNotes();
      openSettings(button.dataset.notesSettings);
    };
  }
  notes.querySelector("[data-dismiss-release]").onclick = dismissNotes;
  if (notes.dataset.auto === "true") notes.hidden = false;

  window.TradesExtensions = {mount, open, reveal, close, refresh, showNotes};
})();
