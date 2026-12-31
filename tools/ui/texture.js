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
  let place3d = { i: -1, n: 0 };  // the 3D view's place (onPlace) and how many places the piece has
  let focused3d = null;           // what the 3D view's gold frame is on (so a redraw doesn't move the camera)
  // Stickers (smb4texture_api sticker calls): one picked sticker replaces the open piece in the middle and right.
  let stkSel = null;              // n of the picked sticker (currentPiece is null then)
  let stkView = new Map();        // n -> {png, quad} from sticker_view: the picture as the game gets it + 3D corners
  let stkViewSig = "";            // which park + sticker list stkView was made for
  let stkEdit = null;             // the picked field sticker while it is dragged or turned (not sent yet)
  let stkDrag = null;
  let fieldMap = null;            // {park, img, t: [pixels per metre, x0, y0]} from field_map()
  let fieldMapPark = null;        // park whose map is being read
  let stripMsg = "";              // a refusal shown in the status strip until the next change
  let onlySpot = false;           // 'Only this spot' on a wall piece
  let spotPick = null;            // {key, panel, place, spot, count, quads}: the spot picked with Prev/Next
  const spotCache = new Map();    // "park|key|place|panel" -> {count, quads, error}
  const stkImgs = new Map();      // picture data URL -> <img> for the field map
  // Equipment for one team ("piece@n" keys) and sleeve logos (smb4texture_api sleeve calls).
  let slvSel = null;              // n of the picked sleeve logo (currentPiece is null then)
  let slvDraft = null;            // its numbers while a slider moves (not sent yet)
  let slvBody = "MaleAverage";    // the player body of the 3D preview
  let slvShown = "";              // which logo + sleeve the camera was last put on
  let slvLive = false, slvAgain = false;
  let patSel = null;              // n of the picked patch (currentPiece is null then); its moving numbers are in slvDraft, too
  let patPlaces = null;           // [{id, label, group}] a patch can sit on
  // Gear looks: a ready-made shape and exact colours for a team or one player (smb4texture_api look calls).
  let lookSel = null;             // n of the picked gear look (currentPiece is null then)
  let lookDraft = null;           // {part: colour} while a colour box is open (not sent yet)
  let lookPieces = null;          // [{id, label}] a look can be made for
  const rosters = {};             // league + team id -> its players
  let teamList = null;            // list_teams(): [{id, name, teams: [{id, name, uniforms: [name]}]}]; null = not read yet
  let lastLeague = null;          // league last picked in a team box
  const BODIES = [["MaleAverage", "Man, average"], ["MaleBeefy", "Man, beefy"], ["MaleRipped", "Man, ripped"],
    ["MaleSkinny", "Man, skinny"], ["FemalePetite", "Woman, petite"], ["FemaleAthletic", "Woman, athletic"],
    ["FemaleBeefy", "Woman, beefy"]];
  const baseKey = (k) => k.split("@")[0];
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
    markGear();
    for (const t of openTabs) t.modified = changed.has(t.key);
    if (currentPiece) {
      currentPiece.modified = changed.has(currentPiece.key);
      currentPiece.edited = changed.size;
    }
  }

  function markGear() {                              // a tile is marked when any version of the piece is changed
    const changed = new Set(((S && S.changed) || []).map(baseKey));
    for (const g of gearGroups) for (const it of g.items) it.modified = changed.has(it.key);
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

    $("gamePath").textContent = S.game || "Not found — click Change...";
    $("gamePath").title = S.game || "";
    $("gamePath").classList.toggle("missing", !S.game);
    $("gameMenuBtn").classList.toggle("missing", !S.game);
    $("gameMenuBtn").title = S.game ? "Game folder: " + S.game : "Game folder not found — click to choose";
  }

  function renderStatus() {
    if (!S) return;
    const warn = !!stripMsg;
    $("status").classList.toggle("warn", warn);
    $("quietHint").classList.toggle("warn", warn);
    $("statusLabel").textContent = warn ? "Can't do that" : "Fine online: looks only";
    clear($("statusIcon")).appendChild(makeIcon(warn ? "warn" : "shield"));
    let sub = "Texture packs only change looks — fine for online play.";
    const st = selSticker();
    if (stripMsg) {
      sub = stripMsg;
    } else if (selLook()) {
      sub = selLook().target ? (selLook().rough ? "Pick shiny or matte on the right. The colours stay the team's own." : selLook().clothes ? "Pick a shape and colours on the right." : "Pick a shape and colours on the right. A part left empty keeps the game's own colour.")
        : "Pick the team that wears it on the right.";
    } else if (selPatch()) {
      sub = selPatch().target ? "Pick the place and set the size on the right; the 3D view shows the patch."
        : "Pick the team that wears this patch on the right.";
    } else if (selSleeve()) {
      sub = selSleeve().target ? "Set the size and place on the right; the 3D view shows the logo on the jersey."
        : "Pick the team that wears this logo on the right.";
    } else if (st) {
      sub = st.kind === "wall"
        ? "Check the sticker in the 3D view; Prev / Next moves it to another spot with the same panel."
        : "Drag the sticker on the field to move it, drag a corner to size it, use Turn on the right to turn it.";
    } else if (spotMode()) {
      sub = "Pick the spot with Prev / Next in the 3D view, then click 'Put a picture here...'.";
    } else if (!S.game) {
      sub = "Super Mega Baseball 4 was not found. Click the settings button (top right) to pick its folder.";
    } else if (S.mode === "stadium") {
      sub = currentPiece
        ? (currentPiece.panels && currentPiece.panels.length
            ? "Click a wall panel or drag a box, then click 'Put a picture here...'."
            : "Drag a box where your picture goes, or edit the whole piece in your photo editor.")
        : "Pick a park on the left, then choose a piece to change.";
    } else if (S.mode === "equipment") {
      sub = currentPiece && currentPiece.fixed
        ? "Ball uses fixed colours: what you paint in your photo editor is what you get."
        : "Paint red, green, or blue zones in your photo editor; unpainted parts keep the game's colours.";
    }
    $("statusText").textContent = sub;

    const count = (S.changed || []).length, ns = stickers().length;
    $("changedSummary").textContent = (count
      ? count + " piece" + (count === 1 ? "" : "s") + " changed in this pack"
      : sleeves().length || looks().length || patches().length ? "In this pack" : "No pieces changed yet") + (ns ? " · " + ns + " sticker" + (ns === 1 ? "" : "s") : "") +
      (sleeves().length ? " · " + sleeves().length + " sleeve logo" + (sleeves().length === 1 ? "" : "s") : "") +
      (looks().length ? " · " + looks().length + (looks().every((x) => x.clothes) ? " clothing item" : looks().some((x) => x.clothes) ? " gear and clothing item" : " gear look") + (looks().length === 1 ? "" : "s") : "") +
      (patches().length ? " · " + patches().length + " patch" + (patches().length === 1 ? "" : "es") : "");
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
      syncStickerView();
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

    if (stickerPark()) renderStickerGroup(box);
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

    renderLookGroup(box);
    renderSleeveGroup(box);
    renderPatchGroup(box);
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

        const isSel = currentPiece && baseKey(currentPiece.key) === it.key;
        const tile = el("button", {
          type: "button",
          cls: "gear-tile" + (isSel ? " sel" : ""),
          title: it.label,
          onclick: () => {                            // the version you painted, when that's only one for a team
            const ch = S.changed || [];
            selectGear(ch.includes(it.key) ? it.key : ch.find((k) => baseKey(k) === it.key) || it.key);
          },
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
      // A newly opened piece sits past the right edge once the strip is full.
      if (isActive) tab.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  function renderCenter() {
    renderWhole();
    const st = selSticker();
    if (st) { renderStickerCenter(st); return; }
    if (selSleeve() || selLook() || selPatch()) { renderSleeveCenter(selSleeve(), selLook(), selPatch()); return; }
    $("stageField").classList.add("hidden");
    $("viewFlat").disabled = false;
    $("zoomTip").style.display = "";
    const hasPiece = !!currentPiece;
    $("canvasBar").classList.toggle("hidden", !hasPiece);
    $("texFrame").classList.toggle("hidden", !hasPiece);
    $("canvasHint").classList.toggle("hidden", !hasPiece);
    $("stageEmpty").classList.toggle("hidden", hasPiece);
    // score bug & jumbotron: no 3D; its pieces get a Preview of the whole screen instead (smb4/guipreview.py)
    const hud = hasPiece && S.mode === "stadium" && S.park === "StadiumShared";
    const isPrev = hud && !!currentPiece.preview && view === "3d";
    const is3d = (hasPiece && view === "3d" && !hud) || isPrev;
    $("viewTabs").classList.toggle("hidden", !hasPiece || (hud && !currentPiece.preview));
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

  // ---------- the whole park / the whole player ----------
  // One Scene3D for both; the single-piece view (View3D) is left alone. The pack's changes are fetched again whenever the view
  // opens or a piece changes while it is open.
  let whole = false, W3 = null, wholeFor = null, wholeRun = 0, wholeMeta = null, wholePicked = null, wholeTex = [], wholeSeen = new Set();
  const pw = { league: null, team: "", player: "", uniform: "Home", doing: "batting", parts: new Map() };
  const NEAR = { near: 0.03, far: 60, speed: 1.2 }, FAR = { near: 0.4, far: 6000, speed: 25 };
  const CAMS = [["home", "Behind home"], ["center", "Centre field"], ["first", "Right foul pole"], ["third", "Left foul pole"], ["above", "Overhead"]];

  const wholeOk = () => !!S && !!S.game && (S.mode === "equipment" || (S.mode === "stadium" && !!S.park && S.park !== "StadiumShared"));
  function showWholeProgress(pct, label, sub) {
    const p = Math.max(0, Math.min(100, Math.round(pct || 0)));
    $("wholeProgressCard").classList.remove("error");
    $("wholeSpinner").classList.remove("hidden");
    $("wholeStageLabel").textContent = label || "Reading the whole park...";
    $("wholePct").textContent = p + "%";
    $("wholeBarFill").style.width = p + "%";
    $("wholeProgressSub").textContent = sub || "Only slow the first time — saved on your PC for next time.";
    $("msgWhole").classList.remove("hidden");
  }
  function showWholeError(msg) {
    $("wholeProgressCard").classList.add("error");
    $("wholeSpinner").classList.add("hidden");
    $("wholeStageLabel").textContent = msg || "Couldn't show the 3D view.";
    $("wholeProgressSub").textContent = "Try switching back to One piece or picking another park.";
    $("msgWhole").classList.remove("hidden");
  }
  function hideWholeProgress() {
    $("msgWhole").classList.add("hidden");
  }
  function syncCamButtons() {
    const cur = $("wholeCam").value || "home";
    for (const b of document.querySelectorAll("#wholeCamBtns .cam-btn")) {
      const act = b.dataset.cam === cur;
      b.classList.toggle("active", act);
      b.setAttribute("aria-pressed", String(act));
    }
  }
  function syncWholeInfoUI() {
    const isPlayer = wholeFor === "player";
    const text = $("wholeText").textContent || "";
    const showPick = !isPlayer && !!text && !!wholePicked;
    $("wholeInfo").classList.toggle("quiet-empty", !showPick && !(isPlayer ? false : !!text && !$("wholeEdit").classList.contains("hidden")));
    if (!isPlayer && text && !showPick && text !== "Click any part of the park to see what it is.") {
      $("wholeInfo").classList.remove("quiet-empty");
    }
    $("wholePopTitle").textContent = isPlayer ? "What isn't shown" : "Whole park view";
    $("wholePopBody").textContent = text || (isPlayer
      ? "Shows your enabled gear changes on the selected player."
      : "Click any part of the park to see what it is or jump straight to editing it.");
  }
  function sayWhole(text) {
    if (!text) { hideWholeProgress(); return; }
    const m = /(\d+)%/.exec(text);
    if (m) {
      const label = text.replace(/\s*:?\s*\d+%\s*$/, "").trim() || "Building the park...";
      showWholeProgress(Number(m[1]), label + "...", "Only slow the first time — saved on your PC for next time.");
    } else if (/can't|couldn't|error/i.test(text)) {
      showWholeError(text);
    } else {
      showWholeProgress(0, text, "Only slow the first time — saved on your PC for next time.");
    }
  }

  function renderWhole() {
    const ok = wholeOk(), park = ok && S.mode === "stadium", on = ok && whole;
    $("wholeBar").classList.toggle("hidden", !ok);
    $("centerCol").classList.toggle("whole-on", on);
    $("stageWhole").classList.toggle("hidden", !on);
    $("wholeInfo").classList.toggle("hidden", !on);
    $("parkTools").classList.toggle("hidden", !on || !park);
    $("playerTools").classList.toggle("hidden", !on || park);
    $("wholeBarHint").textContent = park ? "Click a part of the park to edit it" : "";
    $("wholeBarHint").classList.toggle("hidden", !on || !park);
    $("wholeOn").textContent = park ? "Whole park" : "On a player";
    for (const [id, a] of [["wholeOff", !on], ["wholeOn", on]]) { $(id).classList.toggle("active", a); $(id).setAttribute("aria-pressed", String(a)); }
    if (!on) {
      $("wholeInfoPop").classList.add("hidden");
      $("wholeInfoBtn").classList.remove("active");
      $("wholeInfoBtn").setAttribute("aria-expanded", "false");
      return;
    }
    const now = park ? S.park : "player";
    if (now !== wholeFor) openWhole();
    syncWholeInfoUI();
  }

  function openWhole() {
    if (!W3) { W3 = Scene3D($("stageWhole")); W3.onPick(pickWhole); }
    const now = S.mode === "stadium" ? S.park : "player";
    W3.background(now === "player" ? getComputedStyle(document.body).getPropertyValue("--panel2").trim() || "#1b1f27" : "#93a7ba");
    if (now !== wholeFor) {
      wholeFor = now;
      wholeRun++;
      W3.clear();
      for (const t of wholeTex) if (t) t.dispose();
      wholeTex = []; wholeMeta = null; pw.parts.clear(); wholeSeen = new Set();
      pickWhole(null);
      if (now === "player") { W3.look([0.7, 1.25, 2.45], [0, 0.97, 0], NEAR); W3.sun(3, 6, 5); }
      else { parkCam("home"); $("wholeCam").value = "home"; syncCamButtons(); W3.sun(60, 120, 50); }
    }
    if (now === "player") dressPlayer();
    else if (wholeMeta) editsInPark();
    else {
      showWholeProgress(4, "Reading stadium files...", "Only slow the first time — saved on your PC for next time.");
      call(pywebview.api.whole3d_start());
    }
  }

  function wholeChanged() { if (whole && wholeOk()) openWhole(); }

  // Nearest shapes first, each batch followed by the pictures it needs, so the park can be looked at while it fills up.
  async function buildPark() {
    if (wholeMeta || !wholeOk()) return;
    const my = ++wholeRun, meta = await call(pywebview.api.whole3d());
    if (!meta || my !== wholeRun) return;
    wholeMeta = meta;
    wholeTex = meta.pictures.map(() => null);
    const all = meta.groups.length;
    for (let i = 0; i < all;) {
      const ids = [];
      for (let n = 0; i < all && (!ids.length || n + meta.groups[i].tris < 90000); i++) { ids.push(i); n += meta.groups[i].tris; }
      const got = await call(pywebview.api.whole3d_shapes(ids));
      if (!got || my !== wholeRun) return;
      for (let k = 0; k < ids.length; k++) {
        const g = meta.groups[ids[k]];
        const buf = await buffers(got[k], { pos: Float32Array, uv: Float32Array, tri: Uint32Array });
        if (my !== wholeRun) return;
        W3.add(ids[k], buf, { color: g.tint, mode: g.mode, shared: true, order: g.mode === "blend" ? 1 : 0 });
      }
      await parkPictures([...new Set(ids.map((k) => meta.groups[k].tex))].filter((t) => t !== null && !wholeTex[t]), my);
      if (my !== wholeRun) return;
      if (i < all) {
        const pct = 50 + Math.round(50 * i / all);
        showWholeProgress(pct, "Building the park and loading textures...", "Only slow the first time — saved on your PC for next time.");
      } else {
        hideWholeProgress();
      }
    }
    wholeSeen = new Set(meta.pictures.map((p, i) => (p.edited ? i : -1)).filter((i) => i >= 0));
    await parkStickers(my);
  }

  async function parkPictures(nums, my) {
    if (!nums.length) return;
    const got = await call(pywebview.api.whole3d_pictures(nums));
    if (!got || my !== wholeRun) return;
    await Promise.all(got.map((url, k) => new Promise((done) => W3.texture(url, true, (t) => {
      if (my !== wholeRun) { t.dispose(); done(); return; }
      if (wholeTex[nums[k]]) wholeTex[nums[k]].dispose();
      wholeTex[nums[k]] = t;
      wholeMeta.groups.forEach((g, i) => { if (g.tex === nums[k]) W3.paint(i, t); });
      done();
    }))));
  }

  // The pack changed since: the pictures edited now, and those edited before, once more; and the stickers.
  async function editsInPark() {
    const my = wholeRun, meta = await call(pywebview.api.whole3d());
    if (!meta || my !== wholeRun) return;
    wholeMeta.pictures = meta.pictures;
    const now = new Set(meta.pictures.map((p, i) => (p.edited ? i : -1)).filter((i) => i >= 0));
    const again = [...new Set([...now, ...wholeSeen])].filter((i) => wholeTex[i]);
    wholeSeen = now;
    await parkPictures(again, my);
    if (my === wholeRun) await parkStickers(my);
  }

  let stickersShown = 0;
  async function parkStickers(my) {
    const list = (S.stickers || []).length ? await call(pywebview.api.sticker_view()) : [];
    if (!list || my !== wholeRun) return;
    for (; stickersShown > 0; stickersShown--) W3.drop("s" + stickersShown);
    for (const st of list) {
      if (!st.quad) continue;
      const id = "s" + ++stickersShown;
      W3.add(id, { pos: new Float32Array(st.quad.flat()), uv: new Float32Array([0, 1, 1, 1, 1, 0, 0, 0]), tri: new Uint32Array([0, 1, 2, 0, 2, 3]) },
        { mode: "blend", order: 2 });
      W3.texture(st.png, true, (t) => W3.paint(id, t));
    }
  }

  function parkCam(id) {
    const wall = (x, z) => Math.min(Math.max(W3.reach([x * 5, 1.2, z * 5], [x, 0, z], 50) || 95, 60), 135);
    if (id === "home") W3.look([-8.3, 3.6, 8.3], [35, 1, -35], FAR);
    else if (id === "center") { const d = (wall(0.707, -0.707) - 6) * 0.707; W3.look([d, 10, -d], [6, 0, -6], FAR); }
    else if (id === "first") W3.look([wall(1, 0) - 3, 9, -2], [12, 0, -14], FAR);
    else if (id === "third") W3.look([2, 9, 3 - wall(0, -1)], [14, 0, -12], FAR);
    else W3.look([42, 190, -41.9], [42, 0, -42], FAR);
  }

  function pickWhole(id) {
    wholePicked = null;
    const g = wholeMeta && id !== null && wholeMeta.groups[id];
    const p = g && g.tex !== null ? wholeMeta.pictures[g.tex] : null;
    if (typeof id === "string" && id[0] === "s") $("wholeText").textContent = "One of your stickers";
    else if (g) {
      wholePicked = p && p.key;
      $("wholeText").textContent = p && p.key ? p.label : p && p.label ? p.label + " (can't be changed here)"
        : (g.name || "plain part").replace(/_/g, " ") + (S.advanced ? " (can't be changed)" : ' (turn on "Show every piece" to look for it)');
    } else $("wholeText").textContent = wholeFor === "player" ? "" : "Click any part of the park to see what it is.";
    $("wholeEdit").classList.toggle("hidden", !wholePicked);
    syncWholeInfoUI();
  }

  function fill(sel, rows, value) {
    clear(sel);
    for (const [v, text] of rows) sel.appendChild(el("option", { value: v, text, selected: v === value }));
    sel.classList.toggle("hidden", !rows.length);
  }
  async function playerBoxes() {
    if (!teamList) { const r = await quiet(pywebview.api.list_teams()); teamList = r.ok || []; }
    const lg = teamList.find((g) => g.id === pw.league) || teamList[0];
    pw.league = lg ? lg.id : null;
    const t = lg && lg.teams.find((x) => x.id === pw.team);
    if (!t) pw.team = pw.player = "";
    if (t && !t.uniforms.includes(pw.uniform)) pw.uniform = t.uniforms[0];
    const key = pw.league + "|" + pw.team;
    if (t && !rosters[key]) { const r = await quiet(pywebview.api.list_players(pw.league, pw.team)); rosters[key] = r.ok || []; }
    const men = t ? rosters[key] || [] : [];
    if (t && !men.some((p) => p.id === pw.player)) pw.player = men.length ? men[0].id : "";
    fill($("pwLeague"), teamList.map((g) => [g.id, g.name]), pw.league);
    fill($("pwTeam"), [["", "Sample player"]].concat(lg ? lg.teams.map((x) => [x.id, x.name]) : []), pw.team);
    fill($("pwPlayer"), men.map((p) => [p.id, (POSITIONS[p.position] || "?") + " · " + p.name + " #" + p.number]), pw.player);
    fill($("pwUniform"), t ? t.uniforms.map((u) => [u, u]) : [], pw.uniform);
    $("pwDoing").value = pw.doing;
  }

  async function dressPlayer() {
    const my = ++wholeRun;
    if (!pw.parts.size) sayWhole("Getting the player dressed. The first time takes a few seconds...");
    await playerBoxes();
    if (my !== wholeRun) return;
    const r = await call(pywebview.api.player3d(pw.team ? pw.league : null, pw.team || null, pw.player || null, pw.uniform, pw.doing, [...pw.parts.keys()]));
    if (my !== wholeRun) return;
    if (!r) { sayWhole("This player can't be shown."); return; }
    const now = new Set(r.parts.map((p) => p.id));
    for (const p of r.parts) {
      if (!p.pos) { pw.parts.delete(p.id); pw.parts.set(p.id, p.name); continue; }       // the newest last
      const kinds = { pos: Float32Array, uv: Float32Array, tri: Uint32Array };
      if (p.nrm) kinds.nrm = Float32Array;
      const buf = await buffers(p, kinds);
      const url = (u, colour) => new Promise((done) => (u ? W3.texture(u, colour, done) : done(null)));
      const [map, bumps] = await Promise.all([url(p.image, true), url(p.normal, false)]);
      if (my !== wholeRun) { if (map) map.dispose(); if (bumps) bumps.dispose(); return; }
      W3.add(p.id, buf, { smooth: true, mode: "solid", rough: p.rough });
      W3.paint(p.id, map, bumps);
      pw.parts.set(p.id, p.name);
    }
    W3.show(now);
    for (const id of [...pw.parts.keys()]) {                    // keep some of what was worn before: switching back is instant
      if (pw.parts.size <= 80) break;
      if (!now.has(id)) { W3.drop(id); pw.parts.delete(id); }
    }
    sayWhole("");
    $("wholeText").textContent = r.missing;
    syncWholeInfoUI();
  }

  function wireWhole() {
    fill($("wholeCam"), CAMS, "home");
    const camBox = clear($("wholeCamBtns"));
    for (const [id, label] of CAMS) {
      camBox.appendChild(el("button", {
        type: "button",
        cls: "cam-btn" + (id === "home" ? " active" : ""),
        "data-cam": id,
        "aria-pressed": String(id === "home"),
        text: label,
        onclick: () => {
          $("wholeCam").value = id;
          parkCam(id);
          syncCamButtons();
        },
      }));
    }
    $("wholeCam").addEventListener("change", () => { parkCam($("wholeCam").value); syncCamButtons(); });
    $("wholeOff").prepend(makeIcon("image"));
    $("wholeOn").prepend(makeIcon("cube"));
    $("wholeInfoBtn").appendChild(makeIcon("info"));
    $("wholeInfoBtn").addEventListener("click", (e) => {
      e.stopPropagation();
      const open = $("wholeInfoPop").classList.toggle("hidden") === false;
      $("wholeInfoBtn").classList.toggle("active", open);
      $("wholeInfoBtn").setAttribute("aria-expanded", String(open));
    });
    $("wholeOff").addEventListener("click", () => { whole = false; renderCenter(); });
    $("wholeOn").addEventListener("click", () => {
      if (whole || !wholeOk()) return;
      whole = true;
      const t = (selLook() || selSleeve() || selPatch() || currentPiece || {}).target;       // whoever the open piece is for
      if (S.mode === "equipment" && t && t.team_id) {
        Object.assign(pw, { league: t.league, team: t.team_id, uniform: t.uniforms[0] || "Home" });
        if (t.player && t.player.id) pw.player = t.player.id;
      }
      const same = wholeFor === (S.mode === "stadium" ? S.park : "player");
      renderCenter();
      if (same) openWhole();
    });
    $("wholeFly").addEventListener("click", () => {
      const on = $("wholeFly").getAttribute("aria-pressed") !== "true";
      $("wholeFly").setAttribute("aria-pressed", String(on));
      $("wholeFly").classList.toggle("active", on);
      W3.fly(on);
      W3.canvas.focus();
    });
    $("wholeEdit").addEventListener("click", () => { const k = wholePicked; if (!k) return; whole = false; selectPiece(k); });
    for (const [id, k] of [["pwLeague", "league"], ["pwTeam", "team"], ["pwPlayer", "player"], ["pwUniform", "uniform"], ["pwDoing", "doing"]]) {
      $(id).addEventListener("change", () => { pw[k] = $(id).value; dressPlayer(); });
    }
  }

  // Equipment: the piece in sample team colours on a plain player (bat and ball alone).
  async function syncGear3d() {
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    View3D.closeUp(true);
    const key = currentPiece.key, id = "gear|" + key + "|" + (currentPiece.which || 0), my = ++token3d;
    const fresh = shown3d !== id;
    if (fresh) { placeText(-1, 0); msg3d("Reading the piece in 3D..."); }
    const g = await call(pywebview.api.gear3d(key, fresh));
    if (my !== token3d) return;
    if (!g) { msg3d("The 3D view could not be made."); return; }
    if (!fresh) { View3D.setImage(g.image); return; }   // live: the paint changed, the shapes did not
    const list = [];
    for (const pl of g.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
    const b = g.body ? await buffers(g.body, { pos: Float32Array, tri: Uint32Array }) : {};
    if (my !== token3d) return;
    shown3d = id;
    outline3d = focused3d = null;
    msg3d("");
    View3D.setOutline(b.pos, b.tri);
    View3D.setPiece(list, g.image);
  }

  async function sync3d() {
    const st = selSticker();
    if (selSleeve() || selLook() || selPatch()) { if (!$("stage3d").classList.contains("hidden")) liveSleeve(); return; }
    if (currentPiece && S && S.mode === "equipment" && !$("stage3d").classList.contains("hidden")) return syncGear3d();
    if (!(currentPiece || st) || !S || S.mode !== "stadium" || S.park === "StadiumShared" ||
        $("stage3d").classList.contains("hidden")) return;
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    View3D.closeUp(false);
    if (shown3d && shown3d.startsWith("gear|")) { shown3d = null; placeText(-1, 0); }   // back from equipment
    const park = S.park, my = ++token3d;
    const key = currentPiece ? currentPiece.key : st.kind === "wall" ? wallKey(st) : "";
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
    if (!key) {                                        // a field sticker: the park and the stickers only
      if (shown3d !== park + "|") { View3D.clearPiece(); shown3d = park + "|"; focused3d = null; }
      msg3d("");
      focus3d();
      return;
    }
    if (shown3d !== park + "|" + key) {
      placeText(-1, 0);                                // Prev/Next off until the new piece's places are known
      const pc = await call(pywebview.api.piece3d(key));
      if (!pc || my !== token3d) return;
      const list = [];
      for (const pl of pc.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      if (my !== token3d) return;
      shown3d = park + "|" + key;
      focused3d = null;
      if (pc.unused) { View3D.clearPiece(); msg3d(UNUSED_3D); return; }
      msg3d("");
      View3D.setPiece(list, currentPiece ? currentPiece.image : null);   // a wall sticker: the wall plain white
      focus3d();
      return;
    }
    if (currentPiece) View3D.setImage(currentPiece.image);   // live: the picture changed, the shapes did not
    focus3d();
  }

  // The gold frame: on the picked sticker, or on the spot picked for 'Only this spot'; moves the camera only when
  // the framed thing changes.
  function focus3d() {
    if (!mounted3d) return;
    const st = selSticker();
    let q = null;
    if (st) {
      const v = stkView.get(st.n);
      q = v && v.quad;
      msg3d(v && !v.quad ? "This sticker's spot can't be read from the park (is another mod applied that changes it?)." : "");
    } else if (spotMode() && spotPick && spotPick.key === currentPiece.key && spotPick.panel === selectedPanel.label) {
      q = spotPick.quads[spotPick.spot];
    }
    const k = q ? JSON.stringify(q) : null;
    if (k !== focused3d) { focused3d = k; View3D.focus(q, !!(st && st.kind === "field")); }
    render3dHint();
  }

  function placeText(i, n) {
    place3d = { i, n };
    render3dHint();
  }

  function render3dHint() {
    const { i, n } = place3d, st = selSticker();
    let t = S && S.mode === "equipment" ? (selSleeve() ? "Plain jersey" : selPatch() ? "Plain cloth" : selLook() ? "Your colours, sample ones for the rest" : "Sample team colours") +
        (n > 1 ? " · " + (i < 0 ? "right and left" : i ? "left" : "right") : "")
      : !n ? "" : i >= 0 ? "Place " + (i + 1) + " of " + n
      : (n === 1 ? "1 place uses this picture" : n + " places use this picture");
    if (st && st.kind === "wall") {
      const c = spotCache.get(spotKey(wallKey(st), st.place, st.panel));
      t = "Place " + (st.place + 1) + (n ? " of " + n : "") + " · spot " + ((st.spot || 0) + 1) +
        (c && c.count ? " of " + c.count : "");
    } else if (st) {
      t = "Sticker " + st.n + " on the field";
    } else if (spotMode()) {
      const sp = spotPick && spotPick.key === currentPiece.key && spotPick.panel === selectedPanel.label ? spotPick : null;
      t = sp ? "Place " + (sp.place + 1) + " of " + n + " · spot " + (sp.spot + 1) + " of " + sp.count
        : "Prev / Next picks the spot";
      $("places3d").title = "Panel " + selectedPanel.label + ": " + t;
    } else {
      $("places3d").title = t;
    }
    $("places3d").textContent = t;
    $("prev3d").disabled = $("next3d").disabled = st ? st.kind !== "wall" || !n : spotMode() ? !n : n < 2;
  }

  // ---------- one team: who wears a piece or a sleeve logo ----------
  async function readTeams() {
    if (teamList) return;
    const r = await quiet(pywebview.api.list_teams());
    teamList = r.ok || [];
    renderRight();
  }

  // League, team and uniform boxes for a target ({league, team_id, team, uniforms, warn} or null) into `box`.
  function teamPicker(box, target, pick) {
    clear(box);
    const say = (text, cls) => box.appendChild(el("div", { cls: cls || "muted small-note", text }));
    if (!teamList) { say("Reading your leagues..."); readTeams(); return; }
    const saving = !!(S && S.saving);
    const lg = teamList.find((g) => g.id === ((target && target.league) || lastLeague)) || teamList[0];
    if (!lg) say("No leagues found on this PC. Start the game once, then open this again.");
    else {
      const ls = el("select", { "aria-label": "League", disabled: saving });
      for (const g of teamList) ls.appendChild(el("option", { value: g.id, text: g.name, selected: g === lg }));
      ls.addEventListener("change", () => { lastLeague = ls.value; teamPicker(box, null, pick); });
      const mine = target && target.league === lg.id ? lg.teams.find((t) => t.id === target.team_id) : null;
      const ts = el("select", { "aria-label": "Team", disabled: saving });
      if (!mine) ts.appendChild(el("option", { value: "", text: target ? target.team + " (from the pack)" : "Pick a team...", selected: true }));
      for (const t of lg.teams) ts.appendChild(el("option", { value: t.id, text: t.name, selected: t === mine }));
      ts.addEventListener("change", () => {
        const t = lg.teams.find((x) => x.id === ts.value);
        lastLeague = lg.id;
        if (t) pick(lg.id, t.id, t.uniforms);
      });
      box.append(ls, ts);
      if (mine) {
        const on = new Set(target.uniforms);
        box.appendChild(el("div", { cls: "wear-chips", role: "group", "aria-label": "Uniforms" }, mine.uniforms.map((u) =>
          el("label", { cls: "check" }, el("input", { type: "checkbox", checked: on.has(u), disabled: saving, onchange: (e) => {
            if (e.target.checked) on.add(u); else on.delete(u);
            pick(lg.id, mine.id, mine.uniforms.filter((x) => on.has(x)));
          } }), u))));
      } else if (target) say("Uniforms: " + target.uniforms.join(", "));
    }
    for (const w of (target && target.warn) || []) say(w, "warn-box");
    if (target && target.team_id && (target.twins || []).length) {
      box.appendChild(el("button", { type: "button", cls: "btn block", disabled: saving, text: "Make them different for me...",
        title: "Change one hidden option in the league save, so the game can tell these uniforms apart", onclick: () => makeDifferent(target) }));
    }
    if (S && (S.tags || []).length) {
      box.appendChild(el("button", { type: "button", cls: "btn block ghost", disabled: saving, text: "Earlier uniform changes...", onclick: earlierChanges }));
    }
  }

  // Uniforms the game can't tell apart: a hidden change in the league save, asked about every time (smb4/uniformtag.py).
  async function makeDifferent(t) {
    const p = await call(pywebview.api.tag_plan(t.league, t.team_id, t.uniforms));
    if (!p) return;
    if (!p.question) {
      tagShow(p.state);
      ui.toast("The game can tell these uniforms apart already. This pack uses them as they are now: save it to keep that.");
      return;
    }
    if (!(await ui.confirm("Make them different", p.question + "\n\nClose the game before you continue.", "Change my save", "Cancel"))) return;
    tagDone(await call(pywebview.api.tag_apply(true)), "The uniforms are different to the game now. Save this pack to keep its gear on them.");
  }

  function tagShow(state) {
    afterSleeves(state);
    if (currentPiece && S.mode === "equipment") selectGear(currentPiece.key);
  }

  async function tagDone(r, text) {
    if (!r) return;
    tagShow(r);
    if (r.tag_warn) await ui.alert(T(), r.tag_warn, true);
    if ((r.left || []).length) await ui.alert(T(), "Left as it is, because it was restyled in the game since: " + r.left.join(", ") + ".");
    if (r.packs.length && await ui.confirm("Update your other packs", "These packs were made for the uniforms as they were:\n" +
        r.packs.map((p) => p.name).join("\n") + "\nUpdate them too, so their gear stays where it was?", "Update them", "Leave them")) {
      if (await call(pywebview.api.tag_update_packs(r.packs.map((p) => p.id))) !== undefined) text += " Your other packs are updated: apply them again in the mod manager.";
    }
    ui.toast(text);
  }

  async function earlierChanges() {
    let pick;
    const rows = S.tags.map((t) => el("div", { cls: "stack" }, el("div", { text: t.team + " (" + t.league + "), " + t.when }),
      el("div", { cls: "muted small-note", text: t.text }),
      el("div", { cls: "wear-chips" }, el("button", { type: "button", cls: "btn", text: "Undo", "aria-label": "Undo the change to the " + t.team, onclick: () => pick(t.id) }))));
    const id = await ui.modal("Earlier uniform changes", el("div", { cls: "stack", style: { gap: "14px" } }, rows), [{ text: "Close", value: null, cancel: true }],
      { onOpen: (done) => { pick = done; } });
    if (id === null) return;
    const p = await call(pywebview.api.tag_undo(id));
    if (!p || !(await ui.confirm("Undo this change", p.question + "\n\nClose the game before you continue.", "Put it back", "Cancel"))) return;
    tagDone(await call(pywebview.api.tag_undo(id, true)), "The uniforms are as they were. Save this pack to keep it in step.");
  }

  // A button per item under its group's name; gives the picked item's id or null.
  function pickGrouped(title, items) {
    let pick;
    const groups = [...new Set(items.map((x) => x.group))].map((g) => el("div", { cls: "stack" }, el("div", { cls: "label", text: g }),
      el("div", { cls: "wear-chips" }, items.filter((x) => x.group === g).map((x) =>
        el("button", { type: "button", cls: "btn", text: x.label, onclick: () => pick(x.id) })))));
    return ui.modal(title, el("div", { cls: "stack", style: { gap: "14px" } }, groups), [{ text: "Cancel", value: null, cancel: true }],
      { onOpen: (done) => { pick = done; } });
  }

  // Everyone / one team on a piece of gear: a chip per version of the piece in this pack.
  function renderWear(p) {
    const box = clear($("gearWear")), saving = !!(S && S.saving);
    box.appendChild(el("div", { cls: "label", text: "Who wears it" }));
    if (p.fixed) { box.appendChild(el("div", { cls: "muted small-note", text: "Everyone. The game has one ball for all teams." })); return; }
    box.appendChild(el("div", { cls: "wear-chips" },
      (p.versions || []).map((v) => el("button", { type: "button", cls: "chip" + (v.key === p.key ? " active" : ""),
        "aria-pressed": String(v.key === p.key), onclick: () => { if (v.key !== p.key) selectGear(v.key); } },
      v.modified ? el("span", { cls: "dot", title: "Changed" }) : null, v.one ? v.team || "One team" : "Everyone")),
      el("button", { type: "button", cls: "chip", disabled: saving, text: p.key.includes("@") ? "+ Another team" : "+ One team",
        title: "Make a version of this piece that only one team wears", onclick: gearForTeam })));
    if (!p.key.includes("@")) return;
    const pick = el("div", { cls: "stack" });
    box.appendChild(pick);
    teamPicker(pick, p.target, async (league, team, uniforms) => {
      const r = await call(pywebview.api.set_gear_team(p.key, league, team, uniforms));
      if (r) applyPieceResult(r); else renderRight();
    });
    if (!p.modified) box.appendChild(el("div", { cls: "muted small-note", text: "Nothing painted on this version yet, so it is not saved in the pack." }));
  }

  async function gearForTeam() {
    const from = currentPiece.key;
    let r = await call(pywebview.api.gear_for_team(from, from.includes("@") ? "copy" : null));
    if (r && r.ask === "paint") {
      const how = await ui.modal("One Team", "You painted the " + r.label.toLowerCase() + " for everyone. What should happen to that paint?", [
        { text: "Cancel", value: null, cancel: true },
        { text: "Keep it for everyone too", value: "copy" },
        { text: "Move it to one team", value: "move", cls: "primary" },
      ]);
      if (!how) return;
      r = await call(pywebview.api.gear_for_team(from, how));
      if (r && how === "move") {
        updatePieceModified(from, false);
        if (watchedKeys[from]) { watchedKeys[r.key] = watchedKeys[from]; delete watchedKeys[from]; }
      }
    }
    if (r) applyPieceResult(r);
  }

  // ---------- sleeve logos ----------
  function sleeves() { return (S && S.sleeves) || []; }
  function selSleeve() { return S && S.mode === "equipment" && slvSel !== null ? sleeves().find((s) => s.n === slvSel) || null : null; }
  const sideOf = (s) => (s.sides.length === 2 ? "both" : s.sides[0]);
  const SIDE_TEXT = { left: "Left sleeve", right: "Right sleeve", both: "Both sleeves" };

  function renderSleeveGroup(box) {
    const list = sleeves();
    box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: "Sleeve logos" }), el("span", { text: String(list.length) })));
    box.appendChild(el("button", { type: "button", cls: "btn block add-sticker", disabled: busy || !!S.saving,
      title: "Put your own .png on one team's jersey sleeves", onclick: addSleeve }, makeIcon("shirt"), "Add a sleeve logo..."));
    for (const s of list) {
      const t = s.target;
      box.appendChild(el("button", { type: "button", cls: "piece-row" + (slvSel === s.n ? " sel" : ""), title: "Sleeve logo " + s.n,
        onclick: () => selectSleeve(s.n) },
      el("div", { cls: "piece-thumb" }, el("img", { src: s.thumb, alt: "" })),
      el("div", { cls: "piece-meta" },
        el("div", { cls: "piece-title", text: t ? t.team : "Pick a team" }),
        el("div", { cls: "piece-sub", text: SIDE_TEXT[sideOf(s)] + (t ? " · " + t.uniforms.join(", ") : "") }))));
    }
  }

  function selectSleeve(n) {
    slvSel = n;
    lookSel = patSel = null;
    slvDraft = null;
    currentPiece = null;
    afterSleeves();
  }

  function afterSleeves(state) {
    if (state) S = state;
    stripMsg = "";
    slvDraft = lookDraft = null;
    if (slvSel !== null && !selSleeve()) slvSel = null;
    if (lookSel !== null && !selLook()) lookSel = null;
    if (patSel !== null && !selPatch()) patSel = null;
    syncChangedFromState();
    renderLeft();
    renderTabs();
    renderCenter();
    renderRight();
    renderStatus();
    wholeChanged();                                   // the player in the 3D view wears it at once
  }

  async function addSleeve() {
    if (busy || S.saving) return;
    const before = new Set(sleeves().map((s) => s.n));
    const r = await call(pywebview.api.add_sleeve());
    if (!r) return;                                   // cancelled, or the refusal was shown
    S = r;
    selectSleeve(r.sleeves.find((s) => !before.has(s.n)).n);
  }

  async function sleeveCall(promise) {                // a change to the picked logo; a refusal puts the old values back
    const r = await call(promise);
    afterSleeves(r || undefined);
  }

  function renderSleeveCenter(s, look, patch) {
    $("canvasBar").classList.remove("hidden");
    $("canvasTitle").textContent = look ? look.label + " - " + lookWho(look) : patch ? patch.label + " - " + lookWho(patch) : "Sleeve logo" + (s.target ? " - " + s.target.team : "");
    for (const id of ["zoomFit", "zoom100", "zoomIn", "zoomOut", "zoomPct", "selectionPill"]) $(id).style.display = "none";
    for (const id of ["viewTabs", "stageEmpty", "texFrame", "stagePrev", "stageField", "canvasHint"]) $(id).classList.add("hidden");
    for (const id of ["stage3d", "hint3d"]) $(id).classList.remove("hidden");
    $("canvasStage").style.overflow = "hidden";
    liveSleeve();
  }

  // One 3D request at a time; what changed meanwhile is asked for right after.
  async function liveSleeve() {
    if (slvLive) { slvAgain = true; return; }
    slvLive = true;
    try { do { slvAgain = false; await (selLook() ? syncLook3d() : selPatch() ? syncPatch3d() : syncSleeve3d()); } while (slvAgain); } finally { slvLive = false; }
  }

  async function syncSleeve3d() {
    const s = selSleeve();
    if (!s) return;
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    View3D.closeUp(true);
    const id = "gear|sleeve|" + slvBody, my = ++token3d, fresh = shown3d !== id;
    if (fresh) { placeText(-1, 0); msg3d("Reading the jersey in 3D..."); }
    const r = await quiet(pywebview.api.sleeve3d(s.n, slvBody, fresh, slvDraft));
    if (my !== token3d) return;
    if (r.error) { msg3d(r.error); return; }
    if (fresh) {
      const list = [];
      for (const pl of r.ok.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      const b = await buffers(r.ok.body, { pos: Float32Array, tri: Uint32Array });
      if (my !== token3d) return;
      list[0].view = [-1.35, 0.75];                    // the arms hang out to the side: look from there, a bit from above
      list[1].view = [1.35, 0.75];
      list[2].rest = true;
      shown3d = id;
      outline3d = focused3d = null;
      View3D.setOutline(b.pos, b.tri);
      View3D.setPiece(list, r.ok.image);
      slvShown = "";
    } else {
      View3D.setImage(r.ok.image);
    }
    msg3d("");
    const at = s.n + sideOf(s);
    if (slvShown !== at) { slvShown = at; View3D.go(sideOf(s) === "right" ? 0 : 1); }
  }

  // ---------- gear looks ----------
  function looks() { return (S && S.looks) || []; }
  function selLook() { return S && S.mode === "equipment" && lookSel !== null ? looks().find((x) => x.n === lookSel) || null : null; }
  const lookWho = (x) => !x.target ? "Pick a team" : x.target.player ? x.target.player.name : x.target.team;
  const POSITIONS = ["", "P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"];

  function renderLookGroup(box) {
    const list = looks();
    box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: "Gear and clothes" }), el("span", { text: String(list.length) })));
    box.appendChild(el("button", { type: "button", cls: "btn block add-sticker", disabled: busy || !!S.saving,
      title: "A new shape or exact colours for one team or one player", onclick: addLook }, "Add gear or clothes..."));
    for (const x of list) {
      const t = x.target, shape = x.styles.find((s) => s.id === x.style);
      box.appendChild(el("button", { type: "button", cls: "piece-row" + (lookSel === x.n ? " sel" : ""), title: "Gear look " + x.n,
        onclick: () => selectLook(x.n) },
      el("div", { cls: "piece-thumb look-dots" }, x.parts.map((p) => x.colours[p.id] || p.usual).filter(Boolean).slice(0, 4).map((c) => el("span", { style: { background: c } }))),
      el("div", { cls: "piece-meta" },
        el("div", { cls: "piece-title", text: lookWho(x) }),
        el("div", { cls: "piece-sub", text: x.label + (x.style === "game" || x.team_only ? "" : " · " + shape.label) + (t && t.player ? " · " + t.team : t && x.team_only ? " · " + t.uniforms.join(", ") : "") }))));
    }
  }

  function selectLook(n) {
    lookSel = n;
    slvSel = patSel = null;
    currentPiece = null;
    afterSleeves();
  }

  async function addLook() {
    if (busy || S.saving) return;
    if (!lookPieces) lookPieces = await call(pywebview.api.look_pieces());
    if (!lookPieces) return;
    const piece = await pickGrouped("What should look different?", lookPieces);
    if (!piece) return;
    const before = new Set(looks().map((x) => x.n));
    const r = await call(pywebview.api.add_look(piece));
    if (!r) return;
    S = r;
    selectLook(r.looks.find((x) => !before.has(x.n)).n);
  }

  async function syncLook3d() {
    const x = selLook();
    if (!x) return;
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    View3D.closeUp(true, x.rough);
    const id = ["look", x.piece, x.style, x.target && x.target.player ? x.target.player.name : "", x.closed].join("|"), my = ++token3d, fresh = shown3d !== id;
    if (fresh) { placeText(-1, 0); msg3d("Reading the gear in 3D..."); }
    const r = await quiet(pywebview.api.look3d(x.n, fresh, lookDraft && { colours: lookDraft }));
    if (my !== token3d) return;
    if (r.error) { msg3d(r.error); return; }
    if (fresh) {
      const list = [];
      for (const pl of r.ok.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      const b = await buffers(r.ok.body, { pos: Float32Array, tri: Uint32Array });
      if (my !== token3d) return;
      if (x.piece === "elbow_guard") list[0].view = [list[0].pos[0] < 0 ? -2.6 : 2.6, 1.4];     // it sits on the back of the arm
      shown3d = id;
      outline3d = focused3d = null;
      slvShown = "";
      View3D.setOutline(b.pos, b.tri);
      View3D.setPiece(list, r.ok.image);
      if (x.piece === "neck" && list[0]) View3D.go(0);
    } else {
      View3D.setImage(r.ok.image);
    }
    msg3d(x.closed ? "This jersey has no buttons, so it stays closed." : fresh && !r.ok.places.length ? "The game has none of its own: pick another shape to see one." : "");
  }

  const lookCall = async (promise) => { afterSleeves((await call(promise)) || undefined); };
  const lookColours = (colours) => lookCall(pywebview.api.update_look(lookSel, { colours }));

  // The whole team, or one of its players (the game finds them by face, hair, body and hands).
  function playerPicker(box, x, pick) {
    clear(box);
    const t = x.target;
    if (!t || !t.team_id) { if (t && t.player) box.appendChild(el("div", { cls: "muted small-note", text: "Player: " + t.player.name })); return; }
    const key = t.league + "|" + t.team_id;
    if (!rosters[key]) {
      box.appendChild(el("div", { cls: "muted small-note", text: "Reading the players..." }));
      quiet(pywebview.api.list_players(t.league, t.team_id)).then((r) => { rosters[key] = r.ok || []; renderRight(); });
      return;
    }
    const sel = el("select", { "aria-label": "Player", disabled: !!S.saving });
    const mine = t.player && rosters[key].find((p) => p.id === t.player.id || (!t.player.id && p.name === t.player.name));
    sel.appendChild(el("option", { value: "", text: "The whole team", selected: !t.player }));
    if (t.player && !mine) sel.appendChild(el("option", { value: "?", text: t.player.name + " (from the pack)", selected: true }));
    for (const p of rosters[key]) {
      sel.appendChild(el("option", { value: p.id, text: (POSITIONS[p.position] || "?") + " · " + p.name + " #" + p.number, selected: p === mine }));
    }
    sel.addEventListener("change", () => { if (sel.value !== "?") pick(sel.value || null); });
    box.appendChild(sel);
  }

  function renderLookRight(x) {
    const saving = !!S.saving;
    $("rightTitle").textContent = x.clothes ? "These clothes" : "This gear look";
    $("lookName").textContent = x.label;
    $("lookNote").textContent = x.note;
    teamPicker($("lookTeam"), x.target, (league, team, uniforms) => lookCall(pywebview.api.set_look_team(x.n, league, team, uniforms)));
    $("lookPlayer").classList.toggle("hidden", x.team_only && !(x.target && x.target.player));
    playerPicker($("lookPlayer"), x, (id) => lookCall(pywebview.api.set_look_player(x.n, id)));
    const st = clear($("lookStyles"));
    $("lookStyleBlock").classList.toggle("hidden", x.styles.length < 2);
    $("lookStyleLabel").textContent = x.rough ? "Finish" : "Shape";
    st.setAttribute("aria-label", x.rough ? "Finish" : "Shape");
    const chip = (box, label, id, on) => box.appendChild(el("button", { type: "button", cls: "chip" + (on ? " active" : ""), disabled: saving,
      "aria-pressed": String(on), onclick: () => lookCall(pywebview.api.update_look(x.n, { style: id })) }, label));
    const has = (id) => x.styles.some((s) => s.id === id), base = x.style.replace(/_under$/, ""), under = base !== x.style;
    for (const s of x.styles) if (!s.id.endsWith("_under")) chip(st, s.label, under && has(s.id + "_under") ? s.id + "_under" : s.id, s.id === base);
    const wear = clear($("lookWear"));           // a necklace: over or under the jersey
    wear.classList.toggle("hidden", !has(base + "_under"));
    if (has(base + "_under")) { chip(wear, "Over the jersey", base, !under); chip(wear, "Under the jersey", base + "_under", under); }
    const box = clear($("lookColours"));
    $("lookColourBlock").classList.toggle("hidden", !x.parts.length || (x.clothes && x.style === "game"));
    const team = (x.target && x.target.colours) || [];
    $("lookColourNote").textContent = (team.length ? "Click one of the team's colours, pick your own" : "Pick a colour") + " or type its hex code. Empty the box to get the " + (x.clothes ? "usual colour back." : "game's own colour back.");
    for (const p of x.parts) {
      const c = x.colours[p.id];
      const pick = el("input", { type: "color", value: (c || p.usual || "#808080").toLowerCase(), cls: c || p.usual ? "" : "unset", disabled: saving, "aria-label": p.label + " colour" });
      const hex = el("input", { type: "text", value: c || "", placeholder: p.usual || p.unset || (x.clothes ? "None" : "Game's own"), maxLength: 7, spellcheck: false, disabled: saving,
        "aria-label": p.label + " colour as hex" });
      pick.addEventListener("input", () => { hex.value = pick.value.toUpperCase(); lookDraft = { [p.id]: pick.value }; liveSleeve(); });
      pick.addEventListener("change", () => lookColours({ [p.id]: pick.value }));
      hex.addEventListener("change", () => {
        const v = hex.value.trim();
        lookColours({ [p.id]: v ? (v.startsWith("#") ? v : "#" + v) : null });
      });
      box.appendChild(el("div", { cls: "look-row" }, el("span", { text: p.label }), pick, hex,
        team.length ? el("div", { cls: "team-dots", role: "group", "aria-label": p.label + ": team colours" }, team.map((o) =>
          el("button", { type: "button", cls: c === o.hex ? "active" : "", disabled: saving, title: o.name + " (" + o.hex + ")", "aria-label": o.name,
            "aria-pressed": String(c === o.hex), style: { background: o.hex }, onclick: () => lookColours({ [p.id]: o.hex }) }))) : null));
    }
    $("lookLogoBtn").classList.toggle("hidden", x.piece !== "neck" || x.style === "game");
    for (const id of ["lookUndoBtn", "lookRemoveBtn", "lookLogoBtn"]) $(id).disabled = saving;
  }

  function wireLooks() {
    $("lookLogoBtn").addEventListener("click", () => addPatch(lookSel));
    $("lookUndoBtn").addEventListener("click", () => lookCall(pywebview.api.undo_look()));
    $("lookRemoveBtn").addEventListener("click", async () => {
      const x = selLook();
      if (!x || !(await ui.confirm(T(), "Take this look out of the pack?", "Remove look", "Keep it"))) return;
      lookCall(pywebview.api.remove_look(x.n));
    });
  }

  // ---------- patches ----------
  function patches() { return (S && S.patches) || []; }
  function selPatch() { return S && S.mode === "equipment" && patSel !== null ? patches().find((x) => x.n === patSel) || null : null; }

  function renderPatchGroup(box) {
    const list = patches();
    box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: "Patches" }), el("span", { text: String(list.length) })));
    box.appendChild(el("button", { type: "button", cls: "btn block add-sticker", disabled: busy || !!S.saving,
      title: "Put your own .png on a jersey, cap, helmet, pants or turtleneck", onclick: () => addPatch() }, "Add a patch..."));
    for (const x of list) {
      box.appendChild(el("button", { type: "button", cls: "piece-row" + (patSel === x.n ? " sel" : ""), title: "Patch " + x.n,
        onclick: () => selectPatch(x.n) },
      el("div", { cls: "piece-thumb" }, el("img", { src: x.thumb, alt: "" })),
      el("div", { cls: "piece-meta" },
        el("div", { cls: "piece-title", text: lookWho(x) }),
        el("div", { cls: "piece-sub", text: x.label + (x.target ? " · " + (x.target.player ? x.target.team : x.target.uniforms.join(", ")) : "") }))));
    }
  }

  function selectPatch(n) {
    patSel = n;
    slvSel = lookSel = null;
    currentPiece = null;
    afterSleeves();
  }

  async function readPlaces() {
    if (!patPlaces) patPlaces = await call(pywebview.api.patch_places());
    return patPlaces;
  }

  async function addPatch(look) {                     // look: a collar's logo, for whoever wears it
    if (busy || S.saving || !(await readPlaces())) return;
    const place = await pickGrouped("Where should the patch go?", look ? patPlaces.filter((p) => p.id.startsWith("collar_")) : patPlaces);
    if (!place) return;
    const before = new Set(patches().map((x) => x.n));
    const r = await call(pywebview.api.add_patch(place, null, look || null));
    if (!r) return;                                   // cancelled, or the refusal was shown
    S = r;
    selectPatch(r.patches.find((x) => !before.has(x.n)).n);
  }

  async function syncPatch3d() {
    const x = selPatch(), t = x && x.target;
    if (!x) return;
    if (!mounted3d) { View3D.mount($("stage3d")); View3D.onPlace(placeText); mounted3d = true; }
    View3D.resize();
    View3D.closeUp(true);
    const id = ["patch", x.place, slvBody, t && t.team_id, t && t.uniforms[0], t && t.player && t.player.name].join("|"), my = ++token3d, fresh = shown3d !== id;
    if (fresh) { placeText(-1, 0); msg3d("Reading the clothes in 3D..."); }
    const r = await quiet(pywebview.api.patch3d(x.n, slvBody, fresh, slvDraft));
    if (my !== token3d) return;
    if (r.error) { msg3d(r.error); return; }
    if (fresh) {
      const list = [];
      for (const pl of r.ok.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      const b = await buffers(r.ok.body, { pos: Float32Array, tri: Uint32Array });
      if (my !== token3d) return;
      list[0].view = r.ok.view;
      if (list[1]) list[1].rest = true;                // the camera goes to the spot of the patch
      shown3d = id;
      outline3d = focused3d = null;
      slvShown = "";
      View3D.setOutline(b.pos, b.tri);
      View3D.setPiece(list, r.ok.image);
      if (list[1] || r.ok.view) View3D.go(0);
    } else if (r.ok.places) {                         // a collar: its cloth goes round the logo
      const list = [];
      for (const pl of r.ok.places) list.push(await buffers(pl, { pos: Float32Array, uv: Float32Array, tri: Uint32Array }));
      if (my !== token3d) return;
      View3D.setPiece(list, r.ok.image, true);
    } else {
      View3D.setImage(r.ok.image);
    }
    msg3d("");
  }

  const patCall = (promise) => sleeveCall(promise);
  function renderPatchRight(x) {
    $("rightTitle").textContent = "This patch";
    $("patThumb").src = x.thumb;
    $("patName").textContent = "Patch " + x.n;
    $("patNote").textContent = x.note || "";
    teamPicker($("patTeam"), x.target, (league, team, uniforms) => patCall(pywebview.api.set_patch_team(x.n, league, team, uniforms)));
    playerPicker($("patPlayer"), x, (id) => patCall(pywebview.api.set_patch_player(x.n, id)));
    const sel = clear($("patPlace"));
    if (!patPlaces) readPlaces().then((l) => { if (l) renderRight(); });
    for (const g of new Set((patPlaces || []).map((p) => p.group))) {
      sel.appendChild(el("optgroup", { label: g }, patPlaces.filter((p) => p.group === g).map((p) => el("option", { value: p.id, text: p.label, selected: p.id === x.place }))));
    }
    renderNumbers("pat_", PAT, Object.assign({}, x, slvDraft));
    $("patHideRow").classList.toggle("hidden", !x.can_hide);
    $("patHide").checked = x.hide_logo;
    $("patBody").value = slvBody;
    $("patBodyBlock").classList.toggle("hidden", !!(x.target && x.target.player) || !["jersey", "pants"].includes(x.part));
    for (const id of ["patPlace", "patHide", "patPicBtn", "patUndoBtn", "patRemoveBtn"]) $(id).disabled = !!S.saving;
  }

  function wirePatches() {
    for (const [v, text] of BODIES) $("patBody").appendChild(el("option", { value: v, text }));
    $("patBody").addEventListener("change", () => { slvBody = $("patBody").value; liveSleeve(); });
    $("patPlace").addEventListener("change", () => patCall(pywebview.api.update_patch(patSel, { place: $("patPlace").value })));
    $("patHide").addEventListener("change", () => patCall(pywebview.api.update_patch(patSel, { hide_logo: $("patHide").checked })));
    wireNumbers("pat_", PAT, selPatch, (n, v) => patCall(pywebview.api.update_patch(n, v)));
    $("patPicBtn").addEventListener("click", async () => { const r = await call(pywebview.api.patch_picture(patSel)); if (r) afterSleeves(r); });
    $("patUndoBtn").addEventListener("click", async () => { const r = await call(pywebview.api.undo_patch()); if (r) afterSleeves(r); });
    $("patRemoveBtn").addEventListener("click", async () => {
      const x = selPatch();
      if (!x || !(await ui.confirm(T(), "Take this patch out of the pack?", "Remove patch", "Keep it"))) return;
      patCall(pywebview.api.remove_patch(x.n));
    });
  }

  const SLV = { size: 100, up: 100, front: 100, turn: 1 };   // metres -> centimetres; degrees stay
  const PAT = { size: 100, up: 100, across: 100, turn: 1 };
  function renderNumbers(pre, map, s) {
    for (const [k, f] of Object.entries(map)) {
      const v = String(num(s[k] * f));
      for (const id of [pre + k, pre + k + "_n"]) if (document.activeElement !== $(id)) $(id).value = v;
    }
  }

  function renderSleeveRight(s) {
    $("rightTitle").textContent = "This sleeve logo";
    $("slvThumb").src = s.thumb;
    $("slvName").textContent = "Sleeve logo " + s.n;
    $("slvWhere").textContent = SIDE_TEXT[sideOf(s)];
    teamPicker($("slvTeam"), s.target, (league, team, uniforms) => sleeveCall(pywebview.api.set_sleeve_team(s.n, league, team, uniforms)));
    document.querySelectorAll("[data-side]").forEach((b) => b.classList.toggle("active", b.dataset.side === sideOf(s)));
    renderNumbers("slv_", SLV, Object.assign({}, s, slvDraft));
    $("slvBody").value = slvBody;
    const saving = !!S.saving;
    for (const id of ["slvPicBtn", "slvUndoBtn", "slvRemoveBtn"]) $(id).disabled = saving;
  }

  // Slider + number box per setting: live in 3D while the slider moves, sent to `update` when it is let go.
  function wireNumbers(pre, map, get, update) {
    for (const [k, f] of Object.entries(map)) {
      const slider = $(pre + k), box = $(pre + k + "_n");
      slider.addEventListener("input", () => {
        slvDraft = { [k]: parseFloat(slider.value) / f };
        box.value = slider.value;
        liveSleeve();
      });
      const send = (from) => () => {
        const s = get(), v = parseFloat(from.value) / f;
        if (!s) return;
        if (!isFinite(v)) { renderNumbers(pre, map, s); return; }
        from.blur();                                   // so the kept value is shown again
        update(s.n, { [k]: v });
      };
      slider.addEventListener("change", send(slider));
      box.addEventListener("change", send(box));
    }
  }

  function wireSleeves() {
    for (const [v, text] of BODIES) $("slvBody").appendChild(el("option", { value: v, text }));
    $("slvBody").addEventListener("change", () => { slvBody = $("slvBody").value; liveSleeve(); });
    document.querySelectorAll("[data-side]").forEach((b) => b.addEventListener("click", () => {
      if (slvSel !== null) sleeveCall(pywebview.api.update_sleeve(slvSel, { sides: b.dataset.side === "both" ? ["left", "right"] : [b.dataset.side] }));
    }));
    wireNumbers("slv_", SLV, selSleeve, (n, v) => sleeveCall(pywebview.api.update_sleeve(n, v)));
    $("slvPicBtn").addEventListener("click", async () => {
      const r = await call(pywebview.api.sleeve_picture(slvSel));
      if (r) afterSleeves(r);
    });
    $("slvUndoBtn").addEventListener("click", async () => {
      const r = await call(pywebview.api.undo_sleeve());
      if (r) afterSleeves(r);
    });
    $("slvRemoveBtn").addEventListener("click", async () => {
      const s = selSleeve();
      if (!s || !(await ui.confirm(T(), "Take this sleeve logo out of the pack?", "Remove Sleeve Logo", "Keep it"))) return;
      sleeveCall(pywebview.api.remove_sleeve(s.n));
    });
  }

  // ---------- stickers ----------
  const R2 = Math.SQRT1_2;
  function stickers() { return (S && S.stickers) || []; }
  function selSticker() { return stkSel === null ? null : stickers().find((s) => s.n === stkSel) || null; }
  function stickerPark() { return !!(S && S.mode === "stadium" && S.game && S.park && S.park !== "StadiumShared"); }
  function wallKey(st) { return S.park + "|" + st.texture; }
  function spotKey(key, place, panel) { return S.park + "|" + key + "|" + place + "|" + panel; }
  function spotMode() {
    return !!(currentPiece && onlySpot && selectedPanel && currentPiece.panels && currentPiece.panels.length);
  }
  const num = (v) => Math.round(v * 100) / 100;
  const turnShown = (t) => { const v = ((t % 360) + 360) % 360; return v > 180 ? v - 360 : v; };

  // A call whose refusal goes to the status strip instead of a dialog: {ok} or {error}.
  async function quiet(promise) {
    try { return (await promise) || { error: "No answer from the tool." }; } catch (e) { return { error: String(e) }; }
  }
  async function working(promise) {                 // the footer's 'Working...' while Python reads the park
    document.body.classList.add("busy");
    try { return await promise; } finally { document.body.classList.toggle("busy", busy); }
  }
  function setStrip(msg) { stripMsg = msg || ""; renderStatus(); }

  function stickerWhere(st) {
    if (st.kind === "wall") {
      const p = parkPieces.find((x) => x.key === wallKey(st));
      return (p ? p.label : "Wall") + ": panel " + st.panel + ", place " + (st.place + 1) + ", spot " + ((st.spot || 0) + 1);
    }
    return "Field: " + num(st.w) + " × " + num(st.h) + " m" + (st.turn ? ", turned " + Math.round(turnShown(st.turn)) + "°" : "");
  }

  function renderStickerGroup(box) {
    const list = stickers();
    box.appendChild(el("div", { cls: "group-hdr" }, el("span", { text: "Stickers" }), el("span", { text: String(list.length) })));
    box.appendChild(el("button", {
      type: "button", cls: "btn block add-sticker", disabled: busy || !!S.saving || list.length >= 16,
      title: list.length >= 16 ? "At most 16 stickers per park in one pack." : "Put your own picture on the field (PNG, see-through kept)",
      onclick: addSticker,
    }, makeIcon("image"), "Add a sticker..."));
    for (const st of list) {
      box.appendChild(el("button", {
        type: "button", cls: "piece-row" + (stkSel === st.n ? " sel" : ""), title: "Sticker " + st.n,
        onclick: () => selectSticker(st.n),
      },
        el("div", { cls: "piece-thumb" }, st.thumb ? el("img", { src: st.thumb, alt: "" }) : el("span", { text: "#" + st.n })),
        el("div", { cls: "piece-meta" },
          el("div", { cls: "piece-title", text: "Sticker " + st.n }),
          el("div", { cls: "piece-sub", text: stickerWhere(st) }))));
    }
  }

  function selectSticker(n) {
    stkSel = n;
    stkEdit = null;
    currentPiece = null;
    selectedPanel = null;
    selectedBox = null;
    stripMsg = "";
    const st = selSticker();
    if (st && st.kind === "wall") view = "3d";
    renderLeft();
    renderTabs();
    renderCenter();
    renderRight();
    renderStatus();
  }

  // After any sticker call that returned the state: redraw everything that shows stickers.
  function afterStickers(state) {
    if (state) { S = state; stripMsg = ""; }
    if (stkSel !== null && !selSticker()) stkSel = null;
    stkEdit = null;
    syncChangedFromState();
    renderLeft();
    renderCenter();
    renderRight();
    renderStatus();
  }

  // The pictures (as the game gets them) and 3D corners of the stickers, fetched again when the list changes.
  async function syncStickerView() {
    if (!stickerPark() || !parkPieces.length) return;
    const list = stickers();
    const sig = S.park + JSON.stringify(list.map((s) => Object.assign({}, s, { thumb: "" })));
    if (sig === stkViewSig) return;
    stkViewSig = sig;
    const r = list.length ? await quiet(pywebview.api.sticker_view()) : { ok: [] };
    if (sig !== stkViewSig) return;
    if (r.error) { setStrip(r.error); return; }
    stkView = new Map(r.ok.map((s) => [s.n, s]));
    View3D.setStickers(r.ok);
    paintField();
    if (selSticker()) renderRight();                   // the picture as the game gets it
    if (!$("stage3d").classList.contains("hidden")) focus3d();
  }

  async function addSticker() {
    if (!stickerPark() || busy || S.saving) return;
    const before = new Set(stickers().map((s) => s.n));
    const r = await working(call(pywebview.api.add_sticker()));
    if (!r) return;                                   // cancelled, or the refusal was shown
    const nw = r.stickers.find((s) => !before.has(s.n));
    afterStickers(r);
    if (nw) { view = "flat"; selectSticker(nw.n); }
  }

  async function commitSticker(rec) {
    const r = await quiet(pywebview.api.update_sticker(rec.n, num(rec.x), num(rec.y), num(rec.w), num(rec.h),
      num(rec.turn), !!rec.paint));
    if (r.error) { stkEdit = null; afterStickers(); setStrip(r.error); return; }
    afterStickers(r.ok);
  }

  async function undoSticker() {
    const r = await call(pywebview.api.undo_sticker());
    if (r) afterStickers(r);
  }

  async function removeSticker() {
    const st = selSticker();
    if (!st || !(await ui.confirm(T(), "Take Sticker " + st.n + " out of the pack?", "Remove Sticker", "Keep it"))) return;
    const r = await call(pywebview.api.remove_sticker(st.n));
    if (r) { stkSel = null; afterStickers(r); }
  }

  function renderStickerCenter(st) {
    const wall = st.kind === "wall", is3d = wall || view === "3d";
    $("canvasBar").classList.remove("hidden");
    $("canvasTitle").textContent = "Sticker " + st.n;
    $("viewTabs").classList.remove("hidden");
    $("view3d").textContent = "3D";
    $("viewFlat").disabled = wall;                    // a wall sticker sits on its wall spot: 3D only
    $("viewFlat").classList.toggle("active", !is3d);
    $("view3d").classList.toggle("active", is3d);
    for (const id of ["zoomFit", "zoom100", "zoomIn", "zoomOut", "zoomPct", "selectionPill"]) $(id).style.display = "none";
    for (const id of ["stageEmpty", "texFrame", "stagePrev"]) $(id).classList.add("hidden");
    $("stageField").classList.toggle("hidden", is3d);
    $("stage3d").classList.toggle("hidden", !is3d);
    $("canvasHint").classList.toggle("hidden", is3d);
    $("hint3d").classList.toggle("hidden", !is3d);
    $("zoomTip").style.display = "none";
    $("canvasStage").style.overflow = "hidden";
    if (is3d) { sync3d(); return; }
    $("canvasHintText").textContent = "Centre field is up. Drag the sticker to move it, drag a corner to size it.";
    drawField();
  }

  function msgField(text) {
    $("msgField").textContent = text || "";
    $("msgField").classList.toggle("hidden", !text);
  }

  async function drawField() {
    const park = S.park;
    if (!fieldMap || fieldMap.park !== park) {
      if (fieldMapPark === park) return;
      fieldMapPark = park;
      msgField("Reading the field from above...");
      const r = await working(quiet(pywebview.api.field_map()));
      fieldMapPark = null;
      if (!S || S.park !== park) return;
      if (r.error) { msgField("The field map could not be made: " + r.error); return; }
      const img = new Image();
      img.src = r.ok.png;
      try { await img.decode(); } catch (e) { msgField("The field map could not be shown."); return; }
      fieldMap = { park, img, t: r.ok.transform };
      msgField("");
    }
    paintField();
  }

  // Field metres (x = RF line, y = LF line, as stickers.field_quad) <-> canvas pixels, seen from above, centre field
  // up, home plate near the bottom: pixel x = cx + r (x - y), pixel y = cy - r (x + y).
  function fieldLayout() {
    const c = $("fieldCanvas"), W = c.clientWidth || 1, H = c.clientHeight || 1;
    const BACK = 30, DEEP = 128, SIDE = 95;           // metres shown: behind home, to deep CF, either side
    const r = Math.min(H / ((BACK + DEEP) * Math.SQRT2), W / (2 * SIDE * Math.SQRT2));
    return { W, H, r, cx: W / 2, cy: H - BACK * Math.SQRT2 * r };
  }
  const m2s = (L, x, y) => [L.cx + L.r * (x - y), L.cy - L.r * (x + y)];
  const s2m = (L, X, Y) => { const u = (X - L.cx) / L.r, v = (L.cy - Y) / L.r; return [(u + v) / 2, (v - u) / 2]; };

  function fieldCorners(st) {                         // bottom-left, bottom-right, top-right, top-left (metres)
    const a = (45 + st.turn) * Math.PI / 180, up = [Math.cos(a), Math.sin(a)], rt = [up[1], -up[0]];
    return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) =>
      [st.x + (rt[0] * i * st.w + up[0] * j * st.h) / 2, st.y + (rt[1] * i * st.w + up[1] * j * st.h) / 2]);
  }
  function inSticker(st, x, y) {                      // (across, up) of a field point in the sticker's own frame
    const a = (45 + st.turn) * Math.PI / 180, up = [Math.cos(a), Math.sin(a)], rt = [up[1], -up[0]];
    const dx = x - st.x, dy = y - st.y;
    return [dx * rt[0] + dy * rt[1], dx * up[0] + dy * up[1]];
  }

  function stickerImg(n) {
    const v = stkView.get(n);
    if (!v || !v.png) return null;
    let img = stkImgs.get(v.png);
    if (!img) {
      if (stkImgs.size > 40) stkImgs.clear();
      img = new Image();
      img.onload = () => paintField();
      img.src = v.png;
      stkImgs.set(v.png, img);
    }
    return img.complete && img.naturalWidth ? img : null;
  }

  function paintField() {
    const st = selSticker(), c = $("fieldCanvas");
    if (!st || st.kind !== "field" || $("stageField").classList.contains("hidden")) return;
    const L = fieldLayout(), dpr = window.devicePixelRatio || 1;
    if (c.width !== Math.round(L.W * dpr) || c.height !== Math.round(L.H * dpr)) {
      c.width = Math.round(L.W * dpr);
      c.height = Math.round(L.H * dpr);
    }
    const g = c.getContext("2d");
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, c.width, c.height);
    if (!fieldMap || fieldMap.park !== S.park) return;
    const [k, x0, y0] = fieldMap.t, a = L.r / k;
    g.setTransform(dpr * a, -dpr * a, -dpr * a, -dpr * a, dpr * (L.cx + L.r * (x0 - y0)), dpr * (L.cy - L.r * (x0 + y0)));
    g.drawImage(fieldMap.img, 0, 0);
    const [hx, hy] = m2s(L, 0, 0);                    // home plate: a small white mark
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = "#ffffff";
    g.beginPath(); g.arc(hx, hy, 3, 0, 2 * Math.PI); g.fill();
    for (const s of stickers()) {
      if (s.kind !== "field") continue;
      const rec = s.n === st.n && stkEdit ? stkEdit : s;
      const q = fieldCorners(rec).map(([x, y]) => m2s(L, x, y));     // BL, BR, TR, TL on screen
      const img = stickerImg(s.n);
      if (img) {
        const [bl, , tr, tl] = q;
        g.setTransform(dpr * (tr[0] - tl[0]) / img.naturalWidth, dpr * (tr[1] - tl[1]) / img.naturalWidth,
          dpr * (bl[0] - tl[0]) / img.naturalHeight, dpr * (bl[1] - tl[1]) / img.naturalHeight, dpr * tl[0], dpr * tl[1]);
        g.drawImage(img, 0, 0);
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
      const sel = s.n === st.n;
      g.beginPath();
      q.forEach(([X, Y], i) => (i ? g.lineTo(X, Y) : g.moveTo(X, Y)));
      g.closePath();
      if (!img) { g.fillStyle = "rgba(41, 182, 246, .35)"; g.fill(); }
      g.lineWidth = sel ? 2 : 1;
      g.setLineDash(sel ? [] : [4, 3]);
      g.strokeStyle = sel ? "#f5c542" : "rgba(255, 255, 255, .7)";
      g.stroke();
      g.setLineDash([]);
      if (sel) {
        g.fillStyle = "#f5c542";
        for (const [X, Y] of q) g.fillRect(X - 4.5, Y - 4.5, 9, 9);
        const tx = (q[2][0] + q[3][0]) / 2, ty = (q[2][1] + q[3][1]) / 2;   // the picture's top edge
        g.beginPath(); g.arc(tx, ty, 3, 0, 2 * Math.PI); g.fill();
      }
    }
  }

  function wireField() {
    const c = $("fieldCanvas");
    const at = (e) => { const b = c.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    const corner = (L, st, X, Y) => {               // a small sticker keeps its middle for moving
      const near = Math.min(9, Math.max(3, Math.min(st.w, st.h) * L.r * Math.SQRT2 / 4));
      return fieldCorners(st).map(([x, y]) => m2s(L, x, y)).findIndex(([px, py]) => Math.hypot(px - X, py - Y) <= near);
    };
    const inside = (st, x, y) => { const [u, v] = inSticker(st, x, y); return Math.abs(u) <= st.w / 2 && Math.abs(v) <= st.h / 2; };
    c.addEventListener("pointerdown", (e) => {
      let st = selSticker();
      if (!st || st.kind !== "field" || e.button !== 0 || !fieldMap) return;
      const L = fieldLayout(), [X, Y] = at(e), [x, y] = s2m(L, X, Y);
      let mode = corner(L, st, X, Y) >= 0 ? "size" : inside(st, x, y) ? "move" : null;
      if (!mode) {                                    // another field sticker under the pointer: pick it
        const other = stickers().find((s) => s.kind === "field" && s.n !== st.n && inside(s, x, y));
        if (!other) return;
        selectSticker(other.n);
        st = other;
        mode = "move";
      }
      e.preventDefault();
      c.setPointerCapture(e.pointerId);
      stkEdit = Object.assign({}, st);
      stkDrag = { id: e.pointerId, mode, x, y, st: Object.assign({}, st), moved: false };
    });
    c.addEventListener("pointermove", (e) => {
      const L = fieldLayout(), [X, Y] = at(e), [x, y] = s2m(L, X, Y);
      if (!stkDrag || e.pointerId !== stkDrag.id) {
        const st = selSticker();
        c.style.cursor = st && st.kind === "field" ? (corner(L, st, X, Y) >= 0 ? "nwse-resize" : inside(st, x, y) ? "move" : "default") : "default";
        return;
      }
      const d = stkDrag, s0 = d.st;
      d.moved = true;
      if (d.mode === "move") {
        stkEdit = Object.assign({}, s0, { x: s0.x + x - d.x, y: s0.y + y - d.y });
      } else {                                        // corners size it round its middle
        const [u, v] = inSticker(s0, x, y);
        let w = 2 * Math.abs(u), h = 2 * Math.abs(v);
        if (!$("stkStretch").checked) { const f = Math.max(w / s0.w, h / s0.h); w = s0.w * f; h = s0.h * f; }
        const f = Math.min(Math.max(1, 0.5 / Math.min(w, h)), 60 / Math.max(w, h));   // 0.5 .. 60 m
        stkEdit = Object.assign({}, s0, { w: w * f, h: h * f });
      }
      paintField();
      renderStickerNumbers(stkEdit);
    });
    const end = (e) => {
      if (!stkDrag || e.pointerId !== stkDrag.id) return;
      const d = stkDrag;
      stkDrag = null;
      if (c.hasPointerCapture(e.pointerId)) c.releasePointerCapture(e.pointerId);
      if (d.moved && stkEdit) commitSticker(stkEdit);
      else { stkEdit = null; paintField(); }
    };
    c.addEventListener("pointerup", end);
    c.addEventListener("pointercancel", end);
    new ResizeObserver(() => paintField()).observe(c);

    // the sticker's number boxes, slider and check boxes
    const edited = (fn) => () => {
      const st = selSticker();
      if (!st || st.kind !== "field") return;
      const rec = Object.assign({}, st);
      fn(rec);
      if ([rec.x, rec.y, rec.w, rec.h, rec.turn].some((v) => !isFinite(v))) { renderStickerNumbers(st); return; }
      commitSticker(rec);
    };
    const val = (id) => parseFloat($(id).value);
    const place = (rec) => { const a = val("stkAcross"), d = val("stkDeep"); rec.x = (d + a) * R2; rec.y = (d - a) * R2; };
    for (const id of ["stkAcross", "stkDeep", "stkW", "stkH", "stkTurn"]) {
      $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") $(id).blur(); });   // Enter = done typing
    }
    $("stkAcross").addEventListener("change", edited(place));
    $("stkDeep").addEventListener("change", edited(place));
    $("stkW").addEventListener("change", edited((rec) => {
      const w = val("stkW");
      if (!$("stkStretch").checked) rec.h = rec.h * w / rec.w;
      rec.w = w;
    }));
    $("stkH").addEventListener("change", edited((rec) => {
      const h = val("stkH");
      if (!$("stkStretch").checked) rec.w = rec.w * h / rec.h;
      rec.h = h;
    }));
    $("stkTurn").addEventListener("change", edited((rec) => { rec.turn = ((val("stkTurn") % 360) + 360) % 360; }));
    $("stkTurnSlider").addEventListener("input", () => {
      const st = selSticker();
      if (!st || st.kind !== "field") return;
      stkEdit = Object.assign({}, st, { turn: (val("stkTurnSlider") + 360) % 360 });
      $("stkTurn").value = val("stkTurnSlider");
      paintField();
    });
    $("stkTurnSlider").addEventListener("change", edited((rec) => { rec.turn = (val("stkTurnSlider") + 360) % 360; }));
    $("stkPaint").addEventListener("change", edited((rec) => { rec.paint = $("stkPaint").checked; }));
    $("stkUndoBtn").addEventListener("click", undoSticker);
    $("stkRemoveBtn").addEventListener("click", removeSticker);
  }

  function renderStickerNumbers(st) {
    const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = String(num(v)); };
    set("stkAcross", (st.x - st.y) * R2);
    set("stkDeep", (st.x + st.y) * R2);
    set("stkW", st.w);
    set("stkH", st.h);
    set("stkTurn", turnShown(st.turn));
    if (document.activeElement !== $("stkTurnSlider")) $("stkTurnSlider").value = String(Math.round(turnShown(st.turn)));
  }

  function renderStickerRight(st) {
    $("rightTitle").textContent = "This Sticker";
    $("stkThumb").src = (stkView.get(st.n) || {}).png || st.thumb || "";
    $("stkName").textContent = "Sticker " + st.n;
    $("stkWhere").textContent = stickerWhere(st);
    const field = st.kind === "field";
    $("stkFieldBlock").classList.toggle("hidden", !field);
    $("stkWallBlock").classList.toggle("hidden", field);
    if (field) {
      renderStickerNumbers(stkEdit || st);
      $("stkPaint").checked = !!st.paint;
    }
    const saving = !!(S && S.saving);
    $("stkUndoBtn").disabled = saving;
    $("stkRemoveBtn").disabled = saving;
  }

  // ---------- 'Only this spot': Prev / Next step through every spot of the panel, place by place ----------
  async function spotsAt(key, place, panel) {
    const k = spotKey(key, place, panel);
    if (spotCache.has(k)) return spotCache.get(k);
    const r = await working(quiet(pywebview.api.wall_spots_count(key, place, panel)));
    if (r.error) return { count: 0, quads: [], error: r.error };    // not kept: it may be a passing refusal
    spotCache.set(k, r.ok);
    return r.ok;
  }

  // The next spot (dir +1 / -1) after cur ({place, spot} or null), skipping places where the panel can't take one.
  async function stepSpot(dir, key, panel, cur, n) {
    if (cur) {
      const c = await spotsAt(key, cur.place, panel), s = cur.spot + dir;
      if (s >= 0 && s < c.count) return { place: cur.place, spot: s, count: c.count, quads: c.quads };
    }
    let place = cur ? cur.place : (dir > 0 ? -1 : n), why = "";
    for (let i = 0; i < n; i++) {
      place = (place + dir + n) % n;
      const c = await spotsAt(key, place, panel);
      if (c.count) return { place, spot: dir > 0 ? 0 : c.count - 1, count: c.count, quads: c.quads };
      why = why || c.error || "";
    }
    return { error: why || "Panel " + panel + " doesn't show anywhere on this wall where a sticker can go." };
  }

  async function step3d(dir) {
    const st = selSticker();
    if (!place3d.n && (spotMode() || (st && st.kind === "wall"))) return;   // the 3D view doesn't know the places yet
    if (st && st.kind === "wall") {
      const r = await stepSpot(dir, wallKey(st), st.panel, { place: st.place, spot: st.spot || 0 }, place3d.n);
      if (r.error) { setStrip(r.error); return; }
      if (r.place === st.place && r.spot === (st.spot || 0)) return;
      const m = await quiet(pywebview.api.move_wall_sticker(st.n, r.place, r.spot));
      if (m.error) { setStrip(m.error); return; }
      afterStickers(m.ok);
      return;
    }
    if (spotMode()) {
      const key = currentPiece.key, panel = selectedPanel.label;
      const cur = spotPick && spotPick.key === key && spotPick.panel === panel ? spotPick : null;
      const r = await stepSpot(dir, key, panel, cur, place3d.n);
      if (r.error) { setStrip(r.error); return; }
      spotPick = Object.assign({ key, panel }, r);
      setStrip("");
      focus3d();
      return;
    }
    if (dir > 0) View3D.next(); else View3D.prev();
  }

  async function putWallSticker() {
    if (!selectedPanel) {
      await ui.alert(T(), "First click the wall panel your picture goes on (Flat view).");
      return;
    }
    const key = currentPiece.key, panel = selectedPanel.label;
    const sp = spotPick && spotPick.key === key && spotPick.panel === panel ? spotPick : null;
    if (!sp) {
      await ui.alert(T(), "Now pick the spot: in the 3D view, click Prev / Next until the gold frame is where your picture goes.");
      view = "3d";
      renderCenter();
      return;
    }
    const before = new Set(stickers().map((s) => s.n));
    const r = await call(pywebview.api.wall_sticker(key, sp.place, panel, null, sp.spot));
    if (!r) return;
    const nw = r.stickers.find((s) => !before.has(s.n));
    afterStickers(r);
    if (nw) ui.toast("Sticker " + nw.n + " is on panel " + panel + " (place " + (sp.place + 1) + ", spot " + (sp.spot + 1) + ").");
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
    const st = selSticker(), sl = selSleeve(), lk = selLook(), pt = selPatch();
    $("stickerActions").classList.toggle("hidden", !st);
    $("sleeveActions").classList.toggle("hidden", !sl);
    $("lookActions").classList.toggle("hidden", !lk);
    $("patchActions").classList.toggle("hidden", !pt);
    if (pt) {
      for (const id of ["emptyActions", "stadiumActions", "gearActions"]) $(id).classList.add("hidden");
      renderPatchRight(pt);
      return;
    }
    if (lk) {
      for (const id of ["emptyActions", "stadiumActions", "gearActions"]) $(id).classList.add("hidden");
      renderLookRight(lk);
      return;
    }
    if (sl) {
      for (const id of ["emptyActions", "stadiumActions", "gearActions"]) $(id).classList.add("hidden");
      renderSleeveRight(sl);
      return;
    }
    if (st) {
      for (const id of ["emptyActions", "stadiumActions", "gearActions"]) $(id).classList.add("hidden");
      renderStickerRight(st);
      return;
    }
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
      $("rightTitle").textContent = "Change this piece";
      const isCol = !!currentPiece.colour;          // score bug tints: a colour, not a picture
      $("colourBlock").classList.toggle("hidden", !isCol);
      for (const id of ["putPicBtn", "fitBlock", "blankBtn", "testBlock"]) $(id).classList.toggle("hidden", isCol);
      const walls = !isCol && !!(currentPiece.panels && currentPiece.panels.length);
      $("onlySpotBlock").classList.toggle("hidden", !walls);
      $("onlySpot").checked = onlySpot;
      if (walls && onlySpot) $("fitBlock").classList.add("hidden");   // a spot sticker covers its panel
      if (isCol && $("colourInput").value.toUpperCase() !== currentPiece.colour) $("colourInput").value = currentPiece.colour;
      const wp = watchedKeys[currentPiece.key];
      $("watchPill").classList.toggle("hidden", !wp);
      if (wp) {
        $("watchPillText").textContent = "Watching work file — save PNG in your editor to update live.";
        $("watchPill").title = wp;
      }
    } else if (isEq) {
      $("rightTitle").textContent = "Gear details and actions";
      $("gearItemName").textContent = currentPiece.label;
      const notes = [currentPiece.scope_note, currentPiece.colour_note].filter(Boolean).join(" ");
      $("gearScopeNote").textContent = notes;

      $("gearMirrorNote").classList.toggle("hidden", !currentPiece.mirror_note);
      if (currentPiece.mirror_note) $("gearMirrorNote").textContent = currentPiece.mirror_note;

      renderWear(currentPiece);

      const legend = clear($("gearLegendBox"));
      if (currentPiece.fixed) {
        legend.appendChild(el("div", { style: { fontWeight: 600, fontSize: "12.5px" },
          text: "Fixed colours: what you paint is what you get." }));
      } else {
        legend.appendChild(el("div", { cls: "label", style: { marginBottom: "2px" }, text: "Paint with" }));
        for (const z of currentPiece.zones || []) {
          legend.appendChild(el("div", { cls: "zone-row" },
            el("span", { cls: "swatch", style: { background: ZONE_HEX[z.colour] || "#888" } }),
            el("span", null, el("b", { text: ZONE_NAME[z.colour] || z.colour }), " = " + z.label)));
        }
        legend.appendChild(el("div", { cls: "zone-row" },
          el("span", { cls: "swatch", style: { background: "#000000" } }),
          el("span", null, el("b", { text: "Black" }), " = No colour")));
        legend.appendChild(el("div", { cls: "muted", style: { fontSize: "12px", marginTop: "2px" },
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
        ? "What you paint is what you get"
        : "Sample team colours (navy, gold, white)";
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
    stkSel = slvSel = lookSel = patSel = null;
    teamList = null;
    for (const k of Object.keys(rosters)) delete rosters[k];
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
      stkSel = null;
      spotPick = null;
      stripMsg = "";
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
    stkSel = null;
    stripMsg = "";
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
    slvSel = lookSel = patSel = null;
    stripMsg = "";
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
    markGear();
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
    if (onlySpot && currentPiece.panels && currentPiece.panels.length) { await putWallSticker(); return; }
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
    stkSel = slvSel = lookSel = patSel = null;
    teamList = null;
    for (const k of Object.keys(rosters)) delete rosters[k];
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
        if (onlySpot) renderStatus();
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

  ui.on("whole3d", (data) => {
    if (!data || !S || data.park !== S.park || !whole) return;
    if (data.state === "building") {
      const pct = Math.round(50 * data.done / Math.max(data.total, 1));
      showWholeProgress(pct, "Reading stadium files...", "Only slow the first time — saved on your PC for next time.");
    } else if (data.state === "error") {
      showWholeError("Can't show the park: " + data.message);
    } else {
      showWholeProgress(50, "Building the park and loading textures...", "Only slow the first time — saved on your PC for next time.");
      buildPark();
    }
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
    stkSel = slvSel = lookSel = patSel = null;
    teamList = null;
    for (const k of Object.keys(rosters)) delete rosters[k];
    spotPick = null;
    stripMsg = "";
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
    } else if (data.look) selectLook(data.look);
    else if (data.sleeve) selectSleeve(data.sleeve);
    else if (data.patch) selectPatch(data.patch);
    ui.toast("Opened '" + (S.name || (S.opened && S.opened.id) || "pack") + "' for editing.");
  });

  ui.on("piece_updated", (data) => {
    if (!data) return;
    wholeChanged();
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
          background: "var(--bg2)", border: "1px solid var(--line)", fontFamily: "Consolas, monospace", fontSize: "12px",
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
    $("statusIcon").appendChild(makeIcon("shield"));
    $("searchIcon").appendChild(makeIcon("search"));
    $("openPackBtn").prepend(makeIcon("folder"));
    $("gameMenuBtn").appendChild(makeIcon("settings"));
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

    const toggleGamePop = (show) => {
      const pop = $("gamePopover");
      const btn = $("gameMenuBtn");
      const next = show !== undefined ? show : pop.hidden;
      pop.hidden = !next;
      btn.setAttribute("aria-expanded", String(next));
      if (next) {
        const r = btn.getBoundingClientRect();
        const pw = pop.offsetWidth || 360;
        pop.style.left = Math.max(8, Math.min(window.innerWidth - pw - 8, r.right - pw)) + "px";
        pop.style.top = (r.bottom + 6) + "px";
      }
    };
    $("gameMenuBtn").addEventListener("click", (e) => { e.stopPropagation(); toggleGamePop(); });
    document.addEventListener("pointerdown", (e) => {
      const pop = $("gamePopover");
      if (!pop.hidden && !pop.contains(e.target) && !$("gameMenuBtn").contains(e.target)) toggleGamePop(false);
      const infoPop = $("wholeInfoPop");
      if (!infoPop.classList.contains("hidden") && !infoPop.contains(e.target) && !$("wholeInfoBtn").contains(e.target)) {
        infoPop.classList.add("hidden");
        $("wholeInfoBtn").classList.remove("active");
        $("wholeInfoBtn").setAttribute("aria-expanded", "false");
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        toggleGamePop(false);
        $("wholeInfoPop").classList.add("hidden");
        $("wholeInfoBtn").classList.remove("active");
        $("wholeInfoBtn").setAttribute("aria-expanded", "false");
      }
    });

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

    wireWhole();
    $("zoomFit").addEventListener("click", () => { zoomMode = "fit"; applyZoom(); });
    $("viewFlat").addEventListener("click", () => { view = "flat"; stripMsg = ""; renderCenter(); renderStatus(); });
    $("view3d").addEventListener("click", () => { view = "3d"; stripMsg = ""; renderCenter(); renderStatus(); });
    $("prev3d").addEventListener("click", () => step3d(-1));
    $("next3d").addEventListener("click", () => step3d(1));
    $("onlySpot").addEventListener("change", () => {
      onlySpot = $("onlySpot").checked;
      renderRight();
      renderStatus();
      focus3d();
    });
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
    wireField();
    wireSleeves();
    wireLooks();
    wirePatches();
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
