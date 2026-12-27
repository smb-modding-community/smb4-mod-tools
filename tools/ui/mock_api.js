// DEV ONLY: a stand-in for pywebview.api so mm.html can be previewed in a browser (open mm.html?mock).
// Optional preview flags: ?mock=nogame | ?mock=empty | ?mock=looks | ?mock=nolooks | ?mock=original | ?mock=offline | ?mock=uptodate | ?mock=nointernet
// Never loaded in the real window (mm.html only loads it when the URL starts with ?mock).
(function () {
  const flag = (location.search.split("=")[1] || "").toLowerCase();
  const mk = (id, name, category, filter, on, order, changes, version, extra) => Object.assign({
    id, name, version, author: "Community", description: "Sample mod for the page preview.", category, filter, on,
    order, changes, parks: [], pack: false, overlaps: [], compat: { level: "ok", text: "Compatible" }
  }, extra || {});

  let rows = [
    mk("aluminum-bat", "Aluminum bat", "Equipment", "Gameplay", true, 1, 49, "3.0.0", {
      author: "SMB4 Lab",
      description: "Replaces wood bat textures and hit sounds with an aluminum barrel look and ping audio.",
      compat: { level: "ok", text: "Compatible (Build 17068112)" },
    }),
    mk("apple-short", "Apple Field short right field", "Stadium", "Stadiums", true, 2, 2, "1.0.0", {
      author: "ParkBuilder",
      parks: ["Apple Field"],
      description: "Brings the right-field porch closer for more opposite-field action.",
    }),
    mk("brewers", "Brewers", "Team", "Uniforms & Logos", true, 3, 5, "1.0.0", {
      author: "JerseyMaker",
      description: "Custom team uniforms, palette, and logo layers.",
    }),
    mk("fb", "Fenway first-base grandstand in Motor Yard", "Stadium", "Stadiums", true, 4, 40, "0.2.0", {
      parks: ["Motor Yard"],
      overlaps: [{ with: "Fenway bleachers in Motor Yard", what: "Stadium05.DAE" }],
      compat: { level: "warn", text: "Overlaps Fenway bleachers in Motor Yard" },
    }),
    mk("bl", "Fenway bleachers in Motor Yard", "Stadium", "Stadiums", true, 5, 57, "0.8.0", {
      parks: ["Motor Yard"],
      overlaps: [{ with: "Fenway first-base grandstand in Motor Yard", what: "Stadium05.DAE" }],
      compat: { level: "warn", text: "Overlaps Fenway first-base grandstand in Motor Yard" },
    }),
    mk("cf", "Fenway outfield scoreboards and light towers", "Stadium", "Stadiums", true, 6, 24, "0.3.0", {
      parks: ["Motor Yard"],
      description: "Replaces the center-field scoreboard frame and adds classic light stanchions.",
    }),
    mk("pack1", "My Stadium Pack", "Texture Pack", "Packs", true, 7, 5, "1.2.0", {
      author: "You",
      pack: true,
      description: "Custom outfield wall panels and scoreboard bar styling.",
    }),
    mk("snd", "Metal bat sounds", "Sound", "Gameplay", false, null, 3, "0.4.0", {
      author: "AudioMod",
      description: "Alternative metallic crack sounds for sweet-spot contact.",
    }),
    mk("bad", "broken-mod", "Other", "Gameplay", false, null, 0, "", {
      author: "",
      compat: { level: "error", text: "Can't load: mod.json: missing 'ops'" },
    }),
  ];

  if (flag === "empty") rows = [];
  if (flag === "looks") {
    rows = [
      mk("pack1", "My Stadium Pack", "Texture Pack", "Packs", true, 1, 5, "1.2.0", { author: "You", pack: true }),
      mk("brewers", "Sleeve Logo Pack", "Logo", "Uniforms & Logos", true, 2, 12, "1.0.0", { author: "You" }),
    ];
  }

  let profile = "Testing";
  let profiles = ["Default", "Testing", "Online only looks"];
  let pending = flag !== "uptodate" && flag !== "original" && flag !== "looks";
  let banner = flag === "nogame" ? "original"
    : flag === "looks" ? "looks"
    : flag === "original" ? "original"
    : "offline";
  let busy = false;
  let checkUpdates = true;
  let packsOn = [{ id: "pack1", name: "My Stadium Pack", author: "You", description: "Outfield ad boards and wall trim.", preview: null, file: true, kind: "texture" }];
  let packsAvail = [{ id: "snd1", name: "Ping Bats", author: "AudioMod", description: "Sound pack: 4 sounds replaced.", preview: null, file: true, kind: "sound" }];

  // Team looks mock data (looks from others also live in rows with look: true so toggle/remove work identically).
  let looksMine = flag === "nolooks" || flag === "empty" ? [] : [
    { team: "Comets", looks: 3, code: "4F92A7C1" },
    { team: "Lanterns", looks: 1, code: "B81D04E6" },
  ];
  let looksTheirs = flag === "nolooks" || flag === "empty" ? [] : [
    { id: "look-river-kings", team: "River Kings", code: "7C3E91A2", looks: 2, on: true, clash: "" },
    { id: "look-harbor-jays", team: "Harbor Jays", code: "D205F84B", looks: 1, on: false, clash: "Same team setup as Lanterns (Away)." },
  ];
  for (const lk of looksTheirs) {
    rows.push(mk(lk.id, lk.team + " looks", "Equipment", "Uniforms & Logos", lk.on, null, lk.looks, "1.0.0", { look: true }));
  }
  let addedLookSeq = 1;

  function renumber() {
    let i = 1;
    const mods = rows.filter((r) => r.on && !r.pack);
    const packs = rows.filter((r) => r.on && r.pack);
    const off = rows.filter((r) => !r.on);
    rows = mods.concat(packs, off);
    for (const r of rows) r.order = r.on ? i++ : null;
  }

  function makeState() {
    const counts = { All: rows.length };
    for (const r of rows) counts[r.filter] = (counts[r.filter] || 0) + 1;
    const enabledCount = rows.filter((r) => r.on).length;
    const status = flag === "nogame"
      ? "Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder."
      : pending
        ? "Your list changed since the last install. Click Apply."
        : enabledCount
          ? "Game build 17068112: " + enabledCount + " mod(s) installed."
          : "Game build 17068112: original game files (no mods installed).";
    return {
      version: "2.15.0",
      title: "SMB4 Mod Manager 2.15.0 (preview)",
      game: flag === "nogame" ? null : "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Super Mega Baseball 4",
      build: flag === "nogame" ? "" : "17068112",
      profile,
      profiles,
      banner,
      status,
      extras: flag === "extras" ? ["version.dll"] : [],
      rows,
      counts,
      busy,
      pending,
      check_updates: checkUpdates,
    };
  }

  function emit(kind, data) {
    if (typeof ui !== "undefined") ui.onEvent({ kind, data });   // ui.js makes a global const, not window.ui
  }

  function runMockJob(name, lines, onFinish) {
    busy = true;
    emit("log", "--- " + name + " ---");
    let i = 0;
    const tick = () => {
      if (!busy) return;
      if (i < lines.length) {
        emit("log", lines[i++]);
        setTimeout(tick, 320);
      } else {
        busy = false;
        if (onFinish) onFinish();
        emit("done", name);
      }
    };
    setTimeout(tick, 180);
  }

  const ok = (v) => Promise.resolve({ ok: v });
  const api = {
    state: () => ok(makeState()),
    stamp_changed: () => ok(false),
    update_check: () => ok(flag === "nogame" || flag === "empty" ? null : { version: "2.15.0", can_install: true }),
    update_setting: (on) => { checkUpdates = !!on; return ok(true); },
    pack_move_offer: () => ok(null),
    toggle: (id) => {
      const r = rows.find((x) => x.id === id);
      if (r && r.compat.level !== "error") {
        r.on = !r.on;
        const lk = looksTheirs.find((x) => x.id === id);
        if (lk) lk.on = r.on;
        pending = true;
        renumber();
      }
      return ok(true);
    },
    enable_all: () => {
      for (const r of rows) if (r.compat.level !== "error") r.on = true;
      pending = true;
      renumber();
      return ok(true);
    },
    disable_all: () => {
      for (const r of rows) r.on = false;
      pending = true;
      renumber();
      return ok(true);
    },
    move: (id, delta) => {
      const en = rows.filter((r) => r.on && !r.pack);
      const i = en.findIndex((r) => r.id === id);
      const j = Math.max(0, Math.min(en.length - 1, i + delta));
      if (i >= 0 && j !== i) {
        const [item] = en.splice(i, 1);
        en.splice(j, 0, item);
        rows = en.concat(rows.filter((r) => r.on && r.pack), rows.filter((r) => !r.on));
        pending = true;
        renumber();
      }
      return ok(true);
    },
    reorder: (ids) => {
      const map = new Map(rows.filter((r) => r.on && !r.pack).map((r) => [r.id, r]));
      const next = ids.map((id) => map.get(id)).filter(Boolean);
      for (const [id, r] of map) if (!ids.includes(id)) next.push(r);
      rows = next.concat(rows.filter((r) => r.on && r.pack), rows.filter((r) => !r.on));
      pending = true;
      renumber();
      return ok(true);
    },
    apply: (launch) => {
      const label = launch ? "Apply changes and launch" : "Apply changes";
      if (!pending) {
        runMockJob(label, ["Checking installed files...", "nothing to do: the game already has these mods"]);
      } else {
        const hasGameplay = rows.some((r) => r.on && !r.pack && (r.category === "Equipment" || r.category === "Stadium" || r.category === "Gameplay"));
        runMockJob(label, ["Backing up saves...", "Composing Stadium05...", "Writing changed files..."], () => {
          pending = false;
          banner = rows.some((r) => r.on) ? (hasGameplay ? "offline" : "looks") : "original";
        });
      }
      return ok(true);
    },
    restore: () => {
      runMockJob("Restore originals", ["Restoring original game files...", "restored: the game has no smb4mm changes"], () => {
        pending = false;
        banner = "original";
      });
      return ok(true);
    },
    cancel: () => {
      if (busy) {
        busy = false;
        emit("cancelled", "Cancelled: nothing was written to the game.");
      }
      return ok(true);
    },
    profile_use: (name) => {
      runMockJob("Switch to " + name, ["Checking profile...", "Installing " + name + " mods..."], () => {
        profile = name;
        pending = false;
      });
      return ok(true);
    },
    profile_new: (name) => { profiles.push(name); return ok(true); },
    profile_rename: (oldName, newName) => {
      profiles = profiles.map((p) => (p === oldName ? newName : p));
      if (profile === oldName) profile = newName;
      return ok(true);
    },
    profile_delete: (name) => {
      profiles = profiles.filter((p) => p !== name);
      return ok(true);
    },
    remove: (id) => {
      rows = rows.filter((r) => r.id !== id);
      looksTheirs = looksTheirs.filter((l) => l.id !== id);
      pending = true;
      renumber();
      return ok(true);
    },
    looks_list: () => ok({
      mine: looksMine.map((x) => Object.assign({}, x)),
      theirs: looksTheirs.map((x) => {
        const r = rows.find((row) => row.id === x.id);
        return Object.assign({}, x, { on: r ? !!r.on : !!x.on });
      }),
    }),
    looks_export: (team) => {
      const m = looksMine.find((x) => x.team === team);
      if (!m) return Promise.resolve({ error: "No enabled pack dresses " + team + "." });
      return ok({
        file: "C:\\Users\\You\\Desktop\\" + team.replace(/\s+/g, "-") + "-" + m.code + ".smb4look",
        team: m.team,
        code: m.code,
      });
    },
    looks_add: () => {
      const n = addedLookSeq++;
      const item = {
        id: "look-friend-" + n,
        team: n === 1 ? "North Bay Pelicans" : "Ironworks " + n,
        code: (Math.abs(0x9A21B3 + n * 0x13579) % 0x100000000).toString(16).toUpperCase().padStart(8, "0"),
        looks: n === 1 ? 2 : 1,
        on: false,
        clash: "",
      };
      looksTheirs.push(item);
      rows.push(mk(item.id, item.team + " looks", "Equipment", "Uniforms & Logos", false, null, item.looks, "1.0.0", { look: true }));
      pending = true;
      return ok({ id: item.id, team: item.team, code: item.code, looks: item.looks, clash: item.clash });
    },
    check: () => ok({
      checked: rows.filter((r) => r.on).length,
      issues: [
        { mod: "Fenway bleachers in Motor Yard", level: "warn", text: "changes Stadium05.DAE, like Fenway first-base grandstand in Motor Yard (the lower one in the list wins)" },
      ],
    }),
    catalog_list: () => flag === "nointernet"
      ? Promise.resolve({ error: "Couldn't load the mod list: offline" })
      : ok([
        { id: "brewers", name: "Brewers", version: "1.0.0", author: "JerseyMaker", description: "Custom team uniforms and logo artwork.", needs: "", page: true, kind: "mod", have: "yes" },
        { id: "metal-bats", name: "Aluminum bat", version: "3.0.0", author: "SMB4 Lab", description: "Brushed metal bat look with ping hit sounds.", needs: "", page: true, kind: "mod", have: "update ready" },
        { id: "fenway-pack", name: "Classic Ballpark Kit", version: "0.9.0", author: "ParkBuilder", description: "Offline custom park textures and outfield wall layout.", needs: "2.10.0", page: true, kind: "mod", have: "" },
        { id: "hexbox", name: "HEX Colour Box Add-on", version: "1.0.0", author: "Community", description: "Offline runtime helper for picking exact hex colours in the editor.", needs: "", page: true, kind: "add-on (by hand)", have: "" },
      ]),
    packs_list: () => ok({
      folder: "C:\\Users\\You\\SMB4 Texture Packs",
      on: packsOn,
      avail: packsAvail,
      skipped: [],
    }),
    packs_set: (ids) => {
      const all = packsOn.concat(packsAvail);
      packsOn = ids.map((id) => all.find((p) => p.id === id)).filter(Boolean);
      packsAvail = all.filter((p) => !ids.includes(p.id));
      pending = true;
      return ok(true);
    },
    make_shortcut: () => ok("C:\\Users\\You\\Desktop\\Restore SMB4 originals.lnk"),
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
