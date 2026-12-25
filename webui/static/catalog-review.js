/* Shared by the independently packaged Market and Trades apps. */
window.SetupPrompt = (() => {
  const hidden = new Set();
  function dismissed(key) {
    try { if (localStorage.getItem("limdex.setup." + key)) hidden.add(key); } catch {}
    return hidden.has(key);
  }
  function dismiss(key) {
    hidden.add(key);
    try { localStorage.setItem("limdex.setup." + key, "1"); } catch {}
  }
  function update(group, key, ready, setupLabel, activeLabel, returnTo) {
    const action = group.querySelector("button");
    const close = group.querySelector("[data-dismiss-setup]");
    if (ready && !activeLabel) {
      if (group.contains(document.activeElement)) returnTo.focus({preventScroll:true});
      group.hidden = true;
      return;
    }
    group.hidden = !ready && dismissed(key);
    action.textContent = ready ? activeLabel : setupLabel;
    action.classList.toggle("btn-primary", !ready);
    action.classList.toggle("btn-ghost", ready);
    close.hidden = ready;
    close.onclick = () => {
      dismiss(key);
      group.hidden = true;
      returnTo.focus({preventScroll:true});
    };
  }
  return {dismissed, dismiss, update};
})();

window.actionError = message => {
  const box = document.getElementById("actionError");
  const host = document.querySelector("dialog[open]:modal") || document.body;
  if (host !== document.body && host !== box.parentElement)
    host.addEventListener("close", () => {
      if (box.parentElement === host) { box.hidePopover(); document.body.append(box); }
    }, {once:true});
  if (host !== box.parentElement) host.append(box);
  box.querySelector("span").textContent = message;
  box.querySelector("button").onclick = () => box.hidePopover();
  box.showPopover();
};

window.CatalogReview = (() => {
  const get = id => document.getElementById(id);
  const dialog = get("catalogImportDialog");
  const search = get("catalogSearch"), rows = get("catalogImportItems");
  const prev = get("catalogPrev"), next = get("catalogNext");
  const add = get("catalogImportAdd");
  const size = 40;
  let review;

  function drawPage() {
    const {matches, names, blocked} = review;
    const number = review.page;
    get("catalogPageStatus").textContent = "Page " + (number+1) + " of " + Math.ceil(matches.length/size);
    const start = number * size;
    const fragment = document.createDocumentFragment();
    for (const id of matches.slice(start,start + size)) {
      const row = document.createElement("li");
      const name = document.createElement("span");
      const code = document.createElement("small");
      name.textContent = names.get(id) || "ID " + id;
      name.title = name.textContent;
      code.textContent = names.has(id) ? id : "";
      if (blocked.has(id)) {
        row.className = "skipped";
        code.textContent += " · Skipped";
      }
      row.append(name,code);
      fragment.append(row);
    }
    rows.replaceChildren(fragment);
    rows.scrollTop = 0;
    get("catalogNoMatches").hidden = !review.ids.length || !!matches.length;
    prev.disabled = !number;
    next.disabled = start + size >= matches.length;
  }

  function filter(reset = true) {
    const q = search.value.trim().toLowerCase();
    const {ids,names,allowed} = review;
    // Searching narrows the view, never the import.
    const count = q || allowed.length !== ids.length ? " (" + allowed.length + ")" : "";
    add.textContent = search.hidden ? "Add to existing" : "Add all" + count;
    const matches = review.matches = !q ? ids : ids.filter(id =>
      String(id).includes(q) || names.get(id)?.toLowerCase().includes(q));
    review.page = reset ? 0 : Math.max(0, Math.min(review.page, Math.ceil(matches.length/size)-1));
    get("catalogPager").hidden = matches.length <= size;
    drawPage();
  }
  prev.onclick = () => { review.page--; drawPage(); };
  next.onclick = () => { review.page++; drawPage(); };
  search.oninput = () => filter();

  function fail(message) {
    dialog.close();
    actionError(message);
  }
  add.onclick = async () => {
    const state = review;
    if (!state?.allowed.length || add.disabled) return;
    add.disabled = true;
    const {target,allowed,snapshot} = state;
    const current = await target.read().catch(() => null);
    if (state !== review || !dialog.open) return;
    if (!current || current.error || !current.snapshot?.ids?.length ||
        current.snapshot.revision !== snapshot.revision) return fail("Failed to import");
    dialog.close();
    target.replaceIds([...new Set([...target.selectedIds(), ...allowed])]);
  };
  dialog.querySelector("[data-close-import]").onclick = () => dialog.close();
  dialog.addEventListener("close", () => {
    if (!dialog.open) review = undefined;
  });
  function observe(revision) {
    if (dialog.open && review?.snapshot && revision !== review.snapshot.revision)
      fail("Failed to import");
  }
  async function open(target) {
    if (dialog.open) return;
    get("actionError").hidePopover();
    const state = review = {target,names:new Map(),ids:[],blocked:target.blocked || new Set(),allowed:[]};
    search.value = "";
    get("catalogImportTitle").textContent = target.title;
    get("catalogImportStatus").textContent = "Checking for an export…";
    add.disabled = false;
    get("catalogImportWarnings").hidden = true;
    search.hidden = add.hidden = true;
    rows.hidden = true;
    filter();
    dialog.showModal();
    get("catalogImportTitle").focus();
    const result = await target.read().catch(() => null);
    if (review !== state || !dialog.open) return;
    if (!result || result.error) return fail("Failed to import");
    if (!result.snapshot?.ids?.length) return fail("No items to import");
    const snapshot = state.snapshot = result?.snapshot;
    const ids = state.ids = [...new Set(snapshot?.ids || [])];
    const allowed = state.allowed = ids.filter(id => !state.blocked.has(id));
    const conflicts = ids.length - allowed.length;
    const warnings = get("catalogImportWarnings");
    warnings.textContent = [
      snapshot?.invalid ? snapshot.invalid + (snapshot.invalid === 1 ? " invalid ID skipped." : " invalid IDs skipped.") : "",
      conflicts ? conflicts + " skipped · already in " + target.other + "." : "",
    ].filter(Boolean).join(" ");
    warnings.hidden = !warnings.textContent;
    get("catalogImportStatus").textContent = ids.length + (ids.length === 1 ? " item" : " items");
    rows.hidden = false;
    search.hidden = ids.length <= 12;
    add.hidden = !allowed.length;
    filter();
    state.names = await target.namesFor(ids);
    if (review === state) filter(false);
  }
  return {open,observe};
})();
