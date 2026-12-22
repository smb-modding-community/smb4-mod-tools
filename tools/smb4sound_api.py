"""The SMB4 Sound Tool window's API: every button of the page (tools/ui/sound.html) as a method here.

The page calls `pywebview.api.<method>(...)` and gets {"ok": value} or {"error": text} back (smb4.uiapi.Bridge).
Sounds go to the page as WAV data URLs; the page never reads files. Questions the page must ask first come back as
{"ok": {"ask": "drop", "count", "why"}}; the page asks, then calls again with drop=True.
start() reads the game's sounds once (job; event "index" {done, msg}); everything else needs that first.
Sound packs only change sounds: fine for online play. Library: smb4.sounds, smb4.soundpack. Window: smb4sound_app.py.
"""
import os
import shutil
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import modmgr, packs, soundpack, sounds  # noqa: E402
from smb4.modmgr import ModError  # noqa: E402
from smb4.uiapi import Bridge  # noqa: E402

VERSION = "2.11.1"   # same as smb4texture_app.VERSION (test sound_app_selftest)
TITLE = f"SMB4 Sound Tool {VERSION}"
NOT_FOUND = "Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder."
NOT_READY = "Still reading the game's sounds - wait until it says done."
WAV_TYPES = ("WAV sound (*.wav)",)


class SoundApi(Bridge):
    def __init__(self, home=None, game="find"):
        super().__init__(TITLE)
        from smb4texture_api import find_game_dir
        self._home = home or modmgr.state_home(say=None)
        self._game = find_game_dir(self._home) if game == "find" else game
        self._lock_ix = threading.RLock()
        self._ix = None
        self._open_at_start = None               # --open <zip>
        self._saving = False
        self._tmp = None                         # this window's own unsaved-work folder (two windows: two folders)
        self._reset_pack()

    # ---------- internals ----------
    def _reset_pack(self):
        self._pack = {"name": "", "author": "", "items": {}}   # soundpack pack dict (items: id -> work WAV)
        self._clean, self._changed = {}, False   # _changed: a replace reuses <id>.wav, so items can look equal
        self._drop_tmp()
        self._work = None                        # made on the first replace (_workdir)

    def _drop_tmp(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def _workdir(self):
        if not self._work:
            editing = os.path.join(packs.default_dir(), packs.EDITING)
            os.makedirs(editing, exist_ok=True)
            self._work = self._tmp = tempfile.mkdtemp(dir=editing, prefix="_unsaved-")
        return self._work

    def _assets(self):
        if not self._game or not os.path.isdir(os.path.join(self._game, "D3D12", "assets")):
            raise ModError(NOT_FOUND)
        return os.path.join(self._game, "D3D12", "assets")

    def _ww(self):
        return os.path.join(self._assets(), "audio", "wwise")

    def _index(self):
        if self._ix is None:
            raise ModError(NOT_READY)
        return self._ix

    def _load_index(self):
        ix = sounds.load_index(self._ww(), os.path.join(self._home, "sounds"))
        with self._lock_ix:
            self._ix = ix

    def _dirty(self):
        return self._changed or self._pack["items"] != self._clean

    def _ask_drop(self, drop, why):
        if not drop and self._dirty():
            return {"ask": "drop", "count": len(self._pack["items"]), "why": why}
        return None

    def _rows(self, rows):
        for r in rows:
            r["mine"] = r["id"] in self._pack["items"]
        return rows

    def _row(self, mid):
        ix = self._index()
        sounds.fill_seconds(ix, [mid], self._ww())
        return self._rows([sounds._row(ix, mid)])[0]

    def _pick(self, types):
        import webview
        r = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=types)
        return (r[0] if isinstance(r, (list, tuple)) else r) if r else None

    def _check_replaceable(self, mid):
        e = self._index()["media"].get(str(int(mid)))
        if e is None:
            raise ModError(f"Sound {mid} is not in this game.")
        if sounds.locked_why(e):
            raise ModError(f"This sound {sounds.locked_why(e)}.")
        return e

    def _music_note(self, mid):
        e = self._index()["media"][str(int(mid))]
        if not e["music"]:
            return None
        s = int(round(e["seconds"]))
        return "Your sound will be cut or padded with silence to %d:%02d (the original's length)." % (s // 60, s % 60)

    def _state(self):
        ix = self._ix
        return {"version": VERSION, "title": TITLE, "game_ok": self._game_ok(), "ready": ix is not None,
                "pack": {k: self._pack.get(k, "") for k in ("name", "author", "version", "file")},
                "tabs": [{"key": t, "label": lab, "count": len(ix["tabs"][t]) if ix else 0}
                         for t, lab, _ in sounds.TABS],
                "replaced": len(self._pack["items"]), "dirty": self._dirty(), "busy": self._busy}

    def _game_ok(self):
        return bool(self._game) and os.path.isdir(os.path.join(self._game, "D3D12", "assets"))

    # ---------- page calls ----------
    def state(self):
        return self._call(self._state)

    def start(self):
        """Read the game's sounds (job; 'index' event). The first time takes a few seconds."""
        if self._ix is not None:
            return {"ok": True}
        try:
            self._assets()
        except ModError as e:
            return {"error": str(e)}

        def run(say):
            say("Reading the game's sounds...")
            self._load_index()
            self._emit("index", {"done": True, "msg": "%d sounds" % len(self._ix["media"])})
            if self._open_at_start:
                p, self._open_at_start = self._open_at_start, None
                self._open(p)
                self._emit("opened", self._state())
        return self._start_job("Read the game's sounds", run)

    def pick_game(self, drop=False):
        def go():
            ask = self._ask_drop(drop, "picking another game folder")
            if ask:
                return ask
            import webview
            r = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not p:
                return None
            if not os.path.isdir(os.path.join(p, "D3D12", "assets")):
                raise ModError("That folder has no D3D12\\assets inside. Pick the game's main folder.")
            self._game, self._ix = os.path.normpath(p), None
            self._reset_pack()
            return self._state()
        return self._call(go)

    def groups(self, tab, page=0):
        return self._call(lambda: sounds.groups_page(self._index(), tab, int(page)))

    def sounds(self, group_key, page=0):
        def go():
            p = sounds.sounds_page(self._index(), group_key, int(page), ww_dir=self._ww())
            self._rows(p["sounds"])
            return p
        return self._call(go)

    def search(self, text):
        def go():
            r = sounds.search(self._index(), text)
            self._rows(r["sounds"])
            return r
        return self._call(go)

    def only_mine(self):
        return self._call(lambda: {"sounds": [self._row(m) for m in sorted(self._pack["items"])], "more": False})

    def play_original(self, media_id):
        def go():
            p = sounds.preview_wav(self._index(), int(media_id), self._assets(), os.path.join(self._home, "sounds"))
            return sounds.wav_data_url(p)
        return self._call(go)

    def play_mine(self, media_id):
        def go():
            p = self._pack["items"].get(int(media_id))
            if not p:
                raise ModError("This sound isn't replaced in your pack.")
            return sounds.wav_data_url(p)
        return self._call(go)

    def replace(self, media_id, path=None):
        """Replace one sound with the player's WAV (converted into the pack's work folder now, so a bad file is
        reported at once). -> the sound's row (+ "note" for music)."""
        def go():
            mid = int(media_id)
            self._check_replaceable(mid)
            p = path or self._pick(WAV_TYPES)
            if not p:
                return None
            dst = os.path.join(self._workdir(), "%d.wav" % mid)
            sounds.to_pack_wav(p, dst + ".new")
            os.replace(dst + ".new", dst)
            self._pack["items"][mid] = dst
            self._changed = True
            row = self._row(mid)
            note = self._music_note(mid)
            if note:
                row["note"] = note
            return row
        return self._call(go)

    def replace_group(self, group_key, path=None):
        """One WAV into every sound of a group (sounds that can't be replaced are skipped and listed)."""
        def go():
            ids = self._index()["groups"][group_key]["media"]
            p = path or self._pick(WAV_TYPES)
            if not p:
                return None
            one = os.path.join(self._workdir(), "_group.wav")
            sounds.to_pack_wav(p, one)
            done, skipped = 0, []
            for mid in ids:
                try:
                    self._check_replaceable(mid)
                except ModError as e:
                    skipped.append("%d: %s" % (mid, e))
                    continue
                dst = os.path.join(self._work, "%d.wav" % mid)
                shutil.copyfile(one, dst)
                self._pack["items"][int(mid)] = dst
                self._changed = True
                done += 1
            os.remove(one)
            return {"replaced": done, "skipped": skipped}
        return self._call(go)

    def undo(self, media_id):
        def go():
            if self._pack["items"].pop(int(media_id), None):
                self._changed = True
            return self._row(int(media_id))
        return self._call(go)

    def set_info(self, name, author):
        self._pack["name"], self._pack["author"] = str(name or "").strip(), str(author or "").strip()
        return {"ok": True}

    def new_pack(self, drop=False):
        def go():
            ask = self._ask_drop(drop, "starting a new pack")
            if ask:
                return ask
            self._reset_pack()
            return self._state()
        return self._call(go)

    def _open(self, path):
        try:
            pk = soundpack.read_pack(path)
        except ModError as e:
            raise ModError(f"Can't open that pack: {e}") from None
        self._pack = pk
        self._work = os.path.dirname(next(iter(pk["items"].values()))) if pk["items"] else self._work
        self._clean, self._changed = dict(pk["items"]), False

    def open_pack(self, path=None, drop=False):
        """Open a sound pack .zip from the pack folder to edit it. Without a path a file dialog asks."""
        def go():
            ask = self._ask_drop(drop, "opening another pack")
            if ask:
                return ask
            p = path
            if not p:
                import webview
                r = self._window.create_file_dialog(webview.OPEN_DIALOG, directory=packs.default_dir(),
                                                    file_types=("Sound pack (*.zip)",))
                p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not p:
                return None
            self._open(p)
            return self._state()
        return self._call(go)

    def list_local_packs(self):
        def go():
            rows = packs.scan()
            return {"folder": packs.default_dir(),
                    "packs": [{"file": r["file"], "id": r["id"], "name": r["name"], "author": r["author"],
                               "version": r["version"], "description": r["description"]}
                              for r in rows if r["ok"] and r["kind"] == "sound"]}
        return self._call(go)

    def save(self):
        """Save the pack into the pack folder (zip). -> {"name", "zip", "version"}."""
        def go():
            if not self._pack.get("name"):
                self._pack["name"] = "My sound pack"
            self._saving = True
            try:
                soundpack.save_pack(self._pack, self._index())
            finally:
                self._saving = False
            # the saved WAVs now live in the pack; keep editing from its work copy
            pk = soundpack.read_pack(self._pack["file"])
            self._pack, self._clean, self._changed = pk, dict(pk["items"]), False
            if pk["items"]:
                self._work = os.path.dirname(next(iter(pk["items"].values())))
            return {"name": pk["name"], "zip": pk["file"], "version": pk["version"]}
        return self._call(go)

    # ---------- closing ----------
    def close_request(self):
        """Closing the window: 'busy' (a save is writing: wait), 'ask_unsaved' or 'close'."""
        if self._saving:
            return {"ok": "busy"}
        if self._dirty():
            return {"ok": "ask_unsaved"}
        self._drop_tmp()
        return {"ok": "close"}

    def close_answer(self, choice):
        """The page's answer to 'ask_unsaved': 'close' closes, anything else stays."""
        if choice == "close":
            self._drop_tmp()
            self._destroy()
        return {"ok": True}
