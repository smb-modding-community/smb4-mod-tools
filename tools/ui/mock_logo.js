// DEV ONLY: stand-in for pywebview.api so logo.html?mock can be previewed in a browser.
// Never loaded in the real window (logo.html only loads it when the URL starts with ?mock).
(function () {
  const AREA_TXT = { colour1: "Colour 1", colour2: "Colour 2", keep: "Keep as is" };
  const ok = (v) => Promise.resolve({ ok: v });
  const err = (msg) => Promise.resolve({ error: msg });

  function rolesText(roles) {
    const n = roles.filter((r) => r !== "keep").length;
    return (n >= 2 ? "2 colours" : "1 colour") + (roles.includes("keep") ? " + kept outline" : "");
  }

  function drawChecker(ctx, size) {
    ctx.fillStyle = "#c8c8c8";
    ctx.fillRect(0, 0, size, size);
    ctx.fillStyle = "#969696";
    const step = 8;
    for (let y = 0; y < size; y += step) {
      for (let x = ((y / step) % 2) * step; x < size; x += step * 2) {
        ctx.fillRect(x, y, step, step);
      }
    }
  }

  function makePiecePng(shape, roles, size) {
    const cv = document.createElement("canvas");
    cv.width = size;
    cv.height = size;
    const ctx = cv.getContext("2d");
    const s = size / 72;
    ctx.scale(s, s);
    const c1 = "#ececec";
    const c2 = roles.includes("colour2") ? "#5488d6" : "#ececec";
    const stroke = roles.includes("keep") ? "#1b2130" : c1;
    ctx.lineWidth = 3;
    ctx.lineJoin = "round";
    ctx.fillStyle = c1;
    ctx.strokeStyle = stroke;

    if (shape === "shades") {
      ctx.fillRect(10, 26, 22, 16);
      ctx.fillRect(40, 26, 22, 16);
      ctx.strokeRect(10, 26, 22, 16);
      ctx.strokeRect(40, 26, 22, 16);
      ctx.fillStyle = c2;
      ctx.fillRect(32, 30, 8, 5);
    } else if (shape === "knight") {
      ctx.beginPath();
      ctx.moveTo(20, 60); ctx.lineTo(52, 60); ctx.lineTo(48, 42);
      ctx.lineTo(54, 24); ctx.lineTo(40, 12); ctx.lineTo(24, 20);
      ctx.lineTo(28, 32); ctx.lineTo(18, 40); ctx.closePath();
      ctx.fill(); ctx.stroke();
    } else if (shape === "star") {
      ctx.beginPath();
      for (let i = 0; i < 10; i++) {
        const r = i % 2 === 0 ? 26 : 11;
        const a = -Math.PI / 2 + (i * Math.PI) / 5;
        const x = 36 + Math.cos(a) * r, y = 36 + Math.sin(a) * r;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (shape === "diamond") {
      ctx.beginPath();
      ctx.moveTo(36, 10); ctx.lineTo(60, 36); ctx.lineTo(36, 62); ctx.lineTo(12, 36);
      ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c2;
      ctx.beginPath();
      ctx.moveTo(36, 21); ctx.lineTo(49, 36); ctx.lineTo(36, 51); ctx.lineTo(23, 36);
      ctx.closePath(); ctx.fill();
    } else if (shape === "hex") {
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3 - Math.PI / 6;
        const x = 36 + Math.cos(a) * 26, y = 36 + Math.sin(a) * 26;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c2;
      ctx.beginPath(); ctx.arc(36, 36, 10, 0, Math.PI * 2); ctx.fill();
    } else if (shape === "bolt") {
      ctx.beginPath();
      ctx.moveTo(40, 10); ctx.lineTo(18, 40); ctx.lineTo(34, 40);
      ctx.lineTo(28, 62); ctx.lineTo(54, 30); ctx.lineTo(38, 30);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (shape === "shield") {
      ctx.beginPath();
      ctx.moveTo(16, 14); ctx.lineTo(56, 14); ctx.lineTo(54, 42);
      ctx.lineTo(36, 60); ctx.lineTo(18, 42); ctx.closePath();
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = c2;
      ctx.fillRect(24, 24, 24, 10);
    } else if (shape === "crown") {
      ctx.beginPath();
      ctx.moveTo(14, 52); ctx.lineTo(14, 24); ctx.lineTo(26, 36);
      ctx.lineTo(36, 18); ctx.lineTo(46, 36); ctx.lineTo(58, 24);
      ctx.lineTo(58, 52); ctx.closePath();
      ctx.fill(); ctx.stroke();
    } else if (shape === "ring") {
      ctx.beginPath(); ctx.arc(36, 36, 24, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c2;
      ctx.beginPath(); ctx.arc(36, 36, 11, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.beginPath(); ctx.roundRect(14, 16, 44, 40, 8); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c2;
      ctx.beginPath(); ctx.arc(36, 36, 10, 0, Math.PI * 2); ctx.fill();
    }
    return cv.toDataURL("image/png");
  }

  const PIECE_SPECS = [
    ["Prop", "Pixel Shades", ["colour1", "keep"], "shades"],
    ["Prop", "Chess Knight", ["colour1", "colour2", "keep"], "knight"],
    ["Prop", "Birthday Cake", ["colour1", "colour2", "keep"], "box"],
    ["Prop", "Chair", ["colour1"], "box"],
    ["Prop", "Harp", ["colour1", "colour2"], "crown"],
    ["Prop", "House", ["colour1", "colour2", "keep"], "shield"],
    ["Prop", "Rose", ["colour1", "colour2"], "ring"],
    ["Prop", "Sock", ["colour1", "colour2"], "knight"],
    ["Prop", "Ribbon", ["colour1", "keep"], "diamond"],
    ["Prop", "Chess Queen", ["colour1", "colour2", "keep"], "crown"],
    ["Prop", "Megaphone", ["colour1", "colour2"], "bolt"],
    ["Prop", "Stopwatch", ["colour1", "keep"], "ring"],
    ["Mascot", "Compass Star", ["colour1", "colour2", "keep"], "star"],
    ["Mascot", "Steel Anvil", ["colour1", "colour2"], "box"],
    ["Mascot", "Lighthouse", ["colour1", "colour2", "keep"], "shield"],
    ["Mascot", "Thunderbolt", ["colour1", "keep"], "bolt"],
    ["Mascot", "Harbor Gull", ["colour1", "colour2", "keep"], "crown"],
    ["Mascot", "Iron Phoenix", ["colour1", "colour2", "keep"], "star"],
    ["Mascot", "Rocket Badger", ["colour1", "colour2"], "knight"],
    ["Mascot", "Coral Kraken", ["colour1", "colour2", "keep"], "ring"],
    ["Mascot", "Timber Wolf", ["colour1", "colour2", "keep"], "knight"],
    ["Mascot", "Golden Owl", ["colour1", "colour2", "keep"], "hex"],
    ["Shape", "Diamond Frame", ["colour1"], "diamond"],
    ["Shape", "Hex Crest", ["colour1", "colour2"], "hex"],
    ["Shape", "Banner Stripe", ["colour1"], "box"],
    ["Shape", "Sunburst Ring", ["colour1", "colour2"], "ring"],
    ["Shape", "Shield Border", ["colour1", "keep"], "shield"],
    ["Shape", "Twin Chevron", ["colour1", "colour2"], "bolt"],
    ["Shape", "Crown Arch", ["colour1", "colour2", "keep"], "crown"],
    ["Shape", "Starburst Badge", ["colour1", "colour2"], "star"],
  ];

  const PIECES = PIECE_SPECS.map(([type, label, roles, shape]) => ({
    name: label,
    label,
    type,
    _roles: roles,
    roles: rolesText(roles),
    image40: makePiecePng(shape, roles, 40),
    image72: makePiecePng(shape, roles, 72),
  }));
  const BY_NAME = Object.fromEntries(PIECES.map((p) => [p.name.toLowerCase(), p]));

  function drawLogoThumb(kind, paletteOverride) {
    const size = 96;
    const cv = document.createElement("canvas");
    cv.width = size;
    cv.height = size;
    const ctx = cv.getContext("2d");
    drawChecker(ctx, size);
    const c = paletteOverride || null;
    if (kind === "pilots") {
      ctx.fillStyle = c ? c[0] : "#163263";
      ctx.strokeStyle = c ? c[1] : "#f5c542";
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(48, 10); ctx.lineTo(82, 26); ctx.lineTo(76, 68);
      ctx.lineTo(48, 86); ctx.lineTo(20, 68); ctx.lineTo(14, 26); ctx.closePath();
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = c ? c[2] : "#29b6f6";
      ctx.beginPath();
      ctx.moveTo(22, 44); ctx.lineTo(48, 30); ctx.lineTo(74, 44); ctx.lineTo(48, 54); ctx.closePath();
      ctx.fill();
      ctx.fillStyle = c ? c[3] : "#f4f6fb";
      ctx.beginPath(); ctx.arc(48, 60, 12, 0, Math.PI * 2); ctx.fill();
    } else if (kind === "crest") {
      ctx.fillStyle = c ? c[0] : "#1d3557";
      ctx.strokeStyle = c ? c[1] : "#f5c542";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(48, 48, 36, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c ? c[3] : "#f4f6fb";
      ctx.beginPath();
      ctx.moveTo(40, 72); ctx.lineTo(44, 34); ctx.lineTo(52, 34); ctx.lineTo(56, 72); ctx.closePath();
      ctx.fill();
      ctx.fillStyle = c ? c[2] : "#e04848";
      ctx.beginPath();
      ctx.moveTo(41, 34); ctx.lineTo(55, 34); ctx.lineTo(52, 22); ctx.lineTo(44, 22); ctx.closePath();
      ctx.fill();
      ctx.fillStyle = c ? c[1] : "#f5c542";
      ctx.beginPath(); ctx.moveTo(58, 26); ctx.lineTo(80, 20); ctx.lineTo(80, 34); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(38, 26); ctx.lineTo(16, 20); ctx.lineTo(16, 34); ctx.closePath(); ctx.fill();
    } else if (kind === "comet") {
      ctx.fillStyle = c ? c[0] : "#7b1fa2";
      ctx.strokeStyle = c ? c[1] : "#ffd54f";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(16, 76); ctx.lineTo(50, 20); ctx.lineTo(80, 44); ctx.closePath();
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = c ? c[2] : "#4fc3f7";
      ctx.beginPath(); ctx.arc(62, 34, 14, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.fillStyle = c ? c[0] : "#1b5e20";
      ctx.strokeStyle = c ? c[1] : "#ffe082";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.roundRect(16, 18, 64, 60, 12); ctx.fill(); ctx.stroke();
      ctx.fillStyle = c ? c[2] : "#ef5350";
      ctx.beginPath(); ctx.arc(48, 48, 16, 0, Math.PI * 2); ctx.fill();
    }
    return cv.toDataURL("image/png");
  }

  function renderGameView(r) {
    const roles = r.piece._roles;
    const mapped = r.colours.map((c) => {
      let eff = c.area;
      if (eff === "colour2" && !roles.includes("colour2")) eff = "colour1";
      if (eff === "keep" && !roles.includes("keep")) eff = "colour1";
      if (eff === "colour1") return "#1e783c";
      if (eff === "colour2") return "#f0aa14";
      return c.rgb;
    });
    const have = ["colour1", "colour2", "keep"].filter((x) => roles.includes(x));
    let note = "Preview with example colours (Colour 1 green, Colour 2 gold); in the game you pick them like for any piece. This piece has " +
      have.map((x) => (x === "keep" ? "a kept layer" : AREA_TXT[x])).join(", ") + ".";
    const used = new Set(r.colours.map((c) => c.area));
    if (used.has("colour2") && !roles.includes("colour2")) {
      note += " It has no Colour 2: those parts use Colour 1 (choose a piece with 3 layers for two colours).";
    }
    if (used.has("keep") && !roles.includes("keep")) {
      note += " It has no kept layer: 'Keep as is' parts use Colour 1.";
    }
    return { game_preview: drawLogoThumb(r.art, mapped), note };
  }

  let modName = "Harbor City Logos";
  let gameDir = "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Super Mega Baseball 4";
  let dirty = false;
  let savedNames = new Set();
  let nextId = 3;

  const rows = [
    {
      id: 1,
      file: "harbor_pilots.png",
      art: "pilots",
      thumb: drawLogoThumb("pilots"),
      label: "Harbor Pilots",
      auto_label: "Pixel Shades",
      mode: "own",
      piece: BY_NAME["pixel shades"],
      colours: [
        { rgb: "#163263", area: "colour1" },
        { rgb: "#f5c542", area: "colour2" },
        { rgb: "#29b6f6", area: "colour2" },
        { rgb: "#f4f6fb", area: "keep" },
      ],
    },
    {
      id: 2,
      file: "beacon_crest.png",
      art: "crest",
      thumb: drawLogoThumb("crest"),
      label: "Beacon Crest",
      auto_label: "Chess Knight",
      mode: "game",
      piece: BY_NAME["chess knight"],
      colours: [
        { rgb: "#1d3557", area: "colour1" },
        { rgb: "#f5c542", area: "colour2" },
        { rgb: "#e04848", area: "colour2" },
        { rgb: "#f4f6fb", area: "keep" },
      ],
    },
  ];

  const EXTRA_SAMPLES = [
    { file: "comet_strikers.png", label: "Comet Strikers", art: "comet", colours: ["#7b1fa2", "#ffd54f", "#4fc3f7", "#f4f6fb"] },
    { file: "iron_anchors.png", label: "Iron Anchors", art: "anchor", colours: ["#1b5e20", "#ffe082", "#ef5350", "#f4f6fb"] },
    { file: "sunburst_aces.png", label: "Sunburst Aces", art: "pilots", colours: ["#b71c1c", "#ffd54f", "#ffffff", "#212121"] },
  ];
  let sampleIdx = 0;

  function viewRow(r) {
    const gv = r.mode === "game" ? renderGameView(r) : { game_preview: null, note: "" };
    return {
      id: r.id,
      file: r.file,
      thumb: r.thumb,
      label: r.label,
      mode: r.mode,
      piece: {
        name: r.piece.name,
        label: r.piece.label,
        type: r.piece.type,
        image: r.piece.image40,
        roles: r.piece.roles,
      },
      colours: r.mode === "game" ? r.colours.map((c) => ({ rgb: c.rgb, area: c.area })) : [],
      game_preview: gv.game_preview,
      note: gv.note,
    };
  }

  function findRow(id) {
    return rows.find((r) => r.id === id) || null;
  }

  function emit(kind, data) {
    if (typeof ui !== "undefined" && ui.onEvent) ui.onEvent({ kind, data });
  }

  let busy = false;
  const api = {
    state: () => ok({
      version: "2.1.0",
      title: "SMB4 Logo Tool 2.1.0 (preview)",
      areas: AREA_TXT,
      game: gameDir,
      count: PIECES.length,
      name: modName,
      rows: rows.map(viewRow),
      busy,
    }),

    load: () => {
      if (!gameDir) return err("Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder.");
      busy = true;
      setTimeout(() => emit("log", "Reading the game's logo pieces... 0/" + PIECES.length), 30);
      setTimeout(() => emit("log", "Reading the game's logo pieces... 15/" + PIECES.length), 110);
      setTimeout(() => {
        busy = false;
        emit("catalog", { count: PIECES.length });
        emit("done", "Read the logo pieces");
      }, 200);
      return ok(true);
    },

    pick_game: () => {
      api.load();
      return ok(gameDir);
    },

    pieces: () => {
      const taken = new Set(rows.map((r) => r.piece.name.toLowerCase()));
      return ok(PIECES.map((p) => ({
        name: p.name,
        label: p.label,
        type: p.type,
        roles: p.roles,
        image: p.image72,
        taken: taken.has(p.name.toLowerCase()),
      })));
    },

    set_name: (name) => {
      modName = String(name || "").trim();
      return ok(true);
    },

    add_pngs: () => {
      const taken = new Set(rows.map((r) => r.piece.name.toLowerCase()));
      const free = PIECES.find((p) => !taken.has(p.name.toLowerCase()));
      if (!free) {
        return ok({ rows: [], skipped: ["new_logo.png (every piece is used already)"] });
      }
      const s = EXTRA_SAMPLES[sampleIdx % EXTRA_SAMPLES.length];
      sampleIdx += 1;
      const r = {
        id: nextId++,
        file: s.file,
        art: s.art,
        thumb: drawLogoThumb(s.art),
        label: free.label,
        auto_label: free.label,
        mode: "own",
        piece: free,
        colours: [
          { rgb: s.colours[0], area: "colour1" },
          { rgb: s.colours[1], area: "colour2" },
          { rgb: s.colours[2], area: "colour2" },
          { rgb: s.colours[3], area: "keep" },
        ],
      };
      rows.push(r);
      dirty = true;
      return ok({ rows: [viewRow(r)], skipped: [] });
    },

    remove: (id) => {
      const idx = rows.findIndex((r) => r.id === id);
      if (idx === -1) return err("That logo is not in the list any more.");
      rows.splice(idx, 1);
      dirty = true;
      return ok(true);
    },

    set_piece: (id, name) => {
      const r = findRow(id);
      if (!r) return err("That logo is not in the list any more.");
      const p = BY_NAME[String(name || "").toLowerCase()];
      if (!p) return err("That piece is not in the game's logo editor.");
      if (rows.some((o) => o !== r && o.piece.name.toLowerCase() === p.name.toLowerCase())) {
        return err(p.label + " is already used by another logo in this mod.");
      }
      if (!r.label.trim() || r.label.trim() === r.auto_label) {
        r.label = p.label;
      }
      r.piece = p;
      r.auto_label = p.label;
      dirty = true;
      return ok(viewRow(r));
    },

    set_label: (id, label) => {
      const r = findRow(id);
      if (!r) return err("That logo is not in the list any more.");
      r.label = String(label || "");
      dirty = true;
      return ok(viewRow(r));
    },

    set_mode: (id, mode) => {
      const r = findRow(id);
      if (!r) return err("That logo is not in the list any more.");
      if (mode !== "own" && mode !== "game") return err("Unknown colour choice: " + mode);
      r.mode = mode;
      dirty = true;
      return ok(viewRow(r));
    },

    set_area: (id, index, area) => {
      const r = findRow(id);
      if (!r) return err("That logo is not in the list any more.");
      const idx = Number(index);
      if (r.mode !== "game" || !AREA_TXT[area] || idx < 0 || idx >= r.colours.length) {
        return err("Pick 'Colour it in the game' first.");
      }
      r.colours[idx].area = area;
      dirty = true;
      return ok(viewRow(r));
    },

    save: (name, add, replace) => {
      if (!rows.length) return err("Add at least one logo PNG first.");
      if (name !== undefined && name !== null) modName = String(name).trim();
      const nm = modName || "My logos";
      const slug = nm.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "my-logos";
      const folder = "C:\\Users\\You\\SMB4 Mods\\" + slug;
      if (savedNames.has(slug) && !replace) {
        return ok({ ask: "replace", name: nm, path: folder, old_form: slug.includes("old") });
      }
      savedNames.add(slug);
      dirty = false;
      const picks = rows.map((r) => r.piece.type + " '" + (r.label.trim() || r.piece.label) + "'");
      return ok({ name: nm, folder, zip: folder + ".zip", added: !!add, picks });
    },

    has_changes: () => ok(rows.length > 0 && dirty),
    close_request: () => ok(rows.length > 0 && dirty ? "ask_unsaved" : "close"),
    close_answer: () => ok(true),
  };

  window.pywebview = { api };
  window.dispatchEvent(new Event("pywebviewready"));
})();
