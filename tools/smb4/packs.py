"""packs: the pack folder (Minecraft style). Every .zip, or folder with a mod.json, in
%USERPROFILE%\\SMB4 Texture Packs is a pack; texture packs (pictures only) and Sound Tool packs are listed, anything
else is skipped with a reason.
The Texture Tool keeps its own working files in `_editing` there (never listed). No UI here."""
import os
import shutil
import tempfile
import zipfile

from .modmgr import ModError, is_pack, is_sound_pack, is_texture_pack, load_mod, safe_rel

EDITING = "_editing"


def default_dir():
    """The pack folder: env SMB4_TEXTURE_PACKS, else %USERPROFILE%\\SMB4 Texture Packs."""
    return os.environ.get("SMB4_TEXTURE_PACKS") or os.path.join(os.path.expanduser("~"), "SMB4 Texture Packs")


def sig(path):
    """Changes when the pack file changes: "size:mtime_ns" of a zip, or of the newest file in a pack folder."""
    if os.path.isfile(path):
        st = os.stat(path)
        return "%d:%d" % (st.st_size, st.st_mtime_ns)
    total, newest = 0, 0
    for r, _, fs in os.walk(path):
        for f in fs:
            st = os.stat(os.path.join(r, f))
            total, newest = total + st.st_size, max(newest, st.st_mtime_ns)
    return "%d:%d" % (total, newest)


def _zip_prefix(names):
    """The folder inside the zip that holds mod.json: "" (top level) or "<one top folder>/"."""
    if "mod.json" in names:
        return ""
    tops = {n.split("/", 1)[0] for n in names if "/" in n}
    if len(tops) == 1:
        t = tops.pop() + "/"
        if t + "mod.json" in names:
            return t
    raise ModError("can't read it as a pack (no mod.json in it)")


def load_source(path):
    """(mod dict, preview PNG bytes or None) of a pack zip or folder. Reads only mod.json and preview.png (a zip is
    never unpacked here). Raises ModError for anything unreadable."""
    tmp = None
    try:
        if os.path.isdir(path):
            folder, preview = path, None
            pv = os.path.join(path, "preview.png")
            if os.path.isfile(pv):
                with open(pv, "rb") as f:
                    preview = f.read()
        else:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                for n in names:
                    safe_rel(n.rstrip("/"))
                pre = _zip_prefix(names)
                tmp = tempfile.mkdtemp(prefix="smb4pack_")
                folder = tmp
                for n in names:                         # empty stand-ins: load_mod checks the files exist
                    if n.startswith(pre) and not n.endswith("/") and n != pre + "mod.json":
                        dst = os.path.join(tmp, n[len(pre):])
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        open(dst, "wb").close()
                with open(os.path.join(tmp, "mod.json"), "wb") as f:
                    f.write(z.read(pre + "mod.json"))
                preview = z.read(pre + "preview.png") if pre + "preview.png" in names else None
        m = load_mod(folder)
        if not isinstance(m.get("id"), str) or not isinstance(m.get("ops"), list):
            raise ModError("mod.json: 'id' must be text and 'ops' a list")
        return m, preview
    except ModError as e:
        msg = str(e).replace((tmp or "\0") + os.sep, "").replace(tmp or "\0", "the zip")
        raise ModError(msg if msg.startswith("can't read") else f"can't read it as a pack: {msg}") from None
    except Exception as e:  # noqa: BLE001  (a friend's broken zip must never break the list)
        raise ModError(f"can't read it as a pack ({type(e).__name__}: {e})") from None
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def extract(path, dest):
    """Unpack a pack zip into `dest` (the files under its mod.json's folder, same checks as load_source) and return
    the folder holding mod.json. A folder path is returned as is."""
    if os.path.isdir(path):
        return path
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            for n in names:
                safe_rel(n.rstrip("/"))
            pre = _zip_prefix(names)
            for n in names:
                if n.startswith(pre) and not n.endswith("/"):
                    dst = os.path.join(dest, n[len(pre):])
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(dst, "wb") as f:
                        f.write(z.read(n))
    except ModError as e:
        msg = str(e)
        raise ModError(msg if msg.startswith("can't read") else f"can't read it as a pack: {msg}") from None
    except Exception as e:  # noqa: BLE001
        raise ModError(f"can't read it as a pack ({type(e).__name__}: {e})") from None
    return dest


def scan(folder=None):
    """Every pack candidate in the folder (created if missing), sorted by name: dicts with id, name, author,
    version, description, file, preview, ok, why. ok=False rows say why they are skipped."""
    folder = folder or default_dir()
    os.makedirs(folder, exist_ok=True)
    out, seen = [], {}
    for f in sorted(os.listdir(folder), key=str.lower):
        p = os.path.join(folder, f)
        if f == EDITING or f.startswith(".") or not (f.lower().endswith(".zip") or
                                                      os.path.isfile(os.path.join(p, "mod.json"))):
            continue
        row = {"id": None, "name": os.path.splitext(f)[0], "author": "", "version": "", "description": "",
               "file": p, "preview": None, "made_with": "", "kind": "", "ok": False, "why": ""}
        try:
            m, row["preview"] = load_source(p)
        except ModError as e:
            row["why"] = str(e)
            out.append(row)
            continue
        row.update(id=m["id"], name=m["name"], author=m.get("author", ""), version=m["version"],
                   description=m.get("description", ""), made_with=m.get("made_with", ""))
        row["kind"] = "sound" if is_sound_pack(m) else "texture"
        if not is_pack(m):
            row["why"] = "not a texture or sound pack (it changes more than pictures or sounds): add it in the mod " \
                         "manager instead"
        elif m["id"] in seen:
            row["why"] = f"same pack as {seen[m['id']]}"
        else:
            row["ok"] = True
            seen[m["id"]] = f
        out.append(row)
    return sorted(out, key=lambda r: r["name"].lower())


# ---------- one-time copy of packs made before the pack folder existed ----------
def migration_candidates(mm, mods_dir=None):
    """Texture Tool packs (picture-only) not yet in the pack folder: [{"id", "name", "src"}], src = the saved .zip
    in SMB4 Mods, else the library copy's folder. Other mods are never candidates."""
    from . import logotool, texturetool
    have = {r["id"] for r in scan() if r["ok"]}
    out, seen = [], set()

    def ours(m):
        return m.get("made_with") == texturetool.MADE_WITH and is_texture_pack(m)
    mods_dir = mods_dir or logotool.default_mods_dir()
    for f in sorted(os.listdir(mods_dir)) if os.path.isdir(mods_dir) else []:
        p = os.path.join(mods_dir, f)
        if not (os.path.isfile(os.path.join(p, "mod.json")) and os.path.isfile(p + ".zip")):
            continue
        try:
            m = load_mod(p)
        except ModError:
            continue
        if ours(m) and m["id"] not in have and m["id"] not in seen:
            seen.add(m["id"])
            out.append({"id": m["id"], "name": m["name"], "src": p + ".zip"})
    for mid, m in sorted(mm.library().items()):
        if ours(m) and mid not in have and mid not in seen:
            seen.add(mid)
            out.append({"id": mid, "name": m["name"], "src": mm.mod_dir(mid)})
    return out


def migrate(mm, cands, folder=None):
    """Copy each candidate into the pack folder as <Pack name>.zip (originals stay). Ones in the library become
    texture packs there: in every profile they stay on, moved after the other mods. Marks the offer as asked (an
    empty list = the player said no). Returns the new zip paths."""
    from . import logotool, texturetool
    folder = folder or default_dir()
    os.makedirs(folder, exist_ok=True)
    tp = mm.state.setdefault("texture_packs", {})
    lib, made = mm.library(), []
    for c in cands:
        z = texturetool.pack_paths(c["id"], c["name"], folder)[1]
        if os.path.isdir(c["src"]):
            logotool.zip_package(c["src"], z)
        else:
            shutil.copy2(c["src"], z)
        made.append(z)
        if c["id"] in lib:
            tp[c["id"]] = {"file": z, "sig": sig(z)}
    for name, en in mm.state["profiles"].items():
        en[:] = [m for m in en if m not in tp] + [m for m in en if m in tp]
    mm.state["packs_migration_asked"] = True
    mm.save()
    return made
