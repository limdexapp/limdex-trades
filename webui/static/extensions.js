
(() => {
  "use strict";
  const get = id => document.getElementById(id);
  const importDialog = get("catalogImportDialog");
  const confirmDialog = get("catalogReplaceDialog");
  const diagnostics = get("tradesDiagnostics");
  const notes = get("releaseNotes");
  let settings;
  let status;
  let openPreview;
  let timer;
  let refreshToken = 0;
  let syncStatus;
  let syncTimer;
  let syncRefreshToken = 0;
  const syncTipPreference = "limdex.credential-sync.tip";

  async function request(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) throw new Error("Request failed");
    return response.json();
  }

  function preference(key, value) {
    try {
      if (value !== undefined) localStorage.setItem(key, value);
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  const formatTime = stamp => new Date(stamp * 1000).toLocaleString();
  const pathFor = picker => picker.dataset.path;
  const tipKey = picker => "limdex.catalog.tip." + pathFor(picker);
  const conflictsFor = picker => {
    const path = pathFor(picker).replace("whitelisted_ids", "blacklisted_ids");
    const excluded = settings.querySelector('[data-path="' + path + '"]');
    return new Set(excluded?.selectedIds() ?? []);
  };

  function displayConnection(message) {
    if (!settings) return;
    const connection = settings.querySelector("[data-catalog-connection]");
    const latest = settings.querySelector("[data-catalog-latest]");
    connection.textContent = message || ({
      ready: "Ready",
      detected: "Detected. Open Catalog Settings and reconnect.",
      waiting: "Waiting for Chrome. Open Catalog Settings and check the connection."
    })[status?.connection] || "Could not check the connection. Try again.";
    const timestamp = status?.snapshot?.saved_at;
    latest.hidden = !timestamp && !status?.error;
    latest.textContent = (status?.error ? "The last export attempt failed. " : "") +
      (timestamp ? "Last successful export " + formatTime(timestamp) + "." : "No successful export yet.");
    settings.querySelector("[data-catalog-download]").textContent = status?.connection === "ready" || timestamp
      ? "Check for updates" : "Get extension";

    for (const button of settings.querySelectorAll("[data-catalog-import]")) {
      const picker = button.closest(".drop-picker");
      const available = !!status?.snapshot?.ids.length || status?.connection === "ready";
      const showTip = !available && preference(tipKey(picker)) !== "dismissed";
      button.textContent = available ? "Import from Catalog" : "Set up Catalog";
      button.toggleAttribute("data-first-use", showTip);
      picker.querySelector("[data-catalog-tip]").hidden = !showTip;
      picker.querySelector("[data-catalog-dismiss]").hidden = !showTip;
    }
  }

  async function refresh(interactive = false) {
    const token = ++refreshToken;
    if (interactive) displayConnection("Checking connection…");
    try {
      const next = await request("/api/extensions/catalog");
      if (token === refreshToken) {
        status = next;
        displayConnection();
        const frozen = openPreview?.snapshot?.revision;
        if (openPreview && next.snapshot?.revision && frozen !== next.snapshot.revision) {
          get("catalogImportNew").hidden = false;
        }
      }
      return next;
    } catch {
      if (token === refreshToken) displayConnection("Could not check the connection. Try again.");
      return undefined;
    }
  }

  function displayCredentialSync(message) {
    const card = get("extension-credential-sync");
    const connection = card.querySelector("[data-sync-connection]");
    const ready = syncStatus?.connection === "ready";
    const statusText = message || ({
      ready: "Ready. Manage sync in the Chrome extension.",
      detected: "Detected. Run Repair installation and confirm the Trades folder.",
      waiting: "Waiting for Chrome. Open Chrome and check that Credential Sync is enabled."
    })[syncStatus?.connection] || "Could not check the connection. Try again.";
    if (connection.textContent !== statusText) connection.textContent = statusText;

    const latest = card.querySelector("[data-sync-latest]");
    const times = Object.entries(syncStatus?.last_success ?? {}).map(([provider, time]) =>
      (provider === "roblox" ? "Roblox" : "Rolimons") + " " + formatTime(time));
    latest.hidden = !times.length;
    latest.textContent = times.length ? "Last successful sync · " + times.join(" · ") : "";
    card.querySelector("[data-sync-download]").textContent = ready || syncStatus?.connection === "detected" || times.length
      ? "Check for updates" : "Get extension";

    const actions = settings.querySelector(".sync-actions");
    const button = actions.querySelector("[data-sync-settings]");
    if ((ready || times.length) && !preference(syncTipPreference)) preference(syncTipPreference, "configured");
    const showTip = !ready && !times.length && !preference(syncTipPreference);
    button.textContent = ready ? "Manage sync" : "Set up Credential Sync";
    button.toggleAttribute("data-first-use", showTip);
    actions.querySelector("[data-sync-tip]").hidden = !showTip;
    actions.querySelector("[data-sync-dismiss]").hidden = !showTip;
  }

  async function refreshCredentialSync(interactive = false) {
    const token = ++syncRefreshToken;
    if (interactive) displayCredentialSync("Checking connection…");
    try {
      const next = await request("/api/extensions/credentials", {signal: AbortSignal.timeout(5000)});
      if (token !== syncRefreshToken) return;
      syncStatus = next;
      displayCredentialSync();
    } catch {
      if (token !== syncRefreshToken) return;
      syncStatus = {last_success: syncStatus?.last_success};
      displayCredentialSync("Could not check the connection. Try again.");
    }
  }

  function open() {
    syncStatus = undefined;
    void refreshCredentialSync(true);
    syncTimer = setInterval(refreshCredentialSync, 15000);
  }

  function reveal(section) {
    const card = get(section.replace(/^extensions-/, "extension-"));
    if (!card) return;
    reMaskSettings();
    card.closest("details").open = true;
    card.classList.add("extension-highlight");
    card.focus({preventScroll: true});
    card.scrollIntoView({block: "nearest"});
    setTimeout(() => card.classList.remove("extension-highlight"), 2000);
  }

  function drawItems(preview) {
    const target = get("catalogImportItems");
    const warnings = get("catalogImportWarnings");
    const ids = preview.snapshot?.ids ?? [];
    const excluded = conflictsFor(preview.picker);
    const blocked = ids.filter(id => excluded.has(id)).length;
    const invalid = preview.snapshot?.invalid ?? 0;
    warnings.textContent = [
      invalid ? invalid + " invalid " + (invalid === 1 ? "ID skipped." : "IDs skipped.") : "",
      blocked ? blocked + " " + (blocked === 1 ? "item conflicts" : "items conflict") + " with Excluded items and will be skipped." : ""
    ].filter(Boolean).join(" ");
    warnings.hidden = !warnings.textContent;
    const canUse = ids.length > blocked;
    get("catalogImportAdd").hidden = get("catalogImportReplace").hidden = !canUse;
    function appendPage(start) {
      const end = Math.min(start + 80, ids.length);
      const group = document.createDocumentFragment();
      for (const id of ids.slice(start, end)) {
        const row = document.createElement("li");
        const span = document.createElement("span");
        const name = preview.names.get(id);
        row.textContent = name ? name + " " : "";
        span.textContent = "ID " + id + (excluded.has(id) ? " · conflicts with Excluded items" : "");
        row.append(span);
        group.append(row);
      }
      if (end < ids.length) {
        const more = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn btn-ghost";
        button.textContent = "Show more (" + (ids.length - end) + " left)";
        button.onclick = () => {
          more.remove();
          appendPage(end);
          target.children[end]?.setAttribute("tabindex", "-1");
          target.children[end]?.focus();
        };
        more.append(button);
        group.append(more);
      }
      target.append(group);
    }
    target.replaceChildren();
    if (ids.length) appendPage(0);
  }

  async function begin(picker) {
    if (importDialog.open || !picker.isConnected) return;
    const title = pathFor(picker).includes(".upgrade.") ? "Upgrade" : "Downgrade";
    const preview = {picker, names: new Map(), snapshot: null};
    openPreview = preview;
    get("catalogImportTitle").textContent = "Import from Catalog · " + title;
    get("catalogImportStatus").textContent = "Checking for an export…";
    get("catalogImportNew").hidden = true;
    drawItems(preview);
    importDialog.showModal();
    get("catalogImportTitle").focus();
    const next = await refresh();
    if (openPreview !== preview) return;
    preview.snapshot = next?.snapshot;
    get("catalogImportNew").hidden = true;
    get("catalogImportStatus").textContent = !next ? "Could not check the export. Close this preview and try again." :
      !preview.snapshot ? "No export yet. Open Catalog and choose Export to Limdex." :
      preview.snapshot.ids.length + (preview.snapshot.ids.length === 1 ? " item" : " items") +
        " · " + formatTime(preview.snapshot.saved_at) +
        (next.error ? ". The last export attempt failed. This is the last successful export." : ".");
    drawItems(preview);
    timer = setInterval(refresh, 3500);
    if (!preview.snapshot?.ids.length) return;
    preview.names = await picker.namesFor(preview.snapshot.ids);
    if (openPreview === preview && !get("catalogImportItems").contains(document.activeElement)) drawItems(preview);
  }

  function apply(replace) {
    if (!openPreview?.snapshot) return;
    const {picker, snapshot} = openPreview;
    const excluded = conflictsFor(picker);
    const permitted = snapshot.ids.filter(id => !excluded.has(id));
    if (!permitted.length) return;
    const ids = replace ? permitted : [...new Set([...picker.selectedIds(), ...permitted])];
    if (confirmDialog.open) confirmDialog.close();
    importDialog.close();
    picker.replaceIds(ids);
    get("settingsStatus").textContent = "Review the list, then choose Save changes.";
  }

  function mount(body) {
    settings = body;
    body.append(get("extensionsTemplate").content.cloneNode(true));
    const credentials = body.querySelector('[data-path="credentials.roblox_cookie"]').closest("details");
    credentials.append(get("credentialSyncActions").content.cloneNode(true));
    const syncButton = credentials.querySelector("[data-sync-settings]");
    syncButton.onclick = () => reveal("extensions-credential-sync");
    credentials.querySelector("[data-sync-dismiss]").onclick = () => {
      preference(syncTipPreference, "dismissed");
      displayCredentialSync();
      syncButton.focus();
    };
    body.querySelector("[data-check-sync]").onclick = () => refreshCredentialSync(true);

    for (const button of body.querySelectorAll("[data-catalog-import]")) {
      const picker = button.closest(".drop-picker");
      button.onclick = () => {
        if (status?.snapshot?.ids.length || status?.connection === "ready") begin(picker);
        else reveal("extensions-catalog");
      };
      picker.querySelector("[data-catalog-dismiss]").onclick = () => {
        preference(tipKey(picker), "dismissed");
        displayConnection();
        button.focus();
      };
    }
    body.querySelector("[data-check-catalog]").onclick = () => refresh(true);
    body.querySelector("[data-extension-diagnostics]").onclick = showDiagnostics;
    displayConnection();
    void refresh();
  }

  function close(keepDraft) {
    ++refreshToken;
    ++syncRefreshToken;
    clearInterval(syncTimer);
    if (diagnostics.open) diagnostics.close();
    if (confirmDialog.open) confirmDialog.close();
    if (importDialog.open) importDialog.close();
    if (notes.closest("#settingsOverlay")) {
      notes.hidden = true;
      document.body.append(notes);
    }
    if (!keepDraft) settings = status = undefined;
  }

  importDialog.addEventListener("close", () => {
    if (importDialog.open) return;
    clearInterval(timer);
    openPreview = undefined;
  });
  importDialog.querySelector("[data-close-import]").onclick = () => importDialog.close();
  confirmDialog.querySelector("[data-close-replace]").onclick = () => confirmDialog.close();
  get("catalogImportAdd").onclick = () => apply(false);
  get("catalogImportReplace").onclick = () => {
    if (!openPreview?.snapshot) return;
    const picker = openPreview.picker;
    const excluded = conflictsFor(picker);
    const count = openPreview.snapshot.ids.filter(id => !excluded.has(id)).length;
    get("catalogReplaceCounts").textContent = picker.selectedIds().length + " currently selected. " +
      count + " after replacement. Choose Save changes in Settings to apply.";
    confirmDialog.showModal();
  };
  get("catalogImportConfirm").onclick = () => apply(true);

  const diagnosticsText = get("tradesDiagnosticsText");
  const diagnosticsStatus = get("tradesDiagnosticsStatus");
  const copy = diagnostics.querySelector("[data-confirm-diagnostics]");
  async function showDiagnostics() {
    diagnosticsText.textContent = "";
    diagnosticsStatus.textContent = "Preparing preview…";
    copy.disabled = true;
    diagnostics.showModal();
    try {
      const data = await request("/api/extensions/diagnostics");
      if (!diagnostics.open) return;
      diagnosticsText.textContent = [
        data.product + " " + data.version,
        "OS architecture: " + data.architecture,
        "Catalog connection: " + data.catalog_connection,
        "Catalog export: " + data.catalog_export,
        "Catalog error: " + data.catalog_error
      ].join("\n");
      diagnosticsStatus.textContent = "";
      copy.disabled = false;
    } catch {
      diagnosticsStatus.textContent = "Could not prepare diagnostics. Close this preview and try again.";
    }
  }
  diagnostics.querySelector("[data-close-diagnostics]").onclick = () => diagnostics.close();
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(diagnosticsText.textContent);
      diagnosticsStatus.textContent = "Copied.";
    } catch {
      diagnosticsStatus.textContent = "Could not copy. Select the preview text to copy it manually.";
    }
  };

  function showNotes() {
    if (get("settingsOverlay").classList.contains("open")) get("settingsBody").before(notes);
    notes.hidden = false;
    get("releaseTitle").focus();
  }
  function dismissNotes() {
    const focused = notes.contains(document.activeElement);
    notes.hidden = true;
    if (focused) (notes.closest("#settingsOverlay")?.querySelector("[data-open-release]") ||
      document.querySelector('button[aria-label="Settings"]')).focus();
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
