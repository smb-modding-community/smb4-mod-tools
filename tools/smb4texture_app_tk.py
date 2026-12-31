"""OLD Tk window of the SMB4 Texture Tool (kept until 2.1.0 is accepted; the window is smb4texture_app.py).
SMB4 Texture Tool: make texture packs for Super Mega Baseball 4 without knowing anything about game files.
A stadium pack reskins one park (walls, ad boards, seats...): pick a piece from pictures, drop
your own picture into a box or panel, or paint it in your own photo editor. The pack is a mod (folder + .zip) that
the SMB4 Mod Manager installs and removes.

Run: python -I tools/smb4texture_app.py        Build the exe: tools/build_exe.ps1 -App texture
Library (no Tk): tools/smb4/texturetool.py. Look, game folder and mod manager hand-off follow smb4logo_app.py.
"""
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site  # noqa: E402

sys.path.append(site.getusersitepackages())
from smb4 import errorlog, logotool, packs, texturetool as T  # noqa: E402
from smb4.modmgr import ModError  # noqa: E402
from smb4logo_app_tk import find_game_dir, mm_home, set_icon  # noqa: E402
from smb4texture_view import EditorWatch, PictureView, Tooltip, safe_name  # noqa: E402
import smb4texture_gear_ui as gear_ui  # noqa: E402

VERSION = "2.0.0"
TITLE = f"SMB4 Texture Tool {VERSION}"
THUMB = 48
UNDO_DEPTH = 12
HELP = ("Pick a park, then a piece of it on the left. Click a panel or drag a box on the picture, then put your own "
        "picture there, or edit the whole piece in your photo editor. Save makes a pack (a mod + a .zip to share); "
        "the SMB4 Mod Manager turns it on. Texture packs only change looks: fine for online play.")


class App:
    def __init__(self, root, open_path=None):
        self.root = root
        root.title(TITLE)
        root.geometry("1180x780")
        root.minsize(980, 640)
        self.q = queue.Queue()
        self.game = find_game_dir()
        self.names = {}                 # park id -> name
        self.refs, self.by_key = [], {}
        self.thumbs = {}                # key -> PhotoImage
        self.orig = {}                  # key -> upright original (current piece + edited ones)
        self.hist = {}                  # key -> [(image, replace)] after the original; [-1] is the current state
        self.cur, self.park, self.map = None, None, None   # shown piece, park, its panel map
        self.box, self.panel = None, None
        self._drag = None
        self.work_key, self.saved_id = None, None
        self.opened, self._pending = None, None   # the pack being edited (read_pack minus pictures); one to load
        self.loading, self.saving = 0, False
        self.tip = Tooltip(root)
        self._build()
        self.editor = EditorWatch(root, self.status.set,
                                  lambda k: self.by_key[k]["label"] if k in self.by_key else "a piece", self._from_editor)
        self.enable_screen = lambda: self._enable(bool(self.cur in self.orig))   # the equipment screen sets its own
        root.after(100, self._pump)
        if open_path:
            root.after(200, lambda: self.open_pack(open_path))

    # ---------- plumbing ----------
    def assets(self):
        return os.path.join(self.game, "D3D12", "assets") if self.game else None

    def bg(self, what, fn, done):
        """Run fn() off the window thread; done(result, error) runs on it afterwards."""
        self.status.set(what)

        def work():
            try:
                res, err = fn(), None
            except Exception as e:  # noqa: BLE001  (shown in the window)
                res, err = None, e
            self.q.put(lambda: done(res, err))
        threading.Thread(target=work, daemon=True).start()

    def _pump(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(100, self._pump)

    # ---------- layout ----------
    def _build(self):
        r, pad = self.root, {"padx": 8, "pady": 4}
        top = ttk.Frame(r)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="Game folder:").pack(side="left")
        self.game_lbl = ttk.Label(top, text=self.game or "NOT FOUND - click Change...", foreground="#555")
        self.game_lbl.pack(side="left", padx=6)
        ttk.Button(top, text="Change...", command=self.pick_game).pack(side="right")
        self.help_lbl = ttk.Label(r, text=HELP, wraplength=1150, foreground="#333")
        self.help_lbl.pack(anchor="w", **pad)
        self.status = tk.StringVar(value="")
        ttk.Label(r, textvariable=self.status, foreground="#1d5c99").pack(side="bottom", anchor="w", **pad)
        self.body = ttk.Frame(r)
        self.body.pack(fill="both", expand=True)
        self._start_screen()

    def _start_screen(self):
        self.start = ttk.Frame(self.body)
        self.start.pack(expand=True)
        ttk.Label(self.start, text="What do you want to make?", font=("Segoe UI", 14, "bold")).pack(pady=(40, 16))
        style = ttk.Style()
        style.configure("Big.TButton", font=("Segoe UI", 12), padding=(24, 16))
        ttk.Button(self.start, text="Stadium pack\nnew look for one park's walls, ads, seats...",
                   style="Big.TButton", command=self.open_stadium).pack(fill="x", pady=6)
        ttk.Button(self.start, text="Equipment pack\nbats, gloves, cleats, catcher's gear, the ball",
                   style="Big.TButton", command=self.open_equipment).pack(fill="x", pady=6)
        ttk.Button(self.start, text="Open a pack...\nedit one from your texture pack folder",
                   style="Big.TButton", command=self.open_pack_dialog).pack(fill="x", pady=6)

    # ---------- opening a pack again ----------
    def open_pack_dialog(self):
        p = filedialog.askopenfilename(title="Pick a texture pack to edit", initialdir=packs.default_dir(),
                                       filetypes=[("Texture pack", "*.zip")])
        if p:
            self.open_pack(p)

    def open_pack(self, path):
        """Rebuild a pack's pieces (from the zip and the game's own pictures) and open the right screen with them.
        Only from the start screen, so nothing unsaved is ever dropped."""
        if not self.game:
            messagebox.showerror(TITLE, "Game not found: click Change... and pick the Super Mega Baseball 4 folder "
                                        "first (the game's own pictures are needed to open a pack).")
            return
        a = self.assets()

        def work():
            p = T.read_pack(path, assets=a)
            if p["kind"] == "stadium":
                for it in p["items"]:
                    it["orig"] = T.load_original(it["ref"], a)
            return p
        self.bg(f"Opening {os.path.basename(path)} (the first time takes a few seconds)...", work, self._pack_read)

    def _pack_read(self, p, err):
        if err:
            self.status.set("Not opened.")
            messagebox.showerror(TITLE, f"Can't open that pack: {err}")
            return
        if not getattr(self, "start", None) or not self.start.winfo_exists():
            return
        self.opened = {"file": p["file"], "id": p["id"], "version": p["version"], "kind": p["kind"]}
        if p["kind"] == "equipment":
            self.open_equipment()
            self.bottom_bar_fill(p)
            for it in p["items"]:
                self.gear.hist[it["key"]] = [it["paint"]]
                self.gear.tiles[it["key"]].configure(text=self.gear._tile_text(gear_ui.gear.ITEMS[it["key"]]))
            self.gear.choose(p["items"][0]["key"])
        else:
            self.open_stadium()
            self.bottom_bar_fill(p)
            self.adv.set(p["advanced"])
            for it in p["items"]:
                k = self.key(it["ref"])
                self.by_key[k], self.orig[k], self.hist[k] = it["ref"], it["orig"], [(it["image"], it["replace"])]
            self._pending = {"park": p["park"], "select": self.key(p["items"][0]["ref"])}
        self.saved_id = self.work_key = p["id"]
        self._title()

    def bottom_bar_fill(self, p):
        self.name.set(p["name"])
        self.author.set(p["author"])

    def _title(self):
        o = self.opened
        self.root.title(TITLE + (f"  -  editing {self.name.get().strip() or o['id']} {o['version']} "
                                 "(saving replaces it)" if o else ""))

    def save_target(self, name, kind_default):
        """(pid, out folder, zip path, version, replaces) for a save: over the opened pack, or a new pack."""
        if self.opened:
            pid = self.opened["id"]
            return (pid, T.pack_paths(pid, name)[0], T.opened_zip_path(name, self.opened["file"]),
                    T.next_version(self.opened["version"]), self.opened["file"])
        pid = self.saved_id or T.pack_id(name, self._taken_ids())
        out, z = T.pack_paths(pid, name)
        return pid, out, z, "1.0.0", None

    def _opened_saved(self, pid, zip_path, version):
        self.saved_id = pid
        if self.opened:
            self.opened.update(file=zip_path, version=version)
            self._title()

    def open_equipment(self):
        self.start.destroy()
        self.gear = gear_ui.GearScreen(self)

    def open_stadium(self):
        self.start.destroy()
        b = self.body
        left = ttk.Frame(b, width=300)
        left.pack(side="left", fill="y", padx=(8, 4))
        ttk.Label(left, text="Park:").pack(anchor="w")
        self.park_var = tk.StringVar()
        self.park_cb = ttk.Combobox(left, textvariable=self.park_var, state="readonly", width=34)
        self.park_cb.pack(anchor="w", pady=(0, 4))
        self.park_cb.bind("<<ComboboxSelected>>", lambda e: self.choose_park())
        self.adv = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text="Show every piece (advanced)", variable=self.adv,
                        command=lambda: self.load_park(self.park, keep=True)).pack(anchor="w")
        tf = ttk.Frame(left)
        tf.pack(fill="both", expand=True, pady=4)
        ttk.Style().configure("Pieces.Treeview", rowheight=THUMB + 6)
        self.tree = ttk.Treeview(tf, show="tree", style="Pieces.Treeview", selectmode="browse")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.column("#0", width=280)
        self.tree.tag_configure("off", foreground="#9a9a9a")
        self.tree.tag_configure("group", font=("Segoe UI", 9, "bold"))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.choose_piece())
        self.tree.bind("<Motion>", self._tree_hover)
        self.tree.bind("<Leave>", lambda e: self.tip.hide())

        right = ttk.Frame(b, width=230)
        right.pack(side="right", fill="y", padx=(4, 8))
        self._actions(right)

        mid = ttk.Frame(b)
        mid.pack(side="left", fill="both", expand=True)
        self.view = PictureView(mid, lambda: self.image() if self.cur in self.orig else None, self._draw_panels)
        self.piece_lbl = ttk.Label(self.view.bar, text="", font=("Segoe UI", 10, "bold"))
        self.piece_lbl.pack(side="left", padx=10)
        self.sel_lbl = ttk.Label(self.view.bar, text="", foreground="#555")
        self.sel_lbl.pack(side="right")
        self.cv = self.view.cv
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._motion)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.bottom_bar("My stadium pack")
        self._load_names()

    def bottom_bar(self, default_name):
        """Pack name, author and the two save buttons (shared by the stadium and equipment screens)."""
        bot = ttk.Frame(self.root)
        bot.pack(side="bottom", fill="x", padx=8, pady=4, before=self.body)
        ttk.Label(bot, text="Pack name:").pack(side="left")
        self.name = tk.StringVar(value=default_name)
        ttk.Entry(bot, textvariable=self.name, width=30).pack(side="left", padx=6)
        ttk.Label(bot, text="Made by:").pack(side="left")
        self.author = tk.StringVar(value="")
        ttk.Entry(bot, textvariable=self.author, width=20).pack(side="left", padx=6)
        self.save_btns = [ttk.Button(bot, text="Save and add to mod manager", command=lambda: self.save(add=True)),
                          ttk.Button(bot, text="Save pack", command=self.save)]
        for w in self.save_btns:
            w.pack(side="right", padx=(6, 0))
        return bot

    def _actions(self, f):
        ttk.Label(f, text="Change this piece", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.btns = []

        def btn(text, cmd):
            w = ttk.Button(f, text=text, command=cmd)
            w.pack(fill="x", pady=2)
            self.btns.append(w)
        btn("Put a picture here...", self.put_picture)
        self.mode = tk.StringVar(value="fit")
        mf = ttk.Frame(f)
        mf.pack(anchor="w", pady=(0, 6))
        for val, txt in (("fit", "fit (whole picture)"), ("fill", "fill (crop to the box)"), ("stretch", "stretch")):
            ttk.Radiobutton(mf, text=txt, value=val, variable=self.mode).pack(anchor="w")
        btn("Edit in my photo editor", self.edit_outside)
        btn("Start from blank", self.blank)
        btn("Undo last", self.undo)
        btn("Reset this piece", self.reset)
        ttk.Separator(f).pack(fill="x", pady=8)
        btn("Test pattern...", self.pattern)
        ttk.Label(f, text="Test pattern saves a separate pack with a labelled grid on this piece. Turn it on, look "
                          "in the game which squares you see, then turn it off.",
                  wraplength=220, foreground="#555").pack(anchor="w")
        self.changed_lbl = ttk.Label(f, text="", wraplength=220, foreground="#2e7d32")
        self.changed_lbl.pack(anchor="w", pady=(10, 0))
        self._enable(False)

    def _enable(self, on):
        on = on and not self.saving                         # nothing changes while a save reads the pieces
        for w in self.btns:
            w.state(["!disabled" if on else "disabled"])

    def pick_game(self):
        p = filedialog.askdirectory(title="Pick the 'Super Mega Baseball 4' folder")
        if p and os.path.isdir(os.path.join(p, "D3D12", "assets")):
            self.game = os.path.normpath(p)
            self.game_lbl.configure(text=self.game)
            if hasattr(self, "tree"):
                self._clear_edits()
                self._load_names()
            elif hasattr(self, "gear"):
                self.gear.reload()
        elif p:
            messagebox.showerror(TITLE, "That folder has no D3D12\\assets inside. Pick the game's main folder.")

    # ---------- parks and pieces ----------
    def _load_names(self):
        if not self.game:
            self.status.set("Game not found: click Change... and pick the Super Mega Baseball 4 folder.")
            return
        a = self.assets()
        self.bg("Reading the park names...", lambda: T.park_names(a), self._names_loaded)

    def _names_loaded(self, names, err):
        self.names = names or {p: p for p in T.PARKS}
        self.park_cb.configure(values=[self.names[p] for p in T.PARKS])
        self.park = None
        self.status.set("Pick a park to start." if not err else f"Could not read the park names: {err}")
        if self._pending:                                    # an opened pack: its park, with its pieces
            park = self._pending["park"]
            self.park_cb.set(self.names.get(park, park))
            self.load_park(park)

    def choose_park(self):
        park = T.PARKS[self.park_cb.current()]
        if park == getattr(self, "park", None):
            return
        if self._edited_keys() and not messagebox.askyesno(
                TITLE, f"Your changes to {self.names.get(self.park, self.park)} are not saved and will be dropped "
                       f"(a pack covers one park). Switch to {self.names[park]}?"):
            self.park_cb.set(self.names[self.park])
            return
        self._clear_edits()
        self.load_park(park)

    def _clear_edits(self):
        self.orig, self.hist, self.by_key = {}, {}, {}
        self.editor.clear()
        self.cur, self.box, self.panel, self.saved_id, self.work_key, self.map = None, None, None, None, None, None
        self.opened, self._pending = None, None                # another park: a new pack from here on
        self._title()
        self.cv.delete("all")
        self.piece_lbl.configure(text="")
        self._enable(False)

    def load_park(self, park, keep=False):
        if not park:
            return
        self.park, a, adv = park, self.assets(), self.adv.get()
        self.loading += 1
        token = self.loading

        def work():
            refs = T.park_textures(park, assets=a, advanced=adv)
            self.q.put(lambda: self._list(refs, token))
            for r, im in T.thumbnails(refs, THUMB, a):
                self.q.put(lambda r=r, im=im: self._thumb(r, im, token))
            try:
                T.preload(refs, a)                       # pieces open at once after this
            except Exception:  # noqa: BLE001  (a piece click reads the archive itself and reports errors)
                pass
            return len(refs)
        self.bg(f"Reading {self.names.get(park, park)} (the first time takes a few seconds)...", work,
                lambda n, err: token == self.loading and self.status.set(
                    f"Could not read this park: {err}" if err else
                    f"{n} pieces. Click one to see it." + ("" if self.adv.get() else
                                                           "  Tick 'Show every piece' for more.")))

    @staticmethod
    def key(ref):
        return ref["container"] + "|" + ref["asset"]

    def _list(self, refs, token):
        if token != self.loading:
            return
        self.tree.delete(*self.tree.get_children())
        self.refs, self.thumbs = refs, {}                # by_key keeps pieces hidden again by 'advanced'
        groups = {}
        for g in sorted({r["group"] for r in refs}, key=lambda g: (g == "Other", g)):
            groups[g] = self.tree.insert("", "end", text=g, open=True, tags=("group",))
        for r in refs:
            k = self.key(r)
            if k not in self.hist:                           # an edited piece keeps the name it had when changed
                self.by_key[k] = r
            self.tree.insert(groups[r["group"]], "end", iid=k, text="  " + self._row_text(self.by_key.get(k, r)),
                             tags=() if r["editable"] else ("off",))
        if self.cur in self.by_key:
            self.tree.selection_set(self.cur)
        if self._pending and self.tree.exists(self._pending["select"]):
            k, self._pending = self._pending["select"], None
            self.tree.selection_set(k)
            self.tree.see(k)

    def _row_text(self, r):
        k = self.key(r)
        return r["label"] + ("   (changed)" if self.hist.get(k) else "") + ("" if r["editable"] else "   (not editable yet)")

    def _thumb(self, r, im, token):
        from PIL import Image, ImageTk
        k = self.key(r)
        if token != self.loading or not self.tree.exists(k):
            return
        tile = Image.new("RGBA", (THUMB, THUMB), (90, 90, 90, 255))
        if im is not None:
            tile.alpha_composite(im, ((THUMB - im.width) // 2, (THUMB - im.height) // 2))
        if not r["editable"]:
            tile = Image.blend(tile, Image.new("RGBA", tile.size, (200, 200, 200, 255)), 0.6)
        self.thumbs[k] = ImageTk.PhotoImage(tile)
        self.tree.item(k, image=self.thumbs[k])

    def _tree_hover(self, e):
        k = self.tree.identify_row(e.y)
        if k in self.by_key and not self.by_key[k]["editable"]:
            self.tip.show("not editable yet", e.x_root, e.y_root)
        else:
            self.tip.hide()

    def choose_piece(self):
        sel = self.tree.selection()
        if not sel or sel[0] not in self.by_key or (sel[0] == self.cur and sel[0] in self.orig):
            return
        k = sel[0]
        r = self.by_key[k]
        if not r["editable"]:
            self.status.set(f"{r['label']}: not editable yet (the tool can't write this kind of picture).")
            return
        self.cur, self.box, self.panel = k, None, None
        self.piece_lbl.configure(text=r["label"])
        self.map = T.panel_map(r)
        if k in self.orig:
            self._shown()
            return
        a = self.assets()
        self._enable(False)
        self.bg(f"Opening {r['label']}...", lambda: T.load_original(r, a), lambda img, err: self._opened(k, img, err))

    def _opened(self, k, img, err):
        if err:
            self.status.set(f"Could not open this piece: {err}. Click it again to retry.")
            if k == self.cur:
                self.cur = None
                self.tree.selection_remove(k)               # so clicking the same piece again retries
            return
        self.orig[k] = img
        for o in [o for o in self.orig if o not in self.hist and o != self.cur]:
            del self.orig[o]                                 # keep memory small: only edited pieces + this one
        if k == self.cur:
            self._shown()

    def _shown(self):
        self._enable(True)
        self.zoom_fit()
        r = self.by_key[self.cur]
        self.status.set(f"{r['label']}: " + ("click a panel or drag a box, then 'Put a picture here...'." if self.map
                                             else "drag a box where your picture goes, or edit it in your photo editor."))

    # ---------- the picture ----------
    def image(self, k=None):
        k = k or self.cur
        return self.hist[k][-1][0] if self.hist.get(k) else self.orig[k]

    def _map_scale(self):
        r = self.by_key[self.cur]
        mw, mh = (self.map or {}).get("size", [r["width"], r["height"]])
        return r["width"] / mw, r["height"] / mh

    def zoom_fit(self):
        self.view.zoom_fit()

    def zoom_to(self, z, fit=False):
        self.view.zoom_to(z, fit)

    def redraw(self):
        self.view.redraw()

    def _draw_panels(self, cv, scale):
        if self.map:
            sx, sy = self._map_scale()
            for p in self.map["panels"]:
                x, y, pw, ph = [v * scale for v in (p["box"][0] * sx, p["box"][1] * sy, p["box"][2] * sx, p["box"][3] * sy)]
                if not p["visible"]:
                    cv.create_rectangle(x, y, x + pw, y + ph, fill="#202020", stipple="gray50", outline="")
                    if ph > 18:
                        cv.create_text(x + pw / 2, y + ph / 2, text="not seen in the game", fill="#dddddd")
                else:
                    on = p is self.panel
                    cv.create_rectangle(x, y, x + pw, y + ph, outline="#ffd400" if on else "#ffffff",
                                        width=3 if on else 1, dash=() if on else (4, 3))
                    cv.create_text(x + 6, y + 4, text=p["label"], anchor="nw", fill="#ffffff",
                                   font=("Segoe UI", 9, "bold"))
        if self.box and not self.panel:
            x, y, bw, bh = [v * scale for v in self.box]
            cv.create_rectangle(x, y, x + bw, y + bh, outline="#ffd400", width=2)
        self._sel_text()
        self._changed_text()

    def _sel_text(self):
        if self.panel:
            t = f"Panel {self.panel['label']} chosen"
        elif self.box:
            t = "Box: %d x %d pixels" % tuple(self.box[2:])
        else:
            t = "No box yet"
        self.sel_lbl.configure(text=t)

    def _changed_text(self):
        n = len(self._edited_keys())
        self.changed_lbl.configure(text=f"{n} piece{'s' if n != 1 else ''} changed in this pack." if n else "")

    def _edited_keys(self):
        return [k for k, h in self.hist.items() if h]

    # ---------- boxes and panels ----------
    def _img_xy(self, e):
        r = self.by_key[self.cur]
        return self.view.img_xy(e, (r["width"], r["height"]))

    def _press(self, e):
        if self.cur in self.orig:
            self._drag = self._img_xy(e)

    def _motion(self, e):
        if not self._drag:
            return
        (x0, y0), (x1, y1) = self._drag, self._img_xy(e)
        self.cv.delete("band")
        s = self.view.scale
        self.cv.create_rectangle(x0 * s, y0 * s, x1 * s, y1 * s, outline="#ffd400", width=2, dash=(5, 3), tags="band")

    def _release(self, e):
        if not self._drag:
            return
        (x0, y0), (x1, y1) = self._drag, self._img_xy(e)
        self._drag = None
        if abs(x1 - x0) * self.view.scale < 6 and abs(y1 - y0) * self.view.scale < 6:   # a click: pick the panel under it
            self.panel = self._panel_at(x1, y1)
            self.box = self._panel_box(self.panel) if self.panel else None
        else:
            x, y = int(min(x0, x1)), int(min(y0, y1))
            self.box, self.panel = (x, y, max(1, int(max(x0, x1)) - x), max(1, int(max(y0, y1)) - y)), None
        self.redraw()

    def _panel_at(self, x, y):
        if not self.map:
            return None
        sx, sy = self._map_scale()
        for p in self.map["panels"]:
            bx, by, bw, bh = p["box"]
            if p["visible"] and bx * sx <= x < (bx + bw) * sx and by * sy <= y < (by + bh) * sy:
                return p
        return None

    def _panel_box(self, p):
        sx, sy = self._map_scale()
        bx, by, bw, bh = p["box"]
        return round(bx * sx), round(by * sy), round(bw * sx), round(bh * sy)

    # ---------- changes ----------
    def push(self, img, replace=False, k=None):
        k = k or self.cur
        h = self.hist.setdefault(k, [])
        h.append((img, replace or bool(h and h[-1][1])))
        del h[:-UNDO_DEPTH]
        self._row_update(k)
        if k == self.cur:
            self.redraw()

    def _row_update(self, k):
        if self.tree.exists(k):
            self.tree.item(k, text="  " + self._row_text(self.by_key[k]))

    def put_picture(self):
        if not self.box:
            messagebox.showinfo(TITLE, "First " + ("click a panel or " if self.map else "") +
                                "drag a box on the picture to show where your picture goes.")
            return
        png = filedialog.askopenfilename(title="Pick your picture",
                                         filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp"), ("All files", "*.*")])
        if not png:
            return
        try:
            self.push(T.place_picture(self.image(), png, self.box, self.mode.get()))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITLE, f"Can't use that picture: {e}")
            return
        self.status.set(f"Picture placed{' in panel ' + self.panel['label'] if self.panel else ''}. "
                        "Undo last takes it back.")

    def blank(self):
        from PIL import Image
        if not messagebox.askyesno(TITLE, "Replace the whole piece with plain white? (Undo last brings it back.)"):
            return
        self.push(Image.new("RGBA", self.image().size, (255, 255, 255, 255)), replace=True)

    def undo(self):
        if not self.hist.get(self.cur):
            self.status.set("Nothing to undo on this piece.")
            return
        self.hist[self.cur].pop()
        self._row_update(self.cur)
        self.redraw()

    def reset(self):
        if not self.hist.get(self.cur):
            self.status.set("This piece is already the game's original.")
            return
        if messagebox.askyesno(TITLE, "Put this piece back to the game's original? All its changes go."):
            self.hist[self.cur] = []
            self.editor.stop(self.cur)
            self._row_update(self.cur)
            self.redraw()

    # ---------- photo editor round trip ----------
    def _work_folder(self):
        if not self.work_key:
            root = os.path.dirname(T.work_dir("x"))
            taken = set(os.listdir(os.path.dirname(root))) if os.path.isdir(os.path.dirname(root)) else set()
            self.work_key = T.pack_id(self.name.get().strip(), taken)
        d = T.work_dir(self.work_key)
        os.makedirs(d, exist_ok=True)
        return d

    def edit_outside(self):
        r = self.by_key[self.cur]
        path = os.path.join(self._work_folder(), safe_name(r["label"]) + ".png")
        try:
            self.editor.start(self.cur, path, self.image(), (r["width"], r["height"]))
        except OSError as e:
            messagebox.showerror(TITLE, f"Could not open your photo editor: {e}")
            return
        self.status.set(f"Opened in your photo editor: {path}. Save it there (keep PNG); this window updates by itself.")

    def _from_editor(self, k, img):
        cur = self.image(k) if k in self.orig else None
        if cur is None or T.differs(cur, img):
            self.push(img, k=k)

    # ---------- saving ----------
    def _taken_ids(self):
        lib = os.path.join(mm_home(), "mods")
        taken = set(os.listdir(lib)) if os.path.isdir(lib) else set()
        d = logotool.default_mods_dir()
        taken |= set(os.listdir(d)) if os.path.isdir(d) else set()
        return taken | {r["id"] for r in packs.scan() if r["id"]}

    def _write_items(self, folder):
        os.makedirs(folder, exist_ok=True)
        items = []
        for i, k in enumerate(self._edited_keys(), 1):
            p = os.path.join(folder, "piece%02d.png" % i)
            img, replace = self.hist[k][-1]
            img.save(p)
            items.append({"ref": self.by_key[k], "edited": p, "replace": replace})
        return items

    def save(self, add=False):
        if self.saving:
            return
        if not self._edited_keys():
            messagebox.showinfo(TITLE, "Change at least one piece first.")
            return
        name = self.name.get().strip() or "My stadium pack"
        pid, out, z, version, replaces = self.save_target(name, "stadium")
        pack = {"id": pid, "name": name, "author": self.author.get().strip(), "version": version, "kind": "stadium",
                "park": self.park, "items": self._write_items(os.path.join(self._work_folder(), "saved"))}
        self._save_pack(pack, out, add, lambda: self._opened_saved(pid, z, version), zip_path=z, replaces=replaces)

    def pattern(self):
        if self.saving:
            return
        r = self.by_key[self.cur]
        park = self.names.get(self.park, self.park)
        name = f"{park} test pattern"
        add = messagebox.askyesnocancel(TITLE, f"Make a separate pack '{name}' that covers {r['label']} with a "
                                               "labelled grid? Your own pack is not changed.\n\nYes: save it and add "
                                               "it to the mod manager.  No: only save it.")
        if add is None:
            return
        base, taken = T.pack_id(name, set()), self._taken_ids()
        mine = [r for r in packs.scan() if r["id"] == base]    # re-making it replaces our last one, never another
        if mine and all(r.get("made_with") == T.MADE_WITH for r in mine):
            taken.discard(base)
        lib = os.path.join(mm_home(), "mods", base, "mod.json")
        if os.path.isfile(lib):
            try:
                with open(lib, encoding="utf-8-sig") as f:
                    if json.load(f).get("made_with") != T.MADE_WITH:
                        taken.add(base)
            except (OSError, ValueError):
                taken.add(base)
        pid = base if mine and base not in taken else T.pack_id(name, taken)    # ours keeps its id
        folder = os.path.join(self._work_folder(), "pattern")
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, "pattern.png")
        T.test_pattern((r["width"], r["height"])).save(p)
        pack = {"id": pid, "name": name, "author": self.author.get().strip(), "version": "1.0.0", "kind": "stadium",
                "park": self.park, "items": [{"ref": r, "edited": p, "replace": True}]}
        out, z = T.pack_paths(pid, name)
        self._save_pack(pack, out, add, None, zip_path=z)

    def _save_pack(self, pack, out, add, on_saved, labels=None, zip_path=None, replaces=None):
        a, home = self.assets(), mm_home()
        if os.path.isdir(out) and not os.path.isfile(os.path.join(out, "mod.json")) and os.listdir(out):
            messagebox.showerror(TITLE, f"{out} is a folder that is not a pack; give the pack another name.")
            return

        warn = []

        def work():
            T.save_pack(pack, out, assets=a, home=home, zip_path=zip_path, replaces=replaces)
            if replaces and not add:                         # an opened pack that is on stays on, new pictures
                try:
                    T.refresh_if_on(pack["id"], zip_path, home=home)
                except Exception as e:  # noqa: BLE001  (the pack IS saved: say so, then why the manager isn't updated)
                    warn.append(str(e))
            return T.overlaps(out, home=home) if add else []
        self._busy(True)
        self.bg("Saving the pack (each changed piece is compared with the game's own)...", work,
                lambda res, err: self._saved(pack, out, add, on_saved, res, err, labels, zip_path, warn))

    def _busy(self, on):
        self.saving = on
        self.root.configure(cursor="watch" if on else "")
        for w in self.save_btns:
            w.state(["disabled" if on else "!disabled"])
        self.enable_screen()

    def _saved(self, pack, out, add, on_saved, clash, err, labels=None, zip_path=None, warn=()):
        self._busy(False)
        if err:
            self.status.set("Not saved.")
            messagebox.showerror(TITLE, f"The pack was not saved: {err}")
            return
        if on_saved:
            on_saved()
        z = zip_path or out.rstrip("\\/") + ".zip"
        msg = f"Saved '{pack['name']}' in your texture pack folder:\n{z}\n(send this file to share it)"
        if warn:
            msg += "\n\nThe mod manager still has the old copy of this pack: " + "; ".join(warn)
        if add:
            labels = labels or {r["asset"]: r["label"] for r in self.by_key.values()}
            if clash:
                messagebox.showwarning(TITLE, "\n".join(
                    f"This pack and {mid} both change {labels.get(asset, 'the same piece')}; this pack wins (it goes on "
                    "top)." for mid, asset in clash))
            try:
                prof, others = T.manager_profile(home=mm_home(), skip=T.load_mod_id(out))
            except (ValueError, OSError, ModError):
                prof, others = None, []
            if others:
                heavy = [m for m, lo in others if not lo]
                lines = "\n".join(f"  - {m}" + ("   (changes more than looks)" if not lo else "") for m, lo in others)
                if not messagebox.askyesno(TITLE, (
                        f"The mod manager's profile '{prof}' also has these mods turned on:\n{lines}\n\n"
                        "'Apply changes' installs all of them together with this pack"
                        + (" - the ones that change more than looks can take minutes" if heavy else "") + ".\n\n"
                        f"Add this pack to '{prof}' and turn it on?\n(No = the pack stays saved; in the mod manager, "
                        "pick or make a profile and use 'Texture packs...'.)")):
                    self.status.set(f"Saved '{pack['name']}' (not added to the mod manager).")
                    messagebox.showinfo(TITLE, msg)
                    return
            try:
                T.add_to_manager(out, home=mm_home(), zip_path=zip_path)
            except (ValueError, OSError, ModError) as e:
                messagebox.showerror(TITLE, f"Saved, but not added to the mod manager: {e}")
                return
            msg += (f"\n\nIt is turned on at the top of your texture packs in the profile '{prof or 'Default'}'. "
                    "Open the mod manager (an open one updates when you click into it) and click 'Apply changes' "
                    "with the game closed.")
        else:
            try:
                os.startfile(os.path.dirname(z))
            except OSError:
                pass
        self.status.set(f"Saved '{pack['name']}'.")
        messagebox.showinfo(TITLE, msg)


def selftest(out):
    """--selftest <file>: write whether the bundled panel maps load (for checking a built exe)."""
    m = T.panel_map({"asset": "Detroit_FieldWall01_ALB.png", "container": "Stadium05"})
    n = sum(p["visible"] for p in m["panels"]) if m else 0
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"{TITLE}\nmaps folder: {T.MAPS}\nMotor Yard wall panels: {n}\n"
                f"equipment pieces: {len(gear_ui.gear.GEAR)}\n")


def parse_args(argv):
    """{"selftest": file} | {"open": pack zip} | {} from the command line (after the program name)."""
    if len(argv) > 1 and argv[0] in ("--selftest", "--open"):
        return {argv[0][2:]: argv[1]}
    return {}


def main():
    args = parse_args(sys.argv[1:])
    if "selftest" in args:
        selftest(args["selftest"])
        return
    root = tk.Tk()
    errorlog.install(root, TITLE)
    set_icon(root)
    App(root, open_path=args.get("open"))
    root.mainloop()


if __name__ == "__main__":
    main()
