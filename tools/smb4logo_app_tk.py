"""OLD Tk window of the SMB4 Logo Tool (kept until 2.1.0 is accepted; the window is smb4logo_app.py).
SMB4 Logo Tool: turn your own PNG logos into a mod that makes them pickable in Super Mega Baseball 4's logo editor.
Logos only change looks. Separate from the mod manager: it saves a logo mod (folder + .zip) and can add it to the mod
manager's list, where you turn it on and Apply like any mod.

Run: python -I tools/smb4logo_app.py        Build the exe: tools/build_exe.ps1 -App logo
Each logo takes the place of one Mascot, Prop or Shape (the game can't take extra ones); you pick which one from
pictures of the game's own pieces, and can give it a new name in the game. Library: tools/smb4/logotool.py.
"""
import json
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site  # noqa: E402

sys.path.append(site.getusersitepackages())
from smb4 import errorlog, logotool, modmgr  # noqa: E402
from smb4.modmgr import Manager, ModError  # noqa: E402

VERSION = "2.0.0"
TITLE = f"SMB4 Logo Tool {VERSION}"
KIND = {"prop": "Prop", "mascot": "Mascot", "shape": "Shape"}
TABS = ("prop", "mascot", "shape")


def roles_text(roles):
    n = sum(r != "keep" for r in roles)
    return ("2 colours" if n >= 2 else "1 colour") + (" + kept outline" if "keep" in roles else "")


def mm_home():
    """The mod manager's shared state folder (modmgr.state_home: same one as its window and command line)."""
    return modmgr.state_home(say=None)


def find_game_dir():
    """The mod manager's chosen game folder if it has one, else the auto-detected one."""
    try:
        g = json.load(open(os.path.join(mm_home(), "settings.json"))).get("game")
        if g and os.path.isdir(os.path.join(g, "D3D12", "assets")):
            return g
    except (OSError, ValueError, ModError):   # ModError: old states disagree; shown on 'add'
        pass
    return modmgr.find_game()[0]


def set_icon(root):
    try:
        from PIL import ImageTk
        from smb4.icon import draw
        root._icons = [ImageTk.PhotoImage(draw(n)) for n in (16, 32, 64)]
        root.iconphoto(True, *root._icons)
    except Exception:  # noqa: BLE001  (an icon is never worth failing over)
        pass


class PiecePicker:
    """A grid of the game's Mascots/Props/Shapes; calls on_pick(piece) with the one clicked."""
    COLS, CELL = 9, 80

    def __init__(self, app, current, taken, on_pick):
        self.app, self.on_pick, self.taken = app, on_pick, taken
        self.w = tk.Toplevel(app.root)
        self.w.title("Pick the piece your logo replaces")
        self.w.geometry(f"{self.COLS * self.CELL + 60}x640")
        self.w.transient(app.root)
        self.w.grab_set()
        ttk.Label(self.w, text="Click the piece your logo takes the place of. Teams that use it will show your logo "
                               "while the mod is on, so pick one you don't use. Greyed = already used in this mod.",
                  wraplength=self.COLS * self.CELL + 20, foreground="#333").pack(anchor="w", padx=8, pady=6)
        nb = ttk.Notebook(self.w)
        nb.pack(fill="both", expand=True, padx=8)
        self.hover = tk.StringVar(value=" ")
        ttk.Label(self.w, textvariable=self.hover, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=8, pady=6)
        for kind in TABS:
            f = ttk.Frame(nb)
            nb.add(f, text=KIND[kind] + "s")
            self._grid(f, [p for p in app.pieces if p["type"] == kind], current)
            if current and current["type"] == kind:
                nb.select(f)

    def _grid(self, parent, pieces, current):
        cv = tk.Canvas(parent, highlightthickness=0, bg="#5a5a5a")
        sb = ttk.Scrollbar(parent, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        C = self.CELL
        for i, p in enumerate(pieces):
            x, y = (i % self.COLS) * C + 4, (i // self.COLS) * C + 4
            fill = "#2e7d32" if current is p else ("#3a3a3a" if p["name"].lower() in self.taken else "#6e6e6e")
            cv.create_rectangle(x, y, x + C - 6, y + C - 6, fill=fill, outline="", tags=(f"p{i}", "cell"))
            cv.create_image(x + (C - 6) // 2, y + (C - 6) // 2, image=self.app.photo(p, gray=p["name"].lower() in self.taken),
                            tags=(f"p{i}",))
            cv.tag_bind(f"p{i}", "<Button-1>", lambda e, p=p: self._pick(p))
            cv.tag_bind(f"p{i}", "<Enter>", lambda e, p=p: self.hover.set(
                f"{KIND[p['type']]}: {p['label']}   (game colours: {roles_text(p['roles'])})"
                + ("   - already used in this mod" if p["name"].lower() in self.taken else "")))
        rows = (len(pieces) + self.COLS - 1) // self.COLS
        cv.configure(scrollregion=(0, 0, self.COLS * C, rows * C + 8))
        cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>", lambda ev: cv.yview_scroll(-ev.delta // 120, "units")))
        cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))

    def _pick(self, p):
        if p["name"].lower() in self.taken:
            return
        self.w.grab_release()
        self.w.destroy()
        self.on_pick(p)


class App:
    def __init__(self, root):
        self.root = root
        root.title(TITLE)
        root.geometry("860x640")
        root.minsize(760, 520)
        self.game = find_game_dir()
        self.pieces, self.by_name, self._photos = [], {}, {}
        self.rows = []
        self._build()
        self._load()

    # ---------- setup ----------
    def assets(self):
        return os.path.join(self.game, "D3D12", "assets") if self.game else None

    def _build(self):
        r, pad = self.root, {"padx": 8, "pady": 4}
        top = ttk.Frame(r)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="Game folder:").pack(side="left")
        self.game_lbl = ttk.Label(top, text=self.game or "NOT FOUND - click Change...", foreground="#555")
        self.game_lbl.pack(side="left", padx=6)
        ttk.Button(top, text="Change...", command=self.pick_game).pack(side="right")
        intro = ("Your PNG logos become pieces you can pick in the game's logo editor (a team > Edit Team Logos > "
                 "Create Layer > Image). Each logo takes the place of one Mascot, Prop or Shape and can get its own "
                 "name. The result is a mod: add it to the SMB4 Mod Manager, turn it on and Apply. Logos only change looks: fine for online play.")
        ttk.Label(r, text=intro, wraplength=830, foreground="#333").pack(anchor="w", **pad)
        nm = ttk.Frame(r)
        nm.pack(fill="x", **pad)
        ttk.Label(nm, text="Mod name:").pack(side="left")
        self.name = tk.StringVar(value="My logos")
        ttk.Entry(nm, textvariable=self.name, width=40).pack(side="left", padx=6)
        self.state = tk.StringVar(value="")
        ttk.Label(nm, textvariable=self.state, foreground="#777").pack(side="right")

        box = ttk.Frame(r)
        box.pack(fill="both", expand=True, padx=8)
        self.canvas = tk.Canvas(box, highlightthickness=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.list = ttk.Frame(self.canvas)
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.list, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.empty = ttk.Label(self.list, text="No logos yet: click 'Add logo PNGs...'", foreground="#777")
        self.empty.pack(anchor="w", pady=20)

        bot = ttk.Frame(r)
        bot.pack(fill="x", **pad)
        self.add_btn = ttk.Button(bot, text="Add logo PNGs...", command=self.add_pngs)
        self.add_btn.pack(side="left")
        self.save_btn = ttk.Button(bot, text="Save mod", command=self.save)
        self.save_btn.pack(side="right")
        self.to_mm = tk.BooleanVar(value=True)
        ttk.Checkbutton(bot, text="Add it to the SMB4 Mod Manager and turn it on", variable=self.to_mm).pack(side="right", padx=8)
        for b in (self.add_btn, self.save_btn):
            b.state(["disabled"])

    def pick_game(self):
        p = filedialog.askdirectory(title="Pick the 'Super Mega Baseball 4' folder")
        if p and os.path.isdir(os.path.join(p, "D3D12", "assets")):
            self.game = os.path.normpath(p)
            self.game_lbl.configure(text=self.game)
            self._load()
        elif p:
            messagebox.showerror(TITLE, "That folder has no D3D12\\assets inside. Pick the game's main folder.")

    def _load(self):
        if not self.game:
            self.state.set("Game not found: click Change...")
            return
        self.state.set("Reading the game's logo pieces...")
        for b in (self.add_btn, self.save_btn):
            b.state(["disabled"])

        def work():
            try:
                cat = logotool.catalog(self.assets(), on_progress=lambda i, n: self.root.after(
                    0, lambda: self.state.set(f"Reading the game's logo pieces... {i}/{n}")))
                self.root.after(0, lambda: self._loaded(cat, None))
            except Exception as e:  # noqa: BLE001  (shown in the window)
                self.root.after(0, lambda e=e: self._loaded([], str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, cat, err):
        if err:
            self.state.set("Could not read the game's logo pieces")
            messagebox.showerror(TITLE, f"Could not read the game's logo pieces: {err}")
            return
        self.pieces = cat
        self.by_name = {p["name"].lower(): p for p in cat}
        self.state.set(f"{len(cat)} pieces you can replace")
        for b in (self.add_btn, self.save_btn):
            b.state(["!disabled"])

    def photo(self, piece, gray=False, size=None):
        from PIL import Image, ImageTk
        key = (piece["name"], gray, size)
        if key not in self._photos:
            img = piece["image"] if not size else piece["image"].resize((size, size), Image.LANCZOS)
            if gray:
                img = Image.blend(img, Image.new("RGBA", img.size, (58, 58, 58, img.getchannel("A").getextrema()[1])), 0.6)
            self._photos[key] = ImageTk.PhotoImage(img)
        return self._photos[key]

    # ---------- logo rows ----------
    def _taken(self, but=None):
        return {r["piece"]["name"].lower() for r in self.rows if r is not but}

    def add_pngs(self):
        for p in filedialog.askopenfilenames(title="Pick logo PNG(s)", filetypes=[("PNG image", "*.png")]):
            if len(self.rows) >= len(self.pieces):
                break
            self._add_row(p)

    def _next_free(self):
        taken = self._taken()
        for s in logotool.SUGGESTED:
            if s.lower() in self.by_name and s.lower() not in taken:
                return self.by_name[s.lower()]
        return next(p for p in self.pieces if p["name"].lower() not in taken and "keep" in p["roles"])

    def _add_row(self, png):
        from PIL import ImageTk
        try:
            thumb = ImageTk.PhotoImage(logotool.preview(png, 96))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(TITLE, f"Can't read {os.path.basename(png)}: {e}")
            return
        self.empty.pack_forget()
        piece = self._next_free()
        f = ttk.Frame(self.list, padding=4)
        f.pack(fill="x", anchor="w")
        row = {"png": png, "piece": piece, "frame": f, "thumb": thumb, "label": tk.StringVar(value=piece["label"]),
               "auto_label": piece["label"]}
        tk.Label(f, image=thumb).pack(side="left")
        mid = ttk.Frame(f)
        mid.pack(side="left", padx=10, fill="x", expand=True)
        ttk.Label(mid, text=os.path.basename(png), font=("Segoe UI", 9, "bold")).pack(anchor="w")
        line = ttk.Frame(mid)
        line.pack(anchor="w", pady=2)
        ttk.Label(line, text="Replaces:").pack(side="left")
        row["piece_img"] = tk.Label(line, bg="#6e6e6e")
        row["piece_img"].pack(side="left", padx=4)
        row["piece_txt"] = ttk.Label(line, width=26)
        row["piece_txt"].pack(side="left")
        ttk.Button(line, text="Choose...", command=lambda: self._choose(row)).pack(side="left", padx=4)
        line2 = ttk.Frame(mid)
        line2.pack(anchor="w", pady=2)
        ttk.Label(line2, text="Name in the game:").pack(side="left")
        ttk.Entry(line2, textvariable=row["label"], width=28).pack(side="left", padx=4)
        row["mode"] = tk.StringVar(value="own")
        modes = ttk.Frame(mid)
        modes.pack(anchor="w", pady=2)
        ttk.Label(modes, text="Colours:").pack(side="left")
        for val, txt in (("own", "keep my logo's colours"), ("game", "colour it in the game, like the built-in pieces")):
            ttk.Radiobutton(modes, text=txt, value=val, variable=row["mode"],
                            command=lambda: self._mode_changed(row)).pack(side="left", padx=4)
        row["game"] = ttk.Frame(mid)          # filled when "game" is chosen
        ttk.Button(f, text="Remove", command=lambda: self._remove(row)).pack(side="right", anchor="n")
        self.rows.append(row)
        self._show_piece(row)

    # ---------- game colours ----------
    AREA_TXT = {"colour1": "Colour 1", "colour2": "Colour 2", "keep": "Keep as is"}

    def _mode_changed(self, row):
        g = row["game"]
        if row["mode"].get() != "game":
            g.pack_forget()
            return
        if "cols" not in row:
            try:
                row["cols"], _ = logotool.palette(row["png"])
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(TITLE, f"Can't read the colours of {os.path.basename(row['png'])}: {e}")
                row["mode"].set("own")
                return
            row["areas"] = [tk.StringVar(value=self.AREA_TXT[a]) for a in logotool.default_areas(row["cols"])]
            top = ttk.Frame(g)
            top.pack(anchor="w")
            row["gprev"] = tk.Label(top, bg="#9a9a9a")
            row["gprev"].pack(side="left", padx=(0, 8))
            sw = ttk.Frame(top)
            sw.pack(side="left", anchor="n")
            ttk.Label(sw, text="Which of your logo's colours does the game recolour?").grid(row=0, column=0, columnspan=4, sticky="w")
            for i, (c, var) in enumerate(zip(row["cols"], row["areas"])):
                r_, c_ = 1 + i // 2, (i % 2) * 2
                cell = ttk.Frame(sw)
                cell.grid(row=r_, column=c_, sticky="w", padx=(0, 12), pady=1)
                tk.Label(cell, bg="#%02x%02x%02x" % c["rgb"], width=3, relief="solid", bd=1).pack(side="left")
                cb = ttk.Combobox(cell, textvariable=var, values=list(self.AREA_TXT.values()), state="readonly", width=11)
                cb.pack(side="left", padx=4)
                cb.bind("<<ComboboxSelected>>", lambda e: self._game_preview(row))
            row["gnote"] = ttk.Label(g, foreground="#555", wraplength=520)
            row["gnote"].pack(anchor="w", pady=(2, 0))
        g.pack(anchor="w", pady=(2, 4))
        self._game_preview(row)

    def _areas(self, row):
        back = {v: k for k, v in self.AREA_TXT.items()}
        return [back[v.get()] for v in row["areas"]]

    def _game_preview(self, row):
        from PIL import ImageTk
        if row["mode"].get() != "game" or "cols" not in row:
            return
        roles = row["piece"]["roles"]
        layers = logotool.split_layers(row["png"], self._areas(row), roles)
        c1, c2 = logotool.PREVIEW_COLOURS
        row["gimg"] = ImageTk.PhotoImage(logotool.render_game_colours(layers, roles, c1, c2, 96))
        row["gprev"].configure(image=row["gimg"])
        have = [r for r in ("colour1", "colour2", "keep") if r in roles]
        note = ("Preview with example colours (Colour 1 green, Colour 2 gold); in the game you pick them like for any "
                "piece. This piece has " + ", ".join(self.AREA_TXT[r] if r != "keep" else "a kept layer" for r in have) + ".")
        used = set(self._areas(row))
        if "colour2" in used and "colour2" not in roles:
            note += " It has no Colour 2: those parts use Colour 1 (choose a piece with 3 layers for two colours)."
        if "keep" in used and "keep" not in roles:
            note += " It has no kept layer: 'Keep as is' parts use Colour 1."
        row["gnote"].configure(text=note)

    def _show_piece(self, row):
        p = row["piece"]
        row["piece_img"].configure(image=self.photo(p, size=40))
        row["piece_txt"].configure(text=f"{KIND[p['type']]}: {p['label']}")

    def _choose(self, row):
        def picked(p):
            if row["label"].get().strip() in ("", row["auto_label"]):   # name not typed by the user: follow the piece
                row["label"].set(p["label"])
            row["piece"], row["auto_label"] = p, p["label"]
            self._show_piece(row)
            self._game_preview(row)
        PiecePicker(self, row["piece"], self._taken(but=row), picked)

    def _remove(self, row):
        row["frame"].destroy()
        self.rows.remove(row)
        if not self.rows:
            self.empty.pack(anchor="w", pady=20)

    # ---------- save ----------
    def save(self):
        if not self.rows:
            messagebox.showinfo(TITLE, "Add at least one logo PNG first.")
            return
        name = self.name.get().strip() or "My logos"
        mid = logotool.slug(name)
        out = os.path.join(logotool.default_mods_dir(), mid)
        logos = []
        for r in self.rows:
            label = r["label"].get().strip()
            lg = {"png": r["png"], "component": r["piece"]["name"], "tint": "none",
                  "label": None if label in ("", r["piece"]["label"]) else label}
            if r["mode"].get() == "game":
                lg["areas"] = self._areas(r)
            logos.append(lg)
        try:
            logos = logotool.assign(logos, {p["name"]: p["roles"] for p in self.pieces})
            if os.path.exists(os.path.join(out, "mod.json")):
                if not messagebox.askyesno(TITLE, f"A mod called '{name}' already exists in {out}. Replace it?"):
                    return
                logotool.remove_package(out)
            logotool.make_package(out, mid, name, logos)
            z = logotool.zip_package(out)
            added = ""
            if self.to_mm.get():
                mm = Manager(home=mm_home(), assets=self.assets(),
                             manifest=os.path.normpath(os.path.join(self.game, "..", "..", f"appmanifest_{modmgr.APPID}.acf")),
                             on_log=lambda m: None)
                mm.add(out)
                mm.enable(mid)
                added = ("\n\nIt is in the SMB4 Mod Manager's list, turned on. Open the mod manager (an open one updates "
                         "when you click into it) and click 'Apply changes' with the game closed.")
        except (ValueError, OSError, ModError) as e:
            messagebox.showerror(TITLE, str(e))
            return
        picks = ", ".join(f"{KIND[self.by_name[lg['component'].lower()]['type']]} '{lg.get('label') or self.by_name[lg['component'].lower()]['label']}'"
                          for lg in logos)
        messagebox.showinfo(TITLE, f"Saved '{name}':\n{out}\n{z} (to share)" + added +
                            f"\n\nIn the game: a team > Edit Team Logos > Create Layer > Image, then pick {picks}.")


def main():
    root = tk.Tk()
    errorlog.install(root, TITLE)
    set_icon(root)
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
