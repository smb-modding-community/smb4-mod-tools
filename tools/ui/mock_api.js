// DEV ONLY: a stand-in for pywebview.api so mm.html can be previewed in a browser (open mm.html?mock).
// Never loaded in the real window (mm.html only loads it when the URL starts with ?mock).
(function () {
  const mk = (id, name, category, filter, on, order, changes, version, extra) => Object.assign({
    id, name, version, author: "Someone", description: "Sample mod for the page preview.", category, filter, on,
    order, changes, parks: [], pack: false, overlaps: [], compat: { level: "ok", text: "Compatible" } }, extra || {});
  const rows = [
    mk("aluminum-bat", "Aluminum bat", "Equipment", "Gameplay", true, 1, 49, "3.0.0", { compat: { level: "ok", text: "Compatible (Build 17068112)" } }),
    mk("apple-short", "Apple Field short right field", "Stadium", "Stadiums", true, 2, 2, "1.0.0"),
    mk("brewers", "Brewers", "Team", "Uniforms & Logos", true, 3, 5, "1.0.0"),
    mk("fb", "LAB: Fenway first-base grandstand in Motor Yard", "Stadium", "Stadiums", true, 4, 40, "0.2.0",
       { parks: ["Motor Yard"], overlaps: [{ with: "LAB: Fenway bleachers in Motor Yard", what: "Stadium05.DAE" }], compat: { level: "warn", text: "Overlaps LAB: Fenway bleachers in Motor Yard" } }),
    mk("bl", "LAB: Fenway bleachers in Motor Yard", "Stadium", "Stadiums", true, 5, 57, "0.8.0",
       { parks: ["Motor Yard"], overlaps: [{ with: "LAB: Fenway first-base grandstand in Motor Yard", what: "Stadium05.DAE" }], compat: { level: "warn", text: "Overlaps LAB: Fenway first-base grandstand in Motor Yard" } }),
    mk("cf", "LAB: Fenway outfield scoreboards + light towers in Motor Yard", "Stadium", "Stadiums", true, 6, 24, "0.3.0", { parks: ["Motor Yard"] }),
    mk("dug", "LAB: Fenway's dugouts and bullpens", "Stadium", "Stadiums", true, 7, 84, "0.1.0"),
    mk("field", "LAB: Fenway's playing surface", "Stadium", "Stadiums", true, 8, 20, "0.3.0"),
    mk("gear", "Gear orientation debug", "Debug", "Gameplay", true, 9, 7, "0.1.0", { compat: { level: "ok", text: "Compatible (Build 17068112)" } }),
    mk("bad", "broken-mod", "Other", "Gameplay", false, null, 0, "", { compat: { level: "error", text: "Can't load: mod.json: missing 'ops'" } }),
    mk("pack1", "My Stadium Pack", "Texture Pack", "Packs", true, 10, 5, "1.2.0", { pack: true }),
    mk("snd", "Metal bat sounds", "Sound", "Gameplay", false, null, 3, "0.4.0"),
  ];
  const counts = { All: rows.length };
  for (const r of rows) counts[r.filter] = (counts[r.filter] || 0) + 1;
  const ok = (v) => Promise.resolve({ ok: v });
  const api = {
    state: () => ok({ version: "2.0.0", title: "SMB4 Mod Manager 2.0.0 (preview)", game: "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Super Mega Baseball 4",
      build: "17068112", profile: "Testing", profiles: ["Default", "Testing"], banner: "offline",
      status: "Game build 17068112: 10 mod(s) installed.", extras: [], rows, counts, busy: false, pending: true }),
    stamp_changed: () => ok(false), update_check: () => ok({ version: "2.4.0", can_install: true }), pack_move_offer: () => ok(null),
    check: () => ok({ checked: 10, issues: [{ mod: "LAB: Fenway bleachers in Motor Yard", level: "warn", text: "changes Stadium05.DAE, like LAB: Fenway first-base grandstand in Motor Yard (the lower one in the list wins)" }] }),
    catalog_list: () => ok([{ id: "brewers", name: "Brewers", version: "1.0.0", author: "x", description: "A team", needs: "", page: true, kind: "mod", have: "yes" }]),
    packs_list: () => ok({ folder: "C:\\Users\\You\\SMB4 Texture Packs", on: [{ id: "pack1", name: "My Stadium Pack", author: "ModderX", description: "Ad boards", preview: null, file: true, kind: "texture" }], avail: [{ id: "snd1", name: "Ping Bats", author: "Someone", description: "Sound pack: 4 sounds replaced.", preview: null, file: true, kind: "sound" }], skipped: [] }),
  };
  window.pywebview = { api: new Proxy(api, { get: (t, k) => t[k] || (() => ok(true)), ownKeys: (t) => Reflect.ownKeys(t),
                                             getOwnPropertyDescriptor: (t, k) => Reflect.getOwnPropertyDescriptor(t, k) }) };
  window.dispatchEvent(new Event("pywebviewready"));
})();
