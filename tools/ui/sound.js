// SMB4 Sound Tool page: talks to smb4sound_api.SoundApi through pywebview.api (or mock_sound.js with ?mock).
// Text from packs, sounds and Python messages is only ever set with textContent / el(..., {text}).
(function () {
  const $ = (id) => document.getElementById(id);
  const T = () => document.title || "SMB4 Sound Tool";

  // Abstract line icons not in icons.js (24x24 geometric paths only).
  const LOCAL_ICONS = {
    stop: ["M6 6h12v12H6z"],
    music: ["M9 18V5l10-2v13", "M9 9l10-2", "M6 15a3 3 0 1 0 0 6a3 3 0 1 0 0-6", "M16 13a3 3 0 1 0 0 6a3 3 0 1 0 0-6"],
    lock: ["M5 11h14v10H5z", "M8 11V7a4 4 0 0 1 8 0v4"],
    swap: ["M4 8h13", "M14 5l3 3-3 3", "M20 16H7", "M10 13l-3 3 3 3"],
    wave: ["M4 10v4", "M8 6v12", "M12 3v18", "M16 7v10", "M20 10v4"],
  };

  function makeIcon(name, cls) {
    if (typeof ICONS !== "undefined" && ICONS[name] && typeof icon === "function") {
      return icon(name, cls);
    }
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

  let api = null;
  let st = null;
  let tab = "bat";
  let group = null;
  let groupLabel = "";
  let groupCount = 0;
  let gpage = 0;
  let gmore = false;
  let spage = 0;
  let smore = false;
  let sel = null;
  let shown = [];
  let viewMode = "group";        // "group" | "search" | "mine"
  let activeSearch = "";
  let loadingGroups = false;
  let loadingSounds = false;
  let tabReq = 0;
  let sndReq = 0;
  let infoTimer = null;
  let loadingMsg = "Reading the game's sounds...";

  // Audio playback state
  let audio = null;
  let playing = null;            // { id, which: "orig" | "mine" }
  let playToken = 0;

  // Client-side tracking from seen rows (no extra API needed)
  const groupMedia = new Map();  // groupKey -> Set<mediaId>
  const mineIds = new Set();     // mediaIds known to be replaced in the pack
  const musicNotes = new Map();  // mediaId -> note text returned on replace
  const groupBtns = new Map();   // groupKey -> button element

  async function call(promise) { return ui.result(promise, T()); }

  function status(text) {
    const msg = text || "";
    $("status").textContent = msg;
    $("status").title = msg;
    if (msg) loadingMsg = msg;
    if (st && st.game_ok && !st.ready && msg) {
      $("statusText").textContent = msg;
    }
  }

  function formatLen(s) {
    if (!s || !s.seconds || s.seconds <= 0) return "";
    if (s.music) {
      const total = Math.max(0, Math.round(s.seconds));
      const m = Math.floor(total / 60);
      const sec = total % 60;
      return m + ":" + (sec < 10 ? "0" : "") + sec;
    }
    return s.seconds.toFixed(2) + " s";
  }

  // ---------- audio playback ----------
  function stopAudio() {
    playToken++;
    if (audio) {
      try { audio.pause(); } catch (e) { /* ignore */ }
      audio.onended = null;
      audio.onerror = null;
      audio = null;
    }
    if (playing) {
      playing = null;
      syncPlayingUI();
    }
  }

  function syncPlayingUI() {
    for (const rowEl of document.querySelectorAll(".snd")) {
      const id = Number(rowEl.dataset.id);
      const origBtn = rowEl.querySelector(".play-btn");
      if (origBtn) {
        const on = !!(playing && playing.id === id && playing.which === "orig");
        origBtn.classList.toggle("playing", on);
        origBtn.title = on ? "Stop playback" : "Play the game's sound (Space)";
        origBtn.setAttribute("aria-label", origBtn.title);
        clear(origBtn).appendChild(makeIcon(on ? "stop" : "play"));
      }
      const mineBtn = rowEl.querySelector(".play-mine-btn");
      if (mineBtn) {
        const on = !!(playing && playing.id === id && playing.which === "mine");
        mineBtn.classList.toggle("playing", on);
        mineBtn.title = on ? "Stop playback" : "Play your replacement sound (Shift+Space)";
        clear(mineBtn).append(makeIcon(on ? "stop" : "play"), document.createTextNode(on ? "stop" : "yours"));
      }
    }
    const bar = $("nowPlaying");
    if (playing) {
      $("nowPlayingText").textContent = "Playing " + playing.id + (playing.which === "mine" ? " (yours)" : " (game)");
      bar.classList.remove("hidden");
    } else {
      bar.classList.add("hidden");
    }
  }

  async function togglePlay(id, which) {
    if (playing && playing.id === id && playing.which === which) {
      stopAudio();
      return;
    }
    stopAudio();
    const myTok = ++playToken;
    const url = which === "mine"
      ? await call(api.play_mine(id))
      : await call(api.play_original(id));
    if (myTok !== playToken || !url) return;
    const a = new Audio(url);
    audio = a;
    playing = { id, which };
    syncPlayingUI();
    a.onended = () => {
      if (myTok !== playToken) return;
      audio = null;
      playing = null;
      syncPlayingUI();
    };
    a.onerror = () => {
      if (myTok !== playToken) return;
      audio = null;
      playing = null;
      syncPlayingUI();
      ui.toast("Could not play that sound.", true);
    };
    try {
      const p = a.play();
      if (p && typeof p.catch === "function") {
        p.catch(() => {
          if (myTok !== playToken) return;
          audio = null;
          playing = null;
          syncPlayingUI();
        });
      }
    } catch (e) {
      audio = null;
      playing = null;
      syncPlayingUI();
    }
  }

  // ---------- pack info & unsaved guard ----------
  function cancelInfoTimer() {
    if (infoTimer) { clearTimeout(infoTimer); infoTimer = null; }
  }

  async function flushInfo() {
    cancelInfoTimer();
    if (!api || !st) return;
    const name = $("name").value;
    const author = $("author").value;
    if (name !== (st.pack.name || "") || author !== (st.pack.author || "")) {
      st.pack.name = name;
      st.pack.author = author;
      await call(api.set_info(name, author));
    }
  }

  function scheduleInfo() {
    cancelInfoTimer();
    infoTimer = setTimeout(() => { flushInfo(); }, 350);
  }

  async function withDrop(fn) {
    let r = await call(fn(false));
    if (r && r.ask === "drop") {
      const n = r.count;
      const msg = "Your pack has unsaved changes (" + n + " sound" + (n === 1 ? "" : "s") +
                  "). Drop them for " + r.why + "?";
      if (!(await ui.confirm(T(), msg, "Drop changes", "Keep editing"))) return undefined;
      r = await call(fn(true));
    }
    return r;
  }

  // ---------- tracking seen group membership & replaced counts ----------
  function recordSeenRows(groupKey, rows) {
    if (groupKey) {
      let set = groupMedia.get(groupKey);
      if (!set) { set = new Set(); groupMedia.set(groupKey, set); }
      for (const s of rows) set.add(s.id);
    }
    for (const s of rows) {
      if (s.mine) mineIds.add(s.id);
      else mineIds.delete(s.id);
    }
    updateGroupBadges();
  }

  function countMineInGroup(groupKey) {
    const set = groupMedia.get(groupKey);
    if (!set || !mineIds.size) return 0;
    let n = 0;
    for (const id of set) {
      if (mineIds.has(id)) n++;
    }
    return n;
  }

  function updateGroupBadges() {
    for (const [key, btn] of groupBtns.entries()) {
      const badge = btn.querySelector(".gmine");
      const n = countMineInGroup(key);
      if (n > 0) {
        if (badge) {
          badge.querySelector(".gn").textContent = String(n);
          badge.title = n + " sound" + (n === 1 ? "" : "s") + " replaced in your pack";
        } else {
          const pill = el("span", { cls: "gmine", title: n + " sound" + (n === 1 ? "" : "s") + " replaced in your pack" },
            el("span", { cls: "dot" }), el("span", { cls: "gn", text: String(n) }));
          const countEl = btn.querySelector(".n");
          btn.insertBefore(pill, countEl || null);
        }
      } else if (badge) {
        badge.remove();
      }
    }
  }

  async function seedMineIdsIfNeeded(s) {
    if (!s || !s.ready || !s.replaced) return;
    const r = await call(api.only_mine());
    if (!r || !r.sounds) return;
    mineIds.clear();
    for (const item of r.sounds) {
      if (item.mine) mineIds.add(item.id);
    }
    updateGroupBadges();
  }

  // ---------- state rendering ----------
  function showState(s) {
    st = s;
    document.title = s.title || "SMB4 Sound Tool";
    $("ver").textContent = s.version ? "v" + s.version : "";

    if (document.activeElement !== $("name")) $("name").value = s.pack.name || "";
    if (document.activeElement !== $("author")) $("author").value = s.pack.author || "";

    const pill = $("packPill");
    if (s.pack.version) {
      pill.textContent = "v" + s.pack.version;
      pill.title = s.pack.file || "Saved sound pack";
      pill.classList.remove("hidden");
    } else {
      pill.classList.add("hidden");
    }
    $("dirtyPill").classList.toggle("hidden", !s.dirty);

    const bar = $("statusBar");
    const ico = clear($("statusIcon"));
    if (!s.game_ok) {
      bar.className = "warn";
      ico.appendChild(makeIcon("warn"));
      $("statusLabel").textContent = "GAME NOT FOUND:";
      $("statusText").textContent = "Super Mega Baseball 4 was not found. Click 'Change game folder...' below to pick it.";
    } else if (!s.ready) {
      bar.className = "loading";
      ico.appendChild(makeIcon("wave"));
      $("statusLabel").textContent = "LOADING:";
      $("statusText").textContent = loadingMsg || "Reading the game's sounds...";
    } else {
      bar.className = "";
      ico.appendChild(makeIcon("okc"));
      $("statusLabel").textContent = "LOOKS-ONLY MOD:";
      $("statusText").textContent = "Sound packs only change sounds — fine for online play.";
    }

    const repText = s.replaced
      ? s.replaced + " sound" + (s.replaced === 1 ? "" : "s") + " replaced in this pack"
      : "No sounds replaced yet";
    $("count").textContent = repText + (s.dirty ? " (not saved)" : "");
    $("count").classList.toggle("dirty", !!s.dirty);

    $("countTop").textContent = s.replaced
      ? s.replaced + " replaced" + (s.dirty ? " · Unsaved" : "")
      : "";
    $("countTop").classList.toggle("dirty", !!s.dirty);

    $("save").disabled = !s.ready || !!s.busy;
    $("new").disabled = !!s.busy;
    $("open").disabled = !!s.busy;
    $("search").disabled = !s.ready;
    $("onlymine").disabled = !s.ready;
    $("onlyMineLabel").classList.toggle("active", $("onlymine").checked);

    const tabsEl = clear($("tabs"));
    const tabList = s.tabs || [];
    if (tabList.length && !tabList.some((t) => t.key === tab)) tab = tabList[0].key;
    for (const t of tabList) {
      const active = viewMode !== "search" && t.key === tab;
      tabsEl.appendChild(el("button", {
        type: "button",
        role: "tab",
        "aria-selected": String(active),
        cls: "cat-tab" + (active ? " active" : ""),
        disabled: !s.ready,
        onclick: () => {
          clearSearchBox();
          pickTab(t.key);
        },
      },
        el("span", { text: t.label }),
        s.ready ? el("span", { cls: "tcount", text: String(t.count) }) : null
      ));
    }

    if (!s.ready) renderWaiting(s.game_ok);
  }

  function renderWaiting(gameOk) {
    const gBox = clear($("groups"));
    const rBox = clear($("rows"));
    groupBtns.clear();
    $("groupsCount").textContent = "";
    $("ghead").textContent = gameOk ? "Loading sounds..." : "Game folder needed";
    $("gbadge").classList.add("hidden");
    $("gnote").classList.add("hidden");
    $("replgroup").disabled = true;

    gBox.appendChild(el("div", { cls: "waiting-state" },
      gameOk
        ? el("div", { cls: "eq-bars", "aria-hidden": "true" },
            el("span"), el("span"), el("span"), el("span"), el("span"))
        : makeIcon("folder"),
      el("div", { cls: "wtitle", text: gameOk ? "Reading sound groups" : "No game folder" }),
      el("div", { cls: "wsub", text: gameOk
        ? "This only takes a moment."
        : "Pick your Super Mega Baseball 4 folder to browse its sounds." })
    ));

    rBox.appendChild(el("div", { cls: "waiting-state" },
      gameOk
        ? el("div", { cls: "eq-bars", "aria-hidden": "true" },
            el("span"), el("span"), el("span"), el("span"), el("span"))
        : makeIcon("warn"),
      el("div", { cls: "wtitle", text: gameOk ? "Reading the game's sounds..." : "Waiting for game folder" }),
      el("div", { cls: "wsub", text: gameOk
        ? "Categories and sounds will appear here as soon as indexing finishes."
        : "Click 'Change game folder...' in the bottom right to locate Super Mega Baseball 4." })
    ));
  }

  async function refresh() {
    const s = await call(api.state());
    if (s) showState(s);
    return s;
  }

  function clearSearchBox() {
    $("search").value = "";
    activeSearch = "";
    $("searchClear").classList.add("hidden");
    $("backTabBtn").classList.add("hidden");
  }

  // ---------- groups & tabs ----------
  function makeGroupBtn(g) {
    const mineN = countMineInGroup(g.key);
    const btn = el("button", {
      type: "button",
      cls: "grp" + (g.key === group ? " active" : ""),
      "data-key": g.key,
      title: g.label + " (" + g.count + " sound" + (g.count === 1 ? "" : "s") + ")" +
             (mineN ? " — " + mineN + " replaced" : ""),
      onclick: () => pickGroup(g),
    },
      el("span", { cls: "glabel", text: g.label }),
      mineN > 0
        ? el("span", { cls: "gmine", title: mineN + " sound" + (mineN === 1 ? "" : "s") + " replaced in your pack" },
            el("span", { cls: "dot" }), el("span", { cls: "gn", text: String(mineN) }))
        : null,
      el("span", { cls: "n", text: String(g.count) })
    );
    groupBtns.set(g.key, btn);
    return btn;
  }

  async function pickTab(key, more) {
    if (!st || !st.ready) return;
    if (more && (loadingGroups || !gmore)) return;
    tab = key;
    if (!more) {
      viewMode = "group";
      gpage = 0;
      gmore = false;
      $("groupsHead").textContent = "Groups";
      $("backTabBtn").classList.add("hidden");
      showState(st);
    }
    const req = ++tabReq;
    loadingGroups = true;
    try {
      const r = await call(api.groups(tab, gpage));
      if (req !== tabReq || !r) return;
      const box = $("groups");
      if (!more) {
        clear(box);
        groupBtns.clear();
        box.scrollTop = 0;
      } else {
        const old = box.querySelector(".more-wrap");
        if (old) old.remove();
      }
      for (const g of r.groups) box.appendChild(makeGroupBtn(g));
      gmore = !!r.more;
      if (gmore) {
        box.appendChild(el("div", { cls: "more-wrap" },
          el("button", { type: "button", cls: "btn", text: "More...", onclick: () => { gpage++; pickTab(tab, true); } })));
      }
      const tabObj = (st.tabs || []).find((t) => t.key === tab);
      $("groupsCount").textContent = tabObj ? String(tabObj.count) : String(groupBtns.size);

      if (!more) {
        if ($("onlymine").checked) {
          await onlyMine();
        } else if (r.groups.length) {
          const keep = group && r.groups.find((g) => g.key === group);
          await pickGroup(keep || r.groups[0]);
        } else {
          group = null;
          groupLabel = "";
          groupCount = 0;
          $("ghead").textContent = "No groups in this tab";
          $("gbadge").classList.add("hidden");
          $("gnote").classList.add("hidden");
          $("replgroup").disabled = true;
          clear($("rows"));
        }
      }
    } finally {
      if (req === tabReq) loadingGroups = false;
    }
  }

  async function pickGroup(g, more) {
    if (!g) return;
    if (more && (loadingSounds || !smore)) return;
    const isNewGroup = !more;
    group = g.key;
    groupLabel = g.label;
    if (typeof g.count === "number") groupCount = g.count;
    viewMode = "group";

    for (const [k, btn] of groupBtns.entries()) btn.classList.toggle("active", k === g.key);
    $("ghead").textContent = groupLabel;
    $("gbadge").textContent = groupCount ? groupCount + " sound" + (groupCount === 1 ? "" : "s") : "";
    $("gbadge").classList.toggle("hidden", !groupCount);
    $("replgroup").disabled = false;
    $("onlymine").checked = false;
    $("onlyMineLabel").classList.remove("active");
    if (isNewGroup) {
      spage = 0;
      smore = false;
      sel = null;
    }
    const req = ++sndReq;
    loadingSounds = true;
    try {
      const r = await call(api.sounds(group, spage));
      if (req !== sndReq || !r) return;
      recordSeenRows(group, r.sounds);
      showRows(r.sounds, r.more, more);
    } finally {
      if (req === sndReq) loadingSounds = false;
    }
  }

  // ---------- sound rows ----------
  function showRows(rows, hasMore, append) {
    const box = $("rows");
    if (!append) {
      clear(box);
      shown = [];
      $("soundsScroll").scrollTop = 0;
    } else {
      const old = box.querySelector(".more-wrap");
      if (old) old.remove();
    }

    if (!append && !rows.length) {
      const msg = viewMode === "mine"
        ? "No sounds replaced in this pack yet."
        : viewMode === "search"
          ? "No sounds matched that search. Try a group name or a sound number."
          : "No sounds in this group.";
      const title = viewMode === "mine" ? "Your pack is empty"
                  : viewMode === "search" ? "No matching sounds"
                  : "Empty group";
      box.appendChild(el("div", { cls: "waiting-state" },
        makeIcon(viewMode === "search" ? "search" : "speaker"),
        el("div", { cls: "wtitle", text: title }),
        el("div", { cls: "wsub", text: msg })
      ));
      $("gnote").classList.add("hidden");
      smore = false;
      return;
    }

    for (const s of rows) {
      shown.push(s);
      box.appendChild(buildRow(s));
    }

    const hasMusic = shown.some((s) => s.music);
    if (hasMusic) {
      $("gnote").textContent = "Music is cut or padded to the original length";
      $("gnote").classList.remove("hidden");
    } else {
      $("gnote").classList.add("hidden");
    }

    smore = !!hasMore;
    if (smore) {
      box.appendChild(el("div", { cls: "more-wrap" },
        el("button", { type: "button", cls: "btn", text: "More...", onclick: () => {
          spage++;
          pickGroup({ key: group, label: groupLabel, count: groupCount }, true);
        } })));
    }

    if (!append && shown.length && !shown.some((s) => s.id === sel)) {
      select(shown[0].id, false);
    }
    syncPlayingUI();
  }

  function buildRow(s) {
    const isPlayingOrig = !!(playing && playing.id === s.id && playing.which === "orig");
    const isPlayingMine = !!(playing && playing.id === s.id && playing.which === "mine");
    const lenText = formatLen(s);
    const note = s.mine ? musicNotes.get(s.id) : null;

    const infoKids = [];
    if (s.music) {
      infoKids.push(el("span", { cls: "badge-music", title: "Music track: length is matched to the original" },
        makeIcon("music"), el("span", { text: "Music" })));
    }
    if (s.mine) {
      infoKids.push(el("span", { cls: "badge-yours" },
        el("span", { cls: "dot" }), el("span", { text: "yours" })));
      infoKids.push(el("button", {
        type: "button",
        cls: "btn play-mine-btn" + (isPlayingMine ? " playing" : ""),
        title: isPlayingMine ? "Stop playback" : "Play your replacement sound (Shift+Space)",
        onclick: (e) => { e.stopPropagation(); select(s.id, false); togglePlay(s.id, "mine"); },
      }, makeIcon(isPlayingMine ? "stop" : "play"), document.createTextNode(isPlayingMine ? "stop" : "yours")));
    }
    if (s.locked) {
      infoKids.push(el("span", { cls: "why-text" },
        makeIcon("lock"), el("span", { text: s.why || "can't be replaced yet" })));
    }
    if (s.also && s.also.length) {
      const alsoText = "also plays in: " + s.also.join(", ");
      infoKids.push(el("span", { cls: "also-pill", title: "Replacing this sound also changes: " + s.also.join(", ") },
        makeIcon("link"), el("span", { text: alsoText })));
    }

    const actionKids = [];
    if (!s.locked) {
      actionKids.push(el("button", {
        type: "button",
        cls: "btn",
        title: "Replace with your own WAV file (Enter)",
        onclick: (e) => { e.stopPropagation(); select(s.id, false); replace(s.id); },
      }, makeIcon("swap"), document.createTextNode("Replace...")));
    }
    if (s.mine) {
      actionKids.push(el("button", {
        type: "button",
        cls: "btn danger",
        title: "Put the game's original sound back",
        onclick: (e) => { e.stopPropagation(); select(s.id, false); undo(s.id); },
      }, makeIcon("undo"), document.createTextNode("Undo")));
    }

    const rowEl = el("div", {
      cls: "snd" + (s.locked ? " locked" : "") + (s.mine ? " is-mine" : "") + (sel === s.id ? " sel" : ""),
      "data-id": String(s.id),
      tabindex: -1,
      onclick: () => select(s.id, false),
    },
      el("div", { cls: "snd-main" },
        el("button", {
          type: "button",
          cls: "btn play-btn" + (isPlayingOrig ? " playing" : ""),
          title: isPlayingOrig ? "Stop playback" : "Play the game's sound (Space)",
          "aria-label": isPlayingOrig ? "Stop playback" : "Play sound " + s.id,
          onclick: (e) => { e.stopPropagation(); select(s.id, false); togglePlay(s.id, "orig"); },
        }, makeIcon(isPlayingOrig ? "stop" : "play")),
        el("span", { cls: "id", text: String(s.id) }),
        el("span", { cls: "len", text: lenText, title: s.music ? "Music length (m:ss)" : "Length in seconds" }),
        el("div", { cls: "snd-info" }, infoKids),
        el("div", { cls: "snd-actions" }, actionKids)
      ),
      note ? el("div", { cls: "snd-note", text: note }) : null
    );
    return rowEl;
  }

  function select(id, scrollAndFocus) {
    sel = id;
    let target = null;
    for (const n of document.querySelectorAll(".snd")) {
      const match = Number(n.dataset.id) === id;
      n.classList.toggle("sel", match);
      if (match) target = n;
    }
    if (scrollAndFocus && target) {
      target.scrollIntoView({ block: "nearest" });
      target.focus({ preventScroll: true });
    }
  }

  function showMusicBanner(text) {
    $("musicBannerText").textContent = text;
    $("musicBanner").classList.remove("hidden");
  }

  function updateRow(s) {
    if (!s) return;
    if (s.mine) mineIds.add(s.id);
    else {
      mineIds.delete(s.id);
      musicNotes.delete(s.id);
      if (playing && playing.id === s.id && playing.which === "mine") stopAudio();
    }
    const i = shown.findIndex((x) => x.id === s.id);
    if (i >= 0) shown[i] = s;
    const old = document.querySelector('.snd[data-id="' + s.id + '"]');
    if (old) old.replaceWith(buildRow(s));
    updateGroupBadges();
    syncPlayingUI();
    refresh();
  }

  // ---------- actions ----------
  async function replace(id) {
    const rowData = shown.find((x) => x.id === id);
    if (rowData && rowData.locked) {
      ui.toast("This sound " + (rowData.why || "can't be replaced yet") + ".", true);
      return;
    }
    const s = await call(api.replace(id));
    if (!s) return;
    if (s.note) {
      musicNotes.set(s.id, s.note);
      showMusicBanner(s.note);
      ui.toast(s.note);
    }
    updateRow(s);
    status("Replaced sound " + s.id + (s.also && s.also.length ? " (shared with " + s.also.join(", ") + ")" : "") + ".");
  }

  async function undo(id) {
    const s = await call(api.undo(id));
    if (!s) return;
    updateRow(s);
    status("Restored original sound " + s.id + ".");
  }

  async function replaceWholeGroup() {
    if (!group) return;
    const r = await call(api.replace_group(group));
    if (!r) return;
    const skipped = r.skipped || [];
    if (skipped.length) {
      const body = el("div", null,
        el("div", { text: "Replaced " + r.replaced + " sound" + (r.replaced === 1 ? "" : "s") +
                          " in \"" + groupLabel + "\". " + skipped.length + " skipped:" }),
        el("div", { cls: "skip-list", text: skipped.join("\n") })
      );
      ui.modal("Group Replaced", body, [{ text: "OK", value: true, cls: "primary", cancel: true }]);
    } else {
      ui.toast(r.replaced + " sound" + (r.replaced === 1 ? "" : "s") + " replaced in \"" + groupLabel + "\".");
    }
    status("Replaced " + r.replaced + " sound" + (r.replaced === 1 ? "" : "s") + " in " + groupLabel + ".");
    await pickGroup({ key: group, label: groupLabel, count: groupCount });
    await refresh();
  }

  async function onlyMine() {
    if (!$("onlymine").checked) {
      $("onlyMineLabel").classList.remove("active");
      if (group) await pickGroup({ key: group, label: groupLabel, count: groupCount });
      else await pickTab(tab);
      return;
    }
    $("onlyMineLabel").classList.add("active");
    viewMode = "mine";
    const req = ++sndReq;
    const r = await call(api.only_mine());
    if (req !== sndReq || !r) return;
    mineIds.clear();
    for (const s of r.sounds) if (s.mine) mineIds.add(s.id);
    updateGroupBadges();
    $("ghead").textContent = "Sounds in your pack";
    $("gbadge").textContent = r.sounds.length + " sound" + (r.sounds.length === 1 ? "" : "s");
    $("gbadge").classList.remove("hidden");
    $("replgroup").disabled = true;
    for (const btn of groupBtns.values()) btn.classList.remove("active");
    showRows(r.sounds, false, false);
  }

  async function runSearch() {
    const q = $("search").value.trim();
    if (!q) {
      if (viewMode === "search") {
        clearSearchBox();
        await pickTab(tab);
      }
      return;
    }
    activeSearch = q;
    viewMode = "search";
    $("searchClear").classList.remove("hidden");
    $("backTabBtn").classList.remove("hidden");
    $("groupsHead").textContent = "Matching groups";
    $("onlymine").checked = false;
    $("onlyMineLabel").classList.remove("active");

    const reqG = ++tabReq;
    const reqS = ++sndReq;
    const r = await call(api.search(q));
    if (reqG !== tabReq || reqS !== sndReq || !r) return;

    // Update tabs visual active state so none looks exclusively selected in search mode
    for (const btn of $("tabs").querySelectorAll(".cat-tab")) {
      btn.classList.remove("active");
      btn.setAttribute("aria-selected", "false");
    }

    const box = clear($("groups"));
    groupBtns.clear();
    gmore = false;
    if (!r.groups.length) {
      box.appendChild(el("div", { cls: "waiting-state" },
        el("div", { cls: "wsub", text: "No groups match \"" + q + "\"." })));
    } else {
      for (const g of r.groups) box.appendChild(makeGroupBtn(g));
    }
    $("groupsCount").textContent = String(r.groups.length);

    recordSeenRows(null, r.sounds);
    $("ghead").textContent = "Search: " + q;
    $("gbadge").textContent = r.sounds.length ? r.sounds.length + " sound" + (r.sounds.length === 1 ? "" : "s") : "";
    $("gbadge").classList.toggle("hidden", !r.sounds.length);
    $("replgroup").disabled = true;
    showRows(r.sounds, false, false);

    if (!r.groups.length && !r.sounds.length) {
      status("Nothing found for \u201C" + q + "\u201D.");
    } else {
      status("Found " + r.groups.length + " group" + (r.groups.length === 1 ? "" : "s") +
             " and " + r.sounds.length + " sound" + (r.sounds.length === 1 ? "" : "s") +
             " for \u201C" + q + "\u201D.");
    }
  }

  // ---------- open & save pack modals ----------
  async function openPackDialog() {
    const data = await call(api.list_local_packs());
    if (!data) return;

    let picked = null;
    let openBtn = null;
    let doneModal = () => {};
    const listBox = el("div", { cls: "packlist" });
    const rows = [];

    if (!data.packs || !data.packs.length) {
      listBox.appendChild(el("div", { cls: "muted", style: { padding: "20px", textAlign: "center" },
        text: "No sound packs found in your pack folder yet. Use 'Browse for a .zip...' to pick any pack file." }));
    } else {
      for (const p of data.packs) {
        const metaParts = [];
        if (p.author) metaParts.push("by " + p.author);
        if (p.version) metaParts.push("v" + p.version);
        const sub = metaParts.join(" \u2022 ") + (p.description ? (metaParts.length ? " \u2014 " : "") + p.description : "");
        const rowEl = el("div", {
          cls: "packrow",
          onclick: () => {
            picked = p;
            for (const x of rows) x.classList.toggle("sel", x === rowEl);
            if (openBtn) openBtn.disabled = false;
          },
          ondblclick: () => {
            picked = p;
            doneModal("open");
          },
        },
          el("div", { cls: "noimg" }, makeIcon("speaker")),
          el("div", { style: { flex: 1, minWidth: 0 } },
            el("div", { style: { fontWeight: 700 }, text: p.name || p.id }),
            el("div", { cls: "muted", style: { fontSize: "12px" }, text: sub })
          )
        );
        rows.push(rowEl);
        listBox.appendChild(rowEl);
      }
    }

    const body = el("div", null,
      el("div", { text: "Pick a sound pack from your pack folder to edit it. Saving replaces that .zip and raises its version." }),
      el("div", { cls: "muted", style: { margin: "4px 0 10px", fontSize: "12px" }, text: "Pack folder: " + data.folder }),
      listBox
    );

    const v = await ui.modal("Open a Sound Pack", body, [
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

    if (v !== "browse" && !(v === "open" && picked)) return;
    const path = v === "browse" ? null : picked.file;
    const s = await withDrop((d) => api.open_pack(path, d));
    if (s) {
      cancelInfoTimer();
      stopAudio();
      mineIds.clear();
      musicNotes.clear();
      $("musicBanner").classList.add("hidden");
      clearSearchBox();
      showState(s);
      await seedMineIdsIfNeeded(s);
      await pickTab(tab);
      ui.toast("Opened '" + (s.pack.name || "sound pack") + "'" + (s.pack.version ? " v" + s.pack.version : "") + ".");
    }
  }

  async function savePack() {
    await flushInfo();
    const r = await call(api.save());
    if (!r) return;
    await refresh();
    const body = el("div", null,
      el("div", { text: "Saved '" + r.name + "' v" + r.version + " in your pack folder:" }),
      el("div", { cls: "path-box", text: r.zip }),
      el("div", { style: { marginTop: "8px", fontWeight: 600 },
        text: "Open the mod manager's Packs... window to turn it on, then click Apply with the game closed." })
    );
    ui.modal("Pack Saved", body, [{ text: "OK", value: true, cls: "primary", cancel: true }]);
    status("Saved " + r.name + " v" + r.version + ".");
  }

  // ---------- keyboard navigation ----------
  function onKeyDown(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (document.querySelector(".overlay")) return;
    const target = e.target;
    if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" ||
                   target.tagName === "SELECT" || target.isContentEditable)) {
      return;
    }
    if (!st || !st.ready || !shown.length) return;

    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      let idx = shown.findIndex((x) => x.id === sel);
      if (idx < 0) idx = 0;
      else if (e.key === "ArrowDown") idx = Math.min(shown.length - 1, idx + 1);
      else idx = Math.max(0, idx - 1);
      select(shown[idx].id, true);
      return;
    }

    if (target && target.closest && target.closest("button, a")) return;

    if (e.code === "Space" || e.key === " ") {
      if (sel === null) return;
      e.preventDefault();
      const s = shown.find((x) => x.id === sel);
      if (!s) return;
      if (e.shiftKey) {
        if (s.mine) togglePlay(s.id, "mine");
        else ui.toast("This sound isn't replaced yet — press Space to play the game's sound.");
      } else {
        togglePlay(s.id, "orig");
      }
      return;
    }

    if (e.key === "Enter") {
      if (sel === null) return;
      e.preventDefault();
      replace(sel);
    }
  }

  // ---------- infinite scroll paging ----------
  function wireScrollPaging() {
    $("groups").addEventListener("scroll", () => {
      if (viewMode !== "group" || !gmore || loadingGroups) return;
      const elScroll = $("groups");
      if (elScroll.scrollTop + elScroll.clientHeight >= elScroll.scrollHeight - 120) {
        gpage++;
        pickTab(tab, true);
      }
    });
    $("soundsScroll").addEventListener("scroll", () => {
      if (viewMode !== "group" || !smore || loadingSounds) return;
      const elScroll = $("soundsScroll");
      if (elScroll.scrollTop + elScroll.clientHeight >= elScroll.scrollHeight - 160) {
        spage++;
        pickGroup({ key: group, label: groupLabel, count: groupCount }, true);
      }
    });
  }

  // ---------- startup ----------
  function wireStaticIcons() {
    $("new").prepend(makeIcon("plus"));
    $("open").prepend(makeIcon("folder"));
    $("save").prepend(makeIcon("zip"));
    $("searchIcon").appendChild(makeIcon("search"));
    $("searchClear").appendChild(makeIcon("x"));
    $("replgroup").prepend(makeIcon("swap"));
    $("musicBannerIcon").appendChild(makeIcon("music"));
    $("musicBannerClose").appendChild(makeIcon("x"));
    $("stopBtn").prepend(makeIcon("stop"));
    $("game").prepend(makeIcon("folder"));
  }

  async function init() {
    api = window.pywebview.api;
    wireStaticIcons();
    wireScrollPaging();

    ui.on("log", status);
    // Closing the window (Python asks: smb4sound_api.close_request): unsaved changes -> ask; a save -> wait.
    ui.on("close", async (decision) => {
      if (decision === "busy") return ui.alert(T(), "Saving the pack - wait until it says done, then close.");
      if (await ui.confirm(T(), "Your changes are not saved in a pack. Close anyway and lose them?",
                           "Close without saving", "Keep editing"))
        call(api.close_answer("close"));
    });
    ui.on("done", (m) => status(m + ": done"));
    ui.on("error", (m) => { status("Error"); ui.alert(T(), m, true); });
    ui.on("index", async (d) => {
      status("Ready: " + (d && d.msg ? d.msg : "sounds loaded"));
      await refresh();
      await seedMineIdsIfNeeded(st);
      await pickTab(tab);
    });
    ui.on("opened", async (s) => {
      cancelInfoTimer();
      stopAudio();
      mineIds.clear();
      musicNotes.clear();
      $("musicBanner").classList.add("hidden");
      clearSearchBox();
      showState(s);
      await seedMineIdsIfNeeded(s);
      await pickTab(tab);
      ui.toast("Opened '" + (s.pack.name || "sound pack") + "'" + (s.pack.version ? " v" + s.pack.version : "") + ".");
    });

    $("name").addEventListener("input", scheduleInfo);
    $("author").addEventListener("input", scheduleInfo);
    $("name").addEventListener("change", flushInfo);
    $("author").addEventListener("change", flushInfo);

    $("new").onclick = async () => {
      const s = await withDrop((d) => api.new_pack(d));
      if (!s) return;
      cancelInfoTimer();
      stopAudio();
      mineIds.clear();
      musicNotes.clear();
      $("musicBanner").classList.add("hidden");
      clearSearchBox();
      showState(s);
      await pickTab(tab);
      status("Started a new sound pack.");
    };
    $("open").onclick = openPackDialog;
    $("save").onclick = savePack;
    $("replgroup").onclick = replaceWholeGroup;
    $("onlymine").onchange = onlyMine;
    $("stopBtn").onclick = stopAudio;
    $("musicBannerClose").onclick = () => $("musicBanner").classList.add("hidden");
    $("backTabBtn").onclick = async () => {
      clearSearchBox();
      await pickTab(tab);
    };

    $("search").addEventListener("input", () => {
      $("searchClear").classList.toggle("hidden", !$("search").value);
    });
    $("search").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); runSearch(); }
      else if (e.key === "Escape") {
        e.preventDefault();
        if ($("search").value || activeSearch) {
          clearSearchBox();
          pickTab(tab);
        }
        $("search").blur();
      }
    });
    $("searchClear").onclick = async () => {
      clearSearchBox();
      if (viewMode === "search") await pickTab(tab);
      $("search").focus();
    };

    $("game").onclick = async () => {
      const s = await withDrop((d) => api.pick_game(d));
      if (!s) return;
      cancelInfoTimer();
      stopAudio();
      groupMedia.clear();
      mineIds.clear();
      musicNotes.clear();
      groupBtns.clear();
      loadingMsg = "Reading the game's sounds...";
      $("musicBanner").classList.add("hidden");
      clearSearchBox();
      showState(s);
      call(api.start());
    };

    document.addEventListener("keydown", onKeyDown);

    await refresh();
    if (!st) return;
    if (!st.game_ok) {
      status("Super Mega Baseball 4 was not found: use 'Change game folder...'.");
      return;
    }
    call(api.start());
  }

  whenApiReady(init);
})();
