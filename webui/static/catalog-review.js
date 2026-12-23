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

window.CatalogReview = (() => {
  const get = id => document.getElementById(id);
  const dialog = get("catalogImportDialog"), confirm = get("catalogReplaceDialog");
  const search = get("catalogSearch"), rows = get("catalogImportItems");
  const page = get("catalogPages"), prev = get("catalogPrev"), next = get("catalogNext");
  const add = get("catalogImportAdd"), replace = get("catalogImportReplace");
  const size = 40;
  let review;

  function drawPage() {
    const {matches, names, blocked} = review;
    const number = page.selectedIndex < 0 ? 0 : page.selectedIndex;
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
    replace.textContent = "Replace list" + count;
    const matches = review.matches = !q ? ids : ids.filter(id =>
      String(id).includes(q) || names.get(id)?.toLowerCase().includes(q));
    const current = reset ? 0 : page.selectedIndex;
    const options = [];
    for (let i = 0; i < matches.length; i += size)
      options.push(new Option((i+1) + "–" + Math.min(i+size,matches.length) + " / " + matches.length));
    page.replaceChildren(...options);
    page.selectedIndex = Math.max(0,Math.min(current,options.length-1));
    get("catalogPager").hidden = matches.length <= size;
    drawPage();
  }
  prev.onclick = () => { page.selectedIndex--; drawPage(); };
  next.onclick = () => { page.selectedIndex++; drawPage(); };
  page.onchange = drawPage;
  search.oninput = () => filter();

  function apply(useReplacement) {
    if (!review?.allowed.length) return;
    const {target,allowed} = review;
    const ids = useReplacement ? allowed : [...new Set([...target.selectedIds(), ...allowed])];
    if (confirm.open) confirm.close();
    dialog.close();
    target.replaceIds(ids);
  }
  replace.onclick = () => {
    get("catalogReplaceTitle").textContent = "Replace " + review.target.label + "?";
    get("catalogReplaceCounts").textContent = review.target.selectedIds().length + " selected now, " + review.allowed.length + " after replacement.";
    confirm.showModal();
  };
  add.onclick = () => apply(false);
  get("catalogImportConfirm").onclick = () => apply(true);
  confirm.querySelector("[data-close-replace]").onclick = () => confirm.close();
  dialog.querySelector("[data-close-import]").onclick = () => dialog.close();
  dialog.addEventListener("close", () => {
    if (!dialog.open) review = undefined;
  });
  function observe(revision) {
    if (revision && review && "snapshot" in review && revision !== review.snapshot?.revision)
      get("catalogImportNew").hidden = false;
  }
  async function open(target) {
    if (dialog.open) return;
    const state = review = {target,names:new Map(),ids:[],blocked:target.blocked || new Set(),allowed:[]};
    search.value = "";
    get("catalogImportTitle").textContent = target.title;
    get("catalogImportStatus").textContent = "Checking for an export…";
    get("catalogImportNew").hidden = get("catalogImportWarnings").hidden = true;
    search.hidden = add.hidden = replace.hidden = true;
    rows.hidden = true;
    filter();
    dialog.showModal();
    get("catalogImportTitle").focus();
    const result = await target.read();
    if (review !== state || !dialog.open) return;
    const snapshot = state.snapshot = result?.snapshot;
    const ids = state.ids = [...new Set(snapshot?.ids || [])];
    const allowed = state.allowed = ids.filter(id => !state.blocked.has(id));
    const conflicts = ids.length - allowed.length;
    const warnings = get("catalogImportWarnings");
    warnings.textContent = [
      snapshot?.invalid ? snapshot.invalid + (snapshot.invalid === 1 ? " invalid ID skipped." : " invalid IDs skipped.") : "",
      conflicts ? conflicts + " skipped · already in " + target.other + "." : "",
      result?.error ? "Last export failed." : ""
    ].filter(Boolean).join(" ");
    warnings.hidden = !warnings.textContent;
    const time = snapshot?.saved_at ? " · " + new Date(snapshot.saved_at*1000).toLocaleString() : "";
    get("catalogImportStatus").textContent = !result ? "Couldn’t check Catalog. Try again." :
      !ids.length ? "Choose Export to Limdex in Catalog first." :
      ids.length + (ids.length === 1 ? " item" : " items") + time;
    if (!ids.length) return;
    rows.hidden = false;
    search.hidden = ids.length <= 12;
    add.hidden = replace.hidden = !allowed.length;
    filter();
    state.names = await target.namesFor(ids);
    if (review === state) filter(false);
  }
  return {open,observe};
})();
