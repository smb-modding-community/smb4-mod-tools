"""soundpack: Sound Tool packs on disk (no UI here). A pack is an smb4mm package in the pack folder:
mod.json (made_with "SMB4 Sound Tool"; ops wwise for sounds inside a bank, stream for loose <id>.wem sounds) +
audio/<id>.wav (the player's own sounds, 16-bit). Working copies live in <pack folder>/_editing/<id>/."""
import json
import os
import shutil

from . import packs, sounds
from . import texturetool as T
from .modmgr import SOUND_MADE_WITH, Manager, ModError, is_sound_pack


def _taken_ids(folder):
    lib = os.path.join(Manager(check_running=False, on_log=lambda s: None).home, "mods")
    taken = set(os.listdir(lib)) if os.path.isdir(lib) else set()
    return taken | {r["id"] for r in packs.scan(folder) if r["id"]}


def _op(index, mid):
    e = index["media"].get(str(mid))
    if e is None:
        raise ModError(f"sound {mid} is not in this game")
    if sounds.locked_why(e):
        raise ModError(f"sound {mid} {sounds.locked_why(e)}")
    wav = "audio/%d.wav" % int(mid)
    if e["kind"] == "embedded":
        return {"op": "wwise", "bank": "audio/wwise/" + e["bank"], "media": int(mid), "wav": wav}
    return {"op": "stream", "media": int(mid), "wav": wav}


def save_pack(pack, index, folder=None):
    """Write the pack (mod.json + audio/) and its zip in the pack folder; returns the mod.json dict.
    pack: {"name", "author"?, "description"?, "id"? , "version"?, "file"? (the zip it was opened from),
    "items": {media id: path of the player's WAV}}. Built next to the old copy and swapped in only on success."""
    folder = folder or packs.default_dir()
    items = {int(k): v for k, v in (pack.get("items") or {}).items()}
    if not items:
        raise ModError("Nothing replaced yet: replace at least one sound before saving.")
    name = (pack.get("name") or "").strip() or "My sound pack"
    ops = [_op(index, mid) for mid in sorted(items)]
    if not pack.get("id"):
        pack["id"] = T.pack_id(name, _taken_ids(folder), fallback="sound-pack")
    pid = pack["id"]
    out, zip_path = T.pack_paths(pid, name, folder)
    if pack.get("file"):
        zip_path = T.opened_zip_path(name, pack["file"])
    version = T.next_version(pack.get("version")) if pack.get("file") else (pack.get("version") or "1.0.0")
    n = len(items)
    mod = {"id": pid, "name": name, "version": version, "author": pack.get("author") or "",
           "made_with": SOUND_MADE_WITH, "format": 1,
           "description": pack.get("description") or "Sound pack: %d sound%s replaced." % (n, "" if n == 1 else "s"),
           "ops": ops}
    tmp = out + ".saving"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "audio"))
    try:
        for mid, src in items.items():
            sounds.to_pack_wav(src, os.path.join(tmp, "audio", "%d.wav" % mid))
        with open(os.path.join(tmp, "mod.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(mod, f, indent=1)
        os.makedirs(folder, exist_ok=True)
        ztmp = T._zip_package(tmp, zip_path + ".saving")
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        T._remove(zip_path + ".saving")
        raise
    shutil.rmtree(out, ignore_errors=True)
    os.rename(tmp, out)
    os.replace(ztmp, zip_path)
    old = pack.get("file")
    if old and os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(zip_path)):
        T._remove(old)
    pack.update(file=zip_path, version=version, name=name)
    return mod


def read_pack(path):
    """Open a sound pack (.zip or folder) for editing: {"file", "id", "name", "author", "version", "description",
    "items": {media id: WAV path in <pack folder>/_editing/<id>/work}}. ModError for other kinds of pack."""
    m = packs.load_source(path)[0]
    if not is_sound_pack(m):
        if m.get("made_with") == T.MADE_WITH:
            raise ModError(f"'{m['name']}' is a texture pack: open it in the Texture Tool")
        raise ModError(f"'{m['name']}' is not a Sound Tool pack, so the Sound Tool can't edit it")
    work = os.path.join(os.path.dirname(os.path.abspath(path)), packs.EDITING, m["id"], "work")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    src = packs.extract(path, os.path.join(work, "_zip"))
    items = {}
    for op in m["ops"]:
        dst = os.path.join(work, "%d.wav" % op["media"])
        shutil.copyfile(os.path.join(src, op["wav"]), dst)
        items[int(op["media"])] = dst
    return {"file": path, "id": m["id"], "name": m["name"], "author": m.get("author", ""), "version": m["version"],
            "description": m.get("description", ""), "items": items}
