"""selfupdate: the mod manager's update check and self-update (SMB4ModManager.exe).

- `latest()` asks GitHub for the repo's Latest release (`/releases/latest` skips pre-releases); None when offline,
  rate-limited or anything else is off: the window then says nothing.
- `download(rel, folder)` fetches SMB4ModManager.exe + SHA256SUMS.txt and refuses a file whose sha256 differs.
- `swap(new, exe)` renames the running exe to SMB4ModManager.old.exe and moves the new one in its place (Windows lets
  a running exe be renamed, not overwritten); `cleanup(exe)` deletes the .old.exe on the next start.
No token and nothing personal in the requests (generic User-Agent). SMB4MM_RELEASE (URL or a local JSON file) points
the check elsewhere; then asset URLs may be local files too (tests, a fake local release).
"""
import hashlib
import json
import os
import shutil
import urllib.request

from smb4.catalog import REPO, vkey
from smb4.modmgr import ModError

API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
EXE, SUMS = "SMB4ModManager.exe", "SHA256SUMS.txt"
MAX_EXE = 300 << 20
TIMEOUT = 30


def location():
    return os.environ.get("SMB4MM_RELEASE") or API_URL


def _get(src, limit, to=None):
    """Bytes of an https URL or a local file (only when the check itself is local); into `to` when given."""
    if src.startswith("https://"):
        f = urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "smb4mm"}), timeout=TIMEOUT)
    elif "://" in src or location().startswith("https://"):
        raise ModError(f"only https downloads are allowed: {src}")
    else:
        f = open(src, "rb")
    with f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ModError(f"{src} is larger than {limit >> 20} MB")
    if to:
        with open(to, "wb") as out:
            out.write(data)
    return data


def latest(src=None):
    """{'version', 'page', 'exe', 'sums'} of the Latest release, or None (offline, rate-limited, no exe in it...)."""
    try:
        r = json.loads(_get(src or location(), 1 << 20))
        urls = {a["name"]: a["browser_download_url"] for a in r.get("assets", [])}
        return {"version": str(r["tag_name"]).lstrip("vV"), "page": r.get("html_url") or
                f"https://github.com/{REPO}/releases/latest", "exe": urls[EXE], "sums": urls[SUMS]}
    except Exception:  # noqa: BLE001  (any failure = no banner, never an error box)
        return None


def newer(rel, current):
    return bool(rel) and vkey(rel["version"]) > vkey(current)


def download(rel, folder):
    """The release's exe in `folder`, checked against its SHA256SUMS.txt line; ModError on any mismatch."""
    sums = _get(rel["sums"], 1 << 16).decode("utf-8", "replace")
    want = next((ln.split()[0].lower() for ln in sums.splitlines()
                 if len(ln.split()) == 2 and ln.split()[1].lstrip("*") == EXE), None)
    if not want:
        raise ModError(f"{SUMS} of the release has no line for {EXE}: not updating.")
    path = os.path.join(folder, EXE)
    got = hashlib.sha256(_get(rel["exe"], MAX_EXE, to=path)).hexdigest()
    if got != want:
        os.remove(path)
        raise ModError(f"The downloaded {EXE} does not match the release's checksum: not updating. Try again later.")
    return path


def old_path(exe):
    return os.path.splitext(exe)[0] + ".old.exe"


def writable(folder):
    test = os.path.join(folder, ".smb4mm-write-test")
    try:
        open(test, "wb").close()
        os.remove(test)
        return True
    except OSError:
        return False


def swap(new, exe):
    """exe -> .old.exe, new -> exe; puts the old one back if the move fails."""
    old = old_path(exe)
    if os.path.exists(old):
        os.remove(old)
    os.replace(exe, old)
    try:
        shutil.move(new, exe)     # the download folder may be on another drive
    except OSError:
        os.replace(old, exe)
        raise


def cleanup(exe):
    """Delete the .old.exe a previous update left (it may still be running for a moment: then next time)."""
    try:
        os.remove(old_path(exe))
    except OSError:
        pass
