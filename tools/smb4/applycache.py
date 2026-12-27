"""What makes a second Apply quick: remembered file hashes and composed archives (modmgr.Manager uses it).

Under <state home>/cache, always safe to delete:
  hashes.json         path -> size, time, file id, when hashed, sha1. A file is hashed again when any of them changed.
  entries/<key>.json  one composed group (an archive, a loose picture, a bank...): what it read and what came out.
  blobs/<sha1>        outputs that are not in the game folder right now (the oldest go when they pass LIMIT).

An entry is found by its key (this program's code, the ops, the names of the mods' files) and used only when everything
that was READ while composing it is still the same. That list isn't kept by hand: Trace hears every open() and folder
listing of the thread that composes (sys.addaudithook), and the manager adds the originals it hands out."""
import functools
import hashlib
import json
import os
import shutil
import site
import sys
import tempfile
import threading
import time

LIMIT = 2 << 30                 # bytes of blobs kept
ENTRIES = 500
RACY = 2 * 10**9                # ns: a file changed this shortly before it was hashed may change again unseen
_LOCK = threading.RLock()
_HERE = threading.local()       # .trace: the Trace of the group this thread is composing


def sha1(b):
    return hashlib.sha1(b).hexdigest()


class InPlace:
    """An output that is already in the game folder with this sha1: nothing to write, nothing to load."""

    def __init__(self, path, sha):
        self.path, self.sha = path, sha

    def read(self):
        with open(self.path, "rb") as f:
            b = f.read()
        if sha1(b) != self.sha:
            raise ValueError(f"{self.path} changed while it was used")
        return b


# ---------- this program's own code ----------
def _code():
    if getattr(sys, "frozen", False):
        with open(sys.executable, "rb") as f:
            return hashlib.file_digest(f, "sha1").hexdigest()
    h, root = hashlib.sha1(sys.version.encode()), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import PIL
    h.update(f"{sys.modules['numpy'].__version__} {PIL.__version__}".encode())
    for dp, dirs, fs in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", "ui", "public", "blender"))
        for f in sorted(fs):
            with open(os.path.join(dp, f), "rb") as fh:
                h.update(os.path.relpath(os.path.join(dp, f), root).encode() + b"\0" + sha1(fh.read()).encode())
    return h.hexdigest()


_LOADED = None if getattr(sys, "frozen", False) else _code()


def code():
    """Names the code that composes; None when the source files are no longer the ones this program started with."""
    global _LOADED
    if getattr(sys, "frozen", False):               # a running exe can't change
        _LOADED = _LOADED or _code()
        return _LOADED
    return _LOADED if _LOADED == _code() else None


# ---------- hashes ----------
class Hashes:
    def __init__(self, path):
        self.path, self.dirty = path, False
        try:
            with open(path) as f:
                d = json.load(f)
            self.d = d if isinstance(d, dict) and all(isinstance(v, list) and len(v) == 5 for v in d.values()) else {}
        except (OSError, ValueError):
            self.d = {}

    def sha(self, p):
        """sha1 of a file, None when it isn't there."""
        try:
            st = os.stat(p)
        except OSError:
            return None
        k, sig = os.path.normcase(os.path.abspath(p)), [st.st_size, st.st_mtime_ns, st.st_ino]
        with _LOCK:
            e = self.d.get(k)
        if e and e[:3] == sig and e[3] - st.st_mtime_ns > RACY:
            return e[4]
        now = time.time_ns()
        with open(p, "rb") as f:
            s = hashlib.file_digest(f, "sha1").hexdigest()
        with _LOCK:
            self.d[k] = sig + [now, s]
            self.dirty = True
        return s

    def save(self):
        with _LOCK:
            if self.dirty:
                self.dirty = False
                if len(self.d) > 20000:              # long gone files
                    self.d = {k: v for k, v in self.d.items() if os.path.exists(k)}
                _write(self.path, json.dumps(self.d).encode())


_HASHES = {}                    # one per state folder: every Manager of this program shares it


def hashes(home):
    p = os.path.join(os.path.abspath(home), "cache", "hashes.json")
    with _LOCK:
        if p not in _HASHES:
            _HASHES[p] = Hashes(p)
        return _HASHES[p]


def _write(p, b):
    """Best effort: a cache that can't be written only costs time."""
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(b)
        os.replace(tmp, p)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


# ---------- what a group reads ----------
def _hook(event, args):
    if event in ("open", "os.listdir", "os.scandir"):
        t = getattr(_HERE, "trace", None)
        if t is not None and not t.paused:
            t.heard(event, args)


_HOOKED = []


class Trace:
    """with Trace({"game": assets, "mod": ..., ...}) as t: ... -> t.deps: {name: sha1 or None (fill in later)}."""

    def __init__(self, roots):
        norm = lambda p: os.path.normcase(os.path.abspath(p)).rstrip(os.sep) + os.sep
        self.roots = sorted(((norm(p), tag) for tag, p in roots.items()), key=lambda r: -len(r[0]))
        # our own code and Python's (named by code()), and temporary files
        skip = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), sys.prefix, sys.base_prefix,
                site.getusersitepackages(), getattr(sys, "_MEIPASS", None), tempfile.gettempdir()]
        self.skip = [norm(p) for p in skip if p]
        self.deps, self.taken, self.paused = {}, [], 0

    def __enter__(self):
        if not _HOOKED:
            _HOOKED.append(sys.addaudithook(_hook))
        self.outer = getattr(_HERE, "trace", None)
        _HERE.trace = self
        return self

    def __exit__(self, *a):
        _HERE.trace = self.outer

    def heard(self, event, args):
        p = args[0]
        if event == "open":
            mode, flags = args[1], args[2]
            if isinstance(p, int) or (mode and set(mode) & set("wax+")) or \
                    (not mode and isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR)):
                return
        if p is None or isinstance(p, int):
            return
        name = self.name(os.fsdecode(p))
        if name:
            self.deps.setdefault(name if event == "open" else "list " + name, None)

    def name(self, p):
        p = os.path.abspath(p)
        low = os.path.normcase(p)
        for root, tag in self.roots:
            if (low + os.sep).startswith(root):
                rel = p[len(root):].replace(os.sep, "/")
                # a file whose original was handed out by the manager is already on the list as that
                return None if tag == "game" and "orig " + rel in self.deps else f"{tag} {rel}"
        return None if any(low.startswith(s) for s in self.skip) else "file " + p


def trace():
    return getattr(_HERE, "trace", None)


# ---------- composed groups ----------
class Cache:
    def __init__(self, home):
        self.dir = os.path.join(home, "cache")

    @functools.cached_property
    def code(self):
        return code()

    def key(self, *parts):
        return sha1(json.dumps([self.code, *parts], sort_keys=True).encode()) if self.code else None

    def _entry(self, key):
        return os.path.join(self.dir, "entries", key + ".json")

    def get(self, key):
        """The entry, or None (absent, damaged)."""
        try:
            with open(self._entry(key), "rb") as f:
                head, body = f.read().split(b"\n", 1)
            os.utime(self._entry(key))
            return json.loads(body) if head.decode() == sha1(body) else None
        except (OSError, ValueError, TypeError):
            return None

    def put(self, key, entry):
        if key and code():                           # source changed meanwhile: which code made this is unclear
            body = json.dumps(entry).encode()
            _write(self._entry(key), sha1(body).encode() + b"\n" + body)

    def blob_path(self, sha):
        return os.path.join(self.dir, "blobs", sha)

    def keep(self, b, sha):
        if not os.path.exists(self.blob_path(sha)):
            _write(self.blob_path(sha), b)

    def take(self, path, sha):
        """Move a file that leaves the game into the cache; False when it can't (then the caller deletes it).
        shortcut: a game on another drive than the state folder isn't kept (a copy would slow Restore down)."""
        try:
            os.makedirs(os.path.dirname(self.blob_path(sha)), exist_ok=True)
            os.replace(path, self.blob_path(sha))
            os.utime(self.blob_path(sha))
            return True
        except OSError:
            return False

    def drop(self, shas):
        for sha in shas:
            try:
                os.remove(self.blob_path(sha))
            except OSError:
                pass

    def blob(self, sha):
        """The bytes, checked; None when missing or damaged (a damaged one is deleted)."""
        p = self.blob_path(sha)
        try:
            with open(p, "rb") as f:
                b = f.read()
            if sha1(b) == sha:
                os.utime(p)
                return b
            os.remove(p)
        except OSError:
            pass
        return None

    def prune(self):
        try:
            room = min(LIMIT, shutil.disk_usage(self.dir).free // 4)
        except OSError:
            return
        for sub, left, size in (("blobs", room, lambda s: s.st_size), ("entries", ENTRIES, lambda s: 1)):
            try:
                rows = [(e.stat(), e.path) for e in os.scandir(os.path.join(self.dir, sub))]
            except OSError:
                continue
            for st, p in sorted(rows, key=lambda r: -r[0].st_mtime):
                left -= size(st)
                if left < 0:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
