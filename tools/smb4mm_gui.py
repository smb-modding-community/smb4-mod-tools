"""SMB4 Mod Manager: a small window over smb4mm (tools/smb4/modmgr.py). Offline play only.

Run: python -I tools/smb4mm_gui.py      Build the exe: see tools/build_exe.ps1
     python -I tools/smb4mm_gui.py --restore   (or SMB4ModManager.exe --restore): put every original back, no window
"""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import modmgr  # noqa: E402
from smb4.modmgr import Manager, ModError  # noqa: E402

VERSION = "1.7.0"
TITLE = f"SMB4 Mod Manager {VERSION}"


def settings_path(home):
    return os.path.join(home, "settings.json")


def default_home():
    """The shared state folder (modmgr.state_home: same one as the command line and the Logo Tool)."""
    return modmgr.state_home(say=None)


def set_icon(root):
    try:
        from PIL import ImageTk
        from smb4.icon import draw
        root._icons = [ImageTk.PhotoImage(draw(n)) for n in (16, 32, 64)]
        root.iconphoto(True, *root._icons)
    except Exception:  # noqa: BLE001  (an icon is never worth failing over)
        pass


def installed(mm):
    """Files smb4mm wrote that are still in place, plus non-game items next to the exe."""
    return [r for r, s in mm.status() if s in ("modded", "added")], mm.extras()


def restore_shortcut_cmd():
    """(target, arguments) for a desktop shortcut that restores without opening the window."""
    if getattr(sys, "frozen", False):
        return sys.executable, "--restore"
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return (pyw if os.path.isfile(pyw) else sys.executable), f'-I "{os.path.abspath(__file__)}" --restore'


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.busy = False
        root.title(TITLE)
        root.geometry("900x620")
        root.minsize(760, 520)
        self.home = default_home()
        os.makedirs(self.home, exist_ok=True)
        self.game = self._load_game_dir()
        self._build_ui()
        self.refresh()
        root.after(100, self._pump)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._stamp = self._lib_stamp()
        root.bind("<FocusIn>", lambda e: self._maybe_refresh() if e.widget is root else None)

    def _lib_stamp(self):
        """Changes when another program (e.g. the SMB4 Logo Tool) adds or turns on a mod."""
        st = os.path.join(self.home, "state.json")
        try:
            return os.path.getmtime(st), len(os.listdir(os.path.join(self.home, "mods")))
        except OSError:
            return None

    def _maybe_refresh(self):
        s = self._lib_stamp()
        if s != self._stamp and not self.busy:
            self._stamp = s
            self.refresh()

    # ---------- setup ----------
    def _load_game_dir(self):
        try:
            g = json.load(open(settings_path(self.home))).get("game")
            if g and os.path.isdir(os.path.join(g, "D3D12", "assets")):
                return g
        except (OSError, ValueError):
            pass
        g, _ = modmgr.find_game()
        return g

    def _save_game_dir(self):
        json.dump({"game": self.game}, open(settings_path(self.home), "w"), indent=1)

    def manager(self):
        if not self.game:
            raise ModError("Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder.")
        acf = os.path.normpath(os.path.join(self.game, "..", "..", f"appmanifest_{modmgr.APPID}.acf"))
        return Manager(home=self.home, assets=os.path.join(self.game, "D3D12", "assets"), manifest=acf,
                       on_log=lambda m: self.q.put(("log", m)))

    def _build_ui(self):
        r = self.root
        pad = {"padx": 8, "pady": 4}
        top = ttk.Frame(r)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="Game folder:").pack(side="left")
        self.game_lbl = ttk.Label(top, text="", foreground="#555")
        self.game_lbl.pack(side="left", padx=6)
        ttk.Button(top, text="Change...", command=self.pick_game).pack(side="right")

        self.warn = tk.Label(r, text="", anchor="w", padx=8, pady=6, font=("Segoe UI", 10, "bold"))
        self.warn.pack(fill="x", padx=8)

        self.status = tk.StringVar()
        ttk.Label(r, textvariable=self.status, font=("Segoe UI", 10, "bold")).pack(anchor="w", **pad)

        mid = ttk.Frame(r)
        mid.pack(fill="both", expand=True, padx=8)
        cols = ("on", "order", "name", "version", "changes", "build")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="browse", height=10)
        for c, t, w, a in (("on", "On", 40, "center"), ("order", "#", 36, "center"), ("name", "Mod", 300, "w"),
                           ("version", "Version", 80, "w"), ("changes", "Changes", 80, "e"),
                           ("build", "Made for build", 110, "w")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=a, stretch=(c == "name"))
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.toggle())
        self.tree.bind("<space>", lambda e: self.toggle())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_desc())
        side = ttk.Frame(mid)
        side.pack(side="left", fill="y", padx=(8, 0))
        self.buttons = []
        for text, cmd in (("Get mods...", self.get_mods), (None, None), ("Turn on / off", self.toggle), ("Move up", lambda: self.move(-1)),
                          ("Move down", lambda: self.move(1)), (None, None), ("Add mod (.zip)...", self.add_zip),
                          ("Add mod folder...", self.add_folder), ("Remove mod", self.remove)):
            if text is None:
                ttk.Separator(side).pack(fill="x", pady=6)
                continue
            b = ttk.Button(side, text=text, command=cmd, width=18)
            b.pack(fill="x", pady=2)
            self.buttons.append(b)

        self.desc = tk.StringVar()
        ttk.Label(r, textvariable=self.desc, wraplength=860, foreground="#333").pack(anchor="w", **pad)

        bot = ttk.Frame(r)
        bot.pack(fill="x", **pad)
        self.apply_btn = ttk.Button(bot, text="Apply changes", command=self.apply)
        self.apply_btn.pack(side="left")
        self.restore_btn = ttk.Button(bot, text="Restore originals", command=self.restore)
        self.restore_btn.pack(side="left", padx=6)
        self.shortcut_btn = ttk.Button(bot, text="Restore shortcut on desktop", command=self.make_shortcut)
        self.shortcut_btn.pack(side="left")
        self.buttons += [self.apply_btn, self.restore_btn, self.shortcut_btn]
        ttk.Label(bot, text="Later mods in the list win when two change the same thing.", foreground="#777").pack(side="right")

        self.logbox = tk.Text(r, height=8, state="disabled", wrap="word", bg="#f7f7f7", relief="flat")
        self.logbox.pack(fill="both", padx=8, pady=(0, 8))

    # ---------- view ----------
    def log(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def refresh(self):
        keep = self.tree.selection()
        self._refresh()
        if keep and self.tree.exists(keep[0]):
            self.tree.selection_set(keep[0])

    def _refresh(self):
        self.game_lbl.configure(text=self.game or "NOT FOUND - click Change...")
        self.tree.delete(*self.tree.get_children())
        self._banner(False)
        try:
            mm = self.manager()
        except ModError as e:
            self.status.set(str(e))
            return
        self.lib = mm.library()
        en = mm.state["enabled"]
        for mid in en + sorted(m for m in self.lib if m not in en):
            m = self.lib.get(mid)
            if not m:
                continue
            self.tree.insert("", "end", iid=mid, values=(
                "✔" if mid in en else "", en.index(mid) + 1 if mid in en else "", m["name"], m["version"],
                len(m["ops"]), m.get("game_build", "")))
        applied = mm.state.get("applied", [])
        changed = [r for r, s in mm.status() if s not in ("original",)]
        build = mm.build_id()
        if any(s in ("CHANGED BY GAME", "MISSING", "missing") for _, s in mm.status()):
            self.status.set(f"Game build {build}: the game updated some modded files - click 'Apply changes' to re-apply.")
        elif en != applied and not applied:
            self.status.set(f"Game build {build}: original game files. Mods turned on here are installed when you click 'Apply changes'.")
        elif en != applied:
            self.status.set(f"Game build {build}: your list changed since the last install - click 'Apply changes'.")
        elif applied and changed:
            self.status.set(f"Game build {build}: {len(applied)} mod(s) installed.")
        else:
            self.status.set(f"Game build {build}: original game files (no mods installed).")
        files, extra = installed(mm)
        self._banner(bool(files or extra))
        if extra:
            self.status.set(f"WARNING: not a game file next to the exe: {', '.join(extra)} (runtime add-on?) - remove "
                            f"it before online play. " + self.status.get())

    def _banner(self, modded):
        if modded:
            self.warn.configure(text="MODS ARE INSTALLED: play offline only. Click 'Restore originals' before any "
                                     "online or ranked game.", bg="#c62828", fg="white")
        else:
            self.warn.configure(text="Game files are original. Mods are for offline play only: restore before going "
                                     "online.", bg="#fff4d6", fg="#6b4b00")

    def show_desc(self):
        sel = self.tree.selection()
        m = self.lib.get(sel[0]) if sel else None
        self.desc.set(f"{m['name']} {m['version']} by {m.get('author', '?')}: {m.get('description', '')}" if m else "")

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(TITLE, "Pick a mod in the list first.")
        return sel[0] if sel else None

    # ---------- actions ----------
    def guarded(self, fn):
        try:
            fn()
        except ModError as e:
            messagebox.showerror(TITLE, str(e))
        self.refresh()

    def toggle(self):
        mid = self.selected()
        if not mid:
            return
        def go():
            mm = self.manager()
            (mm.disable if mid in mm.state["enabled"] else mm.enable)(mid)
        self.guarded(go)
        self.tree.selection_set(mid)

    def move(self, d):
        mid = self.selected()
        if not mid:
            return
        mm = self.manager()
        en = mm.state["enabled"]
        if mid not in en:
            return
        i = en.index(mid)
        j = max(0, min(len(en) - 1, i + d))
        en[i], en[j] = en[j], en[i]
        mm.save()
        self.refresh()
        self.tree.selection_set(mid)

    def get_mods(self):
        """Released mods from the repo's catalog: pick one, Get = download, check, add to the list."""
        from smb4 import catalog
        win = tk.Toplevel(self.root)
        win.title(f"{TITLE}: get mods")
        win.geometry("760x420")
        win.transient(self.root)
        msg = tk.StringVar(value="Loading the list of released mods...")
        ttk.Label(win, textvariable=msg, wraplength=740).pack(anchor="w", padx=8, pady=6)
        cols = ("name", "version", "have", "kind")
        tv = ttk.Treeview(win, columns=cols, show="headings", selectmode="browse", height=10)
        for c, t, w in (("name", "Mod", 380), ("version", "Version", 80), ("have", "In your list", 110),
                        ("kind", "Type", 120)):
            tv.heading(c, text=t)
            tv.column(c, width=w, stretch=(c == "name"))
        tv.pack(fill="both", expand=True, padx=8)
        desc = tk.StringVar()
        ttk.Label(win, textvariable=desc, wraplength=740, foreground="#333").pack(anchor="w", padx=8, pady=6)
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=8, pady=(0, 8))
        state = {"cat": None, "src": catalog.location()}

        def fill(cat):
            state["cat"] = cat
            lib = getattr(self, "lib", None) or {}
            tv.delete(*tv.get_children())
            for e in catalog.entries(cat):
                have = {"installed": "yes", "update": "update ready"}.get(catalog.state_of(e, lib), "")
                kind = "mod" if e.get("kind") == "mod" else "add-on (by hand)"
                tv.insert("", "end", iid=e["id"], values=(e.get("name", e["id"]), e.get("version", ""), have, kind))
            msg.set("Pick a mod and click Get. It is checked, then added to your list (turned off): turn it on and "
                    "click Apply changes.")

        got = queue.Queue()   # the download runs on a thread; only this window's own timer touches Tk

        def load():
            try:
                got.put(("ok", catalog.load(state["src"])))
            except catalog.CatalogError as e:
                got.put(("err", str(e)))

        def poll():
            try:
                kind, val = got.get_nowait()
            except queue.Empty:
                if win.winfo_exists():
                    win.after(100, poll)
                return
            fill(val) if kind == "ok" else msg.set(f"Couldn't load the mod list: {val}")
        threading.Thread(target=load, daemon=True).start()
        win.after(100, poll)

        def entry():
            sel = tv.selection()
            return catalog.find(state["cat"], sel[0]) if sel and state["cat"] else None

        def show(_=None):
            e = entry()
            desc.set(f"{e.get('name')} {e.get('version', '')} by {e.get('author', '?')}: {e.get('description', '')}"
                     + (f"  (needs mod manager {e['needs']})" if e and e.get("kind") == "mod" else "") if e else "")
        tv.bind("<<TreeviewSelect>>", show)

        def get():
            e = entry()
            if not e:
                return
            if e.get("kind") != "mod":
                page()
                return
            win.destroy()
            self.run_bg(f"Get {e['id']}", lambda mm: catalog.get(mm, e, state["src"], say=lambda m: self.q.put(("log", m))))

        def page():
            e = entry()
            if e and e.get("page"):
                import webbrowser
                webbrowser.open(f"https://github.com/{catalog.REPO}/blob/main/{e['page']}")   # public layout path
        ttk.Button(bar, text="Get", command=get).pack(side="left")
        ttk.Button(bar, text="Open guide", command=page).pack(side="left", padx=6)
        ttk.Button(bar, text="Close", command=win.destroy).pack(side="right")
        tv.bind("<Double-1>", lambda _: get())

    def add_zip(self):
        p = filedialog.askopenfilename(title="Pick a mod package", filetypes=[("Mod package", "*.zip")])
        if p:
            self.guarded(lambda: self.manager().add(p))

    def add_folder(self):
        p = filedialog.askdirectory(title="Pick a mod folder (the one holding mod.json)")
        if p:
            self.guarded(lambda: self.manager().add(p))

    def remove(self):
        mid = self.selected()
        if mid and messagebox.askyesno(TITLE, f"Remove '{mid}' from the list? (Turn it off and apply first.)"):
            self.guarded(lambda: self.manager().remove(mid))

    def pick_game(self):
        p = filedialog.askdirectory(title="Pick the 'Super Mega Baseball 4' folder")
        if not p:
            return
        if not os.path.isdir(os.path.join(p, "D3D12", "assets")):
            messagebox.showerror(TITLE, "That folder has no D3D12\\assets inside. Pick the game's main folder.")
            return
        self.game = os.path.normpath(p)
        self._save_game_dir()
        self.refresh()

    def run_bg(self, what, fn):
        if self.busy:
            return
        self.busy = True
        for b in self.buttons:
            b.state(["disabled"])
        self.log(f"--- {what} ---")

        def work():
            try:
                fn(self.manager())
                self.q.put(("done", None))
            except ModError as e:
                self.q.put(("error", str(e)))
            except Exception as e:  # noqa: BLE001  (show anything unexpected instead of dying silently)
                self.q.put(("error", f"unexpected error: {e!r}"))
        threading.Thread(target=work, daemon=True).start()

    def apply(self):
        self.run_bg("Apply changes", lambda mm: mm.apply())

    def restore(self):
        if messagebox.askyesno(TITLE, "Put every original game file back? Your mod list stays as it is."):
            self.run_bg("Restore originals", lambda mm: mm.restore())

    def make_shortcut(self):
        target, args = restore_shortcut_cmd()
        desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
        lnk = os.path.join(desk, "Restore SMB4 originals.lnk")
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:TGT; "
              "$s.Arguments=$env:ARGS; $s.IconLocation=$env:TGT; $s.Description='Put every original Super Mega "
              "Baseball 4 file back (before online play)'; $s.Save()")
        env = dict(os.environ, LNK=lnk, TGT=target, ARGS=args)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode or not os.path.isfile(lnk):
            messagebox.showerror(TITLE, f"Could not create the shortcut: {r.stderr.strip()[:300]}")
        else:
            self.log(f"Desktop shortcut made: {lnk}")
            messagebox.showinfo(TITLE, "Made 'Restore SMB4 originals' on your desktop. Double-click it before playing "
                                       "online: it puts every original file back without opening this window.")

    def on_close(self):
        if self.busy:
            messagebox.showinfo(TITLE, "Still working - wait until it says done.")
            return
        try:
            files, extra = installed(self.manager())
        except ModError:
            files, extra = [], []
        if files:
            a = messagebox.askyesnocancel(TITLE, "Mods are still installed, so the game must be played OFFLINE.\n\n"
                                                 "Restore the original files now?\n(Your mod list stays as it is; "
                                                 "'Apply changes' puts them back later.)")
            if a is None:
                return
            if a:
                self.closing = True
                self.run_bg("Restore originals", lambda mm: mm.restore())
                return
        elif extra:
            messagebox.showwarning(TITLE, f"Not a game file next to the game exe: {', '.join(extra)}. Remove it "
                                          "before playing online.")
        self.root.destroy()

    def _pump(self):
        try:
            while True:
                kind, msg = self.q.get_nowait()
                if kind == "log":
                    self.log(msg)
                else:
                    self.busy = False
                    for b in self.buttons:
                        b.state(["!disabled"])
                    if kind == "error":
                        self.log("ERROR: " + msg)
                        messagebox.showerror(TITLE, msg)
                    else:
                        self.log("done.")
                        if getattr(self, "closing", False):
                            self.root.destroy()
                            return
                    self.closing = False
                    self.refresh()
        except queue.Empty:
            pass
        self.root.after(100, self._pump)


def restore_only():
    """--restore: put every original back with no main window; report in a message box."""
    root = tk.Tk()
    root.withdraw()
    set_icon(root)
    try:
        home = default_home()
        g = None
        try:
            g = json.load(open(settings_path(home))).get("game")
        except (OSError, ValueError):
            pass
        if not (g and os.path.isdir(os.path.join(g, "D3D12", "assets"))):
            g, _ = modmgr.find_game()
        if not g:
            raise ModError("Super Mega Baseball 4 was not found. Open SMB4 Mod Manager and pick the game folder.")
        acf = os.path.normpath(os.path.join(g, "..", "..", f"appmanifest_{modmgr.APPID}.acf"))
        mm = Manager(home=home, assets=os.path.join(g, "D3D12", "assets"), manifest=acf)
        mm.restore()
        files, extra = installed(mm)
        if files:
            raise ModError("Some files are still not original:\n" + "\n".join(files[:10]))
        msg = "Done: every original game file is back. Safe to play online."
        if extra:
            msg += f"\n\nBut first remove this from the game folder (not a game file): {', '.join(extra)}"
        messagebox.showinfo(TITLE, msg)
        return 0
    except Exception as e:  # noqa: BLE001  (ModError included: always tell the player)
        messagebox.showerror(TITLE, f"Restore failed: {e}")
        return 1
    finally:
        root.destroy()


def main():
    if "--restore" in sys.argv[1:]:
        sys.exit(restore_only())
    root = tk.Tk()
    set_icon(root)
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    try:
        App(root)
    except ModError as e:   # e.g. old states that disagree (modmgr.migrate_home): tell the player, change nothing
        messagebox.showerror(TITLE, str(e))
        root.destroy()
        sys.exit(1)
    root.mainloop()


if __name__ == "__main__":
    main()
