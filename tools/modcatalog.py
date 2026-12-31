"""modcatalog: keep the released-mods catalog (mods/catalog.json) and build the zips players download.

  python -I tools/modcatalog.py list          # what the catalog holds
  python -I tools/modcatalog.py check         # every entry's folder is a valid, shareable package; fields match
  python -I tools/modcatalog.py build [out]   # zip every entry (default build/catalog/), fill version, sha256,
                                              # size and url into mods/catalog.json; then upload the zips to the
                                              # repo's `mods` release (maintainers; see CONTRIBUTING.md)

A mod entry's "source" is a mod folder in this repo (mods/examples/..., mods/community/<id>/). An "addon" entry
(the hex colour box) is built from its C source with zig and zipped with its read-me.
A mod whose files are not in this repo names its finished zip ("zip": "build/...") instead of a "source": build copies it
as it is. Where that zip is missing (any other PC), check and build keep the values the catalog has and say so.
Zips are reproducible: same files -> same bytes (fixed timestamps, sorted names, LF line endings in text files),
so sha256 only changes with content, on any checkout.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import smb4paths  # noqa: E402
from smb4 import catalog  # noqa: E402
from smb4.modmgr import ModError, load_mod  # noqa: E402

ROOT = smb4paths.ROOT
CAT = os.path.join(ROOT, "mods", "catalog.json")
STAMP = (2026, 1, 1, 0, 0, 0)
TEXT = {".json", ".md", ".txt", ".obj", ".csv"}   # LF inside the zip whatever the checkout did (CRLF on Windows)


def norm(name, data):
    return data.replace(b"\r\n", b"\n") if os.path.splitext(name)[1].lower() in TEXT else data


def read():
    return json.load(open(CAT, encoding="utf-8"))


def write(cat):
    with open(CAT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, indent=1, ensure_ascii=False)
        f.write("\n")


def zip_files(out, files):
    """files: [(name in zip, bytes)] -> a reproducible zip."""
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files):
            zi = zipfile.ZipInfo(name, STAMP)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)


def folder_files(src):
    out = []
    for dp, dn, fn in os.walk(src):
        dn[:] = sorted(d for d in dn if d != "__pycache__")
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, src).replace(os.sep, "/")
            out.append((rel, norm(rel, open(p, "rb").read())))
    return out


@contextlib.contextmanager
def mod_folder(e):
    """The entry's mod folder: in this repo, or unpacked from its finished zip. None: that zip is not on this PC."""
    if "zip" not in e:
        yield os.path.join(ROOT, e.get("source", ""))
        return
    path = os.path.join(ROOT, e["zip"])
    if not os.path.isfile(path):
        yield None
        return
    with tempfile.TemporaryDirectory(prefix="smb4_catalog_") as d:
        try:
            with zipfile.ZipFile(path) as z:
                z.extractall(d)
        except zipfile.BadZipFile as err:
            raise ModError(f"{e['zip']} is not a zip: {err}") from None
        yield d


def check_recorded(e):
    """What players' mod managers compare a finished zip with. -> problems"""
    out = []
    if not re.fullmatch(r"[0-9a-f]{64}", str(e.get("sha256"))):
        out.append("sha256 is missing or wrong")
    if type(e.get("size")) is not int or e["size"] <= 0:
        out.append("size is missing or wrong")
    if not e.get("version"):
        out.append("version is empty")
    if e.get("url") != f"{catalog.RELEASE_URL}{e['id']}-{e.get('version')}.zip":
        out.append("url is not this version's zip on the release")
    path = os.path.join(ROOT, e["zip"])
    if not out and os.path.isfile(path):
        data = open(path, "rb").read()
        if (len(data), hashlib.sha256(data).hexdigest()) != (e["size"], e["sha256"]):
            out.append(f"sha256 or size is not that of {e['zip']}")
    return [f"{e['id']}: {p} (run build)" for p in out]


def check_mod(e, src):
    from smb4 import modcheck
    mid, problems = e["id"], []
    m = load_mod(src)
    if m["id"] != mid:
        problems.append(f"{mid}: the folder's mod.json says id {m['id']}")
    rep = modcheck.check(src)
    if not rep.shareable:
        problems.append(f"{mid}: not shareable: " + "; ".join(rep.errors[:3]))
    for k in ("name", "version"):
        if e.get(k) and e[k] != m.get(k):
            problems.append(f"{mid}: catalog {k} {e[k]!r} != mod.json {m.get(k)!r} (run build)")
    return problems


def check(cat=None, quiet=False):
    cat = cat or read()
    problems, seen, notes = [], set(), []
    for e in cat["mods"]:
        mid = e.get("id")
        if not mid or mid in seen:
            problems.append(f"entry without an id, or a duplicate id: {mid}")
            continue
        seen.add(mid)
        if e.get("kind") == "mod":
            if "zip" in e:
                problems += check_recorded(e)
            try:
                with mod_folder(e) as src:
                    if src:
                        problems += check_mod(e, src)
                    else:
                        notes.append(f"{mid}: {e['zip']} is not on this PC: only the values in the catalog were checked")
            except ModError as err:
                problems.append(f"{mid}: {err}")
        elif e.get("kind") == "addon":
            if not os.path.isdir(os.path.join(ROOT, e.get("source", ""))):
                problems.append(f"{mid}: source folder {e.get('source')} missing")
        else:
            problems.append(f"{mid}: kind must be 'mod' or 'addon'")
        for k in ("name", "description", "author", "needs"):
            if not e.get(k):
                problems.append(f"{mid}: '{k}' is empty")
        if e.get("page") and not os.path.exists(os.path.join(ROOT, e["page"])):
            problems.append(f"{mid}: page {e['page']} missing")
    if not quiet:
        print("\n".join(notes + (problems or [f"catalog ok: {len(cat['mods'])} entries"])))
    return problems


def build_addon(e, out_dir):
    import hexbox
    if e["id"] != "hexbox":
        raise SystemExit(f"{e['id']}: don't know how to build this add-on")
    dll = os.path.join(out_dir, "_hexbox", "version.dll")
    os.makedirs(os.path.dirname(dll), exist_ok=True)
    import subprocess
    r = subprocess.run(hexbox.build_cmd(hexbox.find_zig(), dll), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    readme = open(os.path.join(ROOT, e["source"], "README.txt"), "rb").read().replace(b"\r\n", b"\n")
    return [("version.dll", open(dll, "rb").read()), ("README.txt", readme)]


def build(out_dir=None):
    out_dir = out_dir or os.path.join(ROOT, "build", "catalog")
    os.makedirs(out_dir, exist_ok=True)
    cat = read()
    for e in cat["mods"]:
        if e["kind"] == "mod":
            with mod_folder(e) as src:
                if not src:
                    continue                    # check says so
                m = load_mod(src)
                files = folder_files(src)
            e["name"], e["version"] = m["name"], m["version"]
        else:
            files = build_addon(e, out_dir)
        fname = f"{e['id']}-{e['version']}.zip"
        out = os.path.join(out_dir, fname)
        if "zip" in e:
            shutil.copyfile(os.path.join(ROOT, e["zip"]), out)
        else:
            zip_files(out, files)
        data = open(out, "rb").read()
        e["sha256"], e["size"] = hashlib.sha256(data).hexdigest(), len(data)
        e["url"] = catalog.RELEASE_URL + fname
        print(f"{fname}: {len(data):,} B sha256 {e['sha256'][:12]}...")
    write(cat)
    problems = check(cat)
    if problems:
        raise SystemExit(1)
    print(f"zips in {out_dir}: upload them to the `mods` release (gh release upload mods <zips> --clobber)")


def main(a):
    cmd = a[0] if a else "list"
    if cmd == "list":
        for e in read()["mods"]:
            print(f"{e['kind']:<5} {e['id']:<14} {e.get('version', '?'):<7} {e['name']}")
    elif cmd == "check":
        sys.exit(1 if check() else 0)
    elif cmd == "build" and len(a) <= 2:
        build(a[1] if len(a) == 2 else None)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
