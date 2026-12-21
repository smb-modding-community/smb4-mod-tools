"""sounds: every replaceable game sound, grouped for the Sound Tool (no UI here).

The index is built from the player's own Wwise banks (audio/wwise/*.bnk) and cached as JSON:
  tabs   {tab: [group key...]}                      tab order = TABS
  groups {"<bank stem>:<container id>"|"<bank stem>:other": {"tab", "label", "bank", "media": [id...], "events": [id...]}}
  media  {"<id>": {"bank", "kind": "embedded"|"stream", "prefetched", "nodata", "music", "seconds", "groups": [key...]}}
A group is the container right above the sounds (a random pick of 6 bat cracks is one group); a music track's group
is its music segment. Events (HIRC 4) -> Play actions (3) -> targets are walked down to know which events reach a
group (for names). Media no event reaches still get a group ("<Tab> other"), so nothing is unreachable.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wwbank  # noqa: E402
import wwpatch  # noqa: E402

TABS = [("bat", "Bat & ball", ("sb_sfx_foley.bnk",)), ("crowd", "Crowd", ("sb_sfx_crowd.bnk",)),
        ("stadium", "Stadium", ("sb_sfx_stadiums.bnk",)), ("music", "Music", ("sb_music.bnk",)),
        ("announcer", "Announcer", ("sb_vo_announcer.bnk",)), ("umpire", "Umpire", ("sb_vo_umpire.bnk",)),
        ("players", "Players", ("sb_vo_player_characters.bnk",)),
        ("menus", "Menus & HUD", ("sb_sfx_ui.bnk", "sb_sfx_hud.bnk", "sb_alwaysloaded.bnk", "sb_sfx_cinematic.bnk")),
        ("japanese", "Japanese", ("sb_japanese.bnk",))]
TAB_OF = {b: t for t, _, bs in TABS for b in bs}
TAB_LABEL = {t: lab for t, lab, _ in TABS}
CONTAINERS = (5, 6, 7, 9)            # RanSeq, Switch, ActorMixer, Layer: DirectParentID like Sound (2)
MUSIC = (10, 11, 12, 13)             # MusicSegment, MusicTrack, MusicSwitch, MusicRanSeq
LOCKED_WHY = "can't be replaced yet (its start is stored in the bank)"
NODATA_WHY = "has no sound data in this game"   # streamed, but no loose <id>.wem shipped
NAMES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "soundnames.json")
_PREFIXES = ("PLAY_", "SFX_", "VO_", "MUSIC_")


def load_names(path=NAMES):
    """{fnv1 hash: name}: our own brute-force guesses (tools/soundnames.py), never names from the exe."""
    try:
        with open(path, encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except OSError:
        return {}


def pretty(name):
    """"PLAY_SFX_BAT_BREAK" -> "Bat break"."""
    s = name.upper()
    for p in _PREFIXES:
        if s.startswith(p):
            s = s[len(p):]
    s = s.replace("_", " ").strip().lower()
    return s[:1].upper() + s[1:]


def wem_seconds(head):
    """Length of a .wem from its first bytes (RIFF fmt; Wwise Vorbis keeps the sample count at fmt+0x18). 0 = unknown."""
    if head[:4] not in (b"RIFF", b"RIFX") or head[8:12] != b"WAVE":
        return 0.0
    i, fmt = 12, None
    while i + 8 <= len(head):
        cid, n = head[i:i + 4], struct.unpack_from("<I", head, i + 4)[0]
        if cid == b"fmt ":
            fmt = head[i + 8:i + 8 + n]
        elif cid == b"data" and fmt and len(fmt) >= 16:
            tag, ch = struct.unpack_from("<HH", fmt)
            if tag in (1, 0xFFFE) and ch:
                bits = struct.unpack_from("<H", fmt, 14)[0] or 16
                return n / (ch * bits // 8) / struct.unpack_from("<I", fmt, 4)[0]
        i += 8 + n + (n & 1)
    if fmt and len(fmt) >= 0x1C and struct.unpack_from("<H", fmt)[0] == 0xFFFF:
        rate = struct.unpack_from("<I", fmt, 4)[0]
        return struct.unpack_from("<I", fmt, 0x18)[0] / rate if rate else 0.0
    return 0.0


def _music_children(raw, o, n, objs, want):
    """Children of a music container: the first run "u32 count, count ids" whose ids are all objects of `want` types."""
    for p in range(o, o + n - 8):
        c = struct.unpack_from("<I", raw, p)[0]
        if 1 <= c <= 4096 and p + 4 + 4 * c <= o + n:
            ids = struct.unpack_from("<%dI" % c, raw, p + 4)
            if all(objs.get(i, (0,))[0] in want for i in ids):
                return list(ids)
    return []


def _switch_states(raw, o, n, kids):
    """{child id: state id} of a Switch container (v140: ... u32 count + sorted children, then u32 nStates and per
    state u32 id + u32 count + node ids). {} when the layout isn't found."""
    ks = sorted(kids)
    body = raw[o:o + n]
    i = body.find(struct.pack("<%dI" % (len(ks) + 1), len(ks), *ks)) if ks else -1
    if i < 0:
        return {}
    p = i + 4 * (len(ks) + 1)
    out = {}
    try:
        for _ in range(struct.unpack_from("<I", body, p)[0]):
            st, cnt = struct.unpack_from("<II", body, p + 4)
            for c in struct.unpack_from("<%dI" % cnt, body, p + 12):
                out[c] = st
            p += 8 + 4 * cnt
    except struct.error:
        return {}
    return out


def _bank(path, stem):
    """-> (groups {key: {"media": [...], "events": set, "cid": int}}, sources [(media, stream type, music)], didx)."""
    bank = wwbank.read(path)
    raw = bank["raw"]
    objs = {oid: (ty, o, n) for ty, oid, o, n in bank["hirc"]}
    kids, parent = {}, {}
    for oid, (ty, o, n) in objs.items():
        if ty == 2 or ty in CONTAINERS:
            p = wwbank.node_parent(bank, ty, o)
            parent[oid] = p
            kids.setdefault(p, []).append(oid)
        elif ty in (10, 12, 13):
            for k in _music_children(raw, o, n, objs, (11,) if ty == 10 else (10, 12, 13)):
                kids.setdefault(oid, []).append(k)
                if objs[k][0] == 11:
                    parent[k] = oid
    src_of = {}
    for ty, so, plug, st, sid in wwpatch.stream_sources(bank):
        oid = next(i for i, (t, o, n) in objs.items() if o <= so < o + n) if ty == 11 else None
        src_of.setdefault(oid, []).append((sid, st, ty == 11))
    # stream_sources gives no object id for Sounds: a Sound's source starts its body
    sound_src = {}
    for oid, (ty, o, n) in objs.items():
        if ty == 2:
            plug, st, sid = struct.unpack_from("<IBI", raw, o)
            sound_src[oid] = [(sid, st, False)]
    sources = {**sound_src, **{k: v for k, v in src_of.items() if k is not None}}
    sw = {oid: _switch_states(raw, o, n, kids.get(oid, ())) for oid, (ty, o, n) in objs.items() if ty == 6}

    def path_of(cid):
        """Switch states from the top down to container `cid`, and whether `cid` is a layer (parent is a Layer)."""
        states, node = [], cid
        while parent.get(node, 0) in objs:
            par = parent[node]
            if par in sw:
                states.append((sw[par].get(node, 0), tuple(set(sw[par].values()))))
            node = par
        return states[::-1], objs.get(parent.get(cid, 0), (0,))[0] == 9
    groups = {}

    def group_of(oid):
        p = parent.get(oid, 0)
        return "%s:%d" % (stem, p) if p in objs else "%s:other" % stem
    for oid, srcs in sources.items():
        g = groups.setdefault(group_of(oid), {"media": [], "events": set(), "cid": parent.get(oid, 0)})
        if "path" not in g:
            g["path"], g["layer"] = path_of(g["cid"]) if g["cid"] in objs else ([], False)
        for sid, _, _ in srcs:
            if sid not in g["media"]:
                g["media"].append(sid)
    in_src = {sid for srcs in sources.values() for sid, _, _ in srcs}
    for m in bank["didx"]:
        if m not in in_src:
            g = groups.setdefault("%s:other" % stem, {"media": [], "events": set(), "cid": 0, "path": [], "layer": False})
            g["media"].append(m)
    for oid, (ty, o, n) in objs.items():          # events -> Play actions -> walk down
        if ty != 4:
            continue
        cnt = raw[o]
        for aid in struct.unpack_from("<%dI" % cnt, raw, o + 1):
            a = objs.get(aid)
            if not a or a[0] != 3 or struct.unpack_from("<H", raw, a[1])[0] >> 8 != 4:
                continue
            todo, seen = [struct.unpack_from("<I", raw, a[1] + 2)[0]], set()
            while todo:
                t = todo.pop()
                if t in seen:
                    continue
                seen.add(t)
                if t in sources:
                    gk = group_of(t)
                    if gk in groups:
                        groups[gk]["events"].add(oid)
                todo.extend(kids.get(t, ()))
    flat = [(sid, st, mu) for srcs in sources.values() for sid, st, mu in srcs]
    return groups, flat, set(bank["didx"]), bank


def bank_sig(ww_dir):
    """Changes when any bank changes (game update): name:size:mtime of every *.bnk."""
    out = []
    for f in sorted(os.listdir(ww_dir)):
        if f.lower().endswith(".bnk"):
            st = os.stat(os.path.join(ww_dir, f))
            out.append("%s:%d:%d" % (f, st.st_size, int(st.st_mtime)))
    return "|".join(out)


def index_sig(ww_dir):
    """bank_sig + the name list's size/mtime: new names relabel the cached index."""
    st = os.stat(NAMES) if os.path.isfile(NAMES) else None
    return "v3|" + bank_sig(ww_dir) + ("|names:%d:%d" % (st.st_size, int(st.st_mtime)) if st else "")


def build_index(ww_dir, names=None):
    names = load_names() if names is None else names
    tabs = {t: [] for t, _, _ in TABS}
    groups, media = {}, {}
    loose = set(os.listdir(ww_dir)) if os.path.isdir(ww_dir) else set()
    for bfile in [b for _, _, bs in TABS for b in bs]:
        path = os.path.join(ww_dir, bfile)
        if not os.path.isfile(path):
            continue
        stem, tab = bfile[:-4], TAB_OF[bfile]
        g, flat, didx, bank = _bank(path, stem)
        for m in didx:
            media[str(m)] = {"bank": bfile, "kind": "embedded", "prefetched": False, "nodata": False, "music": False,
                             "seconds": round(wem_seconds(wwbank.media(bank, m)[:256]), 3), "groups": []}
        for sid, st, mu in flat:
            e = media.get(str(sid))
            if e is None:
                e = media[str(sid)] = {"bank": bfile, "kind": "stream", "prefetched": False, "music": False,
                                       "nodata": "%d.wem" % sid not in loose,
                                       "seconds": 0.0, "groups": []}   # read per page (fill_seconds): 39k files
            e["prefetched"] = e["prefetched"] or st == 1
            e["music"] = e["music"] or mu
        order = sorted(g, key=lambda k: (k.endswith(":other"), min(g[k]["events"], default=1 << 32), g[k]["cid"]))
        reach = {}                               # named event -> its groups, in order
        for k in order:
            for ev in g[k]["events"]:
                if ev in names:
                    reach.setdefault(ev, []).append(k)
        n, labels, by_path = 0, {}, {}
        for k in order:
            named = sorted((names[ev], ev) for ev in g[k]["events"] if ev in names)
            if g[k]["cid"] in names:
                label = pretty(names[g[k]["cid"]])
            elif (named and (g[k].get("path") or g[k].get("layer"))) or any(st in names for st, _ in g[k].get("path", ())):
                base = pretty(named[0][0]) if named else TAB_LABEL[tab]   # placed by switch states / layer below
                words = set(base.lower().split())
                # a state without a name says "other" only where its switch has a named state ("not that one")
                parts = [base] + [pretty(names[st]) if st in names else "other" for st, alls in g[k]["path"]
                                  if (st in names or any(a in names for a in alls))
                                  and not (st in names and pretty(names[st]).lower() in words)]
                by_path.setdefault((" \u00b7 ".join(parts), g[k]["layer"]), []).append(k)
                continue
            elif named:
                nm, ev = named[0]
                label = pretty(nm) + (" %d" % (reach[ev].index(k) + 1) if len(reach[ev]) > 1 else "")
            elif k.endswith(":other"):
                label = "%s other" % TAB_LABEL[tab]
            else:
                n += 1
                label = "%s group %d" % (TAB_LABEL[tab], n)
            labels[k] = label
        for (head, layer), ks in by_path.items():     # layers shortest first; same-place groups numbered
            ks.sort(key=lambda k: (max((media[str(m)]["seconds"] for m in g[k]["media"]), default=0), g[k]["cid"]))
            for i, k in enumerate(ks):
                labels[k] = head + (" \u00b7 layer %d" % (i + 1) if layer else " %d" % (i + 1) if len(ks) > 1 else "")
        for k in order:
            label = labels[k]
            groups[k] = {"tab": tab, "label": label, "bank": bfile, "media": g[k]["media"],
                         "events": sorted(g[k]["events"])}
            tabs[tab].append(k)
            for m in g[k]["media"]:
                media[str(m)]["groups"].append(k)
    return {"sig": index_sig(ww_dir), "tabs": tabs, "groups": groups, "media": media}


def switch_ids(ww_dir):
    """Every switch state id in the Sound Tool's banks (named like events: FNV-1 of the lowercased name)."""
    out = set()
    for b in [b for _, _, bs in TABS for b in bs]:
        p = os.path.join(ww_dir, b)
        if os.path.isfile(p):
            bank = wwbank.read(p)
            objs, kids = wwbank.tree(bank)
            for oid, (ty, o, n) in objs.items():
                if ty == 6:
                    out |= set(_switch_states(bank["raw"], o, n, kids.get(oid, ())).values())
    return out


def load_index(ww_dir, cache_dir):
    """The cached index (cache_dir/index.json) while the banks are unchanged, else a fresh one (written there)."""
    path = os.path.join(cache_dir, "index.json")
    sig = index_sig(ww_dir)
    try:
        with open(path, encoding="utf-8") as f:
            ix = json.load(f)
        if ix.get("sig") == sig:
            return ix
    except (OSError, ValueError):
        pass
    ix = build_index(ww_dir)
    os.makedirs(cache_dir, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(ix, f)
    os.replace(path + ".tmp", path)
    return ix


def locked_why(e):
    """Why a sound (index media entry) can't be replaced, or ""."""
    return NODATA_WHY if e.get("nodata") else LOCKED_WHY if e["prefetched"] else ""


def _row(ix, mid, group=None):
    e = ix["media"][str(mid)]
    why = locked_why(e)
    return {"id": int(mid), "seconds": e["seconds"], "music": e["music"], "locked": bool(why), "why": why,
            "also": [ix["groups"][g]["label"] for g in e["groups"] if g != group]}


def groups_page(ix, tab, page, size=200):
    keys = ix["tabs"].get(tab, [])
    part = keys[page * size:(page + 1) * size]
    return {"groups": [{"key": k, "label": ix["groups"][k]["label"], "count": len(ix["groups"][k]["media"])}
                       for k in part], "more": (page + 1) * size < len(keys)}


def fill_seconds(ix, ids, ww_dir):
    """Lengths of streamed sounds from their loose .wem headers (once; kept in the index)."""
    for m in ids:
        e = ix["media"][str(m)]
        if e["kind"] == "stream" and not e["seconds"]:
            try:
                with open(os.path.join(ww_dir, "%s.wem" % m), "rb") as f:
                    e["seconds"] = round(wem_seconds(f.read(256)), 3)
            except OSError:
                pass


def sounds_page(ix, group_key, page, size=200, ww_dir=None):
    ids = ix["groups"][group_key]["media"]
    if ww_dir:
        fill_seconds(ix, ids[page * size:(page + 1) * size], ww_dir)
    return {"sounds": [_row(ix, m, group_key) for m in ids[page * size:(page + 1) * size]],
            "more": (page + 1) * size < len(ids)}


def search(ix, text, limit=200):
    t = (text or "").strip().lower()
    if not t:
        return {"groups": [], "sounds": []}
    sounds = [_row(ix, t)] if t.isdigit() and t in ix["media"] else []
    gs = [{"key": k, "label": g["label"], "count": len(g["media"])} for k, g in ix["groups"].items()
          if t in g["label"].lower()][:limit]
    return {"groups": gs, "sounds": sounds}


# ---------------------------------------------------------------- player's WAVs and previews
CACHE_CAP = 500 * 1024 * 1024
MAX_SECONDS = 600
_banks = {}


def _np():
    import site
    sys.path.append(site.getusersitepackages())
    import numpy
    return numpy


def to_pack_wav(src, dst):
    """The player's WAV -> 16-bit PCM WAV at dst (8-bit unsigned, 16/24/32-bit PCM, 32-bit float, extensible; more
    than 2 channels mixed to stereo). -> {"seconds", "channels", "rate"}. ModError with a plain reason otherwise."""
    from .modmgr import ModError
    np = _np()
    name = os.path.basename(src)
    try:
        with open(src, "rb") as f:
            b = f.read()
    except OSError as e:
        raise ModError(f"{name}: can't read it ({e.strerror})") from None
    if b[:4] != b"RIFF" or b[8:12] != b"WAVE":
        raise ModError(f"{name} is not a WAV file (only WAV sounds can be used for now)")
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, n = b[i:i + 4], struct.unpack_from("<I", b, i + 4)[0]
        if cid == b"fmt ":
            fmt = b[i + 8:i + 8 + n]
        elif cid == b"data":
            data = b[i + 8:i + 8 + n]
        i += 8 + n + (n & 1)
    if not fmt or len(fmt) < 16 or data is None:
        raise ModError(f"{name}: this WAV file is damaged (no sound data found)")
    tag, ch, rate, _, _, bits = struct.unpack_from("<HHIIHH", fmt)
    if tag == 0xFFFE and len(fmt) >= 26:
        tag = struct.unpack_from("<H", fmt, 24)[0]            # sub-format GUID starts with the real tag
    width = bits // 8
    if not ch or not rate or width not in (1, 2, 3, 4) or (tag == 3 and width != 4) or tag not in (1, 3):
        raise ModError(f"{name}: this kind of WAV can't be used ({bits}-bit, format {tag}); save it as 16-bit PCM")
    frames = len(data) // (width * ch)
    if not frames:
        raise ModError(f"{name} has no sound in it (0 seconds)")
    if frames / rate > MAX_SECONDS:
        raise ModError(f"{name} is longer than {MAX_SECONDS // 60} minutes")
    data = data[:frames * width * ch]
    if tag == 3:
        x = np.frombuffer(data, "<f4").astype(np.float32)
    elif width == 1:
        x = (np.frombuffer(data, np.uint8).astype(np.float32) - 128) / 128
    elif width == 2:
        x = np.frombuffer(data, "<i2").astype(np.float32) / 32768
    elif width == 3:
        a = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
        v = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        x = (np.where(v >= 1 << 23, v - (1 << 24), v)).astype(np.float32) / (1 << 23)
    else:
        x = np.frombuffer(data, "<i4").astype(np.float32) / 2147483648
    x = x.reshape(-1, ch)
    if ch > 2:
        x = np.stack([x[:, 0::2].mean(1), x[:, 1::2].mean(1)], 1)
    from .edits import write_wav
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    write_wav(dst, np.clip(x, -1, 1), rate)
    return {"seconds": frames / rate, "channels": x.shape[1], "rate": rate}


def _bank_bytes(path):
    st = os.stat(path)
    k = (path, st.st_size, st.st_mtime_ns)
    if k not in _banks:
        _banks.clear()                                         # one bank at a time (foley is 15 MB)
        _banks[k] = wwbank.read(path)
    return _banks[k]


def _trim_cache(folder, keep):
    files = [os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".wav")]
    total = sum(os.path.getsize(f) for f in files)
    for f in sorted(files, key=os.path.getatime):
        if total <= CACHE_CAP:
            break
        if f != keep:
            total -= os.path.getsize(f)
            os.remove(f)


def preview_wav(ix, media_id, assets, cache_dir):
    """The game's original sound decoded to <cache_dir>/cache/<id>.wav (once; vgmstream). -> path."""
    import time
    from . import edits
    folder = os.path.join(cache_dir, "cache")
    out = os.path.join(folder, "%d.wav" % int(media_id))
    if os.path.isfile(out):
        os.utime(out, (time.time(), os.path.getmtime(out)))   # last played: kept longest
        return out
    e = ix["media"][str(media_id)]
    ww = os.path.join(assets, "audio", "wwise")
    if e["kind"] == "embedded" and not e["prefetched"]:    # prefetched: the bank holds only the start
        wem = wwbank.media(_bank_bytes(os.path.join(ww, e["bank"])), int(media_id))
    else:
        with open(os.path.join(ww, "%d.wem" % int(media_id)), "rb") as f:
            wem = f.read()
    x, sr = edits.decode_wem(wem)
    os.makedirs(folder, exist_ok=True)
    edits.write_wav(out + ".tmp", x, sr)
    os.replace(out + ".tmp", out)
    _trim_cache(folder, out)
    return out


def wav_data_url(path, max_seconds=30):
    """A WAV as a data: URL for the page's <audio> (first max_seconds only, so music stays small)."""
    import base64
    import io
    import wave
    with wave.open(path) as f:
        p = f.getparams()
        frames = f.readframes(min(p.nframes, int(p.framerate * max_seconds)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(p.nchannels)
        w.setsampwidth(p.sampwidth)
        w.setframerate(p.framerate)
        w.writeframes(frames)
    return "data:audio/wav;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
