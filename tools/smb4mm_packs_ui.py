"""The mod manager's "Texture packs" window (Minecraft style): packs in %USERPROFILE%\\SMB4 Texture Packs on the
left, the ones turned on (top wins) on the right. Library: smb4/packs.py + Manager.set_texture_packs."""
import io
import os
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from smb4 import packs
from smb4.modmgr import ModError, is_texture_pack

TITLE = "Texture packs"
THUMB = 48


def _thumb(data):
    """A 48 px Tk image of a pack's preview.png bytes, or None."""
    if not data:
        return None
    try:
        from PIL import Image, ImageTk
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im.thumbnail((THUMB, THUMB))
        return ImageTk.PhotoImage(im)
    except Exception:  # noqa: BLE001  (a broken preview only loses its picture)
        return None


def _short(text, n=70):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 1] + "…"


class PacksWindow:
    def __init__(self, app):
        self.app = app
        self.mm = app.manager()
        self.start = self.mm.texture_packs()
        self.sel = list(self.start)
        self.imgs = {}
        w = self.win = tk.Toplevel(app.root)
        w.title(TITLE)
        w.geometry("980x560")
        w.minsize(820, 440)
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        ttk.Style().configure("Packs.Treeview", rowheight=THUMB + 6)
        pad = {"padx": 8, "pady": 4}
        ttk.Label(w, text="Put texture pack .zip files in your pack folder; they show up here. Turn packs on with "
                          "→. Where two packs change the same picture, the one higher in 'Turned on' wins.",
                  wraplength=940).pack(anchor="w", **pad)
        self.folder_lbl = ttk.Label(w, text="Pack folder: " + packs.default_dir(), foreground="#555")
        self.folder_lbl.pack(anchor="w", padx=8)
        self.skipped = tk.StringVar()
        bot = ttk.Frame(w)
        bot.pack(side="bottom", fill="x", **pad)
        ttk.Button(bot, text="Add pack (.zip)...", command=self.add_zip).pack(side="left")
        ttk.Button(bot, text="Open pack folder", command=self.open_folder).pack(side="left", padx=6)
        ttk.Button(bot, text="Refresh", command=self.fill).pack(side="left")
        ttk.Button(bot, text="Done", command=self.done).pack(side="right")
        ttk.Label(w, textvariable=self.skipped, foreground="#888", wraplength=940).pack(side="bottom", anchor="w",
                                                                                         padx=8)
        mid = ttk.Frame(w)
        mid.pack(fill="both", expand=True, **pad)
        self.avail = self._tree(mid, "Available")
        btns = ttk.Frame(mid)
        btns.pack(side="left", fill="y", padx=6, pady=40)
        for text, cmd in (("→  Turn on", self.turn_on), ("←  Turn off", self.turn_off), (None, None),
                          ("Up", lambda: self.move(-1)), ("Down", lambda: self.move(1)), (None, None),
                          ("Edit...", self.edit)):
            if text is None:
                ttk.Separator(btns).pack(fill="x", pady=8)
                continue
            ttk.Button(btns, text=text, command=cmd, width=12).pack(pady=2)
        self.on = self._tree(mid, "Turned on (top wins)")
        self.avail.bind("<Double-1>", lambda e: self.turn_on())
        self.on.bind("<Double-1>", lambda e: self.turn_off())
        self.fill()

    def _tree(self, parent, title):
        f = ttk.Frame(parent)
        f.pack(side="left", fill="both", expand=True)
        ttk.Label(f, text=title, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        t = ttk.Treeview(f, columns=("name", "what"), show="tree headings", style="Packs.Treeview",
                         selectmode="browse")
        t.heading("#0", text="")
        t.column("#0", width=THUMB + 24, stretch=False)
        t.heading("name", text="Pack")
        t.column("name", width=190)
        t.heading("what", text="What it changes")
        t.column("what", width=200)
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        return t

    # ---------- lists ----------
    def fill(self):
        scanned = packs.scan()                          # one read of the folder per refresh
        self.rows = {r["id"]: r for r in scanned if r["ok"]}
        lib = self.mm.library()
        keep = (self.avail.selection(), self.on.selection())
        for t in (self.avail, self.on):
            t.delete(*t.get_children())
        for mid in self.sel:
            r = self.rows.get(mid)
            if r:
                name = r["name"] + (f"\nby {r['author']}" if r["author"] else "")
                what = _short(r["description"])
            else:
                name = lib.get(mid, {}).get("name", mid)
                what = "File missing from the pack folder (the copy in the mod manager is used)"
            self._row(self.on, mid, name, what, r)
        for mid, r in sorted(self.rows.items(), key=lambda kv: kv[1]["name"].lower()):
            if mid not in self.sel:
                self._row(self.avail, mid, r["name"] + (f"\nby {r['author']}" if r["author"] else ""),
                          _short(r["description"]), r)
        bad = [r for r in scanned if not r["ok"]]
        self.skipped.set("Not listed: " + "; ".join(f"{os.path.basename(r['file'])} ({r['why']})" for r in bad)
                         if bad else "")
        for t, k in zip((self.avail, self.on), keep):
            if k and t.exists(k[0]):
                t.selection_set(k[0])

    def _row(self, tree, mid, name, what, r):
        if mid not in self.imgs and r:
            self.imgs[mid] = _thumb(r["preview"])
        img = self.imgs.get(mid)
        tree.insert("", "end", iid=mid, values=(name, what), **({"image": img} if img else {}))

    # ---------- actions ----------
    def turn_on(self):
        s = self.avail.selection()
        if s:
            self.sel.insert(0, s[0])                    # new packs go on top, like Minecraft
            self.fill()
            self.on.selection_set(s[0])

    def turn_off(self):
        s = self.on.selection()
        if s:
            self.sel.remove(s[0])
            self.fill()
            if self.avail.exists(s[0]):
                self.avail.selection_set(s[0])

    def move(self, d):
        s = self.on.selection()
        if not s:
            return
        i = self.sel.index(s[0])
        j = max(0, min(len(self.sel) - 1, i + d))
        self.sel[i], self.sel[j] = self.sel[j], self.sel[i]
        self.fill()
        self.on.selection_set(s[0])

    def edit(self):
        """Open the selected pack (either list) in the Texture Tool to change it; saving there replaces its zip."""
        s = self.avail.selection() or self.on.selection()
        r = self.rows.get(s[0]) if s else None
        if not s:
            messagebox.showinfo(TITLE, "Pick a pack first, then click Edit...", parent=self.win)
            return
        if not r or not os.path.isfile(r["file"]):
            messagebox.showinfo(TITLE, "That pack's file is not in the pack folder.", parent=self.win)
            return
        self.app.open_tool("SMB4TextureTool", "texture pack", ["--open", r["file"]])

    def add_zip(self):
        p = filedialog.askopenfilename(parent=self.win, title="Pick a texture pack (.zip)",
                                       filetypes=[("Texture pack", "*.zip")])
        if not p:
            return
        try:
            m = packs.load_source(p)[0]
        except ModError as e:
            messagebox.showerror(TITLE, f"That file is not a pack: {e}", parent=self.win)
            return
        if not is_texture_pack(m):
            messagebox.showerror(TITLE, f"'{m['name']}' is not a texture pack: it changes more than pictures. Use "
                                        "'Add mod (.zip)...' in the mod manager for it.", parent=self.win)
            return
        dst = os.path.join(packs.default_dir(), os.path.basename(p))
        if os.path.normcase(os.path.abspath(p)) != os.path.normcase(os.path.abspath(dst)):
            if os.path.exists(dst) and not messagebox.askyesno(
                    TITLE, f"{os.path.basename(p)} is already in your pack folder. Replace it?", parent=self.win):
                return
            shutil.copy2(p, dst)
        self.fill()

    def open_folder(self):
        try:
            os.startfile(packs.default_dir())
        except OSError as e:
            messagebox.showerror(TITLE, str(e), parent=self.win)

    def done(self):
        try:
            self.mm = self.app.manager()               # fresh state: the main window may have changed it
            self.mm.set_texture_packs(self.sel)
        except ModError as e:
            messagebox.showerror(TITLE, str(e), parent=self.win)
            return
        changed = self.sel != self.start
        self.win.destroy()
        self.app.refresh()
        if changed and messagebox.askyesno(
                TITLE, "Texture packs changed. Apply changes now?\n(Close the game first.)", parent=self.app.root):
            self.app.apply()

    def close(self):
        if self.sel == self.start:
            self.win.destroy()
            return
        a = messagebox.askyesnocancel(TITLE, "Keep your texture pack changes?", parent=self.win)
        if a:
            self.done()
        elif a is False:
            self.win.destroy()
