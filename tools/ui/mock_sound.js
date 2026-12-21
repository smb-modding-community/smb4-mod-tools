// DEV ONLY: a stand-in for pywebview.api so sound.html can be previewed in a browser (open sound.html?mock).
// Never loaded in the real window (sound.html only loads it when the URL starts with ?mock).
// Sounds are short beeps made here (no game audio). Every SoundApi method is here (test sound_mock_covers_api).
(function () {
  const ok = (v) => Promise.resolve({ ok: v });
  const err = (msg) => Promise.resolve({ error: msg });
  const emit = (kind, data) => setTimeout(() => { if (typeof ui !== "undefined") ui.onEvent({ kind, data }); }, 30);

  function beep(hz, secs) {                         // a 16-bit mono WAV data URL
    const sr = 22050, n = Math.floor(sr * secs), b = new DataView(new ArrayBuffer(44 + n * 2));
    const s = (o, t) => { for (let i = 0; i < t.length; i++) b.setUint8(o + i, t.charCodeAt(i)); };
    s(0, "RIFF"); b.setUint32(4, 36 + n * 2, true); s(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true);
    b.setUint16(22, 1, true); b.setUint32(24, sr, true); b.setUint32(28, sr * 2, true); b.setUint16(32, 2, true);
    b.setUint16(34, 16, true); s(36, "data"); b.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) b.setInt16(44 + i * 2, Math.sin(2 * Math.PI * hz * i / sr) * 8000 * (1 - i / n), true);
    let bin = ""; const u = new Uint8Array(b.buffer);
    for (let i = 0; i < u.length; i++) bin += String.fromCharCode(u[i]);
    return "data:audio/wav;base64," + btoa(bin);
  }

  const TABS = [["bat", "Bat & ball"], ["crowd", "Crowd"], ["stadium", "Stadium"], ["music", "Music"],
                ["announcer", "Announcer"], ["umpire", "Umpire"], ["players", "Players"], ["menus", "Menus & HUD"],
                ["japanese", "Japanese"]];
  const groups = {}, sounds = {};
  let nextId = 100000;
  for (const [t, label] of TABS) {
    groups[t] = [];
    const names = t === "bat" ? ["Bat ball impact hit 1", "Bat ball impact hit 2", "Bat break", "Bat swing"] : [];
    for (let i = 0; i < 6; i++) {
      const key = t + ":" + i, lab = names[i] || label + " group " + (i + 1 - names.length + (names.length ? 0 : 0));
      groups[t].push({ key, label: lab, count: 0 });
      const rows = [];
      for (let k = 0; k < (t === "announcer" ? 40 : 5); k++) {
        rows.push({ id: nextId++, seconds: t === "music" ? 95.5 : 0.3 + k * 0.1, music: t === "music", locked: false, why: "", also: [] });
      }
      if (i === 0 && t === "bat") rows[1].also = ["Bat ball impact hit 2"];
      if (i === 1 && t === "umpire") Object.assign(rows[0], { locked: true, why: "can't be replaced yet (its start is stored in the bank)" });
      sounds[key] = rows;
      groups[t][i].count = rows.length;
    }
  }
  const byId = {};
  for (const rows of Object.values(sounds)) for (const r of rows) byId[r.id] = r;
  let pack = { name: "", author: "", version: "", file: "" }, mine = {}, clean = {}, ready = false;
  const dirty = () => JSON.stringify(Object.keys(mine).sort()) !== JSON.stringify(Object.keys(clean).sort());
  const withMine = (r) => Object.assign({}, r, { mine: !!mine[r.id] });
  const state = () => ({ version: "2.10.0", title: "SMB4 Sound Tool 2.10.0 (preview)", game_ok: true, ready, pack,
    tabs: TABS.map(([key, label]) => ({ key, label, count: groups[key].length })),
    replaced: Object.keys(mine).length, dirty: dirty(), busy: false });
  const ask = (drop, why) => (!drop && dirty() ? { ask: "drop", count: Object.keys(mine).length, why } : null);

  const api = {
    state: () => ok(state()),
    start: () => { emit("log", "Reading the game's sounds..."); setTimeout(() => { ready = true; emit("index", { done: true, msg: "40740 sounds" }); }, 300); return ok(true); },
    pick_game: (drop) => { const a = ask(drop, "picking another game folder"); if (a) return ok(a); mine = {}; clean = {}; return ok(state()); },
    close_request: () => ok(dirty() ? "ask_unsaved" : "close"),
    close_answer: (choice) => ok(true),
    groups: (tab, page) => ok({ groups: groups[tab] || [], more: false }),
    sounds: (key, page) => ok({ sounds: (sounds[key] || []).map(withMine), more: false }),
    search: (text) => {
      const q = String(text).toLowerCase();
      const gs = Object.values(groups).flat().filter((g) => g.label.toLowerCase().includes(q));
      const ss = byId[q] ? [withMine(byId[q])] : [];
      return ok({ groups: gs, sounds: ss });
    },
    only_mine: () => ok({ sounds: Object.keys(mine).map((id) => withMine(byId[id])), more: false }),
    play_original: (id) => ok(beep(440 + (id % 7) * 60, 0.4)),
    play_mine: (id) => (mine[id] ? ok(beep(1200, 0.4)) : err("This sound isn't replaced in your pack.")),
    replace: (id) => {
      const r = byId[id];
      if (r.locked) return err("This sound " + r.why + ".");
      mine[id] = true;
      const out = withMine(r);
      if (r.music) out.note = "Your sound will be cut or padded with silence to 1:35 (the original's length).";
      return ok(out);
    },
    replace_group: (key) => {
      let n = 0; const skipped = [];
      for (const r of sounds[key]) { if (r.locked) skipped.push(r.id + ": " + r.why); else { mine[r.id] = true; n++; } }
      return ok({ replaced: n, skipped });
    },
    undo: (id) => { delete mine[id]; return ok(withMine(byId[id])); },
    set_info: (name, author) => { pack.name = name; pack.author = author; return Promise.resolve({ ok: true }); },
    new_pack: (drop) => { const a = ask(drop, "starting a new pack"); if (a) return ok(a); mine = {}; clean = {}; pack = { name: "", author: "", version: "", file: "" }; return ok(state()); },
    open_pack: (path, drop) => {
      const a = ask(drop, "opening another pack"); if (a) return ok(a);
      mine = { [groups.bat[0] && sounds["bat:0"][0].id]: true }; clean = Object.assign({}, mine);
      pack = { name: "Ping Bats", author: "Someone", version: "1.0.2", file: "C:\\Users\\You\\SMB4 Texture Packs\\Ping Bats.zip" };
      return ok(state());
    },
    list_local_packs: () => ok({ folder: "C:\\Users\\You\\SMB4 Texture Packs", packs: [{ file: "Ping Bats.zip", id: "ping-bats", name: "Ping Bats", author: "Someone", version: "1.0.2", description: "Sound pack: 4 sounds replaced." }] }),
    save: () => {
      if (!Object.keys(mine).length) return err("Nothing replaced yet: replace at least one sound before saving.");
      pack.name = pack.name || "My sound pack"; pack.version = pack.version ? "1.0." + (Number(pack.version.split(".")[2]) + 1) : "1.0.0";
      pack.file = "C:\\Users\\You\\SMB4 Texture Packs\\" + pack.name + ".zip"; clean = Object.assign({}, mine);
      return ok({ name: pack.name, zip: pack.file, version: pack.version });
    },
  };
  window.pywebview = { api };
  window.dispatchEvent(new Event("pywebviewready"));
})();
