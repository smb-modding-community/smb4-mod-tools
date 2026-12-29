// SMB4 Logo Tool 2.1.0 page. All rules are in Python (smb4logo_api.LogoApi); this draws state() and calls methods.
const $ = (id) => document.getElementById(id);
const PIECE_TABS = [
  { type: "Prop", label: "Props" },
  { type: "Mascot", label: "Mascots" },
  { type: "Shape", label: "Shapes" },
];
const AREA_KEYS = ["colour1", "colour2", "keep"];
const DEFAULT_AREAS = { colour1: "Colour 1", colour2: "Colour 2", keep: "Keep as is" };

let S = null;
let busy = false;
let loadMessage = "";
let startedInitialLoad = false;
const pendingEdits = new Set();

function trackEdit(promise) {
  pendingEdits.add(promise);
  return promise.finally(() => pendingEdits.delete(promise));
}

const T = () => (S && S.title) || "SMB4 Logo Tool";

async function call(promise) {
  return ui.result(promise, T());
}

function areasMap() {
  return (S && S.areas) || DEFAULT_AREAS;
}

// ---------- header, status & controls ----------
async function refresh() {
  const st = await call(pywebview.api.state());
  if (!st) return;
  S = st;
  document.title = st.title;
  $("ver").textContent = "v" + st.version;
  drawHeader();
  drawSummary();
  drawRows();
  setBusy(!!st.busy);
  if (!startedInitialLoad && st.game && st.count === 0 && !st.busy) {
    startedInitialLoad = true;
    startLoad();
  }
}

async function startLoad() {
  loadMessage = "Reading the game's logo pieces...";
  drawPieceCount();
  const r = await call(pywebview.api.load());
  if (r !== undefined) {
    setBusy(true);
    refresh();
  }
}

function drawHeader() {
  const nameInput = $("modName");
  if (document.activeElement !== nameInput) {
    nameInput.value = S.name || "";
  }
  const pathBox = $("gamePath");
  pathBox.textContent = S.game || "NOT FOUND - click Change...";
  pathBox.title = S.game || "";
  pathBox.classList.toggle("missing", !S.game);
  drawPieceCount();
}

function drawPieceCount() {
  const elCount = $("pieceCount");
  if (!S) {
    elCount.textContent = "";
    return;
  }
  if (!S.game) {
    elCount.textContent = "Game not found — click Change...";
  } else if (busy && loadMessage) {
    elCount.textContent = loadMessage;
  } else if (S.count > 0) {
    elCount.textContent = S.count + " pieces you can replace";
  } else if (busy) {
    elCount.textContent = "Reading the game's logo pieces...";
  } else {
    elCount.textContent = "Could not read the game's logo pieces";
  }
}

function drawSummary() {
  const n = S && S.rows ? S.rows.length : 0;
  $("logoSummary").textContent = n === 0 ? "No logos yet" : n + " logo" + (n === 1 ? "" : "s") + " in this mod";
}

function setBusy(on) {
  busy = on;
  document.body.classList.toggle("busy", on);
  if (!on) loadMessage = "";
  const ready = !!(S && S.game && S.count > 0);
  $("changeGameBtn").disabled = on;
  $("addPngsBtn").disabled = on || !ready;
  $("footerAddBtn").disabled = on || !ready;
  $("saveModBtn").disabled = on || !ready;
  $("modName").disabled = on;
  $("mmSwitch").disabled = on;
  for (const b of $("logoList").querySelectorAll("button, input, select")) {
    b.disabled = on;
  }
  drawPieceCount();
}

// ---------- logo cards ----------
function drawRows() {
  const box = clear($("logoList"));
  if (!S) return;
  if (!S.game) {
    box.appendChild(el("div", {
      cls: "empty-state",
      text: "Super Mega Baseball 4 was not found. Click Change... (top right) and pick its folder.",
    }));
  } else if (S.count === 0) {
    box.appendChild(el("div", {
      cls: "empty-state",
      text: busy ? "Reading the game's logo pieces..." : "Could not read the game's logo pieces. Click Change... to pick the game folder.",
    }));
  } else if (!S.rows.length) {
    box.appendChild(el("div", {
      cls: "empty-state",
      text: "No logos yet. Click 'Add logo PNGs...' to choose one or more PNG logos.",
    }));
  } else {
    for (const r of S.rows) {
      box.appendChild(renderCard(r));
    }
  }
  drawSummary();
}

function replaceCard(updated) {
  if (!updated || !S) return;
  const idx = S.rows.findIndex((r) => r.id === updated.id);
  if (idx === -1) {
    refresh();
    return;
  }
  S.rows[idx] = updated;
  const existing = $("logoList").querySelector('.logo-card[data-row-id="' + updated.id + '"]');
  if (existing) {
    existing.replaceWith(renderCard(updated));
  } else {
    drawRows();
  }
  drawSummary();
}

function renderCard(r) {
  const isGame = r.mode === "game";
  const areas = areasMap();

  const previewBox = el("div", { cls: "checker", title: "Preview in 512x512 logo slot" },
    el("img", { src: r.thumb, alt: r.file }));

  const topRow = el("div", { cls: "logo-top" },
    el("span", { cls: "filename", text: r.file }),
    el("span", { cls: "tag", text: isGame ? "Recolourable in game" : "Full colour PNG" }));

  const pieceRow = el("div", { cls: "field-row" },
    el("span", { cls: "field-lbl", text: "Replaces" }),
    el("div", { cls: "piece-pill", title: r.piece.type + ": " + r.piece.label + " (" + r.piece.roles + ")" },
      el("span", { cls: "piece-mini" }, el("img", { src: r.piece.image, alt: "" })),
      el("span", { cls: "piece-name-txt", text: r.piece.type + ": " + r.piece.label })),
    el("button", { cls: "btn sm", text: "Choose piece...", disabled: busy, onclick: () => openPicker(r) }));

  const inputId = "logoName_" + r.id;
  let lastSentLabel = r.label;
  const labelInput = el("input", {
    type: "text",
    id: inputId,
    value: r.label,
    style: { width: "240px" },
    disabled: busy,
    placeholder: r.piece.label,
  });
  const commitLabel = () => {
    const val = labelInput.value;
    if (val === lastSentLabel) return Promise.resolve();
    lastSentLabel = val;
    return trackEdit((async () => {
      const updated = await call(pywebview.api.set_label(r.id, val));
      if (updated && S) {
        const idx = S.rows.findIndex((x) => x.id === updated.id);
        if (idx !== -1) S.rows[idx] = updated;
        lastSentLabel = updated.label;
        if (document.activeElement !== labelInput) labelInput.value = updated.label;
      }
    })());
  };
  labelInput.addEventListener("change", commitLabel);
  labelInput.addEventListener("blur", commitLabel);
  labelInput.addEventListener("keydown", (e) => { if (e.key === "Enter") commitLabel(); });

  const nameRow = el("div", { cls: "field-row" },
    el("label", { cls: "field-lbl", for: inputId, text: "Name in the game" }),
    labelInput);

  const ownBtn = el("button", {
    type: "button",
    cls: !isGame ? "active" : "",
    text: "Keep my logo's colours",
    disabled: busy,
    onclick: () => changeMode(r.id, "own", r.mode),
  });
  const gameBtn = el("button", {
    type: "button",
    cls: isGame ? "active" : "",
    text: "Colour it in the game",
    disabled: busy,
    onclick: () => changeMode(r.id, "game", r.mode),
  });
  const modeRow = el("div", { cls: "field-row" },
    el("span", { cls: "field-lbl", text: "Colours" }),
    el("div", { cls: "seg", role: "group", "aria-label": "Colour mode for " + r.file }, ownBtn, gameBtn));

  const fieldsKids = [topRow, pieceRow, nameRow, modeRow];

  if (isGame) {
    const swatches = el("div", { cls: "swatch-items" },
      (r.colours || []).map((c, idx) => {
        const sel = el("select", {
          "aria-label": "Swatch " + (idx + 1) + " role",
          disabled: busy,
          onchange: async (e) => {
            const updated = await call(pywebview.api.set_area(r.id, idx, e.target.value));
            if (updated) replaceCard(updated);
            else e.target.value = c.area;
          },
        }, AREA_KEYS.map((k) => el("option", { value: k, text: areas[k] || k, selected: c.area === k })));
        return el("div", { cls: "swatch-item" },
          el("span", { cls: "swatch-box", style: { background: c.rgb }, title: c.rgb }),
          sel);
      }));

    const gameBox = el("div", { cls: "game-colours-box" },
      el("div", { cls: "checker", title: "Sample preview: Colour 1 green, Colour 2 gold" },
        r.game_preview ? el("img", { src: r.game_preview, alt: "Game colour preview" }) : null),
      el("div", { cls: "swatch-grid" },
        el("div", { cls: "label", text: "Which of your logo's colours does the game recolour?" }),
        swatches,
        el("div", { cls: "muted game-note", text: r.note || "" })));
    fieldsKids.push(gameBox);
  }

  const removeBtn = el("button", {
    cls: "btn sm ghost danger",
    disabled: busy,
    onclick: () => removeRow(r.id),
  }, icon("trash"), "Remove");

  return el("article", { cls: "logo-card", "data-row-id": String(r.id) },
    previewBox,
    el("div", { cls: "logo-fields" }, fieldsKids),
    removeBtn);
}

async function changeMode(id, nextMode, currentMode) {
  if (nextMode === currentMode || busy) return;
  const updated = await call(pywebview.api.set_mode(id, nextMode));
  if (updated) replaceCard(updated);
}

async function removeRow(id) {
  if (busy) return;
  const ok = await call(pywebview.api.remove(id));
  if (!ok || !S) return;
  S.rows = S.rows.filter((r) => r.id !== id);
  drawRows();
}

// ---------- piece picker modal ----------
async function openPicker(row) {
  if (busy) return;
  const catalog = await call(pywebview.api.pieces());
  if (!catalog) return;

  let activeTab = PIECE_TABS.some((t) => t.type === row.piece.type) ? row.piece.type : "Prop";
  let query = "";
  let closeModal = null;
  let picking = false;

  const hoverBar = el("div", { cls: "hover-bar", text: "Hover or click a piece to see its name and game colour layers." });
  const grid = el("div", { cls: "picker-grid" });
  const searchInput = el("input", {
    type: "text",
    placeholder: "Filter pieces...",
    "aria-label": "Filter pieces",
    oninput: (e) => { query = e.target.value; renderGrid(); },
  });

  const tabSeg = el("div", { cls: "seg", role: "tablist", "aria-label": "Piece categories" });
  const tabBtns = PIECE_TABS.map((t) => {
    const b = el("button", {
      type: "button",
      role: "tab",
      cls: t.type === activeTab ? "active" : "",
      "aria-selected": String(t.type === activeTab),
      text: t.label,
      onclick: () => {
        activeTab = t.type;
        for (const x of tabBtns) {
          const on = x === b;
          x.classList.toggle("active", on);
          x.setAttribute("aria-selected", String(on));
        }
        renderGrid();
      },
    });
    tabSeg.appendChild(b);
    return b;
  });

  function describePiece(p, isCur, isTaken) {
    let txt = p.type + ": " + p.label + " (game colours: " + p.roles + ")";
    if (isCur) txt += " — current piece";
    else if (isTaken) txt += " — Used in this mod";
    return txt;
  }

  function renderGrid() {
    clear(grid);
    const q = query.trim().toLowerCase();
    const curName = row.piece.name.toLowerCase();
    const list = catalog.filter((p) => p.type === activeTab && (!q || p.label.toLowerCase().includes(q)));
    if (!list.length) {
      grid.appendChild(el("div", { cls: "picker-empty", text: "No pieces match that search." }));
      return;
    }
    for (const p of list) {
      const isCur = p.name.toLowerCase() === curName;
      const isTaken = !!p.taken && !isCur;
      const desc = describePiece(p, isCur, isTaken);
      const cell = el("button", {
        type: "button",
        cls: "pick-cell" + (isCur ? " current" : "") + (isTaken ? " taken" : ""),
        title: desc,
        "aria-disabled": isTaken ? "true" : null,
        onmouseenter: () => { hoverBar.textContent = desc; },
        onfocus: () => { hoverBar.textContent = desc; },
        onclick: async () => {
          if (isTaken || picking) return;
          if (isCur) { if (closeModal) closeModal(null); return; }
          picking = true;
          const updated = await call(pywebview.api.set_piece(row.id, p.name));
          picking = false;
          if (updated) {
            if (closeModal) closeModal(updated);
          }
        },
      },
      isTaken ? el("span", { cls: "used-tag", text: "Used" }) : null,
      el("span", { cls: "pick-img-wrap" }, el("img", { src: p.image, alt: "" })),
      el("span", { cls: "name", text: p.label }));
      grid.appendChild(cell);
    }
  }

  renderGrid();

  const body = el("div", { cls: "picker-body" },
    el("div", {
      cls: "muted",
      text: "Click the piece your logo takes the place of. Teams that use it will show your logo while the mod is on, so pick one you don't use. Greyed = already used in this mod.",
    }),
    el("div", { cls: "picker-tabs" },
      tabSeg,
      el("div", { cls: "picker-search" }, icon("search"), searchInput)),
    grid,
    hoverBar);

  const picked = await ui.modal(
    "Pick the piece your logo replaces",
    body,
    [{ text: "Cancel", value: null, cancel: true }],
    {
      width: "min(820px, 94vw)",
      onOpen: (done) => {
        closeModal = done;
        setTimeout(() => searchInput.focus(), 0);
      },
    }
  );
  if (picked) replaceCard(picked);
}

// ---------- top-level actions ----------
async function pickGame() {
  if (busy) return;
  const p = await call(pywebview.api.pick_game());
  if (p) {
    startedInitialLoad = true;
    loadMessage = "Reading the game's logo pieces...";
    setBusy(true);
    refresh();
  }
}

async function addPngs() {
  if (busy) return;
  const r = await call(pywebview.api.add_pngs());
  if (!r || !S) return;
  if (r.rows && r.rows.length) {
    S.rows.push(...r.rows);
    drawRows();
    if (!r.skipped || !r.skipped.length) {
      ui.toast("Added " + r.rows.length + " logo" + (r.rows.length === 1 ? "" : "s") + ".");
    }
  }
  if (r.skipped && r.skipped.length) {
    await ui.alert("Some PNGs could not be added", r.skipped.join("\n"), true);
  }
}

function commitModName() {
  if (!S) return Promise.resolve();
  const val = $("modName").value.trim();
  if (val === (S.name || "")) return Promise.resolve();
  return trackEdit((async () => {
    const ok = await call(pywebview.api.set_name(val));
    if (ok !== undefined) S.name = val;
  })());
}

async function saveMod() {
  if (busy || !S) return;
  await Promise.all([...pendingEdits]);
  const name = $("modName").value.trim() || "My logos";
  const add = $("mmSwitch").classList.contains("on");
  let res = await call(pywebview.api.save(name, add, false));
  if (!res) return;
  if (res.ask === "replace") {
    const yes = await ui.confirm(
      T(),
      "A mod called '" + res.name + "' already exists in:\n" + res.path + "\n\n" +
      (res.old_form ? "It was made with an older version. If a team in the game uses this logo, first open Edit Team Logos with the old mod " +
        "still applied, delete the logo's layer and save. Otherwise that team's logo editor will crash the game after you replace the mod.\n\n" : "") +
      "Replace it?",
      "Replace",
      "Cancel"
    );
    if (!yes) return;
    res = await call(pywebview.api.save(name, add, true));
    if (!res) return;
  }
  const kids = [
    el("div", { text: "Saved '" + res.name + "' to:" }),
    el("div", { cls: "save-path", text: res.folder }),
    el("div", { text: "Shareable zip:" }),
    el("div", { cls: "save-path", text: res.zip }),
  ];
  if (res.added) {
    kids.push(el("div", { text: "Added to SMB4 Mod Manager and turned on. Open the mod manager and click Apply with the game closed." }));
  }
  kids.push(el("div", {
    text: "In the game: a team > Edit Team Logos > Create Layer > Image, then pick " + (res.picks || []).join(", ") + ".",
  }));
  await ui.modal("Mod saved", el("div", { cls: "save-summary" }, kids), [
    { text: "OK", value: true, cls: "primary", cancel: true },
  ]);
}

// ---------- Python events ----------
ui.on("log", (line) => {
  if (!line || String(line).startsWith("---")) return;
  loadMessage = String(line);
  drawPieceCount();
});

ui.on("catalog", (data) => {
  if (S && data && typeof data.count === "number") {
    S.count = data.count;
    drawPieceCount();
  }
});

ui.on("done", () => {
  setBusy(false);
  refresh();
});

ui.on("error", async (msg) => {
  setBusy(false);
  await refresh();
  await ui.alert(T(), msg, true);
});

// ---------- wiring ----------
$("statusIcon").appendChild(icon("shield"));
$("changeGameBtn").prepend(icon("folder"));
$("addPngsBtn").prepend(icon("plus"));
$("footerAddBtn").prepend(icon("plus"));
$("saveModBtn").prepend(icon("check"));

$("changeGameBtn").onclick = pickGame;
$("addPngsBtn").onclick = addPngs;
$("footerAddBtn").onclick = addPngs;
$("saveModBtn").onclick = saveMod;
$("modName").addEventListener("change", commitModName);
$("modName").addEventListener("blur", commitModName);
$("modName").addEventListener("keydown", (e) => { if (e.key === "Enter") commitModName(); });
$("mmSwitch").onclick = function () {
  const on = this.classList.toggle("on");
  this.setAttribute("aria-pressed", String(on));
};

// Closing the window (Python asks: smb4logo_api.close_request): unsaved logos -> ask first.
ui.on("close", async () => {
  if (await ui.confirm(document.title, "Your logos are not saved as a mod. Close anyway and lose them?",
                       "Close without saving", "Keep editing"))
    ui.result(pywebview.api.close_answer("close"));
});

whenApiReady(refresh);
