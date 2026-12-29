// SMB4 Mod Manager page. All rules live in Python (smb4mm_api.MmApi); this renders state() and calls API methods.
const $ = (id) => document.getElementById(id);
const FILTERS = ["All", "Stadiums", "Uniforms & Logos", "Gameplay", "Packs"];
const FILTER_LABEL = { All: "All", Stadiums: "Stadiums", "Uniforms & Logos": "Uniforms", Gameplay: "Gameplay", Packs: "Packs" };
const CAT_ICON = {
  Stadium: "stadium",
  Team: "shirt",
  Logo: "star",
  Equipment: "wrench",
  Sound: "speaker",
  Gameplay: "pad",
  "Texture Pack": "image",
  "Sound Pack": "speaker",
  Debug: "sliders",
  Other: "layers",
};
const VIEW_TITLES = { mods: "Mods", packs: "Packs", looks: "Team looks", catalog: "Get mods", settings: "Settings" };

let S = null;
let view = "mods";
let filter = "All";
let query = "";
let selected = null;
let panelOpen = false;
let userClosedPanel = false;
let didInitialSelect = false;
let reorderMode = false;
let busy = false;
let jobUpToDate = false;
let lastJobName = "";
let lastDoneNote = "";
let openPop = null;

// Inline view states
let packsData = null, packsStart = [], packsOn = [], packsAvail = [], packsBusy = false, packsErr = null;
let looksData = null, looksBusy = false, looksErr = null;
let catalogList = null, catalogPick = null, catalogQuery = "", catalogErr = null, catalogLoading = false;

const modRows = () => (S ? S.rows.filter((r) => !r.look) : []);

const T = () => (S && S.title) || "SMB4 Mod Manager";
const narrow = () => window.innerWidth < 1150;
let wasNarrow = narrow();

async function call(promise) { return ui.result(promise, T()); }

// ---------- popovers ----------
function closePopovers() {
  if (!openPop) return;
  openPop.menu.hidden = true;
  if (openPop.trigger) openPop.trigger.setAttribute("aria-expanded", "false");
  openPop = null;
}

function togglePopover(menu, trigger, alignRight) {
  const wasSame = openPop && openPop.menu === menu;
  closePopovers();
  if (wasSame) return;
  menu.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  const r = trigger.getBoundingClientRect();
  const mw = menu.offsetWidth || 220;
  const mh = menu.offsetHeight || 160;
  let left = alignRight ? r.right - mw : r.left;
  left = Math.max(8, Math.min(window.innerWidth - mw - 8, left));
  let top = r.bottom + 6;
  if (top + mh > window.innerHeight - 8) top = Math.max(8, r.top - mh - 6);
  menu.style.left = left + "px";
  menu.style.top = top + "px";
  openPop = { menu, trigger };
}

function menuBtn(ic, label, onClick, opts) {
  const o = opts || {};
  const b = el("button", {
    type: "button",
    role: "menuitem",
    cls: "menu-item" + (o.danger ? " danger" : "") + (o.checked ? " checked" : ""),
    disabled: !!o.disabled,
    onclick: () => { closePopovers(); onClick(); },
  }, ic ? icon(ic) : null, el("span", { text: label }), o.checked ? icon("check", "check-mark") : null);
  return b;
}

// ---------- navigation & views ----------
function setView(next) {
  closePopovers();
  view = next;
  $("viewTitle").textContent = VIEW_TITLES[next] || "Mods";
  $("profileCtrl").style.display = next === "mods" ? "flex" : "none";
  for (const b of document.querySelectorAll(".nav-item[data-view]")) {
    b.classList.toggle("active", b.dataset.view === next);
  }
  for (const [key, id] of Object.entries({ mods: "viewMods", packs: "viewPacks", looks: "viewLooks", catalog: "viewGetMods", settings: "viewSettings" })) {
    $(id).classList.toggle("active", key === next);
  }
  if (next === "packs") loadPacksView();
  if (next === "looks") loadLooksView();
  if (next === "catalog") loadCatalogView();
  if (next === "settings") drawSettings();
  if (next === "mods") { syncPanelLayout(); drawRows(); }
}

// ---------- state & rendering ----------
async function refresh() {
  const st = await call(pywebview.api.state());
  if (!st) return;
  S = st;
  document.title = st.title;
  $("ver").textContent = "v" + st.version;
  drawHeader();
  drawStatus();
  drawChips();
  const list = modRows();
  if (selected && !list.some((r) => r.id === selected)) selected = null;
  if (!didInitialSelect && S.game) {
    didInitialSelect = true;
    if (window.innerWidth >= 1400 && !selected && !userClosedPanel && list.length) {
      selected = list[0].id;
      panelOpen = true;
    }
  }
  syncPanelLayout();
  if (view === "looks") drawLooksView();
  if (view === "settings") drawSettings();
  setBusy(!!st.busy);
}

function drawHeader() {
  const sel = clear($("profile"));
  for (const p of S.profiles) sel.appendChild(el("option", { value: p, text: p, selected: p === S.profile }));
  const onCount = modRows().filter((r) => r.on).length;
  $("navModsCount").textContent = S.game && onCount ? String(onCount) : "";
}

function safetySummary() {
  if (!S.game) return { cls: "original", ic: "info", short: "No game found", detail: "", full: "No game found" };
  if (S.banner === "looks") return { cls: "looks", ic: "shield", short: "Fine online", detail: " · looks only", full: "Fine online: looks only" };
  if (S.banner === "offline") {
    const reason = S.extras.length
      ? "Remove " + S.extras.slice(0, 2).join(", ")
      : "Restore before online";
    return { cls: "offline", ic: "warn", short: "Offline only", detail: " · " + reason, full: "Offline only · " + reason };
  }
  return { cls: "original", ic: "info", short: "Original game", detail: "", full: "Original game" };
}

function pendingText() {
  if (!S.game) return "Select game folder";
  if (S.pending) return "Changes to apply";
  if (lastDoneNote === "uptodate") return "Already up to date";
  return "Ready to play";
}

function drawStatus() {
  const sf = safetySummary();
  const pill = $("safetyPill");
  pill.className = "safety-pill " + sf.cls;
  clear($("safetyIcon")).appendChild(icon(sf.ic));
  $("safetyShort").textContent = sf.short;
  $("safetyDetail").textContent = sf.detail;
  pill.setAttribute("aria-label", sf.full);
  pill.title = sf.full + (S.status ? "\n" + S.status : "");

  const ready = $("readyState");
  const pt = pendingText();
  ready.textContent = pt;
  ready.className = S.pending ? "pending" : (lastDoneNote === "uptodate" ? "uptodate" : "");
  const applyBtn = $("apply");
  applyBtn.classList.toggle("has-pending", !!(S.game && S.pending));
  applyBtn.title = pt;
  $("applyLaunchText").textContent = "Play";
}

function openSafetyPopover() {
  if (!S) return;
  const pop = clear($("safetyPop"));
  const sf = safetySummary();
  const titleText = {
    looks: "Looks-only mods installed",
    offline: "Play offline only",
    original: "Original game files",
  }[S.banner] || "Game status";
  pop.appendChild(el("div", { style: { display: "flex", alignItems: "center", gap: "8px", fontWeight: 600, fontSize: "14px" } },
    icon(sf.ic), el("span", { text: S.game ? titleText : "Game not found" })));
  const why = {
    offline: "Some installed files change how the game plays, or can't be told apart from ones that do. Restore the originals before any online or ranked game.",
    looks: "The installed mods only change how things look or sound, so you can play online with them.",
    original: "No mods are installed, so you can play online.",
  }[S.game ? S.banner : ""];
  if (why) pop.appendChild(el("div", { style: { fontSize: "13px", lineHeight: 1.5 }, text: why }));
  pop.appendChild(el("div", { cls: "muted", style: { fontSize: "12.5px", lineHeight: 1.5 }, text: S.status }));
  if (S.extras.length) {
    pop.appendChild(el("div", { cls: "detail-alert error", text: "Extra file next to the game exe: " + S.extras.join(", ") + ". Remove it before playing online." }));
  }
  if (S.banner === "offline" && S.game) {
    pop.appendChild(el("button", {
      type: "button",
      cls: "btn sm block",
      disabled: busy,
      onclick: () => { closePopovers(); confirmRestore(); },
    }, icon("undo"), "Restore originals..."));
  } else if (!S.game) {
    pop.appendChild(el("button", {
      type: "button",
      cls: "btn sm primary block",
      onclick: () => { closePopovers(); edit(pywebview.api.pick_game()); },
    }, icon("folder"), "Select game folder"));
  }
  togglePopover(pop, $("safetyPill"), true);
}

function drawChips() {
  const box = clear($("chips"));
  const list = modRows();
  for (const f of FILTERS) {
    const cnt = f === "All" ? list.length : list.filter((r) => r.filter === f).length;
    const active = f === filter;
    box.appendChild(el("button", {
      type: "button",
      role: "tab",
      "aria-selected": String(active),
      cls: "chip" + (active ? " active" : ""),
      onclick: () => { filter = f; drawChips(); drawRows(); },
    }, FILTER_LABEL[f], el("span", { cls: "cnt", text: String(cnt) })));
  }
}

function visibleRows() {
  const q = query.trim().toLowerCase();
  return modRows().filter((r) => (filter === "All" || r.filter === filter) &&
    (!q || [r.name, r.author, r.category, r.id, (r.parks || []).join(" ")].some((x) => (x || "").toLowerCase().includes(q))));
}

function rowNote(r) {
  if (r.compat.level === "error") return { level: "error", text: "Can't load" };
  if (r.overlaps.length && r.on) {
    const n = new Set(r.overlaps.map((o) => o.with)).size;
    return { level: "warn", text: n === 1 ? "Overlaps 1 mod" : "Overlaps " + n + " mods" };
  }
  if (r.compat.level === "warn") return { level: "warn", text: r.compat.text };
  return null;
}

function metaLine(r) {
  const parts = [];
  if (r.author) parts.push(r.author);
  if (r.version) parts.push("v" + r.version);
  if (r.changes) parts.push(r.changes + " change" + (r.changes === 1 ? "" : "s"));
  if (r.parks && r.parks.length) parts.push(r.parks.slice(0, 2).join(", "));
  return parts.join(" · ") || r.category;
}

function makeModRow(r) {
  const canDrag = r.on && !r.pack && !busy;
  const note = rowNote(r);
  const tileCls = "cat-tile" + (r.compat.level === "error" ? " err" : r.pack ? " pack" : "");
  const sw = el("button", {
    type: "button",
    role: "switch",
    "aria-checked": String(!!r.on),
    "aria-label": (r.on ? "Disable " : "Enable ") + r.name,
    cls: "switch" + (r.on ? " on" : ""),
    disabled: busy || r.compat.level === "error",
    onclick: (e) => { e.stopPropagation(); toggle(r.id); },
  });
  const row = el("div", {
    cls: "mod-row" + (r.id === selected ? " sel" : "") + (!r.on ? " disabled-mod" : "") + (canDrag ? " can-drag" : ""),
    "data-id": r.id,
    tabindex: "0",
    onclick: () => select(r.id, true),
    ondblclick: () => toggle(r.id),
  },
    el("div", { cls: "mod-grip" + (canDrag ? "" : " none"), title: "Drag to reorder" }, icon("grip")),
    el("div", { cls: tileCls }, icon(r.compat.level === "error" ? "warn" : (CAT_ICON[r.category] || "layers"))),
    el("div", { cls: "mod-info" },
      el("div", { cls: "mod-line1" },
        el("span", { cls: "mod-title", text: r.name, title: r.name }),
        note ? el("span", { cls: "inline-note " + note.level, title: compatTitle(r) },
          el("span", { cls: "dot" }), el("span", { text: note.text })) : null),
      el("div", { cls: "mod-meta", text: metaLine(r) })),
    el("div", { cls: "mod-order" + (r.on && r.order != null ? "" : " empty"), text: r.on && r.order != null ? "#" + r.order : "" }),
    sw);
  const grip = row.firstChild;
  if (canDrag) {
    grip.addEventListener("pointerdown", (e) => startDrag(e, row));
    row.addEventListener("pointerdown", (e) => { if (reorderMode && !e.target.closest(".switch")) startDrag(e, row); });
  }
  return row;
}

function drawRows() {
  if (!S) return;
  const box = clear($("listScroll"));
  $("modsToolbar").style.display = S.game ? "flex" : "none";
  box.classList.toggle("reorder", reorderMode);

  if (!S.game) {
    box.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("folder")),
      el("h3", { text: "Game folder not found" }),
      el("p", { text: "Choose your Super Mega Baseball 4 installation folder to start managing mods." }),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", onclick: () => edit(pywebview.api.pick_game()) },
          icon("folder"), "Select game folder"))));
    drawDetail();
    return;
  }

  const rows = visibleRows();
  if (!rows.length) {
    if (!modRows().length) {
      box.appendChild(el("div", { cls: "empty-state" },
        el("div", { cls: "empty-icon" }, icon("layers")),
        el("h3", { text: "No mods yet" }),
        el("p", { text: "Browse released mods or add a mod package (.zip or folder) you downloaded." }),
        el("div", { cls: "empty-actions" },
          el("button", { type: "button", cls: "btn primary", onclick: () => setView("catalog") }, icon("download"), "Get mods"),
          el("button", { type: "button", cls: "btn", onclick: () => edit(pywebview.api.add_zip()) }, icon("plus"), "Add from file..."))));
    } else {
      box.appendChild(el("div", { cls: "empty-state" },
        el("div", { cls: "empty-icon" }, icon("search")),
        el("h3", { text: "No matching mods" }),
        el("p", { text: "Try a different search term or clear your category filter." }),
        el("div", { cls: "empty-actions" },
          el("button", { type: "button", cls: "btn", onclick: () => { query = ""; filter = "All"; $("search").value = ""; drawChips(); drawRows(); } }, "Clear filter"))));
    }
    drawDetail();
    return;
  }

  const enabled = rows.filter((r) => r.on);
  const disabled = rows.filter((r) => !r.on);
  if (enabled.length) {
    box.appendChild(el("div", { cls: "section-head" },
      el("span", { cls: "left" }, "Enabled", el("span", { cls: "count", text: String(enabled.length) })),
      el("span", { cls: "hint", text: reorderMode ? "Drag any row to reorder" : "Lower overrides higher" })));
    const grp = el("div", { cls: "mod-group", id: "enabledGroup" });
    for (const r of enabled) grp.appendChild(makeModRow(r));
    box.appendChild(grp);
  }
  if (disabled.length) {
    box.appendChild(el("div", { cls: "section-head" },
      el("span", { cls: "left" }, "Disabled", el("span", { cls: "count", text: String(disabled.length) }))));
    const grp = el("div", { cls: "mod-group" });
    for (const r of disabled) grp.appendChild(makeModRow(r));
    box.appendChild(grp);
  }
  drawDetail();
}

function compatTitle(r) {
  if (!r.overlaps.length) return r.compat.text;
  return "Changes the same things as:\n" + r.overlaps.map((o) => "• " + o.with + ": " + o.what).join("\n") +
    "\nThe mod lower in the list wins.";
}

function syncPanelLayout() {
  const show = view === "mods" && panelOpen && !!selected && modRows().some((r) => r.id === selected);
  $("viewMods").classList.toggle("panel-open", show);
  $("detailToggleBtn").setAttribute("aria-pressed", String(show));
  $("detailToggleBtn").classList.toggle("on", show);
}

function drawDetail() {
  syncPanelLayout();
  const r = S && S.rows.find((x) => x.id === selected);
  if (!r) return;

  const ic = $("detailIcon");
  ic.className = "cat-tile" + (r.compat.level === "error" ? " err" : r.pack ? " pack" : "");
  clear(ic).appendChild(icon(r.compat.level === "error" ? "warn" : (CAT_ICON[r.category] || "layers")));
  $("detailName").textContent = r.name;
  $("detailSub").textContent = [r.author ? "by " + r.author : "", r.version ? "v" + r.version : ""].filter(Boolean).join(" · ") || r.category;

  const body = clear($("detailBody"));

  // Enable toggle row
  const sw = el("button", {
    type: "button",
    role: "switch",
    "aria-checked": String(!!r.on),
    "aria-label": (r.on ? "Disable " : "Enable ") + r.name,
    cls: "switch" + (r.on ? " on" : ""),
    disabled: busy || r.compat.level === "error",
    onclick: () => toggle(r.id),
  });
  body.appendChild(el("div", { cls: "detail-toggle-row" },
    el("span", { cls: "detail-toggle-label", text: r.on ? "Enabled" : "Disabled" }),
    sw));

  // Load order controls for enabled non-pack mods
  if (r.on && !r.pack) {
    body.appendChild(el("div", { cls: "detail-order-controls" },
      el("span", { cls: "muted", style: { fontSize: "12.5px" }, text: "Load order #" + r.order }),
      el("div", { cls: "detail-order-btns" },
        el("button", { type: "button", cls: "btn sm", disabled: busy, title: "Move up (Alt+Up)", onclick: () => edit(pywebview.api.move(r.id, -1)) }, icon("up"), "Up"),
        el("button", { type: "button", cls: "btn sm", disabled: busy, title: "Move down (Alt+Down)", onclick: () => edit(pywebview.api.move(r.id, 1)) }, icon("down"), "Down"))));
  }

  if (r.compat.level === "error") {
    body.appendChild(el("div", { cls: "detail-alert error" },
      el("strong", { text: "Can't load this mod" }),
      el("div", { style: { marginTop: "4px" }, text: r.compat.text })));
  } else if (r.overlaps.length && r.on) {
    body.appendChild(el("div", { cls: "detail-alert warn" },
      el("strong", { text: "Overlaps enabled mods" }),
      el("div", { style: { marginTop: "2px", fontSize: "12px" }, text: "The mod lower in the list wins." }),
      el("ul", null, r.overlaps.map((o) => el("li", { text: o.with + " (" + o.what + ")" })))));
  } else if (r.compat.level === "warn") {
    body.appendChild(el("div", { cls: "detail-alert warn" },
      el("strong", { text: "Compatibility note" }),
      el("div", { style: { marginTop: "4px" }, text: r.compat.text })));
  }

  if (r.description) {
    body.appendChild(el("div", { cls: "detail-section" },
      el("h4", { text: "About" }),
      el("p", { cls: "detail-desc", text: r.description })));
  }

  const kv = el("div", { cls: "detail-kv" },
    el("div", { cls: "kv-row" }, el("span", { cls: "k", text: "Category" }), el("span", { cls: "v", text: r.category })),
    el("div", { cls: "kv-row" }, el("span", { cls: "k", text: "Changes" }), el("span", { cls: "v", text: r.changes + " change" + (r.changes === 1 ? "" : "s") })),
    r.parks && r.parks.length ? el("div", { cls: "kv-row" }, el("span", { cls: "k", text: "Parks" }), el("span", { cls: "v", text: r.parks.join(", ") })) : null,
    el("div", { cls: "kv-row" }, el("span", { cls: "k", text: "Compatibility" }), el("span", { cls: "v", text: r.compat.text })));
  body.appendChild(el("div", { cls: "detail-section" }, el("h4", { text: "Details" }), kv));

  const foot = clear($("detailFoot"));
  if (r.pack) {
    foot.appendChild(el("button", { type: "button", cls: "btn sm", disabled: busy, onclick: () => call(pywebview.api.packs_edit(r.id)) }, icon("edit"), "Edit pack"));
  }
  foot.appendChild(el("span", { cls: "spacer" }));
  foot.appendChild(el("button", { type: "button", cls: "btn sm danger", disabled: busy, onclick: removeMod }, icon("trash"), "Remove"));
}

function select(id, openPanel) {
  selected = id;
  if (openPanel) { panelOpen = true; userClosedPanel = false; }
  for (const row of document.querySelectorAll(".mod-row")) {
    row.classList.toggle("sel", row.dataset.id === id);
  }
  drawDetail();
}

function needSelection() {
  if (!selected || !S.rows.some((r) => r.id === selected)) { ui.alert(T(), "Pick a mod in the list first."); return null; }
  return selected;
}

// ---------- drag to reorder ----------
function startDrag(e, row) {
  if (busy || e.button !== 0) return;
  const grp = row.parentElement;
  if (!grp) return;
  e.preventDefault();
  select(row.dataset.id, false);
  row.classList.add("dragging");
  row.setPointerCapture(e.pointerId);
  const movable = () => [...grp.children].filter((x) => x.classList.contains("can-drag"));
  const move = (ev) => {
    const others = movable().filter((x) => x !== row);
    let before = null;
    for (const o of others) {
      const b = o.getBoundingClientRect();
      if (ev.clientY < b.top + b.height / 2) { before = o; break; }
    }
    if (before) grp.insertBefore(row, before);
    else if (others.length) grp.insertBefore(row, others[others.length - 1].nextSibling);
  };
  const up = async () => {
    row.removeEventListener("pointermove", move);
    row.removeEventListener("pointerup", up);
    row.classList.remove("dragging");
    const ids = movable().map((x) => x.dataset.id);
    const before = S.rows.filter((r) => r.on && !r.pack).map((r) => r.id);
    const full = ids.concat(before.filter((id) => !ids.includes(id)));
    if (full.join() !== before.join()) await call(pywebview.api.reorder(full));
    refresh();
  };
  row.addEventListener("pointermove", move);
  row.addEventListener("pointerup", up);
}

// ---------- jobs & actions ----------
async function toggle(id) {
  if (!busy && (await call(pywebview.api.toggle(id))) !== undefined) {
    lastDoneNote = "";
    refresh();
  }
}

async function edit(promise) {
  if ((await call(promise)) !== undefined) {
    lastDoneNote = "";
    refresh();
  }
}

function setBusy(on) {
  busy = on;
  document.body.classList.toggle("busy", on);
  const keep = new Set(["cancel", "safetyPill", "detailToggleBtn", "detailCloseBtn"]);
  for (const b of document.querySelectorAll("header .btn, header select, .mods-toolbar .btn, #detailPanel .switch, #detailPanel .detail-order-btns .btn, #detailFoot .btn, #viewPacks .btn, #viewLooks .btn, #viewLooks .switch, #viewGetMods .btn, #viewSettings .btn")) {
    if (!keep.has(b.id)) b.disabled = on;
  }
  $("cancel").disabled = !on;
  if (S && view === "mods") drawRows();
}

async function job(promise, label) {
  jobUpToDate = false;
  lastJobName = label || "Working";
  $("jobTitle").textContent = lastJobName;
  $("jobStep").textContent = "Starting...";
  const r = await call(promise);
  if (r !== undefined) {
    setBusy(true);
    refresh();
  }
}

function humanizeStep(line) {
  const s = (line || "").trim();
  if (!s || s.startsWith("---")) return null;
  if (s.toLowerCase().includes("nothing to do: the game already has these mods")) return "Already up to date";
  if (s.length > 72) return s.slice(0, 69) + "...";
  return s;
}

function log(line) {
  const box = $("logbox");
  box.appendChild(document.createTextNode(line + "\n"));
  while (box.childNodes.length > 2000) box.removeChild(box.firstChild);
  box.scrollTop = box.scrollHeight;
  if (String(line).toLowerCase().includes("nothing to do: the game already has these mods")) {
    jobUpToDate = true;
  }
  const step = humanizeStep(String(line));
  if (step && busy) $("jobStep").textContent = step;
}

ui.on("log", log);
ui.on("done", (what) => {
  log("done.");
  const upToDate = jobUpToDate;
  jobUpToDate = false;
  lastDoneNote = upToDate ? "uptodate" : "";
  setBusy(false);
  refresh();
  if (upToDate) ui.toast("Already up to date.");
  else ui.toast(what + ": done.");
});
ui.on("cancelled", (msg) => {
  log(msg);
  jobUpToDate = false;
  setBusy(false);
  refresh();
});
ui.on("error", async (msg) => {
  log("ERROR: " + msg);
  jobUpToDate = false;
  setBusy(false);
  refresh();
  await ui.alert(T(), msg, true);
});
ui.on("close", closeDialog);

async function closeDialog(decision) {
  const api = pywebview.api;
  if (decision === "busy_writing") return ui.alert(T(), "Writing game files — wait until it finishes.");
  if (decision === "ask_cancel") {
    if (await ui.confirm(T(), "Still working. Cancel it and close? Nothing has been written to the game yet.", "Cancel and close", "Keep working"))
      call(api.close_answer("cancel"));
    return;
  }
  if (decision === "warn_extras") {
    await ui.alert(T(), "Extra file next to the game exe: " + S.extras.join(", ") + ". Remove it before playing online.");
    return call(api.close_answer("close"));
  }
  if (decision === "ask_restore") {
    const v = await ui.modal(T(), "Mods are still installed, so the game must be played offline.\n\nRestore the original files now?\n" +
      "(Your mods, logos included, stay switched on in the list but are out of the game until you click Apply.)",
      [{ text: "Stay", value: "stay", cancel: true }, { text: "Close without restoring", value: "close" },
       { text: "Restore and close", value: "restore", cls: "primary" }]);
    if (v === "restore") { const r = await call(api.close_answer("restore")); if (r !== undefined) { setBusy(true); refresh(); } }
    else if (v === "close") call(api.close_answer("close"));
  }
}

async function confirmRestore() {
  if (await ui.confirm(T(), "Put every original game file back? Your mods stay switched on in the list but are out of the game until you click Apply.", "Restore")) {
    job(pywebview.api.restore(), "Restoring originals");
  }
}

// ---------- profiles ----------
async function switchProfile() {
  const want = $("profile").value;
  if (want === S.profile) return;
  if (await ui.confirm(T(), "Switch to " + want + "? This installs that profile's mods.", "Switch"))
    job(pywebview.api.profile_use(want), "Switching profile");
  else $("profile").value = S.profile;
}

async function newProfile() {
  const name = await ui.prompt(T(), "Name for the new profile:");
  if (!name) return;
  const copy = await ui.modal(T(), "Start with the mods of '" + S.profile + "'?",
    [{ text: "Cancel", value: null, cancel: true }, { text: "Start empty", value: false }, { text: "Copy current mods", value: true, cls: "primary" }]);
  if (copy !== null) edit(pywebview.api.profile_new(name, copy));
}

async function renameProfile() {
  const name = await ui.prompt(T(), "New name for " + S.profile + ":", S.profile);
  if (name && name !== S.profile) edit(pywebview.api.profile_rename(S.profile, name));
}

async function deleteProfile() {
  if (await ui.confirm(T(), "Delete the profile " + S.profile + "? Its mods stay in your library.", "Delete"))
    edit(pywebview.api.profile_delete(S.profile));
}

async function removeMod() {
  const id = needSelection();
  if (!id) return;
  const r = S.rows.find((x) => x.id === id);
  if (await ui.confirm(T(), "Remove '" + r.name + "' from the list? (Turn it off and apply first.)", "Remove")) {
    await edit(pywebview.api.remove(id));
    selected = null;
    syncPanelLayout();
  }
}

async function checkCompat() {
  const r = await call(pywebview.api.check());
  if (!r) return;
  if (!r.issues.length) return ui.alert("Compatibility check", "No problems found in the " + r.checked + " enabled mod(s).");
  const body = el("table", { cls: "list" },
    el("thead", null, el("tr", null, el("th", { text: "" }), el("th", { text: "Mod" }), el("th", { text: "Details" }))),
    el("tbody", null, r.issues.map((i) => el("tr", null,
      el("td", { style: { color: i.level === "error" ? "var(--red-text)" : "var(--amber-text)" } }, icon("warn")),
      el("td", { text: i.mod }),
      el("td", { text: i.text })))));
  ui.modal("Compatibility check", body, [{ text: "Close", value: true, cls: "primary", cancel: true }], { width: "760px" });
}

// ---------- inline Packs view ----------
async function loadPacksView() {
  packsErr = null;
  if (!S || !S.game) { drawPacksView(); return; }
  packsBusy = true;
  drawPacksView();
  const data = await call(pywebview.api.packs_list());
  packsBusy = false;
  if (!data) { packsErr = "Couldn't read your pack folder."; drawPacksView(); return; }
  packsData = data;
  packsStart = data.on.map((p) => p.id);
  packsOn = data.on.slice();
  packsAvail = data.avail.slice();
  drawPacksView();
}

function packsDirty() {
  return packsData && packsOn.map((p) => p.id).join() !== packsStart.join();
}

async function savePacks() {
  const changed = await call(pywebview.api.packs_set(packsOn.map((p) => p.id)));
  packsStart = packsOn.map((p) => p.id);
  await refresh();
  drawPacksView();
  if (changed && await ui.confirm(T(), "Packs saved. Apply changes to the game now?", "Apply now", "Later")) {
    setView("mods");
    job(pywebview.api.apply(false), "Applying changes");
  }
}

async function addPackZip() {
  let r = await call(pywebview.api.packs_add_zip());
  if (r && r.exists && await ui.confirm(T(), r.exists + " is already in your pack folder. Replace it?", "Replace")) {
    r = await call(pywebview.api.packs_add_zip(r.path, true));
  }
  loadPacksView();
}

function packRowEl(p, isOn, idx) {
  const thumb = p.preview
    ? el("img", { cls: "pack-thumb", src: p.preview, alt: "" })
    : el("div", { cls: "pack-thumb" }, icon(p.kind === "sound" ? "speaker" : "image"));
  const btns = el("div", { cls: "pack-btns" });
  if (isOn) {
    btns.appendChild(el("button", { type: "button", cls: "btn sm ghost icon-only", title: "Move up", disabled: idx === 0, onclick: () => {
      [packsOn[idx - 1], packsOn[idx]] = [packsOn[idx], packsOn[idx - 1]]; drawPacksView();
    } }, icon("up")));
    btns.appendChild(el("button", { type: "button", cls: "btn sm ghost icon-only", title: "Move down", disabled: idx === packsOn.length - 1, onclick: () => {
      [packsOn[idx], packsOn[idx + 1]] = [packsOn[idx + 1], packsOn[idx]]; drawPacksView();
    } }, icon("down")));
  }
  if (p.file) {
    btns.appendChild(el("button", { type: "button", cls: "btn sm ghost", title: "Edit in tool", onclick: () => call(pywebview.api.packs_edit(p.id)) }, "Edit"));
  }
  if (isOn) {
    btns.appendChild(el("button", { type: "button", cls: "btn sm", onclick: () => {
      const [item] = packsOn.splice(idx, 1);
      if (item.file) packsAvail.push(item);
      drawPacksView();
    } }, "Turn off"));
  } else {
    btns.appendChild(el("button", { type: "button", cls: "btn sm primary", onclick: () => {
      const [item] = packsAvail.splice(idx, 1);
      packsOn.unshift(item);
      drawPacksView();
    } }, "Turn on"));
  }
  return el("div", { cls: "pack-item" },
    thumb,
    el("div", { cls: "pack-info" },
      el("div", { cls: "pack-name", text: p.name }),
      el("div", { cls: "pack-desc", text: (p.kind === "sound" ? "Sound pack" : "Texture pack") + (p.author ? " · by " + p.author : "") + (p.description ? " · " + p.description : "") })),
    btns);
}

function drawPacksView() {
  const root = clear($("viewPacks"));
  if (!S || !S.game) {
    root.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("folder")),
      el("h3", { text: "Game folder not found" }),
      el("p", { text: "Select your game folder first to manage texture and sound packs." }),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", onclick: () => edit(pywebview.api.pick_game()) }, icon("folder"), "Select game folder"))));
    return;
  }
  root.appendChild(el("div", { cls: "page-intro" },
    el("p", { text: "Packs change stadium art, gear, or sounds. When two packs edit the same item, the one higher in Turned on wins." }),
    el("div", { cls: "btns" },
      el("button", { type: "button", cls: "btn sm primary", onclick: addPackZip }, icon("plus"), "Add pack (.zip)"),
      el("button", { type: "button", cls: "btn sm", onclick: () => call(pywebview.api.packs_open_folder()) }, icon("folder"), "Open folder"),
      el("button", { type: "button", cls: "btn sm ghost", onclick: loadPacksView }, icon("refresh"), "Refresh"))));

  if (packsBusy && !packsData) {
    root.appendChild(el("div", { cls: "empty-state" }, el("p", { text: "Loading packs..." })));
    return;
  }
  if (packsErr) {
    root.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("warn")),
      el("h3", { text: "Couldn't load packs" }),
      el("p", { text: packsErr }),
      el("div", { cls: "empty-actions" }, el("button", { type: "button", cls: "btn primary", onclick: loadPacksView }, "Try again"))));
    return;
  }
  if (!packsData) return;

  const onList = el("div", { cls: "pack-list" });
  if (packsOn.length) packsOn.forEach((p, i) => onList.appendChild(packRowEl(p, true, i)));
  else onList.appendChild(el("div", { cls: "empty-state", style: { padding: "28px 16px" } },
    el("p", { text: "No packs turned on yet." })));

  const avList = el("div", { cls: "pack-list" });
  if (packsAvail.length) packsAvail.forEach((p, i) => avList.appendChild(packRowEl(p, false, i)));
  else avList.appendChild(el("div", { cls: "empty-state", style: { padding: "28px 16px" } },
    el("p", { text: "Add pack .zip files to your pack folder to see them here." })));

  root.appendChild(el("div", { cls: "packs-grid" },
    el("div", { cls: "pack-col" },
      el("div", { cls: "pack-col-head" }, el("span", { text: "Turned on" }), el("span", { cls: "sub", text: "Top wins" })),
      onList),
    el("div", { cls: "pack-col" },
      el("div", { cls: "pack-col-head" }, el("span", { text: "Available" }), el("span", { cls: "sub", text: String(packsAvail.length) })),
      avList)));

  const saveBar = el("div", { cls: "pack-savebar", hidden: !packsDirty() },
    el("span", { cls: "msg", text: "You have unsaved pack changes." }),
    el("button", { type: "button", cls: "btn sm", onclick: loadPacksView }, "Discard"),
    el("button", { type: "button", cls: "btn sm primary", onclick: savePacks }, "Save changes"));
  root.appendChild(saveBar);

  if (packsData.skipped && packsData.skipped.length) {
    root.appendChild(el("div", { cls: "packs-note", text: "Not listed: " + packsData.skipped.join("; ") }));
  }
}

// ---------- inline Team looks view ----------
async function copyLookCode(code) {
  const text = String(code || "");
  if (!text) return;
  let ok = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      ok = true;
    }
  } catch (e) { ok = false; }
  if (!ok) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
  }
  ui.toast(ok ? "Code copied: " + text : "Couldn't copy automatically. Code: " + text, !ok);
}

async function loadLooksView() {
  looksErr = null;
  if (!S || !S.game) { drawLooksView(); return; }
  looksBusy = true;
  drawLooksView();
  const r = await quietCall(pywebview.api.looks_list());
  looksBusy = false;
  if (r.error) { looksErr = r.error; looksData = null; }
  else looksData = r.ok || { mine: [], theirs: [] };
  drawLooksView();
}

async function quietCall(promise) {
  try { return (await promise) || { error: "No answer from the Mod Manager." }; }
  catch (e) { return { error: String(e) }; }
}

async function addLookFile() {
  const res = await call(pywebview.api.looks_add());
  if (!res) return;
  const note = res.clash
    ? " Note: " + (typeof res.clash === "string" ? res.clash : "clashes with another look or pack.")
    : "";
  ui.toast("Added " + res.team + " (" + res.code + "), switched off." + note);
  lastDoneNote = "";
  await refresh();
  await loadLooksView();
}

async function exportTeamLook(team) {
  const res = await call(pywebview.api.looks_export(team));
  if (!res) return;
  ui.toast("Saved look file for " + res.team + " (code " + res.code + ").");
}

async function toggleLook(id) {
  if (busy) return;
  if ((await call(pywebview.api.toggle(id))) !== undefined) {
    lastDoneNote = "";
    await refresh();
    await loadLooksView();
  }
}

async function removeLook(item) {
  if (busy) return;
  const ok = await ui.confirm(T(), "Remove '" + item.team + "' from Added from others? (Turn it off and click Apply if it is installed.)", "Remove");
  if (!ok) return;
  if ((await call(pywebview.api.remove(item.id))) !== undefined) {
    lastDoneNote = "";
    await refresh();
    await loadLooksView();
  }
}

function lookCountText(n) {
  const k = Number(n) || 0;
  return k + " look" + (k === 1 ? "" : "s");
}

function drawLooksView() {
  const root = clear($("viewLooks"));
  const inner = el("div", { cls: "looks-inner" });

  inner.appendChild(el("div", { cls: "page-intro" },
    el("p", { text: "Send your team's look file to a friend and add theirs so both games can show each other's custom gear." }),
    el("div", { cls: "btns" },
      el("button", { type: "button", cls: "btn sm ghost", disabled: busy || !(S && S.game), onclick: loadLooksView }, icon("refresh"), "Refresh"),
      el("button", { type: "button", cls: "btn primary", disabled: busy || !(S && S.game), onclick: addLookFile }, icon("plus"), "Add a look file..."))));

  // Always-visible plain note
  inner.appendChild(el("div", { cls: "looks-note", role: "note" },
    icon("info"),
    el("span", { text: "Not proven in online games yet. You both need the same code." })));

  if (!S || !S.game) {
    inner.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("folder")),
      el("h3", { text: "Game folder not found" }),
      el("p", { text: "Select your game folder first to export or add team look files." }),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", onclick: () => edit(pywebview.api.pick_game()) }, icon("folder"), "Select game folder"))));
    root.appendChild(inner);
    return;
  }

  if (looksBusy && !looksData) {
    inner.appendChild(el("div", { cls: "empty-state" }, el("p", { text: "Loading team looks..." })));
    root.appendChild(inner);
    return;
  }

  if (looksErr) {
    inner.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("warn")),
      el("h3", { text: "Couldn't load team looks" }),
      el("p", { text: looksErr }),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", onclick: loadLooksView }, "Try again"))));
    root.appendChild(inner);
    return;
  }

  const mine = (looksData && looksData.mine) || [];
  const theirs = (looksData && looksData.theirs) || [];

  if (!mine.length && !theirs.length) {
    inner.appendChild(el("div", { cls: "empty-state", style: { padding: "28px 16px" } },
      el("div", { cls: "empty-icon" }, icon("users")),
      el("h3", { text: "No team looks yet" }),
      el("p", { text: "Share custom gear with a friend in three steps:" }),
      el("ol", { cls: "looks-steps" },
        el("li", null, el("span", { cls: "step-num", text: "1" }),
          el("span", { text: "Dress a team in the Texture Tool and turn the pack on in Packs." })),
        el("li", null, el("span", { cls: "step-num", text: "2" }),
          el("span", { text: "Click Export... next to your team here and send the file and 8-character code to your friend." })),
        el("li", null, el("span", { cls: "step-num", text: "3" }),
          el("span", { text: "Your friend clicks Add a look file..., switches it on, and clicks Apply." }))),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", disabled: busy, onclick: addLookFile }, icon("plus"), "Add a look file..."),
        el("button", { type: "button", cls: "btn", onclick: () => call(pywebview.api.open_tool("SMB4TextureTool", [])) }, icon("brush"), "Open Texture Tool"))));
    root.appendChild(inner);
    return;
  }

  // Section 1: My teams
  const myCard = el("div", { cls: "looks-card" });
  if (mine.length) {
    for (const m of mine) {
      myCard.appendChild(el("div", { cls: "looks-row" },
        el("div", { cls: "cat-tile pack" }, icon("shirt")),
        el("div", { cls: "looks-info" },
          el("div", { cls: "looks-line1" }, el("span", { cls: "looks-team", text: m.team })),
          el("div", { cls: "looks-meta", text: lookCountText(m.looks) })),
        el("div", { cls: "looks-code-wrap" },
          el("span", { cls: "code-pill", text: m.code, title: "Share code" }),
          el("button", { type: "button", cls: "btn sm ghost icon-only", title: "Copy code", "aria-label": "Copy code for " + m.team,
            onclick: () => copyLookCode(m.code) }, icon("copy"))),
        el("div", { cls: "looks-actions" },
          el("button", { type: "button", cls: "btn sm", disabled: busy, onclick: () => exportTeamLook(m.team) }, icon("upload"), "Export..."))));
    }
  } else {
    myCard.appendChild(el("div", { cls: "looks-empty-row",
      text: "None of your enabled packs dress a team yet. Turn on a team gear or sleeve-logo pack to export it." }));
  }
  inner.appendChild(el("div", { cls: "looks-section" },
    el("div", { cls: "looks-sec-head" },
      el("span", { text: "My teams" }),
      el("span", { cls: "cnt", text: String(mine.length) })),
    myCard));

  // Section 2: Added from others
  const theirCard = el("div", { cls: "looks-card" });
  if (theirs.length) {
    for (const item of theirs) {
      const clashText = item.clash
        ? (typeof item.clash === "string" && item.clash.trim() ? item.clash : "Clashes with another enabled look or pack.")
        : "";
      const sw = el("button", {
        type: "button",
        role: "switch",
        "aria-checked": String(!!item.on),
        "aria-label": (item.on ? "Turn off " : "Turn on ") + item.team,
        cls: "switch" + (item.on ? " on" : ""),
        disabled: busy,
        onclick: () => toggleLook(item.id),
      });
      theirCard.appendChild(el("div", { cls: "looks-row" + (item.on ? "" : " off") },
        el("div", { cls: "cat-tile" }, icon("users")),
        el("div", { cls: "looks-info" },
          el("div", { cls: "looks-line1" },
            el("span", { cls: "looks-team", text: item.team }),
            clashText ? el("span", { cls: "inline-note warn", title: clashText },
              el("span", { cls: "dot" }), el("span", { text: "Clash" })) : null),
          el("div", { cls: "looks-meta", text: lookCountText(item.looks) }),
          clashText ? el("div", { cls: "looks-clash" }, icon("warn"), el("span", { text: clashText })) : null),
        el("div", { cls: "looks-code-wrap" },
          el("span", { cls: "code-pill", text: item.code, title: "Share code" }),
          el("button", { type: "button", cls: "btn sm ghost icon-only", title: "Copy code", "aria-label": "Copy code for " + item.team,
            onclick: () => copyLookCode(item.code) }, icon("copy"))),
        el("div", { cls: "looks-actions" },
          sw,
          el("button", { type: "button", cls: "btn sm ghost danger", disabled: busy, "aria-label": "Remove " + item.team,
            title: "Remove", onclick: () => removeLook(item) }, icon("trash"), "Remove"))));
    }
  } else {
    theirCard.appendChild(el("div", { cls: "looks-empty-row",
      text: "No look files added from others yet. Click Add a look file... to bring in a friend's team." }));
  }
  inner.appendChild(el("div", { cls: "looks-section" },
    el("div", { cls: "looks-sec-head" },
      el("span", { text: "Added from others" }),
      el("span", { cls: "cnt", text: String(theirs.length) })),
    theirCard));

  root.appendChild(inner);
}

// ---------- inline Get Mods view ----------
async function loadCatalogView() {
  catalogLoading = true;
  catalogErr = null;
  drawCatalogView();
  const l = await call(pywebview.api.catalog_list());
  catalogLoading = false;
  if (!l) {
    catalogErr = "Check your internet connection and try again.";
    catalogList = null;
  } else {
    catalogList = l;
  }
  drawCatalogView();
}

function drawCatalogView() {
  const root = clear($("viewGetMods"));
  const searchIn = el("input", {
    type: "text",
    value: catalogQuery,
    placeholder: "Search released mods...",
    "aria-label": "Search released mods",
    style: { width: "100%", height: "30px", paddingLeft: "32px" },
    oninput: (e) => { catalogQuery = e.target.value; drawCatalogRowsOnly(); },
  });
  root.appendChild(el("div", { cls: "cat-bar" },
    el("div", { cls: "search-wrap" }, icon("search"), searchIn),
    el("div", { style: { flex: 1 } }),
    el("button", { type: "button", cls: "btn sm", onclick: loadCatalogView }, icon("refresh"), "Refresh")));

  if (catalogLoading) {
    root.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("download")),
      el("h3", { text: "Loading mod list" }),
      el("p", { text: "Fetching released mods from the community repository..." })));
    return;
  }
  if (catalogErr) {
    root.appendChild(el("div", { cls: "empty-state" },
      el("div", { cls: "empty-icon" }, icon("wifiOff")),
      el("h3", { text: "Couldn't load the mod list" }),
      el("p", { text: catalogErr }),
      el("div", { cls: "empty-actions" },
        el("button", { type: "button", cls: "btn primary", onclick: loadCatalogView }, "Try again"))));
    return;
  }
  const card = el("div", { cls: "cat-list-card", id: "catCard" },
    el("div", { cls: "cat-list-scroll", id: "catRows" }),
    el("div", { cls: "cat-detail-bar", id: "catDetail" }));
  root.appendChild(card);
  drawCatalogRowsOnly();
}

function drawCatalogRowsOnly() {
  const box = $("catRows");
  const det = $("catDetail");
  if (!box || !det) return;
  clear(box);
  const q = catalogQuery.trim().toLowerCase();
  const list = (catalogList || []).filter((e) => !q || [e.name, e.author, e.description, e.id].some((x) => (x || "").toLowerCase().includes(q)));
  if (!list.length) {
    box.appendChild(el("div", { cls: "empty-state", style: { padding: "36px 20px" } },
      el("p", { text: catalogList && catalogList.length ? "No mods match your search." : "No released mods found." })));
    clear(det).appendChild(el("span", { text: "" }));
    return;
  }
  for (const e of list) {
    const statusCls = e.have === "yes" ? "yes" : (e.have === "update ready" ? "upd" : "");
    const statusLabel = e.have === "yes" ? "Installed" : (e.have === "update ready" ? "Update ready" : "");
    const actionBtn = e.kind === "mod"
      ? el("button", {
          type: "button",
          cls: "btn sm" + (e.have === "yes" ? "" : " primary"),
          disabled: busy,
          onclick: (ev) => { ev.stopPropagation(); setView("mods"); job(pywebview.api.catalog_get(e.id), "Getting " + e.name); },
        }, icon("download"), e.have === "update ready" ? "Update" : "Get")
      : el("button", {
          type: "button",
          cls: "btn sm",
          onclick: (ev) => { ev.stopPropagation(); if (e.page) call(pywebview.api.catalog_page(e.id)); },
        }, icon("external"), "Guide");
    box.appendChild(el("div", {
      cls: "cat-row" + (catalogPick && catalogPick.id === e.id ? " sel" : ""),
      onclick: () => { catalogPick = e; drawCatalogRowsOnly(); },
    },
      el("div", { style: { minWidth: 0 } },
        el("div", { cls: "cat-name", text: e.name + (e.version ? " v" + e.version : "") }),
        el("div", { cls: "cat-desc", text: (e.author ? "by " + e.author + " · " : "") + e.description + (e.needs ? " (needs Mod Manager " + e.needs + ")" : "") })),
      el("span", { cls: "cat-status " + statusCls, text: statusLabel }),
      actionBtn));
  }
  clear(det);
  if (catalogPick) {
    det.appendChild(el("span", { text: "Selected: " + catalogPick.name + " · Added turned off so you can review before applying." }));
    if (catalogPick.page) {
      det.appendChild(el("button", { type: "button", cls: "btn sm ghost", onclick: () => call(pywebview.api.catalog_page(catalogPick.id)) }, icon("external"), "Open guide"));
    }
  } else {
    det.appendChild(el("span", { text: "Downloaded mods are verified and added turned off." }));
  }
}

// ---------- Settings view ----------
function drawSettings() {
  const root = clear($("viewSettings"));
  const inner = el("div", { cls: "settings-inner" });
  const checkOn = S ? S.check_updates !== false : true;

  const updSwitch = el("button", {
    type: "button",
    id: "checkUpdates",
    role: "switch",
    "aria-checked": String(checkOn),
    "aria-label": "Check for updates",
    cls: "switch" + (checkOn ? " on" : ""),
    onclick: () => {
      const next = !(S && S.check_updates !== false);
      if (S) S.check_updates = next;
      updSwitch.classList.toggle("on", next);
      updSwitch.setAttribute("aria-checked", String(next));
      call(pywebview.api.update_setting(next));
    },
  });

  inner.appendChild(el("div", { cls: "set-group" },
    el("h3", { text: "Game" }),
    el("div", { cls: "set-card" },
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Game folder" }),
          el("div", { cls: "set-desc" + (S && S.game ? "" : " missing"), text: (S && S.game) || "Not found — choose your Super Mega Baseball 4 folder" })),
        el("button", { type: "button", cls: "btn sm", onclick: () => edit(pywebview.api.pick_game()) }, "Change...")),
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Restore original files" }),
          el("div", { cls: "set-desc", text: "Returns every game file to stock before online play. Your mod list stays saved." })),
        el("button", { type: "button", cls: "btn sm", disabled: busy || !(S && S.game), onclick: confirmRestore }, "Restore...")),
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Desktop restore shortcut" }),
          el("div", { cls: "set-desc", text: "Creates a shortcut to restore original files without opening this window." })),
        el("button", { type: "button", cls: "btn sm", onclick: makeShortcut }, "Create shortcut")))));

  inner.appendChild(el("div", { cls: "set-group" },
    el("h3", { text: "Maintenance" }),
    el("div", { cls: "set-card" },
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Check compatibility" }),
          el("div", { cls: "set-desc", text: "Scan enabled mods for overlaps, broken files, or build mismatches." })),
        el("button", { type: "button", cls: "btn sm", disabled: busy || !(S && S.game), onclick: checkCompat }, "Check now")),
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Pack folder" }),
          el("div", { cls: "set-desc", text: "Open the folder where texture and sound pack .zip files are stored." })),
        el("button", { type: "button", cls: "btn sm", onclick: () => call(pywebview.api.packs_open_folder()) }, "Open folder")),
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Activity log" }),
          el("div", { cls: "set-desc", text: "Show detailed output from installs, restores, and checks." })),
        el("button", { type: "button", cls: "btn sm", onclick: toggleLog }, document.body.classList.contains("showlog") ? "Hide log" : "Show log")))));

  inner.appendChild(el("div", { cls: "set-group" },
    el("h3", { text: "Updates" }),
    el("div", { cls: "set-card" },
      el("div", { cls: "set-row" },
        el("div", { cls: "set-text" },
          el("div", { cls: "set-title", text: "Check for updates" }),
          el("div", { cls: "set-desc", text: "Look for a newer release when the Mod Manager starts." })),
        updSwitch))));

  root.appendChild(inner);
}

async function makeShortcut() {
  const lnk = await call(pywebview.api.make_shortcut());
  if (lnk) ui.alert(T(), "Created 'Restore SMB4 originals' on your desktop. Double-click it before playing online to restore every original file.");
}

function toggleLog() {
  document.body.classList.toggle("showlog");
  $("navLog").classList.toggle("active", document.body.classList.contains("showlog"));
  if (view === "settings") drawSettings();
}

// ---------- pack move offer & updates ----------
async function offerPackMove() {
  const o = await call(pywebview.api.pack_move_offer());
  if (!o) return;
  const yes = await ui.confirm(T(), "Texture packs now have their own folder:\n" + o.folder + "\n\nCopy your " + o.names.length +
    " texture pack(s) there?\n" + o.names.slice(0, 12).map((n) => "  - " + n).join("\n") + (o.names.length > 12 ? "\n  ..." : "") +
    "\n\nYour files in SMB4 Mods stay where they are.", "Copy them", "No");
  await call(pywebview.api.pack_move_accept(yes));
  refresh();
}

async function checkUpdate() {
  const u = await call(pywebview.api.update_check());
  if (!u) return;
  const txt = clear($("updateText"));
  txt.append(el("strong", { text: "Version " + u.version + " is available." }),
    u.can_install ? " Ready to install." : " Get it from the release page.");
  $("updateGo").hidden = !u.can_install;
  $("updateBanner").hidden = false;
}

async function installUpdate() {
  if (!await ui.confirm(T(), "Download the new version, verify it, and restart the Mod Manager?\n(Your mods and settings stay as they are.)", "Update")) return;
  const r = await call(pywebview.api.update_install());
  if (r === undefined) return;
  $("updateBanner").hidden = true;
  if (r === "page") ui.alert(T(), "This folder can't be written to, so the release page opened: download SMB4ModManager.exe there.");
  else {
    setBusy(true);
    refresh();
  }
}

// ---------- menus ----------
function openProfileMenu() {
  const m = clear($("profileMenu"));
  m.appendChild(menuBtn("plus", "New profile", newProfile, { disabled: busy }));
  m.appendChild(menuBtn("edit", "Rename profile...", renameProfile, { disabled: busy }));
  m.appendChild(el("div", { cls: "menu-sep" }));
  m.appendChild(menuBtn("trash", "Delete profile", deleteProfile, { danger: true, disabled: busy || (S && S.profiles.length <= 1) }));
  togglePopover(m, $("profileMenuBtn"), false);
}

function openAddMenu() {
  const m = clear($("addMenu"));
  m.appendChild(menuBtn("download", "Get mods...", () => setView("catalog")));
  m.appendChild(el("div", { cls: "menu-sep" }));
  m.appendChild(menuBtn("zip", "Add mod (.zip)...", () => edit(pywebview.api.add_zip()), { disabled: busy }));
  m.appendChild(menuBtn("folder", "Add mod folder...", () => edit(pywebview.api.add_folder()), { disabled: busy }));
  togglePopover(m, $("addMenuBtn"), true);
}

function openMoreMenu() {
  const m = clear($("moreMenu"));
  m.appendChild(menuBtn("check", "Enable all", () => edit(pywebview.api.enable_all()), { disabled: busy }));
  m.appendChild(menuBtn("x", "Disable all", () => edit(pywebview.api.disable_all()), { disabled: busy }));
  m.appendChild(menuBtn("sort", "Reorder mode", () => { reorderMode = !reorderMode; drawRows(); }, { checked: reorderMode, disabled: busy }));
  m.appendChild(el("div", { cls: "menu-sep" }));
  m.appendChild(menuBtn("bolt", "Check compatibility", checkCompat, { disabled: busy }));
  m.appendChild(menuBtn("undo", "Restore originals...", confirmRestore, { disabled: busy }));
  togglePopover(m, $("moreMenuBtn"), true);
}

// ---------- wiring ----------
function wire() {
  const api = pywebview.api;

  // Populate static icons
  for (const elIco of document.querySelectorAll("[data-icon]")) {
    elIco.appendChild(icon(elIco.dataset.icon));
  }
  $("profileCaret").appendChild(icon("chevronDown"));
  $("profileMenuBtn").appendChild(icon("more"));
  $("searchIcon").appendChild(icon("search"));
  $("addMenuBtn").prepend(icon("plus"));
  $("moreMenuBtn").appendChild(icon("more"));
  $("detailToggleBtn").appendChild(icon("panel"));
  $("detailCloseBtn").appendChild(icon("x"));
  $("logClose").appendChild(icon("x"));
  $("applyLaunch").prepend(icon("play"));

  // Nav views
  for (const b of document.querySelectorAll(".nav-item[data-view]")) {
    b.addEventListener("click", () => setView(b.dataset.view));
  }
  $("toolTexture").addEventListener("click", () => call(api.open_tool("SMB4TextureTool", [])));
  $("toolLogo").addEventListener("click", () => call(api.open_tool("SMB4LogoTool", [])));
  $("toolSound").addEventListener("click", () => call(api.open_tool("SMB4SoundTool", [])));
  $("navLog").addEventListener("click", toggleLog);
  $("logClose").addEventListener("click", toggleLog);
  $("logClear").addEventListener("click", () => clear($("logbox")));

  // Header
  $("profile").addEventListener("change", switchProfile);
  $("profileMenuBtn").addEventListener("click", openProfileMenu);
  $("safetyPill").addEventListener("click", openSafetyPopover);
  $("applyLaunch").addEventListener("click", () => job(api.apply(true), "Getting the game ready"));
  $("apply").addEventListener("click", () => job(api.apply(false), "Applying changes"));
  $("cancel").addEventListener("click", () => call(api.cancel()));

  // Update banner
  $("updateGo").addEventListener("click", installUpdate);
  $("updateLater").addEventListener("click", () => { $("updateBanner").hidden = true; });
  $("updateNotes").addEventListener("click", () => call(api.update_notes()));

  // Mods toolbar & detail
  $("search").addEventListener("input", (e) => { query = e.target.value; drawRows(); });
  $("addMenuBtn").addEventListener("click", openAddMenu);
  $("moreMenuBtn").addEventListener("click", openMoreMenu);
  $("detailToggleBtn").addEventListener("click", () => {
    const list = modRows();
    if (!selected && list.length) selected = list[0].id;
    panelOpen = !panelOpen;
    userClosedPanel = !panelOpen;
    syncPanelLayout();
    drawDetail();
  });
  const closePanel = () => { panelOpen = false; userClosedPanel = true; syncPanelLayout(); };
  $("detailCloseBtn").addEventListener("click", closePanel);
  $("detailBackdrop").addEventListener("click", closePanel);

  // Close popovers on outside click / resize
  document.addEventListener("pointerdown", (e) => {
    if (openPop && !openPop.menu.contains(e.target) && !openPop.trigger.contains(e.target)) closePopovers();
  });
  window.addEventListener("resize", () => {
    closePopovers();
    const isNowNarrow = narrow();
    if (isNowNarrow && !wasNarrow && panelOpen && view === "mods") {
      panelOpen = false;
      syncPanelLayout();
    }
    wasNarrow = isNowNarrow;
  });

  // External library change check on focus
  window.addEventListener("focus", async () => { if (!busy && (await call(api.stamp_changed()))) refresh(); });

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (openPop) { e.preventDefault(); closePopovers(); return; }
      if (panelOpen && narrow()) { e.preventDefault(); closePanel(); return; }
    }
    if (document.querySelector(".overlay") || e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
    if (e.ctrlKey && e.key.toLowerCase() === "f" && view === "mods") { e.preventDefault(); $("search").focus(); return; }
    if (view !== "mods" || !S) return;
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown") && selected) {
      e.preventDefault();
      edit(api.move(selected, e.key === "ArrowUp" ? -1 : 1));
    } else if (e.key === " " && selected) {
      e.preventDefault();
      toggle(selected);
    } else if (e.key === "Delete" && selected) {
      removeMod();
    } else if (e.key === "Enter" && selected && e.target.classList.contains("mod-row")) {
      panelOpen = true;
      userClosedPanel = false;
      syncPanelLayout();
      drawDetail();
    } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      const rows = visibleRows();
      const i = rows.findIndex((r) => r.id === selected);
      const j = Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowUp" ? -1 : 1)));
      if (rows[j]) select(rows[j].id, !narrow() && panelOpen);
    }
  });
}

whenApiReady(async () => {
  wire();
  await refresh();
  offerPackMove();
  checkUpdate();
});
