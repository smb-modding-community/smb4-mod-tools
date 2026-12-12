"""The equipment screen of the SMB4 Texture Tool: pick a piece of gear from pictures, paint it in your own photo
editor with red / green / blue for its colour zones (black = no colour; unpainted parts keep the game's own), see it
in sample team colours,
save a pack. The ball has fixed colours: what you paint is what you get. Library: tools/smb4/gear.py."""
import os
import tkinter as tk
from tkinter import messagebox, ttk

from smb4 import gear, texturetool as T
from smb4texture_view import EditorWatch, PictureView, safe_name

TILE = 92
PREVIEW = 230
UNDO_DEPTH = 12
GROUPS = [("Catcher's gear and guards", lambda k: k in ("chest_protector", "shin_guards", "elbow_guard", "ankle_guard")),
          ("Batting gloves", lambda k: k.startswith("batting_glove")),
          ("Cleats", lambda k: k.startswith("cleats")),
          ("Bats", lambda k: k.startswith("bat_")),
          ("Ball", lambda k: k == "ball")]
CHIP = ["#ff0000", "#00c000", "#0000ff"]
SCOPE = {"slot": "Replaces this style for every player who wears it.", "everyone": gear.EVERYONE + "."}
HELP = ("Pick a piece of gear on the left and paint it in your own photo editor: red, green and blue mark its colour "
        "zones (black = no colour; what you leave unpainted keeps the game's own); the game fills each zone with the colours named on the right. The ball "
        "keeps the colours you paint. Save makes a pack (a mod + a .zip to share); the SMB4 Mod Manager turns it on. "
        "Texture packs only change looks: fine for online play.")


class GearScreen:
    def __init__(self, app):
        self.app = a = app
        self.title = a.root.title()
        self.hist = {}                  # key -> [paint image] (upright RGBA, item size); [-1] is the current one
        self.guides, self.hints = {}, {}   # key -> guide (L) / game zone hint (RGBA)
        self.game = {}                     # key -> the game's own zone images (L): kept where the paint is the guide
        self.cur, self.which, self.saved_id = None, 0, None
        self.photos, self.tiles = {}, {}
        self.editor = EditorWatch(a.root, a.status.set, lambda k: gear.ITEMS[k]["label"], self._from_editor)
        a.enable_screen = lambda: self._enable(self.cur in self.guides)
        a.save = self.save
        self._build()
        a.bottom_bar("My equipment pack")
        self._load_tiles()

    # ---------- layout ----------
    def _build(self):
        a, b = self.app, self.app.body
        a.help_lbl.configure(text=HELP)
        left = ttk.Frame(b)
        left.pack(side="left", fill="y", padx=(8, 4))
        gc = tk.Canvas(left, width=3 * (TILE + 18), highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=gc.yview)
        gc.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        gc.pack(side="left", fill="y", expand=True)
        grid = ttk.Frame(gc)
        gc.create_window(0, 0, window=grid, anchor="nw")
        grid.bind("<Configure>", lambda e: gc.configure(scrollregion=gc.bbox("all")))
        gc.bind_all("<MouseWheel>", lambda e: self._grid_wheel(gc, e), add="+")
        self.grid_cv = gc
        row = 0
        for title, pick in GROUPS:
            ttk.Label(grid, text=title, font=("Segoe UI", 10, "bold")).grid(row=row, column=0, columnspan=3,
                                                                           sticky="w", pady=(8, 2))
            row += 1
            items = [g for g in gear.GEAR if pick(g["key"])]
            for i, g in enumerate(items):
                t = tk.Button(grid, text=self._tile_text(g), compound="top", wraplength=TILE + 8, width=TILE + 8,
                              height=TILE + 34, relief="groove", bg="#f4f4f4", font=("Segoe UI", 8),
                              command=lambda k=g["key"]: self.choose(k))
                t.grid(row=row + i // 3, column=i % 3, padx=2, pady=2)
                self.tiles[g["key"]] = t
            row += -(-len(items) // 3)

        right = ttk.Frame(b, width=260)
        right.pack(side="right", fill="y", padx=(4, 8))
        right.pack_propagate(False)
        self.item_lbl = ttk.Label(right, text="", font=("Segoe UI", 11, "bold"), wraplength=250)
        self.item_lbl.pack(anchor="w")
        self.notes = ttk.Label(right, text="", wraplength=250, foreground="#333")
        self.notes.pack(anchor="w", pady=(2, 2))
        self.mirror = ttk.Label(right, text="", wraplength=250, foreground="#b35900")
        self.mirror.pack(anchor="w")
        self.legend = ttk.Frame(right)
        self.legend.pack(anchor="w", fill="x", pady=6)
        self.btns = []
        for text, cmd in (("Edit in my photo editor", self.edit_outside), ("Undo last", self.undo),
                          ("Start over", self.reset)):
            w = ttk.Button(right, text=text, command=cmd)
            w.pack(fill="x", pady=2)
            self.btns.append(w)
        self.hint_on = tk.BooleanVar(value=False)
        self.hint_cb = ttk.Checkbutton(right, text="Show where the game puts each colour", variable=self.hint_on,
                                       command=self.redraw)
        self.hint_cb.pack(anchor="w", pady=(4, 0))
        self.sex = tk.IntVar(value=0)
        self.sex_box = ttk.Frame(right)                    # only for items with separate male/female pictures
        for v, txt in ((0, "Male"), (1, "Female")):
            ttk.Radiobutton(self.sex_box, text=txt, value=v, variable=self.sex, command=self._sex).pack(side="left")
        self.prev_title = ttk.Label(right, text="", foreground="#555", wraplength=250)
        self.prev_title.pack(anchor="w", pady=(10, 2))
        self.prev = tk.Label(right, bg="#4a4a4a")
        self.prev.pack(anchor="w")
        self.changed_lbl = ttk.Label(right, text="", wraplength=250, foreground="#2e7d32")
        self.changed_lbl.pack(anchor="w", pady=(8, 0))
        self._enable(False)

        mid = ttk.Frame(b)
        mid.pack(side="left", fill="both", expand=True)
        self.view = PictureView(mid, self.shown_image)
        self.view_lbl = ttk.Label(self.view.bar, text="Pick a piece of gear on the left.", font=("Segoe UI", 10, "bold"))
        self.view_lbl.pack(side="left", padx=10)

    def _grid_wheel(self, gc, e):
        w = e.widget
        while w is not None and w is not gc and not isinstance(w, str):
            w = getattr(w, "master", None)
        if w is gc:
            gc.yview_scroll(-e.delta // 120, "units")

    def _tile_text(self, g):
        return g["label"] + ("\n(changed)" if self.hist.get(g["key"]) else "\n")

    def _enable(self, on):
        on = on and not self.app.saving
        for w in self.btns + [self.hint_cb]:
            w.state(["!disabled" if on else "disabled"])
        if self.cur and gear.ITEMS[self.cur]["fixed"]:
            self.hint_cb.state(["disabled"])

    # ---------- tiles ----------
    def _load_tiles(self):
        a = self.app.assets()
        if not a:
            self.app.status.set("Game not found: click Change... and pick the Super Mega Baseball 4 folder.")
            return

        def work():
            for g in gear.GEAR:
                try:
                    if g["fixed"]:
                        img = gear.guide(g, assets=a).convert("RGBA")
                    else:
                        img = gear.preview(g, gear.game_zones(g, assets=a), base=gear.guide(g, assets=a))
                    img.thumbnail((TILE, TILE))
                except Exception:  # noqa: BLE001  (a plain tile instead)
                    img = None
                self.app.q.put(lambda g=g, img=img: self._tile(g, img))
            return len(gear.GEAR)
        self.app.bg("Drawing the gear pictures...", work,
                    lambda n, err: self.app.status.set(f"Could not read the gear: {err}" if err else
                                                       f"{n} pieces of gear. Click one to paint it."))

    def reload(self):
        """Another game folder: read the pictures again (paints are kept)."""
        self.guides, self.hints, self.game, self.cur = {}, {}, {}, None
        self._enable(False)
        self._load_tiles()

    def _tile(self, g, img):
        from PIL import Image, ImageTk
        tile = Image.new("RGBA", (TILE, TILE), (90, 90, 90, 255))
        if img is not None:
            tile.alpha_composite(img, ((TILE - img.width) // 2, (TILE - img.height) // 2))
        self.photos[g["key"]] = ImageTk.PhotoImage(tile)
        self.tiles[g["key"]].configure(image=self.photos[g["key"]])

    # ---------- one item ----------
    def choose(self, k):
        if k == self.cur:
            return
        g = gear.ITEMS[k]
        self.cur = k
        self.item_lbl.configure(text=g["label"])
        self.view_lbl.configure(text=g["label"])
        for t_k, t in self.tiles.items():
            t.configure(bg="#ffe9a8" if t_k == k else "#f4f4f4")
        notes = [g.get("note", "") + "." if g["scope"] == "everyone" else SCOPE["slot"],
                 gear.COLOURS.get(g["colours"], "")]
        self.notes.configure(text=" ".join(n for n in notes if n))
        self.mirror.configure(text=g["mirror_note"])
        self._legend(g)
        if g["guides"] == 2:
            self.sex_box.pack(anchor="w", after=self.hint_cb)
        else:
            self.sex_box.pack_forget()
        self.prev_title.configure(text="What you paint is what you get:" if g["fixed"] else
                                  "Preview in sample team colours (navy, gold, white):")
        if k in self.guides:
            self._shown()
            return
        self._enable(False)
        a, which = self.app.assets(), self.which

        def work():
            gd = gear.guide(g, which, a)
            if g["fixed"]:
                return gd, None, None
            return gd, gear.hint(g, which, a), gear.game_zones(g, which, a)
        self.app.bg(f"Opening {g['label']}...", work, lambda res, err: self._opened(k, res, err))

    def _opened(self, k, res, err):
        if err:
            self.app.status.set(f"Could not open this piece: {err}. Click it again to retry.")
            if k == self.cur:
                self.cur = None
            return
        self.guides[k], self.hints[k], self.game[k] = res
        if k == self.cur:
            self._shown()

    def _shown(self):
        g = gear.ITEMS[self.cur]
        self._enable(True)
        self.view.zoom_fit()
        self._preview()
        self.app.status.set(f"{g['label']}: " + ("click 'Edit in my photo editor' and paint the ball." if g["fixed"]
                                                 else "click 'Edit in my photo editor' and paint the zones in red, "
                                                      "green and blue."))

    def _legend(self, g):
        for w in self.legend.winfo_children():
            w.destroy()
        if g["fixed"]:
            ttk.Label(self.legend, text="Fixed colours: what you paint is what you get.", wraplength=250,
                      font=("Segoe UI", 9, "bold")).pack(anchor="w")
            return
        ttk.Label(self.legend, text="Paint with:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        for i, z in enumerate(g["zones"]):
            row = ttk.Frame(self.legend)
            row.pack(anchor="w", pady=1)
            tk.Label(row, bg=CHIP[i], width=3, relief="solid", bd=1).pack(side="left")
            ttk.Label(row, text=f"  {('red', 'green', 'blue')[i]}  =  {z['label']}").pack(side="left")
        row = ttk.Frame(self.legend)
        row.pack(anchor="w", pady=1)
        tk.Label(row, bg="#000000", width=3, relief="solid", bd=1).pack(side="left")
        ttk.Label(row, text="  black  =  no colour").pack(side="left")
        ttk.Label(self.legend, text="Unpainted parts keep the game's own colours.", wraplength=250).pack(anchor="w")

    def _sex(self):
        self.which = self.sex.get()
        k, self.cur = self.cur, None
        self.guides.pop(k, None)
        self.game.pop(k, None)
        self.choose(k)

    # ---------- the picture ----------
    def paint(self, k=None):
        k = k or self.cur
        if self.hist.get(k):
            return self.hist[k][-1]
        return self.guides[k].convert("RGBA")

    def shown_image(self):
        if self.cur not in self.guides:
            return None
        img = self.paint()
        if self.hint_on.get() and self.hints.get(self.cur) is not None:
            img = img.copy()
            img.alpha_composite(self.hints[self.cur].resize(img.size))
        return img

    def redraw(self):
        self.view.redraw()
        self._preview()
        n = len([k for k, h in self.hist.items() if h])
        self.changed_lbl.configure(text=f"{n} piece{'s' if n != 1 else ''} of gear changed in this pack." if n else "")

    def _preview(self):
        from PIL import ImageTk
        if self.cur not in self.guides:
            return
        g = gear.ITEMS[self.cur]
        p = self.paint()
        img = p.copy() if g["fixed"] else gear.preview(g, self.zones(self.cur, p), base=self.guides[self.cur])
        img.thumbnail((PREVIEW, PREVIEW))
        self._prev_photo = ImageTk.PhotoImage(img)
        self.prev.configure(image=self._prev_photo)

    def zones(self, k, paint):
        """Zone images of a paint: the formula where painted, the game's own masks where the paint is still the guide
        the tool wrote out (gear.zones_from_paint)."""
        g = gear.ITEMS[k]
        if k not in self.guides or self.game.get(k) is None:     # after reload(): read them again
            a = self.app.assets()
            self.guides[k], self.game[k] = gear.guide(g, self.which, a), gear.game_zones(g, self.which, a)
            self.hints.setdefault(k, None)
        return gear.zones_from_paint(paint, len(g["zones"]), guide=self.guides[k], game=self.game[k])

    def push(self, img, k=None):
        k = k or self.cur
        h = self.hist.setdefault(k, [])
        h.append(img.convert("RGBA"))
        del h[:-UNDO_DEPTH]
        self.tiles[k].configure(text=self._tile_text(gear.ITEMS[k]))
        if k == self.cur:
            self.redraw()

    def undo(self):
        if not self.hist.get(self.cur):
            self.app.status.set("Nothing to undo on this piece.")
            return
        self.hist[self.cur].pop()
        self.tiles[self.cur].configure(text=self._tile_text(gear.ITEMS[self.cur]))
        self.redraw()

    def reset(self):
        if not self.hist.get(self.cur):
            self.app.status.set("This piece is already the game's own.")
            return
        if messagebox.askyesno(self.title, "Start this piece over? All its changes go."):
            self.hist[self.cur] = []
            self.editor.stop(self.cur)
            self.tiles[self.cur].configure(text=self._tile_text(gear.ITEMS[self.cur]))
            self.redraw()

    # ---------- photo editor round trip ----------
    def edit_outside(self):
        g = gear.ITEMS[self.cur]
        path = os.path.join(self.app._work_folder(), safe_name(g["label"]) + ".png")
        try:
            self.editor.start(self.cur, path, self.paint(), tuple(g["size"]))
        except OSError as e:
            messagebox.showerror(self.title, f"Could not open your photo editor: {e}")
            return
        self.app.status.set(f"Opened in your photo editor: {path}. Paint, save it there (keep PNG); this window "
                            "updates by itself.")

    def _from_editor(self, k, img):
        cur = self.paint(k) if (self.hist.get(k) or k in self.guides) else None
        if cur is None or T.differs(cur, img):
            self.push(img, k=k)

    # ---------- saving ----------
    def items(self, folder):
        """Pack items of every changed piece: zone pictures for gear, the picture itself for the ball."""
        os.makedirs(folder, exist_ok=True)
        out = []
        for k, h in self.hist.items():
            if not h:
                continue
            g = gear.ITEMS[k]
            if g["fixed"]:
                p = os.path.join(folder, k + ".png")
                h[-1].save(p)
                out.append({"ref": gear.ref(g), "edited": p, "replace": False})
                continue
            zs = []
            for i, z in enumerate(self.zones(k, h[-1]), 1):
                p = os.path.join(folder, "%s_zone%d.png" % (k, i))
                z.save(p)
                zs.append(p)
            painted = os.path.join(folder, "%s_painted.png" % k)
            gear.painted_mask(h[-1], self.guides[k]).save(painted)
            out.append({"ref": gear.ref(g), "zones": zs, "painted": painted})
        return out

    def save(self, add=False):
        a = self.app
        if a.saving:
            return
        if not any(self.hist.values()):
            messagebox.showinfo(self.title, "Change at least one piece of gear first.")
            return
        name = a.name.get().strip() or "My equipment pack"
        if self.saved_id and not a.opened:
            a.saved_id = self.saved_id
        pid, out, z, version, replaces = a.save_target(name, "equipment")
        pack = {"id": pid, "name": name, "author": a.author.get().strip(), "version": version, "kind": "equipment",
                "items": self.items(os.path.join(a._work_folder(), "saved"))}
        labels = {p: g["label"] for g in gear.GEAR for z in g["zones"] for p in z["masks"] + g["base_flatten"]}
        labels[gear.BALL_ASSET] = "the ball"
        a._save_pack(pack, out, add, lambda: (setattr(self, "saved_id", pid), a._opened_saved(pid, z, version)),
                     labels, zip_path=z, replaces=replaces)
