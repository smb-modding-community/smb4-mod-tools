"""The SMB4 Mod Manager window's API (2.0): every button of the page (tools/ui/mm.html) as a method here.

The page calls `pywebview.api.<method>(...)` and gets {"ok": value} or {"error": text} back (smb4.uiapi.Bridge).
All rules live here and in smb4.modmgr, so they are tested in Python; the page only draws state() and calls these.
The window itself: smb4mm_gui.py.
"""
import base64
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import addonop, modmgr, selfupdate, teamlook  # noqa: E402
from smb4.modmgr import FILTER_OF, Manager, ModError, is_pack, is_sound_pack, load_mod, mod_category, mod_parks  # noqa: E402
from smb4.uiapi import Bridge  # noqa: E402

VERSION = "2.17.0"
TITLE = f"SMB4 Mod Manager {VERSION}"
STEAM_URL = f"steam://run/{modmgr.APPID}"
LOOK_FILES = (f"SMB4 team look (*{teamlook.EXT})",)
FILTERS = ("All", "Stadiums", "Uniforms & Logos", "Gameplay", "Packs")
NOT_FOUND = "Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder."


# ---------- helpers shared with the old window and --restore ----------
def settings_path(home):
    return os.path.join(home, "settings.json")


def load_settings(home):
    """The window's settings.json ({'game': ..., 'check_updates': ...}); {} when missing or broken."""
    try:
        s = json.load(open(settings_path(home)))
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(home, **changes):
    s = load_settings(home)
    s.update(changes)
    json.dump(s, open(settings_path(home), "w"), indent=1)


def default_home():
    """The shared state folder (modmgr.state_home: same one as the command line and the Logo Tool)."""
    return modmgr.state_home(say=None)


def installed(mm):
    """Files smb4mm wrote that are still in place, plus non-game items next to the exe."""
    return [r for r, s in mm.status() if s in ("modded", "added")], mm.extras()


def restore_shortcut_cmd():
    """(target, arguments) for a desktop shortcut that restores without opening the window."""
    if getattr(sys, "frozen", False):
        return sys.executable, "--restore"
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    gui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "smb4mm_gui.py")
    return (pyw if os.path.isfile(pyw) else sys.executable), f'-I "{gui}" --restore'


TOOL_APPS = {"SMB4TextureTool": "smb4texture_app", "SMB4LogoTool": "smb4logo_app", "SMB4SoundTool": "smb4sound_app"}   # windows of this program


def load_game_dir(home):
    """The game folder from settings.json, else found on this PC; None when neither has D3D12\\assets."""
    g = load_settings(home).get("game")
    if g and os.path.isdir(os.path.join(g, "D3D12", "assets")):
        return g
    g, _ = modmgr.find_game()
    return g


def make_manager(home, game, on_log=None):
    if not game or not os.path.isdir(os.path.join(game, "D3D12", "assets")):
        raise ModError(NOT_FOUND)
    acf = os.path.normpath(os.path.join(game, "..", "..", f"appmanifest_{modmgr.APPID}.acf"))
    return Manager(home=home, assets=os.path.join(game, "D3D12", "assets"), manifest=acf, on_log=on_log)


def status_of(mm):
    """(banner, text, pending) for the top bar: banner 'looks' (green), 'offline' (red) or 'original' (grey);
    pending = Apply has something to do (list changed, the game replaced modded files, or an outdated online verdict)."""
    en, applied = mm.state["enabled"], mm.state.get("applied", [])
    st = mm.status()
    changed = [r for r, s in st if s != "original"]
    build = mm.build_id()
    pending = en != applied
    if any(s in ("CHANGED BY GAME", "MISSING", "missing") for _, s in st):
        pending = True
        text = f"Game build {build}: the game updated some modded files. Click Apply to put them back."
    elif en == applied and any(s == addonop.OUTDATED for _, s in st):
        text = (f"Game build {build}: the game was updated and Uniform stains no longer fit it. Get a newer version of that mod, "
                "or turn it off and click Apply.")
    elif en != applied and not applied:
        text = f"Game build {build}: original game files. Mods turned on here are installed when you click Apply."
    elif en != applied:
        text = f"Game build {build}: Your list changed since the last install. Click Apply."
    elif mm.looks_outdated():
        pending = True
        text = f"Game build {build}: the installed mods now count as looks-only. Click Apply to update."
    elif applied and changed:
        text = f"Game build {build}: {len(applied)} mod(s) installed."
    else:
        text = f"Game build {build}: original game files (no mods installed)."
    files, _ = installed(mm)
    banner = mm.online_state()
    if banner == "original" and files:       # files changed that the applied list doesn't explain
        banner = "offline"
    return banner, text, pending


def restore_only():
    """--restore: put every original back with no main window; report in a message box."""
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    try:
        home = default_home()
        g = load_game_dir(home)
        if not g:
            raise ModError("Super Mega Baseball 4 was not found. Open SMB4 Mod Manager and pick the game folder.")
        mm = make_manager(home, g, on_log=print)
        zipped = mm.restore()
        files, extra = installed(mm)
        if files:
            raise ModError("Some files are still not original:\n" + "\n".join(files[:10]))
        msg = "Done: every original game file is back. Safe to play online."
        if not zipped:
            msg += "\n\nNo backup of your saves was made this time. Restore doesn't touch them."
        if extra:
            msg += f"\n\nBut first remove this from the game folder (not a game file): {', '.join(extra)}"
        messagebox.showinfo(TITLE, msg)
        return 0
    except Exception as e:  # noqa: BLE001  (ModError included: always tell the player)
        messagebox.showerror(TITLE, f"Restore failed: {e}")
        return 1
    finally:
        root.destroy()


def _thumb_url(data, size=48):
    """A small PNG data: URL of a pack's preview bytes, or None."""
    if not data:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im.thumbnail((size, size))
        out = io.BytesIO()
        im.save(out, "PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:  # noqa: BLE001  (a broken preview only loses its picture)
        return None


# A mod.json that can't be used raises more than ModError: not UTF-8 (ValueError), wrong shapes (AttributeError,
# TypeError, KeyError), unreadable (OSError). The window shows such a mod as one error row and carries on.
LOAD_ERRORS = (ModError, ValueError, AttributeError, TypeError, KeyError, OSError)


class MmApi(Bridge):
    def __init__(self, home=None, game="find"):
        super().__init__(TITLE)
        self._home = home or default_home()
        os.makedirs(self._home, exist_ok=True)
        self._game = load_game_dir(self._home) if game == "find" else game
        self._job_mm = None
        self._closing_ok = False
        self._close_after_job = False
        self._park_names = {}
        self._stamp = self._lib_stamp()
        self._release = None                       # the newer Latest release update_check() found
        self._exe = sys.executable if getattr(sys, "frozen", False) else None   # None: source run, banner only

    # ---------- internals ----------
    def _manager(self, on_log=None):
        return make_manager(self._home, self._game, on_log=on_log)

    def _lib_stamp(self):
        st = os.path.join(self._home, "state.json")
        try:
            return os.path.getmtime(st), os.path.getsize(st), len(os.listdir(os.path.join(self._home, "mods")))
        except OSError:
            return None

    def _names(self, mm):
        if mm.assets not in self._park_names:
            try:
                from smb4 import texturetool
                self._park_names[mm.assets] = texturetool.park_names(mm.assets)
            except Exception:  # noqa: BLE001  (names are cosmetic: fall back to the ids)
                self._park_names[mm.assets] = {}
        return self._park_names[mm.assets]

    def _job(self, what, fn, on_done=None):
        def run(say):
            self._job_mm = mm = self._manager(on_log=say)
            try:
                fn(mm, say)
            finally:
                self._job_mm = None

        def done(kind):
            if on_done:
                on_done(kind)
            if kind in (self._close_after_job or ()):
                self._destroy()
            self._close_after_job = False
        return self._start_job(what, run, on_done=done)

    def _dialog(self, kind, title="", types=(), name=""):
        """A native file/folder dialog of the window; a path or None. name: the suggested file name (save)."""
        import webview
        k = {"open": webview.OPEN_DIALOG, "folder": webview.FOLDER_DIALOG, "save": webview.SAVE_DIALOG}[kind]
        r = self._window.create_file_dialog(k, allow_multiple=False, save_filename=name, file_types=tuple(types))
        return (r[0] if isinstance(r, (list, tuple)) else r) if r else None

    def _destroy(self):
        self._closing_ok = True
        if self._window is not None:
            self._window.destroy()

    def _enabled_order(self, mm, ids):
        """Enabled list in the page's order: mods first, then texture packs, never mixed."""
        en = mm.state["enabled"]
        order = [m for m in ids if m in en] + [m for m in en if m not in ids]
        return [m for m in order if not mm.is_texture_pack_id(m)] + [m for m in order if mm.is_texture_pack_id(m)]

    # ---------- what the page shows ----------
    def state(self):
        return self._call(self._state)

    def _state(self):
        base = {"version": VERSION, "title": TITLE, "game": None, "build": "", "profile": "", "profiles": [],
                "banner": "original", "status": NOT_FOUND, "pending": False, "extras": [], "rows": [],
                "counts": {f: 0 for f in FILTERS}, "busy": self._busy,
                "check_updates": load_settings(self._home).get("check_updates", True)}
        try:
            mm = self._manager()
        except ModError:
            return base
        names = self._names(mm)
        en = mm.state["enabled"]
        build = mm.build_id()
        rows, lib = [], {}
        for mid in sorted(os.listdir(os.path.join(self._home, "mods"))):
            d = mm.mod_dir(mid)
            if not os.path.isdir(d) or mid.startswith("_"):
                continue
            try:
                lib[mid] = load_mod(d)
            except LOAD_ERRORS as e:
                lib[mid] = ModError(str(e))
        over = {}
        if en and all(isinstance(lib.get(m), dict) for m in en):   # a broken mod that is on: plan() can't run
            try:
                over = mm.overlaps()
            except LOAD_ERRORS:
                over = {}
        title = lambda mid: str(lib[mid]["name"] if isinstance(lib[mid], dict) else mid).lower()
        for mid in en + sorted((m for m in lib if m not in en), key=title):
            m = lib.get(mid)
            if m is None:
                continue
            if not isinstance(m, ModError):
                try:
                    rows.append(self._row(mm, mid, m, lib, over, build, names, en))
                    continue
                except LOAD_ERRORS as e:
                    m = ModError(str(e))
            if isinstance(m, ModError):
                rows.append({"id": mid, "name": mid, "version": "", "author": "", "description": "", "category":
                             "Other", "filter": "Gameplay", "on": mid in en, "order": en.index(mid) + 1 if mid in en
                             else None, "changes": 0, "parks": [], "pack": False, "overlaps": [],
                             "compat": {"level": "error", "text": f"Can't load: {m}"}})
                continue
        counts = {f: sum(1 for r in rows if f == "All" or r["filter"] == f) for f in FILTERS}
        banner, text, pending = status_of(mm)
        return dict(base, game=self._game, build=build, profile=mm.active_profile(), profiles=mm.profiles(),
                    banner=banner, status=text, pending=pending, extras=mm.extras(), rows=rows, counts=counts)

    def _row(self, mm, mid, m, lib, over, build, names, en):
        """One list row for a mod that loaded."""
        pack = mm.is_texture_pack_id(mid)
        cat = mod_category(m, texture_pack=pack)
        ov = [{"with": lib[o]["name"] if isinstance(lib.get(o), dict) else o, "what": w}
              for o, w in over.get(mid, [])]
        mb = m.get("game_build")
        if ov:
            compat = {"level": "warn", "text": "Overlaps " + ", ".join(dict.fromkeys(o["with"] for o in ov))}
        elif mb and build != "unknown" and mb != build:
            compat = {"level": "warn", "text": f"Made for build {mb}"}
        else:
            compat = {"level": "ok", "text": f"Compatible (Build {build})" if mb else "Compatible"}
        return {"id": mid, "name": m["name"], "version": m["version"], "author": m.get("author", ""),
                "description": m.get("description", ""), "category": cat, "filter": FILTER_OF[cat],
                "on": mid in en, "order": en.index(mid) + 1 if mid in en else None,
                "changes": len(m["ops"]), "parks": [names.get(p, p) for p in mod_parks(m)], "pack": pack,
                "overlaps": ov, "compat": compat, "look": teamlook.is_look(m)}

    def stamp_changed(self):
        """True once after another program (Logo Tool, Texture Tool, smb4mm) changed the library or profiles."""
        s = self._lib_stamp()
        changed, self._stamp = s != self._stamp, s
        return {"ok": changed and not self._busy}

    # ---------- the list ----------
    def _edit(self, fn):
        def go():
            mm = self._manager()
            fn(mm)
            mm.save()
            self._stamp = self._lib_stamp()
            return True
        return self._call(go)

    def toggle(self, mid):
        return self._edit(lambda mm: (mm.disable if mid in mm.state["enabled"] else mm.enable)(mid))

    def enable_all(self):
        def go(mm):
            for mid in sorted(os.listdir(os.path.join(self._home, "mods"))):
                try:
                    load_mod(mm.mod_dir(mid))
                except LOAD_ERRORS:
                    continue
                mm.enable(mid)
        return self._edit(go)

    def disable_all(self):
        return self._edit(lambda mm: mm.state["enabled"].clear())

    def reorder(self, ids):
        return self._edit(lambda mm: mm.state["enabled"].__setitem__(slice(None), self._enabled_order(mm, list(ids))))

    def move(self, mid, delta):
        def go(mm):
            en = mm.state["enabled"]
            if mid not in en:
                return
            i = en.index(mid)
            j = max(0, min(len(en) - 1, i + int(delta)))
            if mm.is_texture_pack_id(en[j]) != mm.is_texture_pack_id(mid):    # mods and packs never cross
                return
            en[i], en[j] = en[j], en[i]
        return self._edit(go)

    def add_zip(self):
        p = self._dialog("open", types=("Mod package (*.zip)",))
        return self._call(lambda: p and self._manager().add(p))

    def add_folder(self):
        p = self._dialog("folder")
        return self._call(lambda: p and self._manager().add(p))

    def remove(self, mid):
        return self._call(lambda: self._manager().remove(mid))

    def pick_game(self):
        p = self._dialog("folder")
        if not p:
            return {"ok": False}
        if not os.path.isdir(os.path.join(p, "D3D12", "assets")):
            return {"error": "That folder has no D3D12\\assets inside. Pick the game's main folder."}
        self._game = os.path.normpath(p)
        save_settings(self._home, game=self._game)
        return {"ok": True}

    # ---------- team looks: gear another player sent, or mine to send (smb4/teamlook.py) ----------
    def looks_list(self):
        def go():
            mm = self._manager()
            return {"mine": teamlook.mine(mm), "theirs": teamlook.looks(mm)}
        return self._call(go)

    def looks_export(self, team):
        p = self._dialog("save", types=LOOK_FILES, name=str(team) + teamlook.EXT)
        return self._call(lambda: teamlook.export(self._manager(), team, p) if p else None)

    def looks_add(self):
        p = self._dialog("open", types=LOOK_FILES)

        def go():
            if not p:
                return None
            r = teamlook.install(self._manager(), p)
            self._stamp = self._lib_stamp()
            return dict(r, clash=" ".join(r["notes"]) or None)
        return self._call(go)

    # ---------- profiles ----------
    def profile_use(self, name):
        return self._job(f"Switch to {name}", lambda mm, say: mm.switch_profile(name))

    def profile_new(self, name, copy=True):
        return self._call(lambda: self._manager().new_profile(
            name, copy_from=self._manager().active_profile() if copy else None))

    def profile_rename(self, old, new):
        return self._call(lambda: self._manager().rename_profile(old, new))

    def profile_delete(self, name):
        return self._call(lambda: self._manager().delete_profile(name))

    # ---------- install / restore ----------
    def apply(self, launch=False):
        def after(kind):
            if launch and kind == "done":
                os.startfile(STEAM_URL)
        try:
            self._manager()
        except ModError as e:
            return {"error": str(e)}
        return self._job("Apply changes" + (" and launch" if launch else ""), lambda mm, say: mm.apply(), after)

    def restore(self):
        try:
            self._manager()
        except ModError as e:
            return {"error": str(e)}
        return self._job("Restore originals", lambda mm, say: mm.restore())

    def cancel(self):
        mm = self._job_mm
        if not self._busy or mm is None:
            return {"ok": False}
        if not mm.request_cancel():
            self._emit("log", "Already writing game files: it can't stop halfway safely. Wait a moment, then "
                              "'Restore Originals' if you don't want these mods.")
            return {"ok": False}
        self._emit("log", "Cancelling... (your game is put back as it was before)" if mm.changing() else
                   "Cancelling... (stops before anything is written to the game)")
        return {"ok": True}

    def check(self):
        """Check Compatibility: overlaps, mods that can't load, mods made for another game build."""
        def go():
            mm = self._manager()
            build = mm.build_id()
            lib, issues = {}, []
            for mid in mm.state["enabled"]:
                try:
                    lib[mid] = load_mod(mm.mod_dir(mid))
                except LOAD_ERRORS as e:
                    issues.append({"mod": mid, "level": "error", "text": f"can't load: {e}"})
            name = lambda m: lib[m]["name"] if m in lib else m
            for mid, m in lib.items():
                mb = m.get("game_build")
                if mb and build != "unknown" and mb != build:
                    issues.append({"mod": name(mid), "level": "warn", "text": f"made for game build {mb}, the game "
                                   f"is {build} (usually fine: mods name what they change)"})
            if not issues or all(i["level"] != "error" for i in issues):
                for mid, ov in mm.overlaps().items():
                    for o, what in ov:
                        issues.append({"mod": name(mid), "level": "warn", "text": f"changes {what}, like "
                                       f"{name(o)} (the lower one in the list wins)"})
            return {"issues": issues, "checked": len(mm.state["enabled"])}
        return self._call(go)

    def make_shortcut(self):
        def go():
            target, args = restore_shortcut_cmd()
            lnk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop", "Restore SMB4 originals.lnk")
            ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:TGT; "
                  "$s.Arguments=$env:ARGS; $s.IconLocation=$env:TGT; $s.Description='Put every original Super Mega "
                  "Baseball 4 file back (before online play)'; $s.Save()")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                               env=dict(os.environ, LNK=lnk, TGT=target, ARGS=args), capture_output=True, text=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode or not os.path.isfile(lnk):
                raise ModError(f"Could not create the shortcut: {r.stderr.strip()[:300]}")
            return lnk
        return self._call(go)

    def open_tool(self, name, args=()):
        """The Texture, Logo or Sound Tool as one more window of this program (one exe has them all)."""
        def go():
            if name not in TOOL_APPS:
                raise ModError(f"Unknown tool: {name}")
            importlib.import_module(TOOL_APPS[name]).open_window(list(args))
            return True
        return self._call(go)

    # ---------- released mods (catalog) ----------
    def catalog_list(self):
        def go():
            from smb4 import catalog
            try:
                cat = catalog.load(catalog.location())
            except catalog.CatalogError as e:
                raise ModError(f"Couldn't load the mod list: {e}") from None
            try:
                lib = self._manager().library()
            except ModError:
                lib = {}
            return [{"id": e["id"], "name": e.get("name", e["id"]), "version": e.get("version", ""),
                     "author": e.get("author", ""), "description": e.get("description", ""),
                     "needs": e.get("needs", ""), "page": bool(e.get("page")),
                     "kind": "mod" if e.get("kind") == "mod" else "add-on (by hand)",
                     "have": {"installed": "yes", "update": "update ready"}.get(catalog.state_of(e, lib), "")}
                    for e in catalog.entries(cat)]
        return self._call(go)

    def catalog_get(self, mid):
        from smb4 import catalog
        src = catalog.location()
        try:
            e = catalog.find(catalog.load(src), mid)
        except catalog.CatalogError as ex:
            return {"error": f"Couldn't load the mod list: {ex}"}
        if not e or e.get("kind") != "mod":
            return {"error": "That one is not a mod the manager can add: open its guide instead."}
        return self._job(f"Get {mid}", lambda mm, say: catalog.get(mm, e, src, say=say))

    def catalog_page(self, mid):
        def go():
            from smb4 import catalog
            e = catalog.find(catalog.load(catalog.location()), mid)
            if e and e.get("page"):
                webbrowser.open(f"https://github.com/{catalog.REPO}/blob/main/{e['page']}")
            return True
        return self._call(go)

    # ---------- texture packs (the pack folder) ----------
    def packs_list(self):
        def go():
            from smb4 import packs
            mm = self._manager()
            scanned = packs.scan()
            ok = {r["id"]: r for r in scanned if r["ok"]}
            lib = mm.library()

            def row(mid, r):
                if r:
                    return {"id": mid, "name": r["name"], "author": r["author"], "description": r["description"],
                            "preview": _thumb_url(r["preview"]), "file": True, "kind": r["kind"]}
                m = lib.get(mid, {})
                return {"id": mid, "name": m.get("name", mid), "author": "", "preview": None,
                        "kind": "sound" if isinstance(m, dict) and m.get("ops") and is_sound_pack(m) else "texture",
                        "description": "File missing from the pack folder (the copy in the mod manager is used)",
                        "file": False}
            on = mm.texture_packs()
            return {"folder": packs.default_dir(), "on": [row(m, ok.get(m)) for m in on],
                    "avail": [row(m, r) for m, r in sorted(ok.items(), key=lambda kv: kv[1]["name"].lower())
                              if m not in on],
                    "skipped": [f"{os.path.basename(r['file'])} ({r['why']})" for r in scanned if not r["ok"]]}
        return self._call(go)

    def packs_set(self, ids):
        def go():
            mm = self._manager()
            before = mm.texture_packs()
            mm.set_texture_packs(list(ids))
            self._stamp = self._lib_stamp()
            return mm.texture_packs() != before
        return self._call(go)

    def packs_add_zip(self, path=None, replace=False):
        """Copy a pack .zip into the pack folder. {"ok": "exists"} when a file of that name is there and replace
        is False: the page asks, then calls again with the same path and replace=True."""
        def go():
            from smb4 import packs
            p = path or self._dialog("open", types=("Texture pack (*.zip)",))
            if not p:
                return None
            try:
                m = packs.load_source(p)[0]
            except ModError as e:
                raise ModError(f"That file is not a pack: {e}") from None
            if not is_pack(m):
                raise ModError(f"'{m['name']}' is not a texture or sound pack: it changes more. Use "
                               "'Add Mod (.zip)...' for it.")
            dst = os.path.join(packs.default_dir(), os.path.basename(p))
            if os.path.normcase(os.path.abspath(p)) != os.path.normcase(os.path.abspath(dst)):
                if os.path.exists(dst) and not replace:
                    return {"exists": os.path.basename(p), "path": p}
                shutil.copy2(p, dst)
            return True
        return self._call(go)

    def packs_open_folder(self):
        def go():
            from smb4 import packs
            os.startfile(packs.default_dir())
            return True
        return self._call(go)

    def packs_edit(self, mid):
        def go():
            from smb4 import packs
            r = next((r for r in packs.scan() if r["ok"] and r["id"] == mid), None)
            if not r or not os.path.isfile(r["file"]):
                raise ModError("That pack's file is not in the pack folder.")
            return r["file"], r["kind"]
        r = self._call(go)
        if "error" in r:
            return r
        tool = "SMB4SoundTool" if r["ok"][1] == "sound" else "SMB4TextureTool"
        return self.open_tool(tool, ["--open", r["ok"][0]])

    def pack_move_offer(self):
        """Once: names of Texture Tool packs made before the pack folder existed (None = nothing to ask)."""
        def go():
            from smb4 import packs
            try:
                mm = self._manager()
            except ModError:            # no game folder: nothing to offer (the header already says NOT FOUND)
                return None
            if mm.state.get("packs_migration_asked"):
                return None
            c = packs.migration_candidates(mm)
            return {"folder": packs.default_dir(), "names": [x["name"] for x in c]} if c else None
        return self._call(go)

    def pack_move_accept(self, yes):
        def go():
            from smb4 import packs
            mm = self._manager()
            packs.migrate(mm, packs.migration_candidates(mm) if yes else [])
            return True
        return self._call(go)

    # ---------- updates (Latest release of the public repo) ----------
    def update_check(self):
        """None, or {'version', 'can_install'} when the Latest release is newer. pywebview runs each call on its own
        thread, so the window never waits for this; offline or rate-limited is simply None."""
        def go():
            if not load_settings(self._home).get("check_updates", True):
                return None
            rel = selfupdate.latest()
            if not selfupdate.newer(rel, VERSION):
                return None
            self._release = rel
            return {"version": rel["version"], "can_install": self._exe is not None}
        return self._call(go)

    def update_setting(self, on):
        return self._call(lambda: save_settings(self._home, check_updates=bool(on)))

    def update_notes(self):
        return self._call(lambda: bool(self._release) and webbrowser.open(self._release["page"]))

    def update_install(self):
        """Download, check the sha256, swap the exe, restart. 'page' when the exe folder is read-only (the release
        page opens instead)."""
        rel, exe = self._release, self._exe
        if not rel:
            return {"error": "No update was found."}
        if exe is None:
            return {"error": "This copy runs from source: get the new version from the release page."}
        if self._busy:
            return {"error": "Still working on the last step - wait until it says done."}
        if self._other_windows():
            return {"error": "Close the Texture Tool and Logo Tool windows first (so nothing unsaved is lost)."}
        if not selfupdate.writable(os.path.dirname(exe)):
            webbrowser.open(rel["page"])
            return {"ok": "page"}

        def run(say):
            tmp = tempfile.mkdtemp(prefix="smb4mm-update-")
            try:
                say(f"Downloading SMB4 Mod Manager {rel['version']}...")
                new = selfupdate.download(rel, tmp)
                say("Checksum OK. Replacing the program...")
                selfupdate.swap(new, exe)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        def done(kind):
            if kind == "done":
                self._restart(exe)
        return self._start_job(f"Update to {rel['version']}", run, on_done=done)

    def _other_windows(self):
        try:
            import webview
            return len(webview.windows) > 1
        except ImportError:
            return False

    def _restart(self, exe):
        # a fresh one-file program, not one that reuses this process's unpacked files (PyInstaller 6.9+)
        subprocess.Popen([exe], env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"), close_fds=True)
        self._destroy()

    # ---------- closing ----------
    def close_request(self):
        """What closing needs: 'close', 'ask_restore' (offline mods installed), 'warn_extras' (a non-game file next
        to the exe), 'busy_writing' (wait) or 'ask_cancel' (a job that hasn't written yet)."""
        if self._busy:
            mm = self._job_mm
            return {"ok": "busy_writing" if mm is None or mm.writing else "ask_cancel"}
        try:
            mm = self._manager()
            files, extra = installed(mm)
            state = mm.online_state()
        except ModError:
            files, extra, state = [], [], "original"
        if files and state != "looks":
            return {"ok": "ask_restore"}
        if extra:
            return {"ok": "warn_extras"}
        return {"ok": "close"}

    def close_answer(self, choice):
        """The page's answer: 'restore' (restore, then close), 'cancel' (stop the job, then close), 'close', 'stay'."""
        if choice in ("restore", "cancel"):
            self._close_after_job = ("done",) if choice == "restore" else ("done", "cancelled")
            r = self.restore() if choice == "restore" else self.cancel()
            if "error" in r or r.get("ok") is False:
                self._close_after_job = False
            return r
        if choice == "close":
            self._destroy()
        return {"ok": True}
