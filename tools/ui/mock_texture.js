// DEV ONLY: a stand-in for pywebview.api so texture.html can be previewed in a browser (open texture.html?mock).
// Never loaded in the real window (texture.html only loads it when the URL starts with ?mock).
// All sample images are drawn on a canvas (no external image files, no real brands).
(function () {
  const ok = (v) => Promise.resolve({ ok: v });
  const err = (msg) => Promise.resolve({ error: msg });
  const emit = (kind, data) => {
    setTimeout(() => { if (typeof ui !== "undefined" && ui.onEvent) ui.onEvent({ kind, data }); }, 15);
  };

  function makeCanvas(w, h, drawFn) {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const ctx = c.getContext("2d");
    if (drawFn) drawFn(ctx, w, h);
    return c;
  }

  function dataUrl(w, h, drawFn) {
    return makeCanvas(w, h, drawFn).toDataURL("image/png");
  }

  function drawWallArt(ctx, w, h, title) {
    ctx.fillStyle = "#17382b";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#21523f";
    ctx.lineWidth = 2;
    for (let x = w / 4; x < w; x += w / 4) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h * 0.75); ctx.stroke(); }
    for (let y = h / 4; y < h * 0.75; y += h / 4) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }

    const sign = (x, y, bw, bh, bg, border, t1, t2, c2) => {
      ctx.fillStyle = bg; ctx.fillRect(x, y, bw, bh);
      ctx.strokeStyle = border; ctx.lineWidth = 2; ctx.strokeRect(x, y, bw, bh);
      ctx.fillStyle = "#ffffff"; ctx.font = "bold " + Math.round(bh * 0.25) + "px Segoe UI, sans-serif";
      ctx.textAlign = "center"; ctx.fillText(t1, x + bw / 2, y + bh * 0.48);
      ctx.fillStyle = c2; ctx.font = "bold " + Math.round(bh * 0.15) + "px Segoe UI, sans-serif";
      ctx.fillText(t2, x + bw / 2, y + bh * 0.74);
    };
    const m = Math.round(w * 0.025);
    const cw = Math.round(w * 0.5 - m * 2);
    const ch = Math.round(h * 0.25 - m * 2);
    sign(m, m, cw, ch, "#10254a", "#29b6f6", "PINEWOOD", "ROASTERS", "#f5c542");
    sign(w * 0.5 + m, m, cw, ch, "#7c1d1d", "#f07272", "ROCKET SODA", "ZERO GRAVITY FIZZ", "#ffd2d2");
    sign(m, h * 0.25 + m, cw, ch, "#17345c", "#4b6ea8", "ANCHOR MOTORS", "EST. 1984", "#cfe3ff");
    sign(w * 0.5 + m, h * 0.25 + m, cw, ch, "#1d4232", "#4fd27a", title || "OUTFIELD", "NORTH BAY", "#bdf5cc");

    ctx.fillStyle = "#133024";
    ctx.fillRect(0, h * 0.5, w, h * 0.25);
    ctx.fillStyle = "#f5c542";
    ctx.font = "900 " + Math.round(h * 0.075) + "px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("330", w * 0.14, h * 0.65);
    ctx.fillText("405", w * 0.50, h * 0.65);
    ctx.fillText("325", w * 0.86, h * 0.65);

    ctx.fillStyle = "#0d1e17";
    ctx.fillRect(0, h * 0.75, w, h * 0.25);
  }

  function drawSampleGraphic(ctx, w, h, bg, fg, l1, l2) {
    ctx.fillStyle = bg; ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = fg; ctx.lineWidth = Math.max(4, w * 0.02); ctx.strokeRect(6, 6, w - 12, h - 12);
    ctx.fillStyle = fg;
    ctx.textAlign = "center";
    ctx.font = "900 " + Math.round(h * 0.24) + "px Segoe UI, sans-serif";
    ctx.fillText(l1, w / 2, h * 0.48);
    ctx.font = "bold " + Math.round(h * 0.14) + "px Segoe UI, sans-serif";
    ctx.fillText(l2, w / 2, h * 0.74);
  }

  function drawGearPaint(ctx, w, h, key, which) {
    ctx.fillStyle = "#e6e6e6";
    ctx.fillRect(0, 0, w, h);
    if (key === "ball") {
      ctx.fillStyle = "#f7f8fc";
      ctx.beginPath(); ctx.arc(w / 2, h / 2, w * 0.36, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#c62828"; ctx.lineWidth = Math.max(4, w * 0.025);
      ctx.setLineDash([8, 6]);
      ctx.beginPath(); ctx.arc(w * 0.22, h / 2, w * 0.28, -0.9, 0.9); ctx.stroke();
      ctx.beginPath(); ctx.arc(w * 0.78, h / 2, w * 0.28, Math.PI - 0.9, Math.PI + 0.9); ctx.stroke();
      ctx.setLineDash([]);
      return;
    }
    const pad = w * 0.16;
    ctx.fillStyle = "#ff0000";
    ctx.fillRect(pad, pad, w - pad * 2, h - pad * 2);
    ctx.fillStyle = "#00c000";
    ctx.fillRect(pad * 1.4, h * (which ? 0.32 : 0.28), w - pad * 2.8, h * 0.16);
    ctx.fillStyle = "#0000ff";
    ctx.fillRect(pad * 1.6, h * 0.52, w - pad * 3.2, h * 0.22);
    ctx.fillStyle = "#111111";
    ctx.fillRect(pad, h * 0.78, w - pad * 2, h * 0.08);
  }

  function drawGearHint(ctx, w, h) {
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 4;
    ctx.setLineDash([10, 6]);
    ctx.strokeRect(w * 0.16, h * 0.16, w * 0.68, h * 0.68);
    ctx.setLineDash([]);
    ctx.fillStyle = "rgba(11, 23, 48, 0.72)";
    ctx.fillRect(w * 0.26, h * 0.19, w * 0.48, 28);
    ctx.fillRect(w * 0.26, h * 0.33, w * 0.48, 28);
    ctx.fillRect(w * 0.26, h * 0.59, w * 0.48, 28);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 16px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("ZONE 1 (RED)", w * 0.5, h * 0.19 + 20);
    ctx.fillText("ZONE 2 (GREEN)", w * 0.5, h * 0.33 + 20);
    ctx.fillText("ZONE 3 (BLUE)", w * 0.5, h * 0.59 + 20);
  }

  function drawGearPreview(ctx, w, h, key, painted) {
    ctx.fillStyle = "#1b2847";
    ctx.fillRect(0, 0, w, h);
    if (key === "ball") {
      drawGearPaint(ctx, w, h, key, 0);
      return;
    }
    const pad = w * 0.18;
    ctx.fillStyle = "#1f2d5a"; // Navy
    ctx.fillRect(pad, pad, w - pad * 2, h - pad * 2);
    ctx.fillStyle = "#e6aa1e"; // Gold
    ctx.fillRect(pad * 1.35, h * 0.30, w - pad * 2.7, h * 0.15);
    ctx.fillStyle = painted ? "#29b6f6" : "#ffffff"; // White (or Cyan when edited)
    ctx.fillRect(pad * 1.5, h * 0.52, w - pad * 3.0, h * 0.22);
    ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 3;
    ctx.strokeRect(pad, pad, w - pad * 2, h - pad * 2);
  }

  const PARKS = [
    { id: "Stadium05", name: "Motor Yard" },
    { id: "Stadium01", name: "Apple Field" },
    { id: "Stadium03", name: "Emerald Diamond" },
    { id: "Stadium08", name: "Sakura Hills" },
    { id: "Stadium12", name: "Swagger Center" },
    { id: "Stadium14", name: "Bingata Bowl" },
  ];

  const STADIUM_DEFS = [
    { key: "Stadium05|Detroit_FieldWall01_ALB.png", label: "Outfield wall", group: "Walls", editable: true, width: 512, height: 512,
      panels: [
        { label: "A1", box: [0, 0, 256, 128], visible: true },
        { label: "A2", box: [256, 0, 256, 128], visible: true },
        { label: "B1", box: [0, 128, 256, 128], visible: true },
        { label: "B2", box: [256, 128, 256, 128], visible: true },
        { label: "C1", box: [0, 256, 256, 128], visible: true },
        { label: "C2", box: [256, 256, 256, 128], visible: true },
        { label: "Unused", box: [0, 384, 512, 128], visible: false },
      ],
      draw: (ctx, w, h) => drawWallArt(ctx, w, h, "MOTOR YARD") },
    { key: "Stadium05|Detroit_FoulWall01_ALB.png", label: "Foul-side wall", group: "Walls", editable: true, width: 512, height: 512,
      panels: [
        { label: "F1", box: [0, 0, 256, 256], visible: true },
        { label: "F2", box: [256, 0, 256, 256], visible: true },
        { label: "F3", box: [0, 256, 256, 256], visible: true },
        { label: "F4", box: [256, 256, 256, 256], visible: true },
      ],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#233b5d", "#63ccff", "FOUL WALL", "NORTH BAY") },
    { key: "Stadium05|Detroit_BackstopWall01_ALB.png", label: "Backstop wall", group: "Walls", editable: true, width: 512, height: 512, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#262f42", "#9fb0d6", "BACKSTOP", "HOME PLATE") },
    { key: "Stadium05|Detroit_AdBoards01_ALB.png", label: "Ad boards", group: "Ads & Signs", editable: true, width: 512, height: 512, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#0f2347", "#f5c542", "SUMMIT", "HARDWARE CO.") },
    { key: "Stadium05|Detroit_Scoreboard01_ALB.png", label: "Scoreboard", group: "Ads & Signs", editable: true, width: 512, height: 256, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#182033", "#3fbf63", "SCOREBOARD", "HOME  0  •  GUEST  0") },
    { key: "Stadium05|Detroit_Seats01_ALB.png", label: "Seats", group: "Field & Stands", editable: true, width: 512, height: 512, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#253b6e", "#cfe3ff", "GRANDSTAND", "BLEACHERS") },
    { key: "Stadium05|Detroit_Grass01_ALB.png", label: "Grass", group: "Field & Stands", editable: true, width: 512, height: 512, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#2e7d32", "#a5d6a7", "OUTFIELD", "TURF") },
    { key: "Stadium05|Detroit_LightMask_NRM.png", label: "Stadium lighting mask", group: "Other", editable: false, advanced: true, width: 256, height: 256, panels: [],
      draw: (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#2a2a2a", "#888888", "LIGHT", "MASK") },
  ];

  const GEAR_DEFS = [
    { group: "Catcher's gear and guards", key: "chest_protector", label: "Chest protector", fixed: false, guides: 1,
      scope_note: "Every player wears this.", colour_note: "Shows in the team's 3 colours.",
      mirror_note: "Text and numbers read backwards on the left side — use shapes and stripes.",
      zones: [{ colour: "red", label: "Main pad (Colour 1)" }, { colour: "green", label: "Trim (Colour 2)" }, { colour: "blue", label: "Straps (Colour 3)" }] },
    { group: "Catcher's gear and guards", key: "shin_guards", label: "Shin guards", fixed: false, guides: 1,
      scope_note: "Every player wears this.", colour_note: "Shows in the team's 3 colours.", mirror_note: "",
      zones: [{ colour: "red", label: "Shell (Colour 1)" }, { colour: "green", label: "Knee pad (Colour 2)" }, { colour: "blue", label: "Straps (Colour 3)" }] },
    { group: "Catcher's gear and guards", key: "elbow_guard", label: "Elbow guard", fixed: false, guides: 1,
      scope_note: "Every player wears this.", colour_note: "Shows in the team's 2 colours.", mirror_note: "",
      zones: [{ colour: "red", label: "Guard (Colour 1)" }, { colour: "green", label: "Strap (Colour 2)" }] },
    { group: "Batting gloves", key: "batting_glove_1", label: "Glove style 1", fixed: false, guides: 2,
      scope_note: "Replaces this style for every player who wears it.", colour_note: "Shows in the team's 3 colours.", mirror_note: "",
      zones: [{ colour: "red", label: "Back (Colour 1)" }, { colour: "green", label: "Palm (Colour 2)" }, { colour: "blue", label: "Wrist (Colour 3)" }] },
    { group: "Cleats", key: "cleats_1", label: "High-cut cleats 1", fixed: false, guides: 1,
      scope_note: "Replaces this style for every player who wears it.", colour_note: "Shows in the team's 3 colours.", mirror_note: "",
      zones: [{ colour: "red", label: "Upper (Colour 1)" }, { colour: "green", label: "Laces & trim (Colour 2)" }, { colour: "blue", label: "Sole (Colour 3)" }] },
    { group: "Bats", key: "bat_1", label: "Bat paint 1", fixed: false, guides: 1,
      scope_note: "Replaces this style for every player who wears it.", colour_note: "Shows in the team's 2 colours.", mirror_note: "",
      zones: [{ colour: "red", label: "Barrel (Colour 1)" }, { colour: "green", label: "Handle (Colour 2)" }] },
    { group: "Ball", key: "ball", label: "Ball", fixed: true, guides: 1,
      scope_note: "Every game uses this ball.", colour_note: "Fixed colours: what you paint is what you get.", mirror_note: "",
      zones: [] },
  ];

  const gearDef = (key) => GEAR_DEFS.find((g) => g.key === String(key).split("@")[0]);

  // Made-up leagues for "Who wears it" and sleeve logos.
  const TEAMS = [{ id: "l1", name: "Harbor League", teams: [
    { id: "t1", name: "Comets", uniforms: ["Home", "Away", "Alternate 1"] },
    { id: "t2", name: "Lanterns", uniforms: ["Home", "Away"] },
    { id: "t3", name: "River Kings", uniforms: ["Home", "Away", "Alternate 1"] }] }];

  // Runtime state in mock
  let state = {
    version: "2.16.0",
    title: "SMB4 Texture Tool 2.16.0 (preview)",
    game: "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Super Mega Baseball 4",
    mode: "stadium",
    park: "Stadium05",
    advanced: false,
    parks: PARKS,
    name: "Motor Yard Retro Walls",
    author: "AlexM",
    current: "Stadium05|Detroit_FieldWall01_ALB.png",
    opened: null,
    changed: [],
    busy: false,
    saving: false,
  };

  let orig = {};     // key -> data URL
  let stickers = [];
  let hist = {};     // key -> [{ url, canvas }]
  let whichBody = 0;
  let targets = {};  // "chest_protector@1" -> {league, team_id, team, uniforms, warn}
  let sleeves = [];
  let slvHist = [];
  let looks = [], lookHist = [];
  const LOOK_PIECES = [
    { id: "batting_helmet", label: "Batting helmet", note: "Shows while batting and running the bases.", rough: { game: 0.12, matte: 0.65 }, parts: [],
      styles: [["game", "Shiny (the game's own)"], ["matte", "Matte"]] },
    { id: "catcher_mask", label: "Catcher's mask", note: "Shows while the player catches.", styles: [["game", "The game's own"], ["hockey", "Hockey style"]],
      parts: [["cap", "Helmet"], ["bill", "Trim"], ["cage", "Cage"], ["pads", "Pads"]] },
    { id: "elbow_guard", label: "Elbow guard", note: "Shows while batting, on players who wear one (player editor).", styles: [["game", "The game's own"], ["shell", "Moulded shell"]],
      parts: [["shell", "Shell"], ["cap", "Elbow cap"], ["edge", "Edge"], ["straps", "Straps"]] },
    { id: "pants", label: "Pants", note: "For everyone on the team, whatever pants length they picked.", clothes: true, parts: [],
      styles: [["short", "Short pants"], ["game", "The game's own"]] },
    { id: "waistband", label: "Waistband", note: "", clothes: true, team_only: true, styles: [["elastic", "Elastic band"], ["game", "The game's own"]],
      parts: [["band", "Band", "#F2F2F2"], ["stripe1", "Stripe 1", "#1F2D5A"], ["stripe2", "Stripe 2"]] },
    { id: "necklace", label: "Necklace", note: "", clothes: true, styles: [["chain", "Chain"], ["rope", "Rope"], ["chain_under", "Chain, under the jersey"], ["rope_under", "Rope, under the jersey"], ["game", "The game's own"]],
      parts: [["main", "Colour", "#D9B24A"]] },
    { id: "jersey", label: "Jersey buttons", note: "The top two buttons open.", clothes: true, styles: [["open", "Top two open"], ["game", "Buttoned (the game's own)"]], parts: [] }];
  let patches = [], patHist = [], tags = [], tagPlan = null;
  const PLACES = [["chest_left", "Left chest", "Jersey"], ["chest_right", "Right chest", "Jersey"], ["nape", "Back of the neck", "Jersey"], ["sleeve_left", "Left sleeve", "Jersey"],
    ["cap_front", "Cap front", "Cap"], ["helmet_left", "Helmet, left side", "Batting helmet"], ["thigh_left", "Left thigh", "Pants"]].map(([id, label, group]) => ({ id, label, group }));
  const patPlace = (id) => { const p = PLACES.find((x) => x.id === id), part = p.group === "Batting helmet" ? "helmet" : p.group.toLowerCase(); return { place: id, label: p.label, part, can_hide: part !== "pants" }; };
  function patChange(list) { patHist.push(patches); patches = list; return ok(publicState()); }
  const patEdit = (n, f) => patChange(patches.map((x) => (x.n === n ? Object.assign({}, x, f(x)) : x)));
  function retwin() { for (const x of [...sleeves, ...looks, ...patches, ...Object.keys(targets).map((k) => ({ target: targets[k] }))]) if (x.target) Object.assign(x.target, target(x.target.league, x.target.team_id, x.target.uniforms)); }
  const PLAYERS = [["p1", "Al Harbor", "7", 2], ["p2", "Bo Pier", "22", 2], ["p3", "Cy Anchor", "31", 1], ["p4", "Di Wharf", "4", 6]]
    .map(([id, name, number, position]) => ({ id, name, number, position }));
  function lookChange(list) { lookHist.push(looks); looks = list; return ok(publicState()); }
  const roughOf = (x) => { const r = LOOK_PIECES.find((p) => p.id === x.piece).rough; return Object.assign(x, { rough: r ? r[x.style] : null }); };
  const lookEdit = (n, f) => lookChange(looks.map((x) => (x.n === n ? roughOf(Object.assign({}, x, f(x))) : x)));
  // a waistband goes uniform by uniform: the team's first one without a band
  const nextUniform = (piece, n, t) => {
    if (!t || !LOOK_PIECES.find((p) => p.id === piece).team_only) return t;
    const has = looks.filter((x) => x.piece === piece && x.n !== n && x.target && x.target.team_id === t.team_id).flatMap((x) => x.target.uniforms);
    return target(t.league, t.team_id, TEAMS.find((g) => g.id === t.league).teams.find((x) => x.id === t.team_id).uniforms.filter((u) => !has.includes(u)).slice(0, 1));
  };
  const lookColours = (x, c) => { const all = Object.assign({}, x.colours, c); for (const k of Object.keys(all)) if (!all[k]) delete all[k]; else all[k] = all[k].toUpperCase(); return all; };

  // ---- one team's gear and sleeve logos (mock) ----
  const versionsOf = (key) => [key.split("@")[0]].concat(Object.keys(targets).filter((k) => k.split("@")[0] === key.split("@")[0]));
  function target(league, team, uniforms) {
    const t = TEAMS.find((g) => g.id === league).teams.find((x) => x.id === team);
    const twins = t.id === "t1" && !tags.length && uniforms.length && uniforms.length < 3 ? t.uniforms.filter((u) => !uniforms.includes(u)) : [];
    const colours = [["#1F2D5A", "Team colour 1"], ["#E6AA1E", "Team colour 2"], ["#8A1C1C", "Team colour 3"], ["#FFFFFF", "Home cloth"], ["#7E7E7E", "Away cloth"]].map(([hex, name]) => ({ hex, name }));
    return { league, team_id: team, team: t.name, uniforms, colours, twins, warn: twins.length ?
      ["Also shows on this team's " + twins.join(" and ") + " uniform: the game can't see colours, and the rest is the same."] : t.id === "t2" && uniforms.includes("Away") ?
      ["Also shows on: River Kings (Away). To the game that is the same team: same uniform, name font, number side, home park and sounds."] : [] };
  }
  function slvChange(list) {
    slvHist.push(sleeves);
    sleeves = list;
    return ok(publicState());
  }
  const slvEdit = (n, change) => slvChange(sleeves.map((s) => (s.n === n ? Object.assign({}, s, change) : s)));
  function drawBadge(ctx, r) {                 // round it, radius r: a plain shape, see-through outside
    ctx.fillStyle = "#143c8c"; ctx.strokeStyle = "#f5c542"; ctx.lineWidth = r * 0.14;
    ctx.beginPath(); ctx.arc(0, 0, r * 0.93, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#ffffff"; ctx.beginPath();
    for (let i = 0; i < 10; i++) {
      const a = Math.PI * i / 5, q = r * (i % 2 ? 0.28 : 0.68);
      ctx.lineTo(q * Math.sin(a), -q * Math.cos(a));
    }
    ctx.fill();
  }

  // ---- stickers (mock) ----
  let stkHist = [];
  function stkChange(list) {
    stkHist.push(stickers);
    if (stkHist.length > 12) stkHist.shift();
    stickers = list;
    return ok(publicState());
  }
  function freeN() {
    for (let i = 1; i <= 16; i++) if (!stickers.some((s) => s.n === i)) return i;
    return 17;
  }
  function stkCorners(st) {         // stickers.field_quad: bottom-left first, counter-clockwise from above
    const a = (45 + st.turn) * Math.PI / 180, up = [Math.cos(a), Math.sin(a)], rt = [up[1], -up[0]];
    return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) =>
      [st.x + (rt[0] * i * st.w + up[0] * j * st.h) / 2, st.y + (rt[1] * i * st.w + up[1] * j * st.h) / 2]);
  }
  // A spot on the mock outfield wall (arc r 105 m, 3 m high; 3D frame Y up), 0.03 m in front, bottom-left first.
  function mockSpot(label, k) {
    const a = (Math.PI / 2) * ((["A1", "A2", "B1", "B2", "C1"].indexOf(label) + 1) * 0.13 + k * 0.22), da = 0.03;
    const p = (ang, y) => [104.97 * Math.cos(ang), y, -104.97 * Math.sin(ang)];
    return [p(a + da, 0.3), p(a - da, 0.3), p(a - da, 2.7), p(a + da, 2.7)];
  }
  function mockAspect(q) {
    const d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    return d(q[0], q[1]) / d(q[0], q[3]);
  }
  // The sample sticker picture: plain shapes and the sticker's number, see-through around a round badge.
  function stkPic(n, size, aspect) {      // aspect: squeezed for a wall quad that wide (as prepare_picture)
    const hues = ["#f5c542", "#29b6f6", "#e04848", "#3fbf63"];
    return dataUrl(size, size, (ctx, w, h) => {
      const a = aspect || 1;
      ctx.translate(w / 2, h / 2); ctx.scale(Math.min(1, 1 / a), Math.min(1, a)); ctx.translate(-w / 2, -h / 2);
      ctx.fillStyle = hues[n % hues.length];
      ctx.beginPath(); ctx.arc(w / 2, h / 2, w * 0.46, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = "#0b1730";
      ctx.beginPath(); ctx.moveTo(w / 2, h * 0.12); ctx.lineTo(w * 0.62, h * 0.3); ctx.lineTo(w * 0.38, h * 0.3); ctx.fill();
      ctx.textAlign = "center"; ctx.font = "900 " + Math.round(h * 0.42) + "px Segoe UI, sans-serif";
      ctx.fillText(String(n), w / 2, h * 0.7);
    });
  }

  function ensureOrig(key) {
    if (orig[key]) return orig[key];
    const sd = STADIUM_DEFS.find((d) => d.key === key);
    if (sd) {
      const c = makeCanvas(sd.width, sd.height, sd.draw);
      orig[key] = { url: c.toDataURL("image/png"), canvas: c };
      return orig[key];
    }
    const gd = gearDef(key);
    if (gd) {
      const c = makeCanvas(512, 512, (ctx, w, h) => drawGearPaint(ctx, w, h, key, whichBody));
      orig[key] = { url: c.toDataURL("image/png"), canvas: c };
      return orig[key];
    }
    return null;
  }

  function curEntry(key) {
    const h = hist[key];
    return (h && h.length) ? h[h.length - 1] : ensureOrig(key);
  }

  function curImage(key) {
    const e = curEntry(key);
    return e ? e.url : null;
  }

  function changedKeys() {
    return Object.keys(hist).filter((k) => hist[k] && hist[k].length);
  }

  function publicState() {
    return Object.assign({}, state, { changed: changedKeys(), stickers, sleeves, looks, patches, tags });
  }

  function piecePayload(key) {
    if (state.mode === "equipment") return gearPayload(key);
    const d = STADIUM_DEFS.find((x) => x.key === key);
    if (!d) return null;
    return {
      key: d.key,
      label: d.label,
      width: d.width,
      height: d.height,
      image: curImage(d.key),
      panels: d.panels || [],
      modified: !!(hist[d.key] && hist[d.key].length),
      edited: changedKeys().length,
    };
  }

  function gearPayload(key) {
    const g = gearDef(key);
    if (!g) return null;
    const mod = !!(hist[key] && hist[key].length), one = key.includes("@"), t = targets[key];
    return {
      key,
      label: g.label + (one ? " - " + (t ? t.team : "one team") : ""),
      versions: versionsOf(key).map((k) => ({ key: k, one: k.includes("@"), team: targets[k] && targets[k].team,
        modified: !!(hist[k] && hist[k].length) })),
      target: t || null,
      width: 512,
      height: 512,
      image: curImage(key),
      hint: g.fixed ? null : dataUrl(512, 512, drawGearHint),
      preview: dataUrl(256, 256, (ctx, w, h) => drawGearPreview(ctx, w, h, g.key, mod)),
      fixed: g.fixed,
      guides: g.guides,
      which: g.guides === 2 ? whichBody : 0,
      scope_note: one ? "Only the team below wears this." : g.scope_note,
      colour_note: g.colour_note,
      mirror_note: g.mirror_note,
      zones: g.zones,
      modified: mod,
      edited: changedKeys().length,
    };
  }

  const LOCAL_PACKS = [
    {
      file: "%USERPROFILE%\\SMB4 Texture Packs\\Motor Yard Retro Walls.zip",
      id: "motor-yard-retro-walls",
      name: "Motor Yard Retro Walls",
      author: "AlexM",
      version: "1.0.1",
      description: "Outfield wall ads and retro scoreboard",
      kind: "stadium",
      park: "Stadium05",
      preview: dataUrl(64, 64, (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#17382b", "#f5c542", "MY", "WALLS")),
    },
    {
      file: "%USERPROFILE%\\SMB4 Texture Packs\\Emerald Night Lights.zip",
      id: "emerald-night-lights",
      name: "Emerald Night Lights",
      author: "JordanK",
      version: "1.0.0",
      description: "Evening stadium trim",
      kind: "stadium",
      park: "Stadium03",
      preview: dataUrl(64, 64, (ctx, w, h) => drawSampleGraphic(ctx, w, h, "#13234a", "#29b6f6", "EM", "NIGHT")),
    },
    {
      file: "%USERPROFILE%\\SMB4 Texture Packs\\Classic Pro Gear.zip",
      id: "classic-pro-gear",
      name: "Classic Pro Gear",
      author: "SamR",
      version: "2.0.0",
      description: "Two-tone catcher and batting gloves",
      kind: "equipment",
      preview: dataUrl(64, 64, (ctx, w, h) => drawGearPreview(ctx, w, h, "chest_protector", true)),
    },
  ];

  const MOCK3D = {
    b64(arr) {
      const u = new Uint8Array(arr.buffer);
      let s = "";
      for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode.apply(null, u.subarray(i, i + 8192));
      return btoa(s);
    },
    pack(m, withUv) {
      const o = { pos: this.b64(new Float32Array(m.pos)), tri: this.b64(new Uint32Array(m.tri)) };
      if (withUv) o.uv = this.b64(new Float32Array(m.uv));
      return o;
    },
    join(list) {
      const out = { pos: [], uv: [], tri: [] };
      for (const m of list) {
        const base = out.pos.length / 3;
        out.pos.push(...m.pos); out.uv.push(...m.uv); out.tri.push(...m.tri.map((i) => i + base));
      }
      return out;
    },
    quad(a, b, c, d) {      // corners as [x, y, z]; uv 0..1
      return { pos: [...a, ...b, ...c, ...d], uv: [0, 1, 1, 1, 1, 0, 0, 0], tri: [0, 1, 2, 0, 2, 3] };
    },
    ground() { return this.quad([-20, 0, 20], [130, 0, 20], [130, 0, -130], [-20, 0, -130]); },
    arc(r, h, y0) {         // fair territory: from +x (1B line) round to -z (3B line); repeats the picture 4 times
      const out = { pos: [], uv: [], tri: [] }, n = 24, b = y0 || 0;
      for (let i = 0; i <= n; i++) {
        const a = (Math.PI / 2) * i / n, x = r * Math.cos(a), z = -r * Math.sin(a);
        out.pos.push(x, b, z, x, b + h, z);
        out.uv.push(4 * i / n, 1, 4 * i / n, 0);
        if (i < n) out.tri.push(2 * i, 2 * i + 2, 2 * i + 3, 2 * i, 2 * i + 3, 2 * i + 1);
      }
      return out;
    },
    tube(p, q, rx, rz, d, u0) {   // open tube from p down to q; uv: half a picture round it, its middle outside (side d)
      const out = { pos: [], uv: [], tri: [] }, n = 28, l = Math.hypot(q[0] - p[0], q[1] - p[1]);
      const nx = d * (p[1] - q[1]) / l, ny = Math.abs(q[0] - p[0]) / l;
      for (let i = 0; i <= n; i++) {
        const t = 2 * Math.PI * i / n - Math.PI, a = rx * Math.cos(t), z = rz * Math.sin(t);
        for (const [e, v] of [[p, 0], [q, 1]]) {
          out.pos.push(e[0] + a * nx, e[1] + a * ny, z);
          out.uv.push(u0 + 0.25 * (1 - d * t / Math.PI), v);
        }
        if (i < n) out.tri.push(2 * i, 2 * i + 1, 2 * i + 3, 2 * i, 2 * i + 3, 2 * i + 2);
      }
      return out;
    },
    board(x, z) { return this.quad([x - 4, 0, z], [x + 4, 0, z], [x + 4, 2, z], [x - 4, 2, z]); },
  };

  const api = {
    state: () => ok(publicState()),

    pick_game: () => {
      state.game = "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Super Mega Baseball 4";
      return ok(publicState());
    },

    set_mode: (mode, drop) => {
      if (mode !== "stadium" && mode !== "equipment") return err("Unknown kind of pack: " + mode);
      if (mode === state.mode) return ok(publicState());
      const ch = changedKeys();
      if (!drop && ch.length) return ok({ ask: "drop", count: ch.length, why: "switching kind of pack" });
      hist = {};
      orig = {};
      targets = {};
      sleeves = [];
      looks = [];
      patches = [];
      slvHist = [];
      state.mode = mode;
      state.park = null;
      state.current = null;
      state.opened = null;
      state.name = mode === "equipment" ? "My equipment pack" : "My stadium pack";
      return ok(publicState());
    },

    set_info: (name, author) => {
      state.name = String(name || "").trim();
      state.author = String(author || "").trim();
      return ok(true);
    },

    list_local_packs: () => ok({
      folder: "%USERPROFILE%\\SMB4 Texture Packs",
      packs: LOCAL_PACKS.map((p) => ({
        file: p.file, id: p.id, name: p.name, author: p.author,
        version: p.version, description: p.description, preview: p.preview,
      })),
      skipped: [],
    }),

    open_pack: (path, drop) => {
      const ch = changedKeys();
      if (!drop && ch.length) return ok({ ask: "drop", count: ch.length, why: "opening another pack" });
      const pack = LOCAL_PACKS.find((p) => p.file === path) || LOCAL_PACKS[0];
      state.busy = true;
      emit("log", "--- Open a pack ---");
      emit("log", "Opening " + pack.name + "...");
      setTimeout(() => {
        hist = {};
        orig = {};
        state.opened = { id: pack.id, version: pack.version, file: pack.file };
        state.name = pack.name;
        state.author = pack.author;
        if (pack.kind === "equipment") {
          state.mode = "equipment";
          state.park = null;
          state.current = "chest_protector";
          const c = makeCanvas(512, 512, (ctx, w, h) => {
            drawGearPaint(ctx, w, h, "chest_protector", 0);
            ctx.fillStyle = "#00c000";
            ctx.fillRect(w * 0.25, h * 0.22, w * 0.5, 42);
          });
          hist["chest_protector"] = [{ url: c.toDataURL("image/png"), canvas: c }];
          for (const g of GEAR_DEFS) {
            emit("thumb", { key: g.key, url: dataUrl(92, 92, (ctx, w, h) => drawGearPreview(ctx, w, h, g.key, g.key === "chest_protector")) });
          }
          emit("opened", { state: publicState(), select: "chest_protector" });
        } else {
          state.mode = "stadium";
          state.park = pack.park || "Stadium05";
          const firstKey = STADIUM_DEFS[0].key;
          state.current = firstKey;
          const c = makeCanvas(512, 512, (ctx, w, h) => {
            drawWallArt(ctx, w, h, (PARKS.find((pk) => pk.id === state.park) || PARKS[0]).name.toUpperCase());
            drawSampleGraphic(ctx, w * 0.45, h * 0.22, "#f5c542", "#0b1730", "SUMMIT", "HARDWARE");
          });
          hist[firstKey] = [{ url: c.toDataURL("image/png"), canvas: c }];
          const rows = STADIUM_DEFS.filter((d) => state.advanced || !d.advanced).map((d) => ({
            key: d.key, label: d.label, group: d.group, editable: d.editable,
            modified: !!(hist[d.key] && hist[d.key].length), width: d.width, height: d.height,
          }));
          emit("pieces", { park: state.park, pieces: rows });
          for (const d of rows) {
            emit("thumb", { key: d.key, url: dataUrl(48, 48, d.draw ? d.draw : (c, w, h) => drawWallArt(c, w, h)) });
          }
          emit("opened", { state: publicState(), select: firstKey });
        }
        state.busy = false;
        emit("done", "Open a pack");
      }, 150);
      return ok(true);
    },

    load_park: (park, advanced, drop) => {
      const ch = changedKeys();
      if (park !== state.park && !drop && ch.length) {
        return ok({ ask: "drop", count: ch.length, why: "a pack covers one park" });
      }
      if (park !== state.park) {
        hist = {};
        orig = {};
        state.current = null;
      }
      state.mode = "stadium";
      state.park = park;
      state.advanced = !!advanced;
      state.busy = true;
      const parkName = (PARKS.find((p) => p.id === park) || { name: park }).name;
      emit("log", "--- Read the park ---");
      emit("log", "Reading " + parkName + "...");
      setTimeout(() => {
        const list = STADIUM_DEFS.filter((d) => state.advanced || !d.advanced);
        const rows = list.map((d) => ({
          key: d.key, label: d.label, group: d.group, editable: d.editable,
          modified: !!(hist[d.key] && hist[d.key].length), width: d.width, height: d.height,
        }));
        emit("pieces", { park, pieces: rows });
        for (const d of list) {
          emit("thumb", { key: d.key, url: dataUrl(48, 48, (ctx, w, h) => d.draw(ctx, w, h)) });
        }
        emit("log", rows.length + " pieces.");
        state.busy = false;
        emit("done", "Read the park");
        api.park3d_start();
      }, 120);
      return ok(true);
    },

    // 3D view: a made-up park (ground, a curved outfield wall, two ad boards), never game geometry.
    park3d_start: () => {
      const park = state.park;
      emit("park3d", { park, state: "building", done: 1, total: 2 });
      setTimeout(() => emit("park3d", { park, state: "ready", unused: ["Stadium05|Detroit_Seats01_ALB.png"] }), 300);
      return ok(true);
    },
    park3d_outline: () => {
      const g = MOCK3D.ground(), w = MOCK3D.arc(105, 6), s = MOCK3D.arc(125, 14, 20);
      return ok(MOCK3D.pack(MOCK3D.join([g, w, s])));
    },
    piece3d: (key) => {
      const shapes = {
        "Stadium05|Detroit_FieldWall01_ALB.png": [MOCK3D.arc(105, 3)],
        "Stadium05|Detroit_AdBoards01_ALB.png": [MOCK3D.board(-20, -60), MOCK3D.board(60, 20)],
      }[key];
      if (!shapes) return ok({ key, unused: true, places: [] });
      return ok({ key, unused: false, places: shapes.map((s) => MOCK3D.pack(s, true)) });
    },

    // the whole park: ground, outfield wall and one ad board, made up (docs of the shapes: smb4texture_api.whole3d)
    whole3d_start: () => {
      const park = state.park;
      emit("whole3d", { park, state: "building", done: 1, total: 4 });
      setTimeout(() => emit("whole3d", { park, state: "building", done: 2, total: 4 }), 320);
      setTimeout(() => emit("whole3d", { park, state: "building", done: 3, total: 4 }), 640);
      setTimeout(() => emit("whole3d", { park, state: "ready" }), 950);
      return ok(true);
    },
    whole3d: () => ok({ park: state.park,
      pictures: ["Stadium05|Detroit_FieldWall01_ALB.png", "Stadium05|Detroit_AdBoards01_ALB.png"].map((key) =>
        ({ key, label: STADIUM_DEFS.find((d) => d.key === key).label, edited: !!(hist[key] && hist[key].length) })),
      groups: [{ tex: null, tint: [0.12, 0.2, 0.07], mode: "solid", double: false, name: "ground", tris: 2 },
        { tex: 0, tint: [1, 1, 1], mode: "solid", double: false, name: "wall", tris: 48 },
        { tex: 1, tint: [1, 1, 1], mode: "solid", double: false, name: "board", tris: 2 }] }),
    whole3d_shapes: (nums) => ok(nums.map((i) => MOCK3D.pack([MOCK3D.ground(), MOCK3D.arc(105, 3), MOCK3D.board(-20, -60)][i], true))),
    whole3d_pictures: (nums) => ok(nums.map((i) => stkPic(i + 1, 256, 1))),
    // a whole player: a trunk and two arms
    player3d: (league, team, player, uniform, situation, have) => {
      if (state.mode !== "equipment") return err("Switch to Equipment first.");
      const arm = (d) => MOCK3D.tube([d * 0.2, 1.45, 0], [d * 0.6, 1.1, 0], 0.06, 0.06, d, 0);
      const parts = [["trunk", MOCK3D.tube([0, 1.5, 0], [0, 0.1, 0], 0.2, 0.13, 1, 0)], ["left", arm(1)], ["right", arm(-1)]];
      const worn = (uniform || "Home") + "|" + (team || "") + "|" + situation;
      return ok({ id: player || null, name: "Made-up player", missing: "Made-up shapes: the real tool reads the game.",
        parts: parts.map(([name, m]) => ((have || []).includes(name + worn) ? { id: name + worn, name }
          : { id: name + worn, name, ...MOCK3D.pack(m, true), nrm: null, image: stkPic(1, 256, 1), normal: null })) });
    },

    select_piece: (key) => {
      const d = STADIUM_DEFS.find((x) => x.key === key);
      if (!d) return err("That piece is not in this park.");
      if (!d.editable) return err(d.label + ": not editable yet.");
      state.current = key;
      return ok(piecePayload(key));
    },

    put_picture: (key, box, mode) => {
      if (!box || box.length !== 4 || box[2] < 1 || box[3] < 1) {
        return err("First click a panel or drag a box on the picture to show where your picture goes.");
      }
      const d = STADIUM_DEFS.find((x) => x.key === key);
      if (!d) return err("Piece not found.");
      const prev = curEntry(key);
      const c = makeCanvas(d.width, d.height, (ctx) => {
        if (prev && prev.canvas) ctx.drawImage(prev.canvas, 0, 0);
        else d.draw(ctx, d.width, d.height);
        const [bx, by, bw, bh] = box;
        ctx.save();
        ctx.beginPath();
        ctx.rect(bx, by, bw, bh);
        ctx.clip();
        if (mode === "fit") {
          ctx.fillStyle = "rgba(11, 23, 48, 0.85)";
          ctx.fillRect(bx, by, bw, bh);
          const s = Math.min(bw, bh);
          const ox = bx + (bw - s) / 2;
          const oy = by + (bh - s) / 2;
          ctx.translate(ox, oy);
          drawSampleGraphic(ctx, s, s, "#f5c542", "#0b1730", "SUMMIT", "HARDWARE CO.");
        } else {
          ctx.translate(bx, by);
          drawSampleGraphic(ctx, bw, bh, "#f5c542", "#0b1730", "SUMMIT", "HARDWARE CO.");
        }
        ctx.restore();
      });
      (hist[key] = hist[key] || []).push({ url: c.toDataURL("image/png"), canvas: c });
      return ok(piecePayload(key));
    },

    blank_piece: (key) => {
      const d = STADIUM_DEFS.find((x) => x.key === key);
      if (!d) return err("Piece not found.");
      const c = makeCanvas(d.width, d.height, (ctx, w, h) => {
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, h);
      });
      (hist[key] = hist[key] || []).push({ url: c.toDataURL("image/png"), canvas: c });
      return ok(piecePayload(key));
    },

    undo_piece: (key) => {
      if (!hist[key] || !hist[key].length) return err("Nothing to undo on this piece.");
      hist[key].pop();
      return ok(piecePayload(key));
    },

    // stickers: a plain list with undo; the field checks are faked (grass = 32..100 m from home, see field_map)
    add_sticker: () => {
      if (stickers.length >= 16) return err("At most 16 stickers per park in one pack.");
      return stkChange(stickers.concat([{ n: freeN(), kind: "field", paint: true, x: 46, y: 46, w: 6, h: 6, turn: 0,
        thumb: stkPic(freeN(), 48) }]));
    },
    update_sticker: (n, x, y, w, h, turn, paint) => {
      const s = stickers.find((q) => q.n === n);
      if (!s) return err("That sticker is not in the pack.");
      if (s.kind !== "field") return err("Only field stickers can be moved: a wall sticker sits on its wall spot.");
      if (!(w >= 0.5 && w <= 60 && h >= 0.5 && h <= 60)) return err("A sticker is between 0.5 and 60 metres wide and high.");
      const rec = Object.assign({}, s, { x, y, w, h, turn: ((turn % 360) + 360) % 360, paint: !!paint });
      if (stkCorners(rec).some(([cx, cy]) => Math.hypot(cx, cy) > 100 || Math.hypot(cx, cy) < 32 || cx < 0 || cy < 0)) {
        return err("The sticker has to lie on grass: part of it is off the grass or outside the field.");
      }
      return stkChange(stickers.map((q) => (q === s ? rec : q)));
    },
    remove_sticker: (n) => {
      if (!stickers.some((q) => q.n === n)) return err("That sticker is not in the pack.");
      return stkChange(stickers.filter((q) => q.n !== n));
    },
    undo_sticker: () => {
      if (!stkHist.length) return err("Nothing to undo on the stickers.");
      stickers = stkHist.pop();
      return ok(publicState());
    },
    field_map: () => {
      // the fake field: grass 32..100 m from home in fair territory, everything else brown (as stickers.field_map)
      const c = makeCanvas(300, 300, (ctx) => {
        const k = 2, o = 30 * k;                        // 2 px per metre, origin -30 m
        ctx.fillStyle = "#966e46"; ctx.fillRect(0, 0, 300, 300);
        ctx.fillStyle = "#3e7634";
        ctx.beginPath(); ctx.moveTo(o, o); ctx.arc(o, o, 100 * k, 0, Math.PI / 2); ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#966e46";
        ctx.beginPath(); ctx.moveTo(o, o); ctx.arc(o, o, 32 * k, 0, Math.PI / 2); ctx.closePath(); ctx.fill();
      });
      return ok({ png: c.toDataURL("image/png"), transform: [2, -30, -30] });
    },
    wall_sticker: (key, place, label, path, spot) => {
      if (stickers.length >= 16) return err("At most 16 stickers per park in one pack.");
      if (!(spot >= 0 && spot < 3)) return err("This part of the wall shows the panel 3 time(s); there is no spot " + (spot + 1) + ".");
      return stkChange(stickers.concat([{ n: freeN(), kind: "wall", texture: key.split("|")[1], panel: label, place,
        spot: spot || 0, thumb: stkPic(freeN(), 48) }]));
    },
    wall_spots_count: (key, place, label) => {
      if (label === "C2") return err("Stadium05: panel C2 on place 1 is on a bent wall (a flat sticker would cut into it)");
      return ok({ count: 3, quads: [0, 1, 2].map((k) => mockSpot(label, k)) });
    },
    move_wall_sticker: (n, place, spot) => {
      const s = stickers.find((q) => q.n === n);
      if (!s) return err("That sticker is not in the pack.");
      if (s.kind !== "wall") return err("That is a field sticker.");
      return stkChange(stickers.map((q) => (q === s ? Object.assign({}, s, { place, spot }) : q)));
    },
    sticker_view: () => ok(stickers.map((s) => ({
      n: s.n, kind: s.kind, png: stkPic(s.n, 256, s.kind === "wall" ? mockAspect(mockSpot(s.panel, s.spot)) : 1),
      quad: s.kind === "wall" ? mockSpot(s.panel, s.spot) : stkCorners(s).map(([x, y]) => [x, 0.09, -y]),
    }))),

    reset_piece: (key) => {
      if (!hist[key] || !hist[key].length) return err("This piece is already the game's original.");
      hist[key] = [];
      return ok(piecePayload(key));
    },

    edit_outside: (key) => {
      const fakePath = "%USERPROFILE%\\SMB4 Texture Packs\\.work\\" + key.split("|").pop();
      setTimeout(() => {
        const d = STADIUM_DEFS.find((x) => x.key === key);
        const g = gearDef(key);
        const w = d ? d.width : 512;
        const h = d ? d.height : 512;
        const prev = curEntry(key);
        const c = makeCanvas(w, h, (ctx) => {
          if (prev && prev.canvas) ctx.drawImage(prev.canvas, 0, 0);
          else if (d) d.draw(ctx, w, h);
          else drawGearPaint(ctx, w, h, key, whichBody);
          ctx.fillStyle = "#29b6f6";
          ctx.fillRect(w * 0.1, h * 0.82, w * 0.8, h * 0.08);
        });
        const url = c.toDataURL("image/png");
        (hist[key] = hist[key] || []).push({ url, canvas: c });
        emit("piece_updated", {
          key,
          image: url,
          modified: true,
          edited: changedKeys().length,
          note: (d ? d.label : g.label) + ": updated from your photo editor (mock).",
        });
      }, 900);
      return ok(fakePath);
    },

    test_pattern: (key, add, confirmed) => {
      if (add && !confirmed) {
        return ok({
          ask: "profile",
          profile: "Default",
          others: [{ id: "sample-stadium-tweaks", looks_only: true }],
        });
      }
      state.busy = true;
      emit("log", "--- Save test pattern ---");
      setTimeout(() => {
        state.busy = false;
        emit("saved", {
          name: "Motor Yard test pattern",
          zip: "%USERPROFILE%\\SMB4 Texture Packs\\Motor Yard test pattern.zip",
          added: !!add,
          profile: add ? "Default" : null,
          clashes: [],
          warn: [],
        });
        emit("done", "Save the pack");
      }, 200);
      return ok(true);
    },

    save_pack: (name, author, add, confirmed) => {
      const ch = changedKeys();
      if (!ch.length && !sleeves.length && !looks.length && !patches.length) return err("Change at least one piece first.");
      if (add && !confirmed) {
        return ok({
          ask: "profile",
          profile: "Default",
          others: [{ id: "sample-stadium-tweaks", looks_only: true }],
        });
      }
      state.name = String(name || "").trim() || (state.mode === "equipment" ? "My equipment pack" : "My stadium pack");
      state.author = String(author || "").trim();
      state.busy = true;
      state.saving = true;
      emit("log", "--- Save the pack ---");
      emit("log", "Saving the pack...");
      setTimeout(() => {
        state.busy = false;
        state.saving = false;
        emit("saved", {
          name: state.name,
          zip: "%USERPROFILE%\\SMB4 Texture Packs\\" + state.name + ".zip",
          added: !!add,
          profile: add ? "Default" : null,
          clashes: [],
          warn: [],
        });
        emit("done", "Save the pack");
      }, 220);
      return ok(true);
    },

    list_gear: () => {
      if (state.mode !== "equipment") return err("Switch to Equipment first.");
      const map = new Map();
      for (const g of GEAR_DEFS) {
        if (!map.has(g.group)) map.set(g.group, []);
        map.get(g.group).push({
          key: g.key, label: g.label, fixed: g.fixed, modified: !!(hist[g.key] && hist[g.key].length),
        });
      }
      const groups = Array.from(map.entries()).map(([title, items]) => ({ title, items }));
      state.busy = true;
      emit("log", "--- Draw the gear ---");
      setTimeout(() => {
        for (const g of GEAR_DEFS) {
          emit("thumb", {
            key: g.key,
            url: dataUrl(92, 92, (ctx, w, h) => drawGearPreview(ctx, w, h, g.key, !!(hist[g.key] && hist[g.key].length))),
          });
        }
        state.busy = false;
        emit("done", "Draw the gear");
      }, 120);
      return ok(groups);
    },

    list_teams: () => ok(TEAMS),
    gear_for_team: (key, paint) => {
      if (gearDef(key).fixed) return err("The ball is the same for every team: the game has no rule for it.");
      const h = hist[key];
      if (h && h.length && !paint) return ok({ ask: "paint", label: gearDef(key).label });
      const base = key.split("@")[0], v = base + "@" + (Math.max(0, ...versionsOf(key).slice(1).map((k) => +k.split("@")[1])) + 1);
      targets[v] = null;
      orig[v] = ensureOrig(key);
      if (h && h.length) hist[v] = h.slice();
      if (paint === "move") hist[key] = [];
      state.current = v;
      return ok(gearPayload(v));
    },
    set_gear_team: (key, league, team, uniforms) => {
      targets[key] = target(league, team, uniforms);
      return ok(gearPayload(key));
    },
    look_pieces: () => ok(LOOK_PIECES.map((p) => ({ id: p.id, label: p.label, group: p.clothes ? "Clothes" : "Gear" }))),
    add_look: (piece) => {
      const p = LOOK_PIECES.find((x) => x.id === piece), last = looks.map((x) => x.target).filter(Boolean).pop();
      const pairs = (list) => list.map(([id, label, usual]) => ({ id, label, usual }));
      return lookChange(looks.concat([roughOf({ n: Math.max(0, ...looks.map((x) => x.n)) + 1, piece, label: p.label, note: p.note, colours: {},
        clothes: !!p.clothes, team_only: !!p.team_only, style: p.styles[p.clothes ? 0 : p.styles.length - 1][0], styles: pairs(p.styles), parts: pairs(p.parts),
        target: last ? nextUniform(piece, 0, Object.assign({}, last, { player: null })) : null })]));
    },
    update_look: (n, picks) => {
      if (Object.values(picks.colours || {}).some((c) => c && !/^#[0-9a-f]{6}$/i.test(c))) return err("A colour looks like #FF6A00.");
      return lookEdit(n, (x) => ({ style: picks.style || x.style, colours: lookColours(x, picks.colours) }));
    },
    set_look_team: (n, league, team, uniforms) => lookEdit(n, (x) => ({ target: Object.assign(x.target && x.target.team_id === team ? target(league, team, uniforms) : nextUniform(x.piece, n, target(league, team, uniforms)),
      { player: x.target && x.target.team_id === team ? x.target.player : null }) })),
    list_players: () => ok(PLAYERS),
    set_look_player: (n, id) => lookEdit(n, (x) => ({ target: Object.assign({}, x.target, { player: PLAYERS.find((p) => p.id === id) || null }) })),
    remove_look: (n) => lookChange(looks.filter((x) => x.n !== n)),
    undo_look: () => {
      if (!lookHist.length) return err("Nothing to undo on the gear looks.");
      looks = lookHist.pop();
      return ok(publicState());
    },
    look3d: (n, shapes, picks) => {                    // plain blocks, never game geometry: a stripe per part
      const x = looks.find((y) => y.n === n), c = lookColours(x, picks && picks.colours);
      const out = { image: dataUrl(256, 256, (ctx, w, h) => x.parts.forEach((p, i) => {
        ctx.fillStyle = c[p.id] || p.usual || ["#1f2d5a", "#e6aa1e", "#8a8f96", "#2a2a2e"][i];
        ctx.fillRect(0, i * h / x.parts.length, w, h / x.parts.length);
      })) };
      if (shapes !== false) {
        out.places = [MOCK3D.pack(MOCK3D.tube([0, 1.85, 0], [0, 1.6, 0], x.style === "game" ? 0.13 : 0.1, 0.12, 1, 0), true)];
        out.body = MOCK3D.pack(MOCK3D.tube([0, 1.55, 0], [0, 0.1, 0], 0.2, 0.12, 1, 0));
      }
      return ok(out);
    },
    patch_places: () => ok(PLACES),
    add_patch: (place) => {
      const last = looks.concat(patches).map((x) => x.target).filter(Boolean).pop();
      return patChange(patches.concat([{ n: Math.max(0, ...patches.map((x) => x.n)) + 1, ...patPlace(place), note: "", size: 0.09, up: 0, across: 0, turn: 0, hide_logo: false,
        target: last ? Object.assign({}, last, { player: null }) : null, thumb: dataUrl(56, 56, (ctx) => { ctx.translate(28, 28); drawBadge(ctx, 28); }) }]));
    },
    update_patch: (n, v) => patEdit(n, () => Object.assign({}, v, v.place ? patPlace(v.place) : null)),
    set_patch_team: (n, league, team, uniforms) => patEdit(n, (x) => ({ target: Object.assign(target(league, team, uniforms),
      { player: x.target && x.target.team_id === team ? x.target.player : null }) })),
    set_patch_player: (n, id) => patEdit(n, (x) => ({ target: Object.assign({}, x.target, { player: PLAYERS.find((p) => p.id === id) || null }) })),
    patch_picture: () => ok(null),
    remove_patch: (n) => patChange(patches.filter((x) => x.n !== n)),
    undo_patch: () => {
      if (!patHist.length) return err("Nothing to undo on the patches.");
      patches = patHist.pop();
      return ok(publicState());
    },
    patch3d: (n, body, shapes, numbers) => {           // a plain tube, never game geometry
      const s = Object.assign({}, patches.find((x) => x.n === n), numbers);
      const out = { image: dataUrl(1257, 550, (ctx, w, h) => {
        ctx.fillStyle = "#e9ebf0"; ctx.fillRect(0, 0, w, h);
        ctx.translate(w / 2 + 1000 * s.across, h / 2 - 1000 * s.up); ctx.rotate(s.turn * Math.PI / 180);
        drawBadge(ctx, 500 * s.size);
      }) };
      if (shapes !== false) {
        out.places = [MOCK3D.pack(MOCK3D.tube([0, 1.5, 0], [0, 0.95, 0], 0.2, 0.13, 1, 0), true)];
        out.body = MOCK3D.pack(MOCK3D.tube([0, 0.95, 0], [0, 0.1, 0], 0.18, 0.12, 1, 0));
      }
      return ok(out);
    },
    tag_plan: (league, team, uniforms) => {
      tagPlan = { id: 1, when: "2026-12-27 09:00", team: "Comets", league: "Harbor League", uniforms, text: uniforms.join(", ") + ": a hidden sock colour option. It can't be seen." };
      return ok({ question: "To the game, some uniforms of the Comets are the same. To give each its own gear, the tool makes a tiny change to the team in your save of \"Harbor League\":\n" +
        tagPlan.text + "\nYour saves are backed up first, and you can undo it here at any time. Change the save?" });
    },
    tag_apply: (confirmed) => {
      if (!confirmed || !tagPlan) return err("Look at the change first.");
      tags = [tagPlan]; tagPlan = null; retwin();
      return ok(Object.assign(publicState(), { packs: [{ id: "older", name: "Older pack" }], left: [], tag_warn: null }));
    },
    tag_undo: (id, confirmed) => {
      if (!confirmed) return ok({ question: "Put the uniform of the Comets back as it was? Your saves are backed up first." });
      tags = []; retwin();
      return ok(Object.assign(publicState(), { packs: [], left: [], tag_warn: null }));
    },
    tag_update_packs: (ids) => ok(ids.length),
    add_sleeve: () => {
      const n = Math.max(0, ...sleeves.map((s) => s.n)) + 1;
      return slvChange(sleeves.concat([{ n, sides: ["left", "right"], size: 0.1, up: 0, front: 0, turn: 0, target: null,
        thumb: dataUrl(56, 56, (ctx) => { ctx.translate(28, 28); drawBadge(ctx, 28); }) }]));
    },
    update_sleeve: (n, numbers) => slvEdit(n, numbers),
    set_sleeve_team: (n, league, team, uniforms) => slvEdit(n, { target: target(league, team, uniforms) }),
    sleeve_picture: () => ok(null),
    remove_sleeve: (n) => slvChange(sleeves.filter((s) => s.n !== n)),
    undo_sleeve: () => {
      if (!slvHist.length) return err("Nothing to undo on the sleeve logos.");
      sleeves = slvHist.pop();
      return ok(publicState());
    },
    // Two plain tubes for sleeves on a wider one, never game geometry. Picture: 1000 px per metre, right sleeve | left.
    sleeve3d: (n, body, shapes, numbers) => {
      const s = Object.assign({}, sleeves.find((x) => x.n === n), numbers), both = s.sides.length === 2;
      const out = { image: dataUrl(1140, 320, (ctx, w, h) => {
        ctx.fillStyle = "#e9ebf0"; ctx.fillRect(0, 0, w, h);
        for (const side of s.sides) {
          const right = side === "right";
          ctx.save();
          ctx.translate((right ? w / 4 : 3 * w / 4) + (right ? 1000 : -1000) * s.front, h / 2 - 1000 * s.up);
          ctx.rotate((both && right ? -s.turn : s.turn) * Math.PI / 180);
          drawBadge(ctx, 500 * s.size);
          ctx.restore();
        }
      }) };
      if (shapes !== false) {
        const wide = { FemalePetite: 0.85, MaleSkinny: 0.9, FemaleBeefy: 1.15, MaleBeefy: 1.2 }[body] || 1;
        const arm = (d, r, y0, y1, u0) => MOCK3D.tube([d * 0.2 * wide, y0, 0], [d * (0.2 * wide + (y0 - y1) * 0.6), y1, 0], r * wide, r * wide, d, u0);
        const trunk = MOCK3D.tube([0, 1.5, 0], [0, 0.95, 0], 0.2 * wide, 0.13 * wide, 1, 0);
        trunk.uv = trunk.uv.map(() => 0.001);
        out.places = [arm(-1, 0.09, 1.46, 1.19, 0), arm(1, 0.09, 1.46, 1.19, 0.5), trunk].map((m) => MOCK3D.pack(m, true));
        out.body = MOCK3D.pack(MOCK3D.join([arm(-1, 0.05, 1.19, 0.85, 0), arm(1, 0.05, 1.19, 0.85, 0),
          MOCK3D.tube([0, 0.95, 0], [0, 0.1, 0], 0.18 * wide, 0.12 * wide, 1, 0)]));
      }
      return ok(out);
    },

    // 3D tab: a made-up box on a taller box, never game geometry.
    gear3d: (key, shapes) => {
      const g = gearDef(key);
      if (!g) return err("That is not a piece of gear.");
      const out = { key, image: g.fixed ? curImage(key) :
        dataUrl(256, 256, (ctx, w, h) => drawGearPreview(ctx, w, h, key, !!(hist[key] && hist[key].length))) };
      if (shapes !== false) {
        const q = (w, y, h, z) => MOCK3D.quad([-w, y, z], [w, y, z], [w, y + h, z], [-w, y + h, z]);
        out.places = [MOCK3D.pack(q(0.2, 1.05, 0.5, 0.15), true)];
        out.body = g.fixed ? null : MOCK3D.pack(MOCK3D.join([q(0.25, 0, 1.8, 0.1), q(0.25, 0, 1.8, -0.1)]));
      }
      return ok(out);
    },

    select_gear: (key, which) => {
      if (state.mode !== "equipment") return err("Switch to Equipment first.");
      if (which !== null && which !== undefined) whichBody = which ? 1 : 0;
      const g = gearDef(key);
      if (!g) return err("That is not a piece of gear.");
      state.current = key;
      return ok(gearPayload(key));
    },

    has_changes: () => ok(changedKeys().length > 0),
    start_pack: () => ok(null),
    close_request: () => ok(changedKeys().length > 0 ? "ask_unsaved" : "close"),
    close_answer: () => ok(true),
  };

  window.pywebview = {
    api: new Proxy(api, {
      get: (t, k) => t[k] || (() => ok(true)),
      ownKeys: (t) => Reflect.ownKeys(t),
      getOwnPropertyDescriptor: (t, k) => Reflect.getOwnPropertyDescriptor(t, k),
    }),
  };
  window.dispatchEvent(new Event("pywebviewready"));
})();
