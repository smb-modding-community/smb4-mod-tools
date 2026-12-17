// SMB4 Texture Tool 2.1.0 page logic. All rules and file I/O are in Python (smb4texture_api.TextureApi);
// this draws state(), handles canvas panels/boxes, open-piece tabs, and calls pywebview.api methods.
// Text from packs, pieces, file names and Python messages is only ever set as textContent (never markup).
(function () {
  const $ = (id) => document.getElementById(id);

  const LOCAL_ICONS = {
    grid: ["M3 3h18v18H3z", "M9 3v18", "M15 3v18", "M3 9h18", "M3 15h18"],
  };

  function makeIcon(name, cls) {
    if (typeof ICONS !== "undefined" && ICONS[name]) return icon(name, cls);   // ICONS is a global const, not window.ICONS
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", "icon" + (cls ? " " + cls : ""));
    for (const d of LOCAL_ICONS[name] || []) {
      const p = document.createElementNS(ns, "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    }
    return svg;
  }

  const FIT_HELP = {
    fit: "Whole picture stays visible inside the box.",
    fill: "Fills the whole box and crops edges if needed.",
    stretch: "Stretches picture to match exact box shape.",
  };

  const ZONE_HEX = { red: "#ff0000", green: "#00c000", blue: "#0000ff" };
  const ZONE_NAME = { red: "Red", green: "Green", blue: "Blue" };

  let S = null;                   // last state()
  let busy = false;
  let parkPieces = [];            // [{key, label, group, editable, modified, width, height}]
  let piecesPark = null;          // park id matching parkPieces
  let gearGroups = [];            // [{title, items:[{key, label, fixed, modified}]}]
  let thumbs = {};                // key -> data URL
  const thumbImgs = new Map();    // key -> <img> element currently in DOM
  let openTabs = [];              // [{key, label, modified}]
  let currentPiece = null;        // active piece/gear object from Python
  let selectedPanel = null;       // {label, box, visible}
  let selectedBox = null;         // [x, y, w, h] in picture pixels
  let fitMode = "fit";
  let hintOn = false;
  let zoomMode = "fit";           // "fit" | "manual"
  let zoom = 1;
  let watchedKeys = {};           // key -> work file path
  let pendingSelectKey = null;
  let needGearList = false;
  let searchQuery = "";
  let infoTimer = null;
  let dragState = null;
  let view = "flat";              // "flat" | "3d" (stadium pieces)
  let p3d = null;                 // last 'park3d' event: {park, state, done, total, message, unused: Set}
  let outline3d = null;           // park whose grey outline the 3D view holds
  let shown3d = null;             // "park|key" of the piece the 3D view holds
  let token3d = 0;                // newest sync3d call (older answers are dropped)
  let mounted3d = false;
  const UNUSED_3D = "This picture isn't used anywhere in this park, so changing it probably won't show in the game.";

  const T = () => (S && S.title) || "SMB4 Texture Tool";
  async function call(promise) { return ui.result(promise, T()); }

  function log(line) {
    const box = $("logbox");
    box.appendChild(document.createTextNode(line + "\n"));
    while (box.childNodes.length > 2000) box.removeChild(box.firstChild);
    box.scrollTop = box.scrollHeight;
  }

  // ---------- state & busy ----------
  async function refresh(initial) {
    const st = await call(pywebview.api.state());
    if (!st) return;
    S = st;
    document.title = st.title || "SMB4 Texture Tool";
    $("ver").textContent = "v" + st.version;
    syncChangedFromState();
    renderAll();
    setBusy(!!st.busy || !!st.saving);
    if (initial) {
      if (S.mode === "stadium" && S.park && S.game && piecesPark !== S.park && !S.busy) {
        if (S.current) pendingSelectKey = S.current;
        await loadPark(S.park, S.advanced, true);
      } else if (S.mode === "equipment" && S.game && !gearGroups.length && !S.busy) {
        if (S.current) pendingSelectKey = S.current;
        await loadGear();
      }
    }
  }

  function syncChangedFromState() {
    if (!S) return;
    const changed = new Set(S.changed || []);
    for (const p of parkPieces) p.modified = changed.has(p.key);
    for (const g of gearGroups) {
      for (const it of g.items) it.modified = changed.has(it.key);
    }
    for (const t of openTabs) t.modified = changed.has(t.key);
    if (currentPiece) {
      currentPiece.modified = changed.has(currentPiece.key);
      currentPiece.edited = changed.size;
    }
  }

  function setBusy(on) {
    busy = !!on;
    document.body.classList.toggle("busy", busy);
    const saving = !!(S && S.saving);
    // Disable buttons that start jobs while busy or saving
    $("tabStadium").disabled = busy || saving;
    $("tabEquipment").disabled = busy || saving;
    $("openPackBtn").disabled = busy || saving;
    $("pickGame").disabled = busy || saving;
    $("parkSelect").disabled = busy || saving || !S || !S.game;
    $("advSwitch").disabled = busy || saving || !S || !S.game;
    $("savePackBtn").disabled = busy || saving || !S || !S.mode;
    $("saveAddBtn").disabled = busy || saving || !S || !S.mode;
    $("startStadium").disabled = busy || saving;
    $("startEquipment").disabled = busy || saving;
    $("startOpen").disabled = busy || saving || !S || !S.game;
    updateActionButtons();
  }

  // ---------- rendering ----------
  function renderAll() {
    renderHeader();
    renderStatus();
    renderLeft();
    renderTabs();
    renderCenter();
    renderRight();
    renderFooter();
  }

  function renderHeader() {
    if (!S) return;
    $("tabStadium").classList.toggle("active", S.mode === "stadium");
    $("tabStadium").setAttribute("aria-selected", String(S.mode === "stadium"));
    $("tabEquipment").classList.toggle("active", S.mode === "equipment");
    $("tabEquipment").setAttribute("aria-selected", String(S.mode === "equipment"));

    const pill = $("editingPill");
    if (S.opened) {
      pill.textContent = "Editing v" + S.opened.version;
      pill.title = "Saving replaces " + S.opened.file + " and bumps its version";
      pill.classList.remove("hidden");
    } else {
      pill.classList.add("hidden");
    }

    $("gamePath").textContent = S.game || "NOT FOUND - click Change...";
    $("gamePath").title = S.game || "";
    $("gamePath").classList.toggle("missing", !S.game);
  }

  function renderStatus() {
    if (!S) return;
    let sub = "Texture packs only change looks — fine for online play.";
    if (!S.game) {
      sub = "Super Mega Baseball 4 was not found. Click Change... (top right) and pick its folder.";
    } else if (S.mode === "stadium") {
      sub = currentPiece
        ? (currentPiece.panels && currentPiece.panels.length
            ? "Click a wall panel or drag a box, then click 'Put a Picture Here...'."
            : "Drag a box where your picture goes, or edit the whole piece in your photo editor.")
        : "Pick a park on the left, then choose a piece to change.";
    } else if (S.mode === "equipment") {
      sub = currentPiece && currentPiece.fixed
        ? "Ball uses fixed colours: what you paint in your photo editor is what you get."
        : "Paint red, green, or blue zones in your photo editor; unpainted parts keep the game's colours.";
    }
    $("statusText").textContent = sub;

    const count = (S.changed || []).length;
    $("changedSummary").textContent = count
      ? count + " piece" + (count === 1 ? "" : "s") + " changed in this pack"
      : "No pieces changed yet";
  }

  function renderLeft() {
    if (!S) return;
    const mode = S.mode;
    $("leftHeaderStadium").classList.toggle("hidden", mode !== "stadium");
    $("leftHeaderGear").classList.toggle("hidden", mode !== "equipment");
    $("leftHeaderEmpty").classList.toggle("hidden", mode !== null);
    $("stadiumList").classList.toggle("hidden", mode !== "stadium");
    $("gearList").classList.toggle("hidden", mode !== "equipment");
    $("leftEmpty").classList.toggle("hidden", mode !== null);

    if (mode === null) {
      $("leftEmpty").textContent = S.game
        ? "Pick Stadium Pack or Equipment Pack to browse pieces."
        : "Pick your Super Mega Baseball 4 game folder first (top right).";
      return;
    }

    if (mode === "stadium") {
      renderParkSelect();
      renderStadiumList();
    } else if (mode === "equipment") {
      renderGearList();
    }
  }

  function renderParkSelect() {
    const sel = clear($("parkSelect"));
    if (!S.park) {
      sel.appendChild(el("option", { value: "", text: "Pick a park...", selected: true }));
    }
    for (const p of S.parks || []) {
      sel.appendChild(el("option", { value: p.id, text: p.name, selected: p.id === S.park }));
    }
    const adv = !!S.advanced;
    $("advSwitch").classList.toggle("on", adv);
    $("advSwitch").setAttribute("aria-pressed", String(adv));
  }

  function renderStadiumList() {
    const box = clear($("stadiumList"));
    thumbImgs.clear();
    if (!S.game) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "Game folder not found. Click Change... above." }));
      return;
    }
    if (!S.park) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "Pick a park above to load its pieces." }));
      return;
    }
    if (!parkPieces.length) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "Loading park pieces..." }));
      return;
    }

    const q = searchQuery.trim().toLowerCase();
    const filtered = parkPieces.filter((p) =>
      !q || p.label.toLowerCase().includes(q) || p.group.toLowerCase().includes(q));
    if (!filtered.length) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "No pieces match '" + searchQuery + "'." }));
      return;
    }

    const groups = new Map();
    for (const p of filtered) {
      if (!groups.has(p.group)) groups.set(p.group, []);
      groups.get(p.group).push(p);
    }

    for (const [grp, items] of groups.entries()) {
      box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: grp }), el("span", { text: String(items.length) })));
      for (const p of items) {
        const thumbBox = el("div", { cls: "piece-thumb" });
        if (thumbs[p.key]) {
          const img = el("img", { src: thumbs[p.key], alt: "" });
          thumbImgs.set(p.key, img);
          thumbBox.appendChild(img);
        } else {
          const img = el("img", { alt: "", style: { display: "none" } });
          thumbImgs.set(p.key, img);
          thumbBox.appendChild(img);
          thumbBox.appendChild(el("span", { text: p.editable ? "..." : "N/A" }));
        }

        const isSel = currentPiece && currentPiece.key === p.key;
        const unused = isUnused(p.key);
        const row = el("button", {
          type: "button",
          cls: "piece-row" + (isSel ? " sel" : "") + (p.editable ? "" : " disabled") + (unused ? " unused" : ""),
          title: p.editable ? p.label : p.label + " (not editable yet)",
          onclick: () => {
            if (!p.editable) {
              ui.toast(p.label + ": not editable yet (the tool can't write this kind of picture).");
              return;
            }
            selectPiece(p.key);
          },
        },
          thumbBox,
          el("div", { cls: "piece-meta" },
            el("div", { cls: "piece-title", text: p.label }),
            el("div", { cls: "piece-sub", text: p.editable ? (p.colour ? "Colour" : p.width + " × " + p.height) + (unused ? " · Not used here" : "")
              : "Not editable yet" })),
          p.modified ? el("span", { cls: "badge-mod", text: "Modified" }) : null
        );
        box.appendChild(row);
      }
    }
  }

  function renderGearList() {
    const box = clear($("gearList"));
    thumbImgs.clear();
    if (!S.game) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "Game folder not found. Click Change... above." }));
      return;
    }
    if (!gearGroups.length) {
      box.appendChild(el("div", { cls: "muted", style: { padding: "12px 6px", fontSize: "12px" },
        text: "Loading equipment pieces..." }));
      return;
    }

    for (const grp of gearGroups) {
      box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: grp.title })));
      const grid = el("div", { cls: "gear-grid" });
      for (const it of grp.items) {
        const thumbBox = el("div", { cls: "thumb" });
        const img = el("img", { alt: "" });
        if (thumbs[it.key]) {
          img.src = thumbs[it.key];
        } else {
          img.style.display = "none";
        }
        thumbImgs.set(it.key, img);
        thumbBox.appendChild(img);

        const isSel = currentPiece && currentPiece.key === it.key;
        const tile = el("button", {
          type: "button",
          cls: "gear-tile" + (isSel ? " sel" : ""),
          title: it.label,
          onclick: () => selectGear(it.key),
        },
          it.modified ? el("span", { cls: "dot", title: "Changed" }) : null,
          thumbBox,
          el("span", { cls: "glabel", text: it.label })
        );
        grid.appendChild(tile);
      }
      box.appendChild(grid);
    }
  }

  function renderTabs() {
    const bar = clear($("sheetTabs"));
    if (!S || !S.mode || !openTabs.length) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    for (const t of openTabs) {
      const isActive = currentPiece && currentPiece.key === t.key;
      const tab = el("div", { cls: "sheet-tab" + (isActive ? " active" : ""), role: "tab", "aria-selected": String(!!isActive) },
        el("button", {
          type: "button",
          cls: "tab-btn",
          onclick: () => {
            if (currentPiece && currentPiece.key === t.key) return;
            if (S.mode === "equipment") selectGear(t.key);
            else selectPiece(t.key);
          },
        },
          t.modified ? el("span", { cls: "mod-dot", title: "Changed" }) : null,
          el("span", { text: t.label })
        ),
        el("button", {
          type: "button",
          cls: "close-x",
          title: "Close tab",
          "aria-label": "Close " + t.label + " tab",
          text: "×",
          onclick: (e) => {
            e.stopPropagation();
            closeTab(t.key);
          },
        })
      );
      bar.appendChild(tab);
    }
  }

  function renderCenter() {
    const hasPiece = !!currentPiece;
    $("canvasBar").classList.toggle("hidden", !hasPiece);
    $("texFrame").classList.toggle("hidden", !hasPiece);
    $("canvasHint").classList.toggle("hidden", !hasPiece);
    $("stageEmpty").classList.toggle("hidden", hasPiece);
    // score bug & jumbotron: no 3D; its pieces get a Preview of the whole screen instead (smb4/guipreview.py)
    const hud = hasPiece && S.mode === "stadium" && S.park === "StadiumShared";
    const isPrev = hud && !!currentPiece.preview && view === "3d";
    const is3d = (hasPiece && S.mode === "stadium" && view === "3d" && !hud) || isPrev;
    $("viewTabs").classList.toggle("hidden", !hasPiece || S.mode !== "stadium" || (hud && !currentPiece.preview));
    $("view3d").textContent = hud ? "Preview" : "3D";
    $("viewFlat").classList.toggle("active", !is3d);
    $("view3d").classList.toggle("active", is3d);
    $("stage3d").classList.toggle("hidden", !is3d || isPrev);
    $("stagePrev").classList.toggle("hidden", !isPrev);
    $("hint3d").classList.toggle("hidden", !is3d || isPrev);
    for (const id of ["zoomFit", "zoom100", "zoomIn", "zoomOut", "zoomPct", "selectionPill"]) $(id).style.display = is3d ? "none" : "";
    if (is3d) {
      $("texFrame").classList.add("hidden");
      $("canvasHint").classList.add("hidden");
      $("canvasStage").style.overflow = "hidden";
    } else {
      $("canvasStage").style.overflow = "";
    }

    if (!hasPiece) {
      const showStart = !S || S.mode === null;
      $("startCards").classList.toggle("hidden", !showStart);
      if (!S || !S.game) {
        $("stageEmptyTitle").textContent = "Game folder not found";
        $("stageEmptySub").textContent = "Click 'Change...' (top right) and pick your Super Mega Baseball 4 folder to read parks and gear.";
      } else if (S.mode === null) {
        $("stageEmptyTitle").textContent = "What do you want to make?";
        $("stageEmptySub").textContent = "Pick a kind of texture pack or open a saved pack (.zip) to edit.";
      } else if (S.mode === "stadium") {
        $("stageEmptyTitle").textContent = S.park ? "Pick a piece on the left" : "Pick a park on the left";
        $("stageEmptySub").textContent = S.park
          ? "Click any editable piece in the list to view it and place pictures."
          : "Choose which stadium you want to reskin from the Park dropdown.";
      } else {
        $("stageEmptyTitle").textContent = "Pick a piece of gear";
        $("stageEmptySub").textContent = "Click any piece on the left to see its colour zones and open it in your photo editor.";
      }
      return;
    }

    $("canvasTitle").textContent = currentPiece.label;
    const isSt = S.mode === "stadium";
    $("texFrame").classList.toggle("gear-mode", !isSt);
    $("texImg").src = currentPiece.image;

    // Equipment zone hint overlay
    const showHint = !isSt && !currentPiece.fixed && hintOn && !!currentPiece.hint;
    $("hintImg").classList.toggle("hidden", !showHint);
    if (showHint) $("hintImg").src = currentPiece.hint;

    // Stadium panels + custom box
    $("panelOverlay").classList.toggle("hidden", !isSt);
    if (isSt) {
      renderPanels();
      renderCustomBox();
      $("selectionPill").classList.remove("hidden");
      if (selectedPanel) $("selectionPill").textContent = "Panel " + selectedPanel.label + " chosen";
      else if (selectedBox) $("selectionPill").textContent = "Box: " + selectedBox[2] + " × " + selectedBox[3] + " px";
      else $("selectionPill").textContent = "No box chosen";
      $("canvasHintText").textContent = currentPiece.panels && currentPiece.panels.length
        ? "Click any dashed panel to snap, or drag anywhere to draw a custom box."
        : "Drag anywhere on the picture to draw a box for your picture.";
    } else {
      $("customBox").classList.add("hidden");
      $("selectionPill").classList.remove("hidden");
      $("selectionPill").textContent = currentPiece.fixed ? "Fixed colours" : "Zone paint";
      $("canvasHintText").textContent = currentPiece.fixed
        ? "Fixed colours: what you paint in your photo editor is what you get."
        : "Paint red, green, or blue zones in your photo editor.";
    }

    if (isPrev) {
      syncPreview();
      return;
    }
    if (is3d) {
      $("canvasTitle").textContent = currentPiece.label;
      sync3d();
      return;
    }
    applyZoom();
  }

  // ---------- score bug preview ----------
  let tokenPrev = 0;
  async function syncPreview() {
    const key = currentPiece && currentPiece.key, my = ++tokenPrev;
    if (!key) return;
    const r = await call(pywebview.api.preview(key));
    if (my !== tokenPrev || !r) return;
    $("prevImg").src = r.image;
    $("prevNote").textContent = r.scene + ", with your changes. Names, numbers, players and logos are samples: " +
      "the game fills those in while you play.";
  }

  // ---------- 3D view ----------
  function isUnused(key) {
    return !!(p3d && p3d.state === "ready" && S && p3d.park === S.park && p3d.unused.has(key));
  }

  function msg3d(text) {
    $("msg3d").textContent = text || "";
    $("msg3d").classList.toggle("hidden", !text);
  }

  async function buffers(obj, kinds) {
    const out = {};
    for (const [name, Kind] of Object.entries(kinds)) {
      const r = await fetch("data:application/octet-stream;base64," + obj[name]);
      out[name] = new Kind(await r.arrayBuffer());
    }
    return out;
  }

  async function sync3d() {
    if (!currentPiece || !S || S.mode !== "stadium" || view !== "3d" || S.park === "StadiumShared") return;
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    const park = S.park, key = currentPiece.key, my = ++token3d;
    if (!p3d || p3d.park !== park) {
      msg3d("Reading the park in 3D...");
      await call(pywebview.api.park3d_start());
      return;                                          // the 'park3d' events call sync3d again
    }
    if (p3d.state === "error") { msg3d("The 3D view could not be made: " + p3d.message); return; }
    if (p3d.state !== "ready") {
      msg3d("Reading the park in 3D (the first time takes some seconds)... " +
        (p3d.total ? Math.round(100 * p3d.done / p3d.total) + "%" : ""));
      return;
    }
    if (outline3d !== park) {
      const o = await call(pywebview.api.park3d_outline());
      if (!o || my !== token3d) return;
      const b = await buffers(o, { pos: Float32Array, tri: Uint32Array });
      if (my !== token3d) return;
      View3D.setOutline(b.pos, b.tri);
      outline3d = park;
    }
    if (shown3d !== park + "|" + key) {
      const pc = await call(pywebview.api.piece3d(key));
      if (!pc || my !== token3d) return;
      const list = [];
      for (const pl of pc.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      if (my !== token3d) return;
      shown3d = park + "|" + key;
      if (pc.unused) { View3D.clearPiece(); msg3d(UNUSED_3D); return; }
      msg3d("");
      View3D.setPiece(list, currentPiece.image);
      return;
    }
    View3D.setImage(currentPiece.image);              // live: the picture changed, the shapes did not
  }

  function placeText(i, n) {
    $("places3d").textContent = !n ? "" : i >= 0 ? "Place " + (i + 1) + " of " + n
      : (n === 1 ? "1 place uses this picture" : n + " places use this picture");
    $("prev3d").disabled = $("next3d").disabled = n < 2;
  }

  function renderPanels() {
    const ov = clear($("panelOverlay"));
    if (!currentPiece || !currentPiece.panels || !currentPiece.panels.length) return;
    const W = currentPiece.width || 1;
    const H = currentPiece.height || 1;
    for (const p of currentPiece.panels) {
      const [bx, by, bw, bh] = p.box;
      const posStyle = {
        left: (bx / W * 100) + "%",
        top: (by / H * 100) + "%",
        width: (bw / W * 100) + "%",
        height: (bh / H * 100) + "%",
      };
      if (!p.visible) {
        const hiddenDiv = el("div", {
          cls: "panel-hidden",
          style: posStyle,
          title: "Not seen in the game",
          text: (bh * zoom >= 22) ? "Not seen in the game" : "",
        });
        ov.appendChild(hiddenDiv);
      } else {
        const isActive = selectedPanel && selectedPanel.label === p.label;
        const panelDiv = el("div", {
          cls: "wall-panel" + (isActive ? " active" : ""),
          style: posStyle,
          title: "Click to select panel " + p.label,
        }, el("span", { cls: "plabel", text: p.label }));
        ov.appendChild(panelDiv);
      }
    }
  }

  function renderCustomBox() {
    const boxEl = $("customBox");
    if (!currentPiece || !selectedBox || selectedPanel) {
      boxEl.classList.add("hidden");
      return;
    }
    const W = currentPiece.width || 1;
    const H = currentPiece.height || 1;
    const [bx, by, bw, bh] = selectedBox;
    boxEl.style.left = (bx / W * 100) + "%";
    boxEl.style.top = (by / H * 100) + "%";
    boxEl.style.width = (bw / W * 100) + "%";
    boxEl.style.height = (bh / H * 100) + "%";
    boxEl.classList.remove("hidden");
  }

  function applyZoom() {
    if (!currentPiece) return;
    const W = currentPiece.width || 512;
    const H = currentPiece.height || 512;
    if (zoomMode === "fit") {
      const stage = $("canvasStage");
      const availW = Math.max(120, stage.clientWidth - 32);
      const availH = Math.max(120, stage.clientHeight - 32);
      zoom = Math.max(0.05, Math.min(availW / W, availH / H, 4));
    }
    $("texFrame").style.width = Math.max(1, Math.round(W * zoom)) + "px";
    $("texFrame").style.height = Math.max(1, Math.round(H * zoom)) + "px";
    $("zoomPct").textContent = Math.round(zoom * 100) + "%";
    if (S && S.mode === "stadium") renderPanels();
  }

  function renderRight() {
    if (!S) return;
    const hasPiece = !!currentPiece;
    const isSt = S.mode === "stadium" && hasPiece;
    const isEq = S.mode === "equipment" && hasPiece;

    $("emptyActions").classList.toggle("hidden", hasPiece);
    $("stadiumActions").classList.toggle("hidden", !isSt);
    $("gearActions").classList.toggle("hidden", !isEq);

    if (!hasPiece) {
      $("rightTitle").textContent = "Actions";
      $("emptyActionsText").textContent = !S.game
        ? "Pick your Super Mega Baseball 4 folder first (top right)."
        : (S.mode === null
            ? "Choose Stadium Pack or Equipment Pack to start."
            : "Pick a piece on the left to view it and make changes.");
      return;
    }

    if (isSt) {
      $("rightTitle").textContent = "Change This Piece";
      const isCol = !!currentPiece.colour;          // score bug tints: a colour, not a picture
      $("colourBlock").classList.toggle("hidden", !isCol);
      for (const id of ["putPicBtn", "fitBlock", "blankBtn", "testBlock"]) $(id).classList.toggle("hidden", isCol);
      if (isCol && $("colourInput").value.toUpperCase() !== currentPiece.colour) $("colourInput").value = currentPiece.colour;
      const wp = watchedKeys[currentPiece.key];
      $("watchPill").classList.toggle("hidden", !wp);
      if (wp) {
        $("watchPillText").textContent = "Watching work file — save PNG in your editor to update live.";
        $("watchPill").title = wp;
      }
    } else if (isEq) {
      $("rightTitle").textContent = "Gear Details & Actions";
      $("gearItemName").textContent = currentPiece.label;
      const notes = [currentPiece.scope_note, currentPiece.colour_note].filter(Boolean).join(" ");
      $("gearScopeNote").textContent = notes;

      $("gearMirrorNote").classList.toggle("hidden", !currentPiece.mirror_note);
      if (currentPiece.mirror_note) $("gearMirrorNote").textContent = currentPiece.mirror_note;

      const legend = clear($("gearLegendBox"));
      if (currentPiece.fixed) {
        legend.appendChild(el("div", { style: { fontWeight: 700, fontSize: "12.5px" },
          text: "Fixed colours: what you paint is what you get." }));
      } else {
        legend.appendChild(el("div", { cls: "label", style: { marginBottom: "2px" }, text: "Paint With" }));
        for (const z of currentPiece.zones || []) {
          legend.appendChild(el("div", { cls: "zone-row" },
            el("span", { cls: "swatch", style: { background: ZONE_HEX[z.colour] || "#888" } }),
            el("span", null, el("b", { text: ZONE_NAME[z.colour] || z.colour }), " = " + z.label)));
        }
        legend.appendChild(el("div", { cls: "zone-row" },
          el("span", { cls: "swatch", style: { background: "#000000" } }),
          el("span", null, el("b", { text: "Black" }), " = No colour")));
        legend.appendChild(el("div", { cls: "muted", style: { fontSize: "11.5px", marginTop: "2px" },
          text: "Unpainted parts keep the game's own colours." }));
      }

      const gwp = watchedKeys[currentPiece.key];
      $("gearWatchPill").classList.toggle("hidden", !gwp);
      if (gwp) {
        $("gearWatchPillText").textContent = "Watching work file — save PNG in your editor to update live.";
        $("gearWatchPill").title = gwp;
      }

      const showHintRow = !currentPiece.fixed && !!currentPiece.hint;
      $("hintToggleRow").classList.toggle("hidden", !showHintRow);
      $("hintSwitch").classList.toggle("on", hintOn);
      $("hintSwitch").setAttribute("aria-pressed", String(hintOn));

      const showSex = currentPiece.guides === 2;
      $("sexRow").classList.toggle("hidden", !showSex);
      if (showSex) {
        document.querySelectorAll("[data-sex]").forEach((b) => {
          b.classList.toggle("active", Number(b.dataset.sex) === currentPiece.which);
        });
      }

      $("sampleTitle").textContent = currentPiece.fixed
        ? "What You Paint Is What You Get"
        : "Sample Team Colours (Navy, Gold, White)";
      $("gearPreviewImg").src = currentPiece.preview || "";
    }

    updateActionButtons();
  }

  function updateActionButtons() {
    const saving = !!(S && S.saving);
    const hasPiece = !!currentPiece;
    const mod = !!(currentPiece && currentPiece.modified);
    $("putPicBtn").disabled = !hasPiece || saving;
    $("editOutsideBtn").disabled = !hasPiece || saving;
    $("blankBtn").disabled = !hasPiece || saving;
    $("undoBtn").disabled = !hasPiece || !mod || saving;
    $("resetBtn").disabled = !hasPiece || !mod || saving;
    $("testPatternBtn").disabled = !hasPiece || busy || saving;

    $("gearEditBtn").disabled = !hasPiece || saving;
    $("gearUndoBtn").disabled = !hasPiece || !mod || saving;
    $("gearResetBtn").disabled = !hasPiece || !mod || saving;
  }

  function renderFooter() {
    if (!S) return;
    if (!infoTimer) {
      if (document.activeElement !== $("packName") && $("packName").value !== (S.name || "")) {
        $("packName").value = S.name || "";
      }
      if (document.activeElement !== $("packAuthor") && $("packAuthor").value !== (S.author || "")) {
        $("packAuthor").value = S.author || "";
      }
    }
    $("packName").placeholder = S.mode === "equipment" ? "My equipment pack" : "My stadium pack";
  }

  // ---------- tabs ----------
  function ensureTab(piece) {
    const existing = openTabs.find((t) => t.key === piece.key);
    if (existing) {
      existing.label = piece.label;
      existing.modified = !!piece.modified;
    } else {
      openTabs.push({ key: piece.key, label: piece.label, modified: !!piece.modified });
    }
  }

  function closeTab(key) {
    const idx = openTabs.findIndex((t) => t.key === key);
    if (idx < 0) return;
    const wasCurrent = currentPiece && currentPiece.key === key;
    openTabs.splice(idx, 1);
    if (!wasCurrent) {
      renderTabs();
      return;
    }
    if (openTabs.length) {
      const next = openTabs[Math.min(idx, openTabs.length - 1)];
      if (S.mode === "equipment") selectGear(next.key);
      else selectPiece(next.key);
    } else {
      currentPiece = null;
      selectedPanel = null;
      selectedBox = null;
      renderTabs();
      renderLeft();
      renderCenter();
      renderRight();
      renderStatus();
    }
  }

  // ---------- questions ----------
  async function confirmDrop(ask) {
    return ui.confirm(
      T(),
      "You have " + ask.count + " unsaved change" + (ask.count === 1 ? "" : "s") +
        " that will be lost (" + ask.why + ").\n\nDiscard unsaved changes and continue?",
      "Discard changes",
      "Keep editing"
    );
  }

  async function askProfile(ask) {
    const heavy = (ask.others || []).some((m) => !m.looks_only);
    const list = el("div", { style: { margin: "8px 0", paddingLeft: "14px" } },
      (ask.others || []).map((m) =>
        el("div", { text: "• " + m.id + (m.looks_only ? "" : " (changes more than looks)") })));
    const body = el("div", null,
      el("div", { text: "The mod manager's profile '" + ask.profile + "' also has these mods turned on:" }),
      list,
      el("div", {
        text: "'Apply Changes' installs all of them together with this pack" +
          (heavy ? " — the ones that change more than looks can take a few minutes" : "") + ".",
      }),
      el("div", { style: { marginTop: "10px", fontWeight: 600 },
        text: "Add this pack to '" + ask.profile + "' and turn it on?" })
    );
    return ui.modal(T(), body, [
      { text: "Cancel", value: null, cancel: true },
      { text: "No, only save", value: false },
      { text: "Yes, add & turn on", value: true, cls: "primary" },
    ]);
  }

  // ---------- actions ----------
  async function switchMode(mode) {
    if (!S || busy || S.saving || S.mode === mode) return;
    let r = await call(pywebview.api.set_mode(mode, false));
    if (!r) return;
    if (r.ask === "drop") {
      if (!(await confirmDrop(r))) return;
      r = await call(pywebview.api.set_mode(mode, true));
      if (!r) return;
    }
    S = r;
    openTabs = [];
    currentPiece = null;
    selectedPanel = null;
    selectedBox = null;
    parkPieces = [];
    piecesPark = null;
    gearGroups = [];
    thumbs = {};
    watchedKeys = {};
    hintOn = false;
    searchQuery = "";
    $("pieceSearch").value = "";
    renderAll();
    if (S.mode === "equipment" && S.game) await loadGear();
  }

  async function loadPark(parkId, adv, silent) {
    if (!parkId || !S || !S.game || busy || S.saving) return;
    let r = await call(pywebview.api.load_park(parkId, !!adv, false));
    if (r && r.ask === "drop") {
      if (!(await confirmDrop(r))) {
        $("parkSelect").value = S.park || "";
        return;
      }
      r = await call(pywebview.api.load_park(parkId, !!adv, true));
    }
    if (r === undefined) {
      $("parkSelect").value = S.park || "";
      return;
    }
    if (parkId !== S.park) {
      openTabs = [];
      currentPiece = null;
      selectedPanel = null;
      selectedBox = null;
      watchedKeys = {};
      thumbs = {};
      parkPieces = [];
    }
    S.park = parkId;
    S.advanced = !!adv;
    if (!silent) {
      renderLeft();
      renderTabs();
      renderCenter();
      renderRight();
    }
    setBusy(true);
  }

  async function selectPiece(key) {
    const res = await call(pywebview.api.select_piece(key));
    if (!res) return;
    currentPiece = res;
    selectedPanel = null;
    selectedBox = null;
    zoomMode = "fit";
    ensureTab(res);
    updatePieceModified(res.key, res.modified, res.edited);
    renderTabs();
    renderLeft();
    renderCenter();
    renderRight();
    renderStatus();
  }

  async function loadGear() {
    if (!S || !S.game || busy || S.saving) return;
    const groups = await call(pywebview.api.list_gear());
    if (!groups) return;
    gearGroups = groups;
    setBusy(true); // list_gear starts the Draw the gear thumbnail job
    renderLeft();
    if (pendingSelectKey) {
      const k = pendingSelectKey;
      pendingSelectKey = null;
      selectGear(k);
    }
  }

  async function selectGear(key, which) {
    const res = await call(pywebview.api.select_gear(key, which === undefined ? null : which));
    if (!res) return;
    currentPiece = res;
    selectedPanel = null;
    selectedBox = null;
    zoomMode = "fit";
    ensureTab(res);
    updatePieceModified(res.key, res.modified, res.edited);
    renderTabs();
    renderLeft();
    renderCenter();
    renderRight();
    renderStatus();
  }

  function updatePieceModified(key, modified, editedCount) {
    if (!S) return;
    const set = new Set(S.changed || []);
    if (modified) set.add(key);
    else set.delete(key);
    S.changed = Array.from(set);
    for (const p of parkPieces) if (p.key === key) p.modified = !!modified;
    for (const g of gearGroups) for (const it of g.items) if (it.key === key) it.modified = !!modified;
    for (const t of openTabs) if (t.key === key) t.modified = !!modified;
    if (currentPiece && currentPiece.key === key) {
      currentPiece.modified = !!modified;
      if (editedCount !== undefined) currentPiece.edited = editedCount;
    }
  }

  function applyPieceResult(res) {
    if (!res) return;
    currentPiece = res;
    ensureTab(res);
    updatePieceModified(res.key, res.modified, res.edited);
    renderTabs();
    renderLeft();
    renderCenter();
    renderRight();
    renderStatus();
  }

  async function putPicture() {
    if (!currentPiece) return;
    if (!selectedBox) {
      await ui.alert(T(), "First " + (currentPiece.panels && currentPiece.panels.length ? "click a panel or " : "") +
        "drag a box on the picture to show where your picture goes.");
      return;
    }
    const res = await call(pywebview.api.put_picture(currentPiece.key, selectedBox, fitMode));
    if (res) applyPieceResult(res);
  }

  async function blankPiece() {
    if (!currentPiece) return;
    if (!(await ui.confirm(T(), "Replace the whole piece with plain white?\n\n(Undo Last brings it back.)", "Start from Blank"))) {
      return;
    }
    const res = await call(pywebview.api.blank_piece(currentPiece.key));
    if (res) applyPieceResult(res);
  }

  async function undoPiece() {
    if (!currentPiece) return;
    const res = await call(pywebview.api.undo_piece(currentPiece.key));
    if (res) applyPieceResult(res);
  }

  async function resetPiece() {
    if (!currentPiece) return;
    if (!(await ui.confirm(T(), "Put this piece back to the game's original? All its changes will be lost.",
        S.mode === "equipment" ? "Start Over" : "Reset This Piece"))) {
      return;
    }
    const res = await call(pywebview.api.reset_piece(currentPiece.key));
    if (res) {
      delete watchedKeys[currentPiece.key];
      applyPieceResult(res);
    }
  }

  async function editOutside() {
    if (!currentPiece) return;
    await flushInfo();
    const path = await call(pywebview.api.edit_outside(currentPiece.key));
    if (!path) return;
    watchedKeys[currentPiece.key] = path;
    renderRight();
    ui.toast("Opened in your photo editor. Save the PNG there to update this piece live.");
  }

  async function runTestPattern() {
    if (!currentPiece || busy || (S && S.saving)) return;
    await flushInfo();
    const choice = await ui.modal("Test Pattern",
      "Make a separate pack with a labelled grid on '" + currentPiece.label +
        "'? Your own pack is not changed.\n\nTurn it on in the mod manager, look in the game which squares show, then turn it off.",
      [
        { text: "Cancel", value: null, cancel: true },
        { text: "Only save", value: false },
        { text: "Save and add to mod manager", value: true, cls: "primary" },
      ]);
    if (choice === null) return;
    let r = await call(pywebview.api.test_pattern(currentPiece.key, choice, false));
    if (!r) return;
    if (r.ask === "profile") {
      const ans = await askProfile(r);
      if (ans === null) return;
      r = await call(pywebview.api.test_pattern(currentPiece.key, ans, ans));
      if (!r) return;
    }
    setBusy(true);
  }

  async function savePack(add) {
    if (!S || !S.mode || busy || S.saving) return;
    await flushInfo();
    const name = $("packName").value.trim();
    const author = $("packAuthor").value.trim();
    let r = await call(pywebview.api.save_pack(name, author, add, false));
    if (!r) return;
    if (r.ask === "profile") {
      const ans = await askProfile(r);
      if (ans === null) return;
      r = await call(pywebview.api.save_pack(name, author, ans, ans));
      if (!r) return;
    }
    setBusy(true);
  }

  async function openPackDialog() {
    if (!S || busy || S.saving) return;
    const data = await call(pywebview.api.list_local_packs());
    if (!data) return;

    let picked = null;
    const listBox = el("div", { cls: "packlist" });
    const rows = [];

    if (!data.packs.length) {
      listBox.appendChild(el("div", { cls: "muted", style: { padding: "18px", textAlign: "center" },
        text: "No texture packs found in your pack folder yet. Use 'Browse for a .zip...' to pick any pack file." }));
    } else {
      for (const p of data.packs) {
        const thumb = p.preview
          ? el("img", { src: p.preview, alt: "" })
          : el("div", { cls: "noimg", text: "ZIP" });
        const row = el("div", {
          cls: "packrow",
          onclick: () => {
            picked = p;
            for (const x of rows) x.classList.toggle("sel", x === row);
            if (openBtn) openBtn.disabled = false;
          },
          ondblclick: () => {
            picked = p;
            doneModal("open");
          },
        },
          thumb,
          el("div", { style: { flex: 1, minWidth: 0 } },
            el("div", { style: { fontWeight: 700 }, text: p.name || p.id }),
            el("div", { cls: "muted", style: { fontSize: "12px" },
              text: (p.author ? "by " + p.author + " • " : "") + "v" + p.version + (p.description ? " — " + p.description : "") })
          )
        );
        rows.push(row);
        listBox.appendChild(row);
      }
    }

    let openBtn = null;
    let doneModal = () => {};
    const body = el("div", null,
      el("div", { text: "Pick a pack from your SMB4 Texture Packs folder to edit it. Saving replaces that .zip and raises its version." }),
      el("div", { cls: "muted", style: { margin: "4px 0 10px", fontSize: "12px" }, text: "Pack folder: " + data.folder }),
      listBox,
      data.skipped && data.skipped.length
        ? el("div", { cls: "warn-box", style: { marginTop: "10px" },
            text: "Could not read: " + data.skipped.join("; ") })
        : null
    );

    const v = await ui.modal("Open a Texture Pack", body, [
      { text: "Browse for a .zip...", value: "browse" },
      { text: "Cancel", value: null, cancel: true },
      { text: "Open Selected", value: "open", cls: "primary" },
    ], {
      width: "680px",
      onOpen: (done) => {
        doneModal = done;
        const btns = document.querySelectorAll(".overlay .modal .buttons .btn");
        openBtn = btns[btns.length - 1];
        if (openBtn) openBtn.disabled = true;
      },
    });

    if (v === "browse") {
      await startOpenPack(null);
    } else if (v === "open" && picked) {
      await startOpenPack(picked.file);
    }
  }

  async function startOpenPack(path) {
    let r = await call(pywebview.api.open_pack(path || null, false));
    if (r && r.ask === "drop") {
      if (!(await confirmDrop(r))) return;
      r = await call(pywebview.api.open_pack(path || null, true));
    }
    if (!r) return; // cancelled (null) or error (undefined)
    setBusy(true);
  }

  async function pickGameFolder() {
    if (busy || (S && S.saving)) return;
    const st = await call(pywebview.api.pick_game());
    if (!st) return;
    S = st;
    openTabs = [];
    currentPiece = null;
    selectedPanel = null;
    selectedBox = null;
    parkPieces = [];
    piecesPark = null;
    gearGroups = [];
    thumbs = {};
    watchedKeys = {};
    renderAll();
    if (S.mode === "equipment" && S.game) await loadGear();
  }

  async function flushInfo() {
    if (infoTimer) { clearTimeout(infoTimer); infoTimer = null; }
    if (!S) return;
    const name = $("packName").value;
    const author = $("packAuthor").value;
    if (name !== S.name || author !== S.author) {
      S.name = name;
      S.author = author;
      await call(pywebview.api.set_info(name, author));
    }
  }

  // ---------- canvas pointer interactions (panels + drag box) ----------
  function frameToPicCoords(clientX, clientY) {
    const rect = $("texFrame").getBoundingClientRect();
    const W = currentPiece.width || 1;
    const H = currentPiece.height || 1;
    const rx = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    const ry = Math.max(0, Math.min(1, (clientY - rect.top) / rect.height));
    return [rx * W, ry * H];
  }

  function findVisiblePanelAt(px, py) {
    if (!currentPiece || !currentPiece.panels) return null;
    for (const p of currentPiece.panels) {
      if (!p.visible) continue;
      const [bx, by, bw, bh] = p.box;
      if (px >= bx && px < bx + bw && py >= by && py < by + bh) return p;
    }
    return null;
  }

  function wireCanvas() {
    const frame = $("texFrame");
    frame.addEventListener("pointerdown", (e) => {
      if (!S || S.mode !== "stadium" || !currentPiece || e.button !== 0) return;
      e.preventDefault();
      frame.setPointerCapture(e.pointerId);
      const [px, py] = frameToPicCoords(e.clientX, e.clientY);
      dragState = {
        id: e.pointerId,
        startX: e.clientX,
        startY: e.clientY,
        px0: px,
        py0: py,
        moved: false,
      };
    });

    frame.addEventListener("pointermove", (e) => {
      if (!dragState || e.pointerId !== dragState.id) return;
      if (Math.hypot(e.clientX - dragState.startX, e.clientY - dragState.startY) > 6) {
        dragState.moved = true;
      }
      if (!dragState.moved) return;
      const [px1, py1] = frameToPicCoords(e.clientX, e.clientY);
      const x = Math.round(Math.min(dragState.px0, px1));
      const y = Math.round(Math.min(dragState.py0, py1));
      const w = Math.max(1, Math.round(Math.max(dragState.px0, px1)) - x);
      const h = Math.max(1, Math.round(Math.max(dragState.py0, py1)) - y);
      selectedPanel = null;
      selectedBox = [x, y, w, h];
      renderPanels();
      renderCustomBox();
      $("selectionPill").textContent = "Box: " + w + " × " + h + " px";
    });

    const finishDrag = (e) => {
      if (!dragState || e.pointerId !== dragState.id) return;
      const d = dragState;
      dragState = null;
      if (frame.hasPointerCapture(e.pointerId)) frame.releasePointerCapture(e.pointerId);
      if (!d.moved) {
        const [px, py] = frameToPicCoords(e.clientX, e.clientY);
        const p = findVisiblePanelAt(px, py);
        if (p) {
          selectedPanel = p;
          selectedBox = p.box.slice();
          $("selectionPill").textContent = "Panel " + p.label + " chosen";
        } else {
          selectedPanel = null;
          selectedBox = null;
          $("selectionPill").textContent = "No box chosen";
        }
        renderPanels();
        renderCustomBox();
      }
    };
    frame.addEventListener("pointerup", finishDrag);
    frame.addEventListener("pointercancel", finishDrag);

    $("canvasStage").addEventListener("wheel", (e) => {
      if (!e.ctrlKey || !currentPiece) return;
      e.preventDefault();
      zoomMode = "manual";
      zoom = e.deltaY < 0 ? Math.min(8, zoom * 1.15) : Math.max(0.1, zoom / 1.15);
      applyZoom();
    }, { passive: false });

    window.addEventListener("resize", () => {
      if (currentPiece && zoomMode === "fit") applyZoom();
    });
  }

  // ---------- Python events ----------
  ui.on("log", log);

  ui.on("done", async (what) => {
    log("done.");
    setBusy(false);
    await refresh(false);
    if (needGearList) {
      needGearList = false;
      await loadGear();
    }
    if (what && what !== "Draw the gear" && what !== "Save the pack") {
      ui.toast(what + ": done.");
    }
  });

  ui.on("cancelled", (msg) => {
    log(msg || "Cancelled.");
    setBusy(false);
    refresh(false);
  });

  ui.on("error", async (msg) => {
    log("ERROR: " + msg);
    setBusy(false);
    await refresh(false);
    await ui.alert(T(), msg, true);
  });

  ui.on("pieces", (data) => {
    if (!data) return;
    piecesPark = data.park;
    parkPieces = data.pieces || [];
    for (const p of parkPieces) {
      const t = openTabs.find((x) => x.key === p.key);
      if (t) { t.label = p.label; t.modified = !!p.modified; }
    }
    renderLeft();
    renderTabs();
    if (pendingSelectKey) {
      const k = pendingSelectKey;
      pendingSelectKey = null;
      if (parkPieces.some((p) => p.key === k && p.editable)) selectPiece(k);
    }
  });

  ui.on("park3d", (data) => {
    if (!data || !S || data.park !== S.park) return;
    p3d = { park: data.park, state: data.state, done: data.done, total: data.total, message: data.message,
      unused: new Set(data.unused || []) };
    if (data.state === "ready") renderLeft();
    sync3d();
  });

  ui.on("thumb", (data) => {
    if (!data || !data.key) return;
    thumbs[data.key] = data.url;
    const img = thumbImgs.get(data.key);
    if (img) {
      img.src = data.url;
      img.style.display = "block";
      const sib = img.nextSibling;
      if (sib && sib.nodeType === Node.ELEMENT_NODE) sib.remove();
    }
  });

  ui.on("opened", (data) => {
    if (!data) return;
    S = data.state;
    openTabs = [];
    currentPiece = null;
    selectedPanel = null;
    selectedBox = null;
    watchedKeys = {};
    hintOn = false;
    searchQuery = "";
    $("pieceSearch").value = "";
    if (S.mode === "equipment" && !gearGroups.length) {
      needGearList = true;
    }
    renderAll();
    if (data.select) {
      if (S.mode === "equipment") selectGear(data.select);
      else selectPiece(data.select);
    }
    ui.toast("Opened '" + (S.name || (S.opened && S.opened.id) || "pack") + "' for editing.");
  });

  ui.on("piece_updated", (data) => {
    if (!data) return;
    updatePieceModified(data.key, data.modified, data.edited);
    if (currentPiece && currentPiece.key === data.key) {
      currentPiece.image = data.image;
      currentPiece.modified = !!data.modified;
      currentPiece.edited = data.edited;
      renderCenter();
      renderRight();
      if (S && S.mode === "equipment") {
        // Refresh the sample team colours preview for the updated gear paint
        selectGear(data.key);
      }
    }
    renderTabs();
    renderLeft();
    renderStatus();
    if (data.note) {
      log(data.note);
      ui.toast(data.note);
    }
  });

  ui.on("status", (msg) => {
    if (!msg) return;
    log(msg);
    $("statusText").textContent = msg;
  });

  ui.on("saved", async (data) => {
    if (!data) return;
    await refresh(false);
    const kids = [
      el("div", { text: "Saved '" + data.name + "' in your texture pack folder:" }),
      el("div", {
        style: {
          margin: "8px 0", padding: "8px 10px", borderRadius: "6px",
          background: "#0c1938", border: "1px solid var(--line)", fontFamily: "Consolas, monospace", fontSize: "12px",
        },
        text: data.zip,
      }),
    ];
    for (const w of data.warn || []) {
      kids.push(el("div", { cls: "warn-box", style: { marginTop: "6px" }, text: w }));
    }
    for (const c of data.clashes || []) {
      kids.push(el("div", { cls: "warn-box", style: { marginTop: "6px" }, text: c }));
    }
    if (data.added) {
      kids.push(el("div", { style: { marginTop: "10px", fontWeight: 600 },
        text: "Turned on at the top of your texture packs in profile '" + (data.profile || "Default") + "'." }));
      kids.push(el("div", { style: { marginTop: "4px" },
        text: "Open the mod manager and click Apply with the game closed." }));
    }
    ui.modal("Pack Saved", el("div", null, kids), [{ text: "OK", value: true, cls: "primary", cancel: true }]);
  });

  // ---------- wiring ----------
  function wire() {
    $("statusIcon").appendChild(makeIcon("okc"));
    $("searchIcon").appendChild(makeIcon("search"));
    $("openPackBtn").prepend(makeIcon("folder"));
    $("pickGame").prepend(makeIcon("folder"));
    $("startStadiumIcon").appendChild(makeIcon("stadium"));
    $("startGearIcon").appendChild(makeIcon("shirt"));
    $("startOpenIcon").appendChild(makeIcon("folder"));
    $("putPicBtn").prepend(makeIcon("image"));
    $("editOutsideBtn").prepend(makeIcon("brush"));
    $("gearEditBtn").prepend(makeIcon("brush"));
    $("undoBtn").prepend(makeIcon("undo"));
    $("gearUndoBtn").prepend(makeIcon("undo"));
    $("resetBtn").prepend(makeIcon("refresh"));
    $("gearResetBtn").prepend(makeIcon("refresh"));
    $("testPatternBtn").prepend(makeIcon("grid"));
    $("savePackBtn").prepend(makeIcon("zip"));
    $("saveAddBtn").prepend(makeIcon("check"));
    $("logToggle").prepend(makeIcon("log"));

    $("tabStadium").addEventListener("click", () => switchMode("stadium"));
    $("tabEquipment").addEventListener("click", () => switchMode("equipment"));
    $("startStadium").addEventListener("click", () => switchMode("stadium"));
    $("startEquipment").addEventListener("click", () => switchMode("equipment"));
    $("startOpen").addEventListener("click", openPackDialog);
    $("openPackBtn").addEventListener("click", openPackDialog);
    $("pickGame").addEventListener("click", pickGameFolder);

    $("parkSelect").addEventListener("change", () => {
      const val = $("parkSelect").value;
      if (val) loadPark(val, !!(S && S.advanced));
    });
    $("pieceSearch").addEventListener("input", (e) => {
      searchQuery = e.target.value;
      renderStadiumList();
    });
    $("advSwitch").addEventListener("click", () => {
      if (!S || busy || S.saving) return;
      const next = !S.advanced;
      if (S.park) loadPark(S.park, next);
      else {
        S.advanced = next;
        renderParkSelect();
      }
    });

    $("zoomFit").addEventListener("click", () => { zoomMode = "fit"; applyZoom(); });
    $("viewFlat").addEventListener("click", () => { view = "flat"; renderCenter(); });
    $("view3d").addEventListener("click", () => { view = "3d"; renderCenter(); });
    $("prev3d").addEventListener("click", () => View3D.prev());
    $("next3d").addEventListener("click", () => View3D.next());
    $("reset3d").addEventListener("click", () => View3D.reset());
    $("zoom100").addEventListener("click", () => { zoomMode = "manual"; zoom = 1; applyZoom(); });
    $("zoomIn").addEventListener("click", () => { zoomMode = "manual"; zoom = Math.min(8, zoom * 1.25); applyZoom(); });
    $("zoomOut").addEventListener("click", () => { zoomMode = "manual"; zoom = Math.max(0.1, zoom / 1.25); applyZoom(); });

    document.querySelectorAll("[data-fit]").forEach((b) => {
      b.addEventListener("click", () => {
        fitMode = b.dataset.fit;
        document.querySelectorAll("[data-fit]").forEach((x) => x.classList.toggle("active", x === b));
        $("fitDesc").textContent = FIT_HELP[fitMode] || "";
      });
    });

    $("putPicBtn").addEventListener("click", putPicture);
    $("editOutsideBtn").addEventListener("click", editOutside);
    $("colourInput").addEventListener("change", async () => {
      if (!currentPiece || !currentPiece.colour) return;
      const res = await call(pywebview.api.set_colour(currentPiece.key, $("colourInput").value));
      if (res) applyPieceResult(res);
    });
    $("blankBtn").addEventListener("click", blankPiece);
    $("undoBtn").addEventListener("click", undoPiece);
    $("resetBtn").addEventListener("click", resetPiece);
    $("testPatternBtn").addEventListener("click", runTestPattern);

    $("gearEditBtn").addEventListener("click", editOutside);
    $("gearUndoBtn").addEventListener("click", undoPiece);
    $("gearResetBtn").addEventListener("click", resetPiece);
    $("hintSwitch").addEventListener("click", () => {
      hintOn = !hintOn;
      renderCenter();
      renderRight();
    });
    document.querySelectorAll("[data-sex]").forEach((b) => {
      b.addEventListener("click", () => {
        if (!currentPiece) return;
        selectGear(currentPiece.key, Number(b.dataset.sex));
      });
    });

    const scheduleInfo = () => {
      if (infoTimer) clearTimeout(infoTimer);
      infoTimer = setTimeout(flushInfo, 250);
    };
    $("packName").addEventListener("input", scheduleInfo);
    $("packAuthor").addEventListener("input", scheduleInfo);
    $("packName").addEventListener("change", flushInfo);
    $("packAuthor").addEventListener("change", flushInfo);

    $("savePackBtn").addEventListener("click", () => savePack(false));
    $("saveAddBtn").addEventListener("click", () => savePack(true));
    $("logToggle").addEventListener("click", () => {
      document.body.classList.toggle("showlog");
    });

    wireCanvas();
  }

  // Closing the window (Python asks: smb4texture_api.close_request): unsaved changes -> ask; a save -> wait.
  ui.on("close", async (decision) => {
    if (decision === "busy") return ui.alert(document.title, "Saving the pack - wait until it says done, then close.");
    if (await ui.confirm(document.title, "Your changes are not saved in a pack. Close anyway and lose them?",
                         "Close without saving", "Keep editing"))
      ui.result(pywebview.api.close_answer("close"));
  });

  whenApiReady(async () => {
    wire();
    await refresh(true);
    const p = await ui.result(pywebview.api.start_pack());   // SMB4TextureTool --open <zip> (mod manager's Edit...)
    if (p) await startOpenPack(p);
  });
})();
