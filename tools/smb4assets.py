"""smb4assets: find what is in the game and how to mod it (F4, the asset browser).

  python -I tools/smb4assets.py catalog [--only REGEX]       # scan YOUR install -> catalog CSV (a few minutes)
  python -I tools/smb4assets.py find REGEX [--kind K] [--moddable]   # search the catalog
  python -I tools/smb4assets.py export REGEX OUT_DIR [--limit N]     # originals -> PNG/WAV/JSON + mod.json snippets
  python -I tools/smb4assets.py summary                      # counts by kind and by mod step

Every catalog row is one moddable (or not yet moddable) thing, with the mod step that changes it:
  texture (in an archive)  -> op "texture"     loose texture (.png.mt.stream) -> op "loose"
  sound embedded in a bank -> op "wwise"       streamed sound (<id>.wem) -> op "stream"
  UI text key -> op "strings"
  park                     -> op "fence"       creator logo slot -> op "logo_slot"
  meshes, scenes, animations, prefetched streamed sounds, ... -> op "" (not moddable with smb4mm yet)
The catalog lives in %USERPROFILE%\\SMB4 Mod Manager\\catalog\\catalog_<build>.csv (asset names come from your
install; nothing is uploaded). Exported originals are for reference only: a mod must not ship them (smb4mm check
refuses copies); use "edit" steps or your own art.
"""
import csv
import json
import os
import re
import sys
import time
import zlib

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import smb4paths  # noqa: E402

FIELDS = ["kind", "op", "container", "asset", "detail", "size"]
HOME = os.path.join(os.path.expanduser("~"), "SMB4 Mod Manager", "catalog")
KINDS = {".png": "texture", ".dae": "scene/mesh", ".agx": "asset group", ".ags": "gui animation",
         ".plv": "level", ".plvc": "level component", ".plvp": "level part", ".plvt": "level part",
         ".mac": "character rules", ".fgen": "font page", ".font": "font", ".ttf": "font", ".otf": "font",
         ".fx": "shader", ".cgfx": "shader", ".dds": "texture (dds)"}
NOTES = {"IMGUI": "stored uncompressed (debug UI), not an archive smb4mm edits",
         "LoadingScreenGuard": "empty file shipped by the game"}


def catalog_path(build=None):
    return os.path.join(HOME, f"catalog_{build or smb4paths.build_id(smb4paths.MANIFEST) or 'unknown'}.csv")


def _kind(name):
    n = name.lower().split("#")[0]
    if "_physics" in n and n.endswith(".dae"):
        return "physics"
    for ext, k in KINDS.items():
        if n.endswith(ext):
            return k
    return "other"


ENCODABLE = ("RGBA8", "BC4", "BC5", "BC7", "BC3", "DXT5")   # what phyretex can write (and read back)


def _tex_detail(b):
    """-> (detail, moddable)."""
    import phyretex
    try:
        t = phyretex.parse(b)
    except (ValueError, AttributeError, KeyError) as e:
        return f"format not supported yet ({str(e)[:40]})", False
    d = f"{t['format']} {t['width']}x{t['height']}" + (f" mips {t['mips']}" if t["mips"] > 1 else "")
    return d, t["format"].startswith(ENCODABLE)


def _archives(assets):
    import mtarchive
    return mtarchive.archive_names(assets)


def scan(assets=None, only=None, say=print):
    """-> list of row dicts. `only`: regex on archive name / loose relative path / bank / 'localization' / 'parks'."""
    import mtarchive
    import phyretex
    import wwbank
    from smb4 import stadium as S
    assets = assets or smb4paths.ASSETS
    rx = re.compile(only, re.I) if only else None
    want = (lambda s: rx is None or bool(rx.search(s)))
    rows = []

    # 1) archives
    for a in _archives(assets):
        if not want(a):
            continue
        t0 = time.time()
        try:
            blob = mtarchive.inflate_archive(a, assets)
        except (ValueError, OSError, zlib.error) as e:
            rows.append(dict(kind="archive", op="", container=a, asset="", detail=NOTES.get(a, f"not readable: {e}"),
                             size=0))
            continue
        n0 = len(rows)
        for o, n, nm in mtarchive.clusters(blob):
            k = _kind(nm)
            detail, op = "", ""
            if k == "texture":
                detail, ok = _tex_detail(blob[o:o + n])
                op = "texture" if ok else ""
            rows.append(dict(kind=k, op=op, container=a, asset=nm, detail=detail, size=n))
        say(f"  {a}: {len(rows) - n0} assets ({time.time() - t0:.0f}s)")

    # 2) loose files (streamed sounds: which bank streams each id, and how)
    import wwpatch
    streamed = {}
    wdir = os.path.join(assets, "audio", "wwise")
    for f in sorted(os.listdir(wdir)) if os.path.isdir(wdir) else []:
        if f.endswith(".bnk"):
            for ty, so, plug, st, sid in wwpatch.stream_sources(wwbank.parse(open(os.path.join(wdir, f), "rb").read())):
                if st in (1, 2):
                    streamed.setdefault(sid, set()).add((f[:-4], "music" if ty == 11 else "sound", st))
    for d, _, fs in os.walk(assets):
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, assets).replace("\\", "/")
            if "/" not in rel or not want(rel):
                continue
            if f.endswith(".png.mt.stream"):
                try:
                    detail, ok = _tex_detail(phyretex.inflate(open(p, "rb").read()))
                except (zlib.error, ValueError) as e:
                    detail, ok = f"not readable: {e}", False
                kind = "font page" if "/fonts/" in rel.lower() or "sdf" in rel.lower() else "texture"
                rows.append(dict(kind=kind, op="loose" if kind == "texture" and ok else "", container="(loose)",
                                 asset=rel, detail=detail, size=os.path.getsize(p)))
            elif f.endswith(".mt.stream"):
                rows.append(dict(kind=_kind(f[:-10]), op="", container="(loose)", asset=rel, detail="",
                                 size=os.path.getsize(p)))
            elif f.endswith(".wem"):
                refs = streamed.get(int(f[:-4]) if f[:-4].isdigit() else -1, set())
                pre = any(st == 1 for _, _, st in refs)
                where = ", ".join(sorted(f"{b} {k}" for b, k, _ in refs)) or "no bank"
                rows.append(dict(kind="streamed sound", op="" if pre or not refs else "stream", container="(loose)",
                                 asset=rel, detail=where + (" (prefetched: not supported yet)" if pre else ""),
                                 size=os.path.getsize(p)))
            elif f.endswith(".bnk"):
                b = open(p, "rb").read()
                bank = wwbank.parse(b)
                for mid, (_, sz) in sorted(bank["didx"].items()):
                    rows.append(dict(kind="sound", op="wwise", container=rel, asset=str(mid),
                                     detail="embedded media", size=sz))
    if any(r["kind"] == "sound" for r in rows) or want("audio"):
        say(f"  loose files scanned")

    # 3) text keys
    loc = os.path.join(assets, "localization", "localization.en-US.mt")
    if want("localization") and os.path.exists(loc):
        from smb4 import clusterwrite as W, localization as L
        s, _ = L.strings(W.decode(L.inflate(open(loc, "rb").read())))
        for k in sorted(s):
            v = s[k].replace("\n", " ")
            rows.append(dict(kind="text", op="strings", container="localization/localization.en-US.mt", asset=k,
                             detail=v[:80], size=len(s[k].encode())))

    # 4) parks (fence op) and 5) creator logo slots
    if want("parks"):
        partial = {"Stadium02", "Stadium04", "Stadium07"}       # mod-manager/mod_json_reference.md (F3 survey)
        for i in range(1, 24):
            st = f"Stadium{i:02d}"
            rows.append(dict(kind="park", op="fence", container=st, asset=st,
                             detail="visible wall partly follows: needs allow_partial_visuals" if st in partial
                             else "fence: full", size=0))
    if want("logo"):
        from smb4.modmgr import logo_slot_asset
        for i in range(1, 14):
            rows.append(dict(kind="logo slot", op="logo_slot", container="FrontEndShared", asset=logo_slot_asset(i),
                             detail=f"slot {i}", size=0))
    return rows


def write_catalog(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(path + ".part", path)


def read_catalog(path=None):
    path = path or catalog_path()
    if not os.path.exists(path):
        raise SystemExit(f"no catalog yet ({path}): run  python -I tools/smb4assets.py catalog")
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def search(rows, pattern, kind=None, moddable=False):
    rx = re.compile(pattern, re.I)
    return [r for r in rows if (rx.search(r["asset"]) or rx.search(r["container"]) or rx.search(r["detail"]))
            and (kind is None or r["kind"] == kind) and (not moddable or r["op"])]


def snippet(r, file):
    """The mod.json op that replaces this item, pointing at `file` (the author's own art or sound)."""
    if r["op"] == "texture":
        return {"op": "texture", "archive": r["container"], "asset": r["asset"], "png": file}
    if r["op"] == "loose":
        return {"op": "loose", "path": r["asset"], "png": file}
    if r["op"] == "wwise":
        return {"op": "wwise", "bank": r["container"], "media": int(r["asset"]), "wav": file}
    if r["op"] == "stream":
        return {"op": "stream", "media": int(r["asset"].split("/")[-1][:-4]), "wav": file}
    if r["op"] == "strings":
        return {"op": "strings", "path": r["container"], "set": {r["asset"]: "your text"}}
    if r["op"] == "fence":
        return {"op": "fence", "stadium": r["asset"], "distances_ft": {"left": 330, "center": 400, "right": 330}}
    if r["op"] == "logo_slot":
        return {"op": "logo_slot", "slot": int(r["detail"].split()[-1]), "png": file}
    return None


def export(rows, out, assets=None, say=print):
    """Originals of the given rows -> out/ (PNG / WAV / text JSON) + out/mod_snippets.json. Returns snippet list."""
    import mtarchive
    import phyretex
    import wwbank
    from smb4 import edits
    assets = assets or smb4paths.ASSETS
    os.makedirs(out, exist_ok=True)
    snippets, text, blobs, banks = [], {}, {}, {}

    def safe(name):
        return re.sub(r"[^A-Za-z0-9._-]+", "_", name.split("/")[-1])[-120:]

    for r in rows:
        op = r["op"]
        f = ""
        try:
            if op in ("texture", "logo_slot"):
                if r["container"] not in blobs:
                    blobs.clear()                                  # one archive in memory at a time
                    blobs[r["container"]] = mtarchive.inflate_archive(r["container"], assets)
                blob = blobs[r["container"]]
                (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == r["asset"]]
                img = phyretex.to_image(phyretex.parse(blob[o:o + n]))
                if op == "logo_slot":
                    from PIL import Image
                    img = img.transpose(Image.FLIP_TOP_BOTTOM)    # shown the right way up
                f = safe(r["asset"])
                img.save(os.path.join(out, f))
            elif op == "loose":
                f = safe(r["asset"][: -len(".mt.stream")])
                phyretex.to_image(phyretex.parse(phyretex.inflate(open(os.path.join(assets, r["asset"]), "rb")
                                                                  .read()))).save(os.path.join(out, f))
            elif op == "wwise":
                if r["container"] not in banks:
                    banks[r["container"]] = wwbank.parse(open(os.path.join(assets, r["container"]), "rb").read())
                x, sr = edits.decode_wem(wwbank.media(banks[r["container"]], int(r["asset"])))
                f = f"{r['asset']}.wav"
                edits.write_wav(os.path.join(out, f), x, sr)
            elif op == "stream":
                x, sr = edits.decode_wem(open(os.path.join(assets, r["asset"]), "rb").read())
                f = r["asset"].split("/")[-1][:-4] + ".wav"
                edits.write_wav(os.path.join(out, f), x, sr)
            elif op == "strings":
                text[r["asset"]] = r["detail"]
            if op:
                s = snippet(r, f or None)
                if s:
                    snippets.append(s)
                say(f"  {op:<9} {r['asset']}" + (f" -> {f}" if f else ""))
        except (ValueError, OSError, edits.EditError) as e:
            say(f"  skipped {r['asset']}: {e}")
    if text:
        json.dump(text, open(os.path.join(out, "text.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump({"note": "Originals in this folder are for reference only: do not ship them in a mod. Paste the ops "
                       "into your mod.json, point png/wav at your own files, or replace them with \"edit\" steps.",
               "ops": snippets}, open(os.path.join(out, "mod_snippets.json"), "w", encoding="utf-8"), indent=1)
    return snippets


def main(a):
    if not a or a[0] in ("-h", "--help"):
        raise SystemExit(__doc__)
    cmd = a[0]
    if cmd == "catalog":
        only = a[a.index("--only") + 1] if "--only" in a else None
        t0 = time.time()
        rows = scan(only=only)
        p = catalog_path()
        if only:
            p = p[:-4] + "_partial.csv"
        write_catalog(rows, p)
        print(f"{len(rows):,} rows -> {p} ({time.time() - t0:.0f}s)")
    elif cmd == "find" and len(a) >= 2:
        kind = a[a.index("--kind") + 1] if "--kind" in a else None
        hits = search(read_catalog(), a[1], kind, "--moddable" in a)
        for r in hits[:200]:
            print(f"{r['kind']:<14} {r['op'] or '-':<9} {r['container'][:34]:<34} {r['asset']}  {r['detail']}")
        print(f"{len(hits)} match(es)" + (" (first 200 shown)" if len(hits) > 200 else ""))
    elif cmd == "export" and len(a) >= 3:
        limit = int(a[a.index("--limit") + 1]) if "--limit" in a else 50
        hits = [r for r in search(read_catalog(), a[1]) if r["op"]][:limit]
        snips = export(hits, a[2])
        print(f"{len(snips)} item(s) -> {a[2]} (see mod_snippets.json)")
    elif cmd == "summary":
        rows = read_catalog()
        from collections import Counter
        for (k, op), n in sorted(Counter((r["kind"], r["op"]) for r in rows).items(), key=lambda x: -x[1]):
            print(f"{n:>8}  {k:<16} {op or '(not moddable yet)'}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
