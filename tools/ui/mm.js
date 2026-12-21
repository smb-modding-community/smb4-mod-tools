// SMB4 Mod Manager 2.0 page. All rules are in Python (smb4mm_api.MmApi); this draws state() and calls methods.
const $ = (id) => document.getElementById(id);
const FILTERS = ["All", "Stadiums", "Uniforms & Logos", "Gameplay", "Packs"];
const CHIP_ICON = { All: "star", Stadiums: "stadium", "Uniforms & Logos": "shirt", Gameplay: "pad", Packs: "image" };
let S = null;              // last state()
let filter = "All", query = "", selected = null, reorderMode = false, busy = false;
const T = () => (S && S.title) || "SMB4 Mod Manager";

async function call(promise) { return ui.result(promise, T()); }

// ---------- drawing ----------
async function refresh() {
  const st = await call(pywebview.api.state());
  if (!st) return;
  S = st;
  document.title = st.title;
  $("ver").textContent = "v" + st.version;
  drawHeader();
  drawStatus();
  drawChips();
  $("checkUpdates").checked = st.check_updates !== false;
  setBusy(!!st.busy);   // Python's flag is the truth: a job that failed fast may have ended before the page heard of it
}

function drawHeader() {
  const sel = clear($("profile"));
  for (const p of S.profiles) sel.appendChild(el("option", { value: p, text: p, selected: p === S.profile }));
  $("gamePath").textContent = S.game || "NOT FOUND - click Change...";
  $("gamePath").title = S.game || "";
  $("gamePath").classList.toggle("missing", !S.game);
}

function drawStatus() {
  const box = $("status");
  box.className = S.banner;
  const head = { looks: "Mods are installed: looks-only, fine for online play",
                 offline: "MODS ARE INSTALLED: play offline only. Click 'Restore Originals' before any online or ranked game.",
                 original: "Game files are original. Gameplay mods are for offline play only; looks-only mods are fine online." }[S.banner];
  clear($("statusIcon")).appendChild(icon(S.banner === "offline" ? "warn" : "okc"));
  $("statusText").textContent = "STATUS: " + head;
  $("applyLaunchText").textContent = S.pending ? "Apply Changes & Launch Game" : "Launch Game";
  const on = S.rows.filter((r) => r.on);
  const packs = on.filter((r) => r.pack).length;
  $("statusSub").textContent = " • " + S.status + " • " + (on.length - packs) + " enabled, " + packs +
    " pack" + (packs === 1 ? "" : "s");
  $("extras").textContent = S.extras.length ? " • Not a game file next to the exe: " + S.extras.join(", ") +
    " (runtime add-on?) - remove it before online play." : "";
}

function drawChips() {
  const box = clear($("chips"));
  for (const f of FILTERS) {
    box.appendChild(el("button", { cls: "chip" + (f === filter ? " active" : ""), onclick: () => { filter = f; drawChips(); drawRows(); } },
      icon(CHIP_ICON[f]), f + " (" + (S.counts[f] || 0) + ")"));
  }
}

function visibleRows() {
  const q = query.toLowerCase();
  return S.rows.filter((r) => (filter === "All" || r.filter === filter) &&
    (!q || [r.name, r.author, r.category, r.id].some((x) => (x || "").toLowerCase().includes(q))));
}

function drawRows() {
  const box = clear($("rows"));
  const n = S.rows.filter((r) => r.on).length;
  $("prioHint").textContent = n ? "#1 (lowest overwrite) ... #" + n + " (highest overwrite)" : "turn mods on to give them an order";
  $("table").classList.toggle("reorder", reorderMode);
  const rows = visibleRows();
  if (!S.game) box.appendChild(el("div", { id: "empty", text: "Super Mega Baseball 4 was not found. Click Change... (top right) and pick its folder." }));
  else if (!rows.length) box.appendChild(el("div", { id: "empty", text: S.rows.length ? "No mods match this filter." : "No mods yet. Click Get Mods... to add released mods." }));
  for (const r of rows) {
    const canDrag = r.on && !r.pack && !busy;
    const row = el("div", { cls: "grid row" + (r.id === selected ? " sel" : "") + (r.overlaps.length && r.on ? " overlap" : "") + (canDrag ? " can-drag" : ""),
                           "data-id": r.id, onclick: () => select(r.id), ondblclick: () => toggle(r.id) },
      el("div", { cls: "grip" + (canDrag ? "" : " none"), title: "Drag to change the order" }, icon("grip")),
      el("div", null, el("button", { cls: "switch" + (r.on ? " on" : ""), title: r.on ? "Turn off" : "Turn on", disabled: busy || r.compat.level === "error",
                                     onclick: (e) => { e.stopPropagation(); toggle(r.id); } })),
      el("div", { cls: "num", text: r.order ?? "" }),
      el("div", { cls: "name" }, el("span", { cls: "t", text: r.name, title: r.name }),
        el("span", { cls: "tags" }, r.parks.slice(0, 2).map((p) => el("span", { cls: "tag", text: p, title: "Changes " + p })))),
      el("div", { text: r.category }),
      el("div", { text: r.version }),
      el("div", { cls: "num", text: r.changes }),
      el("div", { cls: "compat " + r.compat.level, title: compatTitle(r) },
        icon(r.compat.level === "ok" ? "okc" : "warn"), el("span", { text: r.compat.text })));
    const grip = row.firstChild;
    if (canDrag) {
      grip.addEventListener("pointerdown", (e) => startDrag(e, row));
      row.addEventListener("pointerdown", (e) => { if (reorderMode && !e.target.closest(".switch")) startDrag(e, row); });
    }
    box.appendChild(row);
  }
  drawDesc();
}

function compatTitle(r) {
  if (!r.overlaps.length) return r.compat.text;
  return "Changes the same things as:\n" + r.overlaps.map((o) => "• " + o.with + ": " + o.what).join("\n") +
    "\nThe mod lower in the list wins.";
}

function drawDesc() {
  const r = S && S.rows.find((x) => x.id === selected);
  $("desc").textContent = r ? r.name + " " + r.version + (r.author ? " by " + r.author : "") + (r.description ? ": " + r.description : "") : "";
  $("desc").title = $("desc").textContent;
}

function select(id) {
  selected = id;
  for (const row of $("rows").children) row.classList.toggle("sel", row.dataset && row.dataset.id === id);
  drawDesc();
}

function needSelection() {
  if (!selected || !S.rows.some((r) => r.id === selected)) { ui.alert(T(), "Pick a mod in the list first."); return null; }
  return selected;
}

// ---------- drag to reorder ----------
function startDrag(e, row) {
  if (busy || e.button !== 0) return;
  e.preventDefault();
  select(row.dataset.id);
  const box = $("rows");
  row.classList.add("dragging");
  row.setPointerCapture(e.pointerId);
  const movable = () => [...box.children].filter((x) => x.classList.contains("can-drag"));
  const move = (ev) => {
    const others = movable().filter((x) => x !== row);
    let before = null;
    for (const o of others) {
      const b = o.getBoundingClientRect();
      if (ev.clientY < b.top + b.height / 2) { before = o; break; }
    }
    if (before) box.insertBefore(row, before);
    else if (others.length) box.insertBefore(row, others[others.length - 1].nextSibling);
  };
  const up = async () => {
    row.removeEventListener("pointermove", move);
    row.removeEventListener("pointerup", up);
    row.classList.remove("dragging");
    const ids = movable().map((x) => x.dataset.id);
    const before = S.rows.filter((r) => r.on && !r.pack).map((r) => r.id);
    // rows hidden by the filter keep their place after the visible ones (the API puts ids it wasn't sent last)
    const full = ids.concat(before.filter((id) => !ids.includes(id)));
    if (full.join() !== before.join()) await call(pywebview.api.reorder(full));
    refresh();
  };
  row.addEventListener("pointermove", move);
  row.addEventListener("pointerup", up);
}

// ---------- actions ----------
async function toggle(id) { if (!busy && (await call(pywebview.api.toggle(id))) !== undefined) refresh(); }

async function edit(promise) { if ((await call(promise)) !== undefined) refresh(); }

function setBusy(on) {
  busy = on;
  document.body.classList.toggle("busy", on);
  document.body.classList.toggle("showlog", on || document.body.classList.contains("keeplog"));
  for (const b of document.querySelectorAll("header .btn, header select, .toolbar .btn, aside .btn, footer .btn")) {
    if (b.id !== "cancel" && b.id !== "logToggle") b.disabled = on;
  }
  $("cancel").disabled = !on;
  if (S) drawRows();
}

async function job(promise) {
  const r = await call(promise);
  if (r !== undefined) { setBusy(true); refresh(); }   // refresh() turns busy off again if the job already ended
}

function log(line) {
  const box = $("logbox");
  box.appendChild(document.createTextNode(line + "\n"));
  while (box.childNodes.length > 2000) box.removeChild(box.firstChild);
  box.scrollTop = box.scrollHeight;
}

ui.on("log", log);
ui.on("done", (what) => { log("done."); setBusy(false); refresh(); ui.toast(what + ": done."); });
ui.on("cancelled", (msg) => { log(msg); setBusy(false); refresh(); });
ui.on("error", async (msg) => { log("ERROR: " + msg); setBusy(false); refresh(); await ui.alert(T(), msg, true); });
ui.on("close", closeDialog);

async function closeDialog(decision) {
  const api = pywebview.api;
  if (decision === "busy_writing") return ui.alert(T(), "Writing game files - wait until it says done.");
  if (decision === "ask_cancel") {
    if (await ui.confirm(T(), "Still working. Cancel it and close? Nothing has been written to the game yet.", "Cancel and close", "Keep working"))
      call(api.close_answer("cancel"));
    return;
  }
  if (decision === "warn_extras") {
    await ui.alert(T(), "Not a game file next to the game exe: " + S.extras.join(", ") + ". Remove it before playing online.");
    return call(api.close_answer("close"));
  }
  if (decision === "ask_restore") {
    const v = await ui.modal(T(), "Mods are still installed, so the game must be played OFFLINE.\n\nRestore the original files now?\n" +
      "(Your mod list stays as it is; 'Apply Changes' puts them back later.)",
      [{ text: "Stay", value: "stay", cancel: true }, { text: "Close without restoring", value: "close" },
       { text: "Restore and close", value: "restore", cls: "primary" }]);
    if (v === "restore") { const r = await call(api.close_answer("restore")); if (r !== undefined) { setBusy(true); refresh(); } }
    else if (v === "close") call(api.close_answer("close"));
  }
}

async function switchProfile() {
  const want = $("profile").value;
  if (want === S.profile) return;
  if (await ui.confirm(T(), "Switch to " + want + "? This puts your game back to original and installs that profile's mods.", "Switch"))
    job(pywebview.api.profile_use(want));
  else $("profile").value = S.profile;
}

async function newProfile() {
  const name = await ui.prompt(T(), "Name for the new profile:");
  if (!name) return;
  const copy = await ui.modal(T(), "Start with the mods of '" + S.profile + "'?",
    [{ text: "Cancel", value: null, cancel: true }, { text: "No, start empty", value: false }, { text: "Yes, copy them", value: true, cls: "primary" }]);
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
  }
}

async function checkCompat() {
  const r = await call(pywebview.api.check());
  if (!r) return;
  if (!r.issues.length) return ui.alert("Check Compatibility", "No problems found in the " + r.checked + " mod(s) turned on.");
  const body = el("table", { cls: "list" }, el("thead", null, el("tr", null, el("th", { text: "" }), el("th", { text: "Mod" }), el("th", { text: "What" }))),
    el("tbody", null, r.issues.map((i) => el("tr", null,
      el("td", { cls: "compat " + i.level }, icon("warn")), el("td", { text: i.mod }), el("td", { text: i.text })))));
  ui.modal("Check Compatibility", body, [{ text: "Close", value: true, cls: "primary", cancel: true }], { width: "820px" });
}

async function getMods() {
  const msg = el("div", { cls: "muted", text: "Loading the list of released mods..." });
  const tbody = el("tbody");
  const desc = el("div", { cls: "muted", style: { minHeight: "38px", marginTop: "8px" } });
  const body = el("div", null, msg, el("table", { cls: "list", style: { marginTop: "8px" } },
    el("thead", null, el("tr", null, ["Mod", "Version", "In your list", "Type"].map((t) => el("th", { text: t })))), tbody), desc);
  let list = [], pick = null;
  const open = ui.modal("Get Mods", body, [{ text: "Close", value: null, cancel: true }, { text: "Open guide", value: "page" },
                                         { text: "Get", value: "get", cls: "gold" }], { width: "820px" });
  call(pywebview.api.catalog_list()).then((l) => {
    if (!l) { msg.textContent = "Couldn't load the mod list."; return; }
    list = l;
    msg.textContent = "Pick a mod and click Get. It is checked, then added to your list (turned off): turn it on and click Apply Changes.";
    for (const e of l) {
      const tr = el("tr", { onclick: () => { pick = e; for (const x of tbody.children) x.classList.toggle("sel", x === tr);
        desc.textContent = e.name + " " + e.version + (e.author ? " by " + e.author : "") + ": " + e.description + (e.needs ? "  (needs mod manager " + e.needs + ")" : ""); } },
        el("td", { text: e.name }), el("td", { text: e.version }), el("td", { text: e.have }), el("td", { text: e.kind }));
      tbody.appendChild(tr);
    }
  });
  const v = await open;
  if (!pick || !v) return;
  if (v === "page" || pick.kind !== "mod") { if (pick.page) call(pywebview.api.catalog_page(pick.id)); return; }
  job(pywebview.api.catalog_get(pick.id));
}

async function packsDialog() {
  const data = await call(pywebview.api.packs_list());
  if (!data) return;
  const start = data.on.map((p) => p.id);
  let on = data.on.slice(), avail = data.avail.slice(), pick = null;
  const onBox = el("div", { cls: "lst" }), avBox = el("div", { cls: "lst" });
  const line = (p) => {
    const tr = el("div", { cls: "packrow", style: { padding: "6px 8px", cursor: "pointer" } },
      p.preview ? el("img", { src: p.preview, alt: "" }) : el("div", { cls: "noimg" }, icon(p.kind === "sound" ? "speaker" : "image")),
      el("div", null, el("div", { text: p.name, style: { fontWeight: 600 } }), el("div", { cls: "muted", text: (p.kind === "sound" ? "Sound pack" : "Texture pack") + " • " + (p.author ? "by " + p.author + " • " : "") + (p.description || "") })));
    tr.addEventListener("click", () => { pick = p.id; draw(); });
    tr.addEventListener("dblclick", () => { pick = p.id; (on.some((x) => x.id === p.id) ? off : turnOn)(); });
    if (p.id === pick) tr.style.background = "rgba(41,182,246,.2)";
    return tr;
  };
  const draw = () => {
    clear(onBox); clear(avBox);
    on.forEach((p) => onBox.appendChild(line(p)));
    avail.forEach((p) => avBox.appendChild(line(p)));
    if (!on.length) onBox.appendChild(el("div", { cls: "muted", style: { padding: "10px" }, text: "No packs turned on." }));
    if (!avail.length) avBox.appendChild(el("div", { cls: "muted", style: { padding: "10px" }, text: "Put texture or sound pack .zip files in your pack folder." }));
  };
  const turnOn = () => { const i = avail.findIndex((p) => p.id === pick); if (i >= 0) { on.unshift(avail[i]); avail.splice(i, 1); draw(); } };
  const off = () => { const i = on.findIndex((p) => p.id === pick); if (i >= 0) { const [p] = on.splice(i, 1); if (p.file) avail.push(p); draw(); } };
  const mv = (d) => { const i = on.findIndex((p) => p.id === pick); const j = i + d; if (i >= 0 && j >= 0 && j < on.length) { [on[i], on[j]] = [on[j], on[i]]; draw(); } };
  const reload = async () => { const d = await call(pywebview.api.packs_list()); if (d) { const ids = on.map((p) => p.id);
    on = ids.map((id) => d.on.concat(d.avail).find((p) => p.id === id)).filter(Boolean); avail = d.on.concat(d.avail).filter((p) => !ids.includes(p.id)); draw(); } };
  const addZip = async () => {
    let r = await call(pywebview.api.packs_add_zip());
    if (r && r.exists && await ui.confirm(T(), r.exists + " is already in your pack folder. Replace it?", "Replace"))
      r = await call(pywebview.api.packs_add_zip(r.path, true));
    reload();
  };
  const side = el("div", { cls: "side" },
    el("button", { cls: "btn", text: "← Turn on", onclick: turnOn }), el("button", { cls: "btn", text: "Turn off →", onclick: off }),
    el("button", { cls: "btn", text: "Up", onclick: () => mv(-1) }), el("button", { cls: "btn", text: "Down", onclick: () => mv(1) }),
    el("button", { cls: "btn", text: "Edit...", onclick: () => pick ? call(pywebview.api.packs_edit(pick)) : ui.alert(T(), "Pick a pack first, then click Edit...") }));
  const body = el("div", null,
    el("div", { text: "Put texture or sound pack .zip files in your pack folder; they show up here. Where two packs change the same picture or sound, the one higher in 'Turned on' wins." }),
    el("div", { cls: "muted", style: { margin: "4px 0 10px" }, text: "Pack folder: " + data.folder }),
    el("div", { cls: "packcols" }, el("div", null, el("div", { cls: "label", text: "Turned on (top wins)" }), onBox), side,
      el("div", null, el("div", { cls: "label", text: "Available" }), avBox)),
    el("div", { style: { display: "flex", gap: "8px", marginTop: "10px" } },
      el("button", { cls: "btn", text: "Add pack (.zip)...", onclick: addZip }),
      el("button", { cls: "btn", text: "Open pack folder", onclick: () => call(pywebview.api.packs_open_folder()) }),
      el("button", { cls: "btn", text: "Refresh", onclick: reload })),
    data.skipped.length ? el("div", { cls: "muted", style: { marginTop: "8px" }, text: "Not listed: " + data.skipped.join("; ") }) : null);
  draw();
  let v = await ui.modal("Packs", body, [{ text: "Cancel", value: "cancel", cancel: true }, { text: "Done", value: "done", cls: "primary" }], { width: "980px" });
  const ids = on.map((p) => p.id);
  if (v === "cancel" && ids.join() !== start.join())
    v = (await ui.confirm(T(), "Keep your pack changes?", "Keep", "Discard")) ? "done" : "cancel";
  if (v !== "done") return;
  const changed = await call(pywebview.api.packs_set(ids));
  await refresh();
  if (changed && await ui.confirm(T(), "Packs changed. Apply changes now?\n(Close the game first.)", "Apply now", "Later"))
    job(pywebview.api.apply(false));
}

async function offerPackMove() {
  const o = await call(pywebview.api.pack_move_offer());
  if (!o) return;
  const yes = await ui.confirm(T(), "Texture packs now have their own folder:\n" + o.folder + "\n\nCopy your " + o.names.length +
    " texture pack(s) there?\n" + o.names.slice(0, 12).map((n) => "  - " + n).join("\n") + (o.names.length > 12 ? "\n  ..." : "") +
    "\n\nYour files in SMB4 Mods stay where they are.", "Copy them", "No");
  await call(pywebview.api.pack_move_accept(yes));
  refresh();
}

// ---------- updates: a banner when the repo's Latest release is newer (checked once at start) ----------
async function checkUpdate() {
  const u = await call(pywebview.api.update_check());
  if (!u) return;
  $("updateText").textContent = "";
  $("updateText").append(el("b", { text: "Version " + u.version + " is out." }),
    u.can_install ? "" : " Get it from the release page.");
  $("updateGo").hidden = !u.can_install;
  $("update").hidden = false;
}

async function installUpdate() {
  if (!await ui.confirm(T(), "Download the new version, check it, and restart the mod manager?\n(Your mods and settings stay as they are.)", "Update")) return;
  const r = await call(pywebview.api.update_install());
  if (r === undefined) return;
  $("update").hidden = true;
  if (r === "page") ui.alert(T(), "This folder can't be written to, so the release page opened: download SMB4ModManager.exe there.");
  else { setBusy(true); refresh(); }   // the job's log shows the download; the program restarts when it is done
}

// ---------- wiring ----------
function wire() {
  const api = pywebview.api;
  const btn = (id, ic, fn) => { const b = $(id); if (ic) b.prepend(icon(ic)); b.addEventListener("click", fn); };
  btn("pNew", "plus", newProfile);
  btn("pRename", "edit", renameProfile);
  btn("pDelete", "trash", deleteProfile);
  btn("pickGame", "folder", () => edit(api.pick_game()));
  $("profile").addEventListener("change", switchProfile);
  $("search").parentNode.prepend(icon("search"));
  $("search").addEventListener("input", (e) => { query = e.target.value; drawRows(); });
  btn("enableAll", "check", () => edit(api.enable_all()));
  btn("disableAll", "x", () => edit(api.disable_all()));
  btn("checkCompat", "bolt", checkCompat);
  btn("reorderMode", "sort", () => { reorderMode = !reorderMode; $("reorderMode").classList.toggle("on", reorderMode); drawRows(); });
  btn("getMods", "star", getMods);
  btn("addZip", "plus", () => edit(api.add_zip()));
  btn("addFolder", "folder", () => edit(api.add_folder()));
  btn("moveUp", "up", () => { const id = needSelection(); if (id) edit(api.move(id, -1)); });
  btn("moveDown", "down", () => { const id = needSelection(); if (id) edit(api.move(id, 1)); });
  btn("packs", "image", packsDialog);
  btn("makePack", "brush", () => call(api.open_tool("SMB4TextureTool", [])));
  btn("makeLogo", "palette", () => call(api.open_tool("SMB4LogoTool", [])));
  btn("makeSound", "speaker", () => call(api.open_tool("SMB4SoundTool", [])));
  btn("toggle", "power", () => { const id = needSelection(); if (id) toggle(id); });
  btn("remove", "trash", removeMod);
  btn("applyLaunch", "play", () => job(api.apply(true)));
  btn("apply", "check", () => job(api.apply(false)));
  btn("restore", "undo", async () => { if (await ui.confirm(T(), "Put every original game file back? Your mod list stays as it is.", "Restore")) job(api.restore()); });
  btn("shortcut", "link", async () => { const lnk = await call(api.make_shortcut());
    if (lnk) ui.alert(T(), "Made 'Restore SMB4 originals' on your desktop. Double-click it before playing online: it puts every original file back without opening this window."); });
  btn("cancel", "x", () => call(api.cancel()));
  btn("logToggle", "log", () => { document.body.classList.toggle("keeplog"); document.body.classList.toggle("showlog", document.body.classList.contains("keeplog") || busy); });
  $("ruleIcon").appendChild(icon("warn"));
  $("checkUpdates").addEventListener("change", (e) => call(api.update_setting(e.target.checked)));
  btn("updateGo", "down", installUpdate);
  btn("updateLater", null, () => { $("update").hidden = true; });
  btn("updateNotes", null, () => call(api.update_notes()));
  window.addEventListener("focus", async () => { if (!busy && (await call(api.stamp_changed()))) refresh(); });
  document.addEventListener("keydown", (e) => {
    if (document.querySelector(".overlay") || e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
    if (e.key === " " && selected) { e.preventDefault(); toggle(selected); }
    else if (e.key === "Delete" && selected) removeMod();
    else if ((e.key === "ArrowUp" || e.key === "ArrowDown") && S) {
      e.preventDefault();
      const rows = visibleRows(), i = rows.findIndex((r) => r.id === selected);
      const j = Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowUp" ? -1 : 1)));
      if (rows[j]) select(rows[j].id);
    } else if (e.ctrlKey && e.key.toLowerCase() === "f") { e.preventDefault(); $("search").focus(); }
  });
}

whenApiReady(async () => {
  wire();
  await refresh();
  offerPackMove();
  checkUpdate();
});
