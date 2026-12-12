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
from smb4 import errorlog, modmgr  # noqa: E402
from smb4.modmgr import Cancelled, Manager, ModError  # noqa: E402

VERSION = "1.10.1"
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


def sibling_app(name, args=()):
    """Command that starts a sister tool ("SMB4TextureTool" or "SMB4LogoTool") with `args`, or None when it is not
    there. Frozen: the exe in the same folder as this one. From source: the tool's script next to this file."""
    if getattr(sys, "frozen", False):
        exe = os.path.join(os.path.dirname(sys.executable), name + ".exe")
        return [exe] + list(args) if os.path.isfile(exe) else None
    script = {"SMB4TextureTool": "smb4texture_app.py", "SMB4LogoTool": "smb4logo_app.py"}.get(name)
    if not script:
        return None
    return [sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), script)] + list(args)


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
        root.after(300, self.offer_pack_move)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._stamp = self._lib_stamp()
        root.bind("<FocusIn>", lambda e: self._maybe_refresh() if e.widget is root else None)

    def _lib_stamp(self):
        """Changes when another program (e.g. the SMB4 Logo Tool) adds or turns on a mod."""
        st = os.path.join(self.home, "state.json")
        try:
            # state.json also holds the profiles, so a profile added/renamed/switched elsewhere changes the stamp
            return os.path.getmtime(st), os.path.getsize(st), len(os.listdir(os.path.join(self.home, "mods")))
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

        prof = ttk.Frame(r)
        prof.pack(fill="x", padx=8)
        ttk.Label(prof, text="Profile:").pack(side="left")
        self.profile_var = tk.StringVar()
        self.profile_box = ttk.Combobox(prof, textvariable=self.profile_var, state="readonly", width=24)
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", lambda e: self.pick_profile())
        self._profile_btns = [ttk.Button(prof, text=t, command=c, width=9) for t, c in (
            ("New...", self.new_profile), ("Rename...", self.rename_profile), ("Delete", self.delete_profile))]
        for b in self._profile_btns:
            b.pack(side="left", padx=2)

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
                          ("Texture packs...", self.open_packs), ("Add mod folder...", self.add_folder), ("Remove mod", self.remove), (None, None),
                          ("Make a texture pack...", lambda: self.open_tool("SMB4TextureTool", "texture pack")),
                          ("Make a logo...", lambda: self.open_tool("SMB4LogoTool", "logo"))):
            if text is None:
                ttk.Separator(side).pack(fill="x", pady=6)
                continue
            b = ttk.Button(side, text=text, command=cmd, width=21)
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
        self.cancel_btn = ttk.Button(bot, text="Cancel", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.cancel_btn.state(["disabled"])
        self.job_mm = None
        self.buttons += [self.apply_btn, self.restore_btn, self.shortcut_btn] + self._profile_btns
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
        self._banner("original")
        try:
            mm = self.manager()
        except ModError as e:
            self.status.set(str(e))
            return
        self.lib = mm.library()
        self.profile_box.configure(values=mm.profiles())
        self.profile_var.set(mm.active_profile())
        en = mm.state["enabled"]
        for mid in en + sorted(m for m in self.lib if m not in en):
            m = self.lib.get(mid)
            if not m or mm.is_texture_pack_id(mid):        # texture packs: own window ('Texture packs...')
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
        n = len(mm.texture_packs())
        if n:
            self.status.set(self.status.get() + f"  {n} texture pack{'s' if n > 1 else ''} on.")
        files, extra = installed(mm)
        state = mm.online_state()
        if state == "original" and files:   # files changed that the applied list doesn't explain
            state = "offline"
        self._banner(state)
        if extra:
            self.status.set(f"WARNING: not a game file next to the exe: {', '.join(extra)} (runtime add-on?) - remove "
                            f"it before online play. " + self.status.get())

    def _banner(self, state):
        if state == "looks":
            self.warn.configure(text="Mods are installed: All mods are suitable for online play",
                                bg="#e3f4e1", fg="#1b5e20")
        elif state == "offline":
            self.warn.configure(text="MODS ARE INSTALLED: play offline only. Click 'Restore originals' before any "
                                     "online or ranked game.", bg="#c62828", fg="white")
        else:
            self.warn.configure(text="Game files are original. Gameplay mods and add-ons are for offline play only; "
                                     "looks-only mods are fine online.", bg="#fff4d6", fg="#6b4b00")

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
        if mm.is_texture_pack_id(en[j]):                   # mods never move past the texture packs
            return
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

    def open_packs(self):
        """The Texture packs window (pack folder, Minecraft style)."""
        import smb4mm_packs_ui
        try:
            smb4mm_packs_ui.PacksWindow(self)
        except ModError as e:
            messagebox.showerror(TITLE, str(e))

    def offer_pack_move(self):
        """Once: copy Texture Tool packs made before the pack folder existed into it (originals stay)."""
        from smb4 import packs
        try:
            mm = self.manager()
            if mm.state.get("packs_migration_asked"):
                return
            c = packs.migration_candidates(mm)
            if c and messagebox.askyesno(TITLE, (
                    "Texture packs now have their own folder:\n" + packs.default_dir() + "\n\nCopy your "
                    f"{len(c)} texture pack(s) there?\n" + "\n".join("  - " + x["name"] for x in c[:12])
                    + ("\n  ..." if len(c) > 12 else "") + "\n\nYour files in SMB4 Mods stay where they are.")):
                packs.migrate(mm, c)
            else:
                packs.migrate(mm, [])
        except (ModError, OSError) as e:
            self.log(f"Texture pack folder: {e}")
        self.refresh()

    def add_folder(self):
        p = filedialog.askdirectory(title="Pick a mod folder (the one holding mod.json)")
        if p:
            self.guarded(lambda: self.manager().add(p))

    def remove(self):
        mid = self.selected()
        if mid and messagebox.askyesno(TITLE, f"Remove '{mid}' from the list? (Turn it off and apply first.)"):
            self.guarded(lambda: self.manager().remove(mid))

    # ---------- profiles and sister tools ----------
    def _ask_name(self, title, prompt, initial=""):
        from tkinter import simpledialog
        return simpledialog.askstring(title, prompt, initialvalue=initial, parent=self.root)

    def pick_profile(self):
        want = self.profile_var.get()
        try:
            cur = self.manager().active_profile()
        except ModError as e:
            messagebox.showerror(TITLE, str(e))
            return
        if want == cur:
            return
        if messagebox.askyesno(TITLE, f"Switch to {want}? This puts your game back to original and installs that "
                                      "profile's mods."):
            self.run_bg(f"Switch to {want}", lambda mm: mm.switch_profile(want))
        else:
            self.profile_var.set(cur)

    def new_profile(self):
        name = self._ask_name(TITLE, "Name for the new profile:")
        if not name:
            return
        try:
            cur = self.manager().active_profile()
        except ModError as e:
            messagebox.showerror(TITLE, str(e))
            return
        copy = messagebox.askyesno(TITLE, f"Start with the mods of '{cur}'?\n\n(No = start with no mods turned on.)")
        self.guarded(lambda: self.manager().new_profile(name, copy_from=cur if copy else None))

    def rename_profile(self):
        old = self.profile_var.get()
        new = self._ask_name(TITLE, f"New name for {old}:", old)
        if new and new.strip() != old:
            self.guarded(lambda: self.manager().rename_profile(old, new))

    def delete_profile(self):
        name = self.profile_var.get()
        if messagebox.askyesno(TITLE, f"Delete the profile {name}? Its mods stay in your library."):
            self.guarded(lambda: self.manager().delete_profile(name))

    def open_tool(self, name, what, args=()):
        cmd = sibling_app(name, args)
        if not cmd or (not getattr(sys, "frozen", False) and not os.path.isfile(cmd[2])):
            messagebox.showinfo(TITLE, f"The {what} tool is not next to the mod manager; download the full SMB4 Mod "
                                       "Tools zip.")
            return
        try:
            subprocess.Popen(cmd)
        except OSError as e:
            messagebox.showerror(TITLE, f"Could not start the {what} tool: {e}")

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

        self.cancel_btn.state(["!disabled"])

        def work():
            try:
                self.job_mm = mm = self.manager()
                fn(mm)
                self.q.put(("done", None))
            except Cancelled as e:
                self.q.put(("cancelled", str(e)))
            except ModError as e:
                self.q.put(("error", str(e)))
            except Exception as e:  # noqa: BLE001  (show anything unexpected instead of dying silently)
                self.q.put(("error", f"unexpected error: {e!r}"))
        threading.Thread(target=work, daemon=True).start()

    def cancel_job(self):
        mm = self.job_mm
        if not self.busy or mm is None:
            return
        if mm.writing:
            self.log("Already writing game files: it can't stop halfway safely. Wait a moment, then 'Restore "
                     "originals' if you don't want these mods.")
            return
        mm.cancel_event.set()
        self.cancel_btn.state(["disabled"])
        self.log("Cancelling... (stops before anything is written to the game)")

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
            mm = self.job_mm
            if mm is not None and not mm.writing and messagebox.askyesno(
                    TITLE, "Still working. Cancel it and close? Nothing has been written to the game yet."):
                self.closing = True
                self.cancel_job()
            elif mm is None or mm.writing:
                messagebox.showinfo(TITLE, "Writing game files - wait until it says done.")
            return
        try:
            mm = self.manager()
            files, extra = installed(mm)
            state = mm.online_state()
        except ModError:
            files, extra, state = [], [], "original"
        if files and state != "looks":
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
                    self.job_mm = None
                    self.cancel_btn.state(["disabled"])
                    for b in self.buttons:
                        b.state(["!disabled"])
                    if kind == "cancelled":
                        self.log(msg)
                        if getattr(self, "closing", False):
                            self.root.destroy()
                            return
                    elif kind == "error":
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
    errorlog.install(root, TITLE)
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
