"""The released-mods catalog: `mods/catalog.json` in the public repo, the zips on its `mods` GitHub release.

Players: `smb4mm catalog` lists it, `smb4mm get <id>` downloads one mod, checks it (size, sha256, a valid and
shareable package) and adds it to the library. The window's "Get mods..." does the same.
Maintainers: `python -I tools/modcatalog.py build` zips every listed mod folder and fills version/sha256/size/url.

Catalog entry: {"id", "kind": "mod" | "addon", "source": repo folder (or "zip": a finished zip on the maintainer's PC),
"name", "version", "author", "description", "needs": lowest mod manager version, "url", "sha256", "size", optional "page" (a guide in the repo)}.
Only kind "mod" entries are installed by the mod manager; "addon" entries (e.g. the hex colour box) are listed with
their own guide.
"""
import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile

from .modmgr import ModError

REPO = "smb-modding-community/smb4-mod-tools"
CATALOG_URL = f"https://raw.githubusercontent.com/{REPO}/main/mods/catalog.json"
RELEASE_URL = f"https://github.com/{REPO}/releases/download/mods/"
MAX_ZIP = 64 << 20
TIMEOUT = 30


class CatalogError(ModError):
    pass


def _open(src):
    """Bytes of a catalog or zip: an https URL, or a local file (tests, a maintainer's own copy)."""
    if src.startswith("https://"):
        req = urllib.request.Request(src, headers={"User-Agent": "smb4mm"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = r.read(MAX_ZIP + 1)
        except OSError as e:
            raise CatalogError(f"download failed: {src}: {e}") from None
    elif "://" in src:
        raise CatalogError(f"only https downloads are allowed: {src}")
    else:
        try:
            data = open(src, "rb").read(MAX_ZIP + 1)
        except OSError as e:
            raise CatalogError(f"can't read {src}: {e}") from None
    if len(data) > MAX_ZIP:
        raise CatalogError(f"{src} is larger than {MAX_ZIP >> 20} MB")
    return data


def location():
    """Where the catalog comes from: SMB4MM_CATALOG (URL or file) or the public repo."""
    return os.environ.get("SMB4MM_CATALOG") or CATALOG_URL


def load(src=None):
    src = src or location()
    try:
        cat = json.loads(_open(src).decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise CatalogError(f"catalog {src} is not valid JSON: {e}") from None
    if not isinstance(cat, dict) or not isinstance(cat.get("mods"), list):
        raise CatalogError(f"catalog {src} has no 'mods' list")
    return cat


def entries(cat, kind=None):
    return [e for e in cat["mods"] if isinstance(e, dict) and e.get("id") and (kind is None or e.get("kind") == kind)]


def find(cat, mid):
    for e in entries(cat):
        if e["id"] == mid:
            return e
    raise CatalogError(f"no mod '{mid}' in the catalog (smb4mm catalog lists them)")


def vkey(v):
    out = []
    for p in str(v).split("."):
        out.append(int(p) if p.isdigit() else 0)
    return tuple(out)


def state_of(e, library):
    """'' (not in the library), 'installed' (same or newer version there) or 'update' (the catalog has newer)."""
    have = library.get(e["id"])
    if not have:
        return ""
    return "update" if vkey(e.get("version", "0")) > vkey(have.get("version", "0")) else "installed"


def zip_url(e, base=None):
    """The entry's url; a relative one is resolved against the catalog's folder (local catalogs, tests)."""
    u = e.get("url") or ""
    if not u:
        raise CatalogError(f"{e['id']}: not uploaded yet (no url)")
    if u.startswith("https://") or os.path.isabs(u):
        return u
    if base and not base.startswith("https://"):
        return os.path.join(os.path.dirname(os.path.abspath(base)), u)
    raise CatalogError(f"{e['id']}: bad url {u}")


def get(mm, e, base=None, say=print):
    """Download one catalog mod, verify it, add it to the manager's library. Returns the mod id."""
    if e.get("kind") != "mod":
        raise CatalogError(f"{e['id']} is not a mod-manager mod; see its guide: {e.get('page', 'the catalog page')}")
    src = zip_url(e, base or location())
    say(f"downloading {e['id']} {e.get('version', '')} ...")
    data = _open(src)
    if e.get("size") is not None and len(data) != e["size"]:
        raise CatalogError(f"{e['id']}: size {len(data)} != catalog {e['size']}: not installed")
    h = hashlib.sha256(data).hexdigest()
    if h != e.get("sha256"):
        raise CatalogError(f"{e['id']}: sha256 does not match the catalog: not installed")
    tmp = tempfile.mkdtemp(prefix="smb4mm_get_")
    try:
        zp = os.path.join(tmp, f"{e['id']}.zip")
        open(zp, "wb").write(data)
        from . import modcheck
        from .modmgr import safe_rel
        stage = os.path.join(tmp, "x")
        with zipfile.ZipFile(zp) as z:
            for n in z.namelist():
                safe_rel(n.rstrip("/"))
            z.extractall(stage)
        inner = [d for d in os.listdir(stage) if os.path.isdir(os.path.join(stage, d))]
        if not os.path.exists(os.path.join(stage, "mod.json")) and len(inner) == 1:
            stage = os.path.join(stage, inner[0])
        game_ok = os.path.isdir(mm.assets) and os.path.exists(os.path.join(mm.assets, "localization"))
        rep = modcheck.check(stage, mm if game_ok else None)
        if not rep.shareable:
            raise CatalogError(f"{e['id']}: failed the package check: " + "; ".join(rep.errors[:3]))
        mid = mm.add(zp)
        if mid != e["id"]:
            raise CatalogError(f"catalog id {e['id']} but the package says {mid}")
        return mid
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
