"""'New logo mod' window of the SMB4 Mod Manager: pick PNGs, choose which editor component each replaces, see a
preview, and create an smb4mm mod (tools/smb4/logotool.py does the work; tools/smb4logo.py is the command line)."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from smb4 import logotool

KIND = {"prop": "Prop", "mascot": "Mascot", "shape": "Shape"}
ORDER = {"prop": 0, "mascot": 1, "shape": 2}


class LogoWindow:
    def __init__(self, app):
        self.app = app
        self.w = tk.Toplevel(app.root)
        self.w.title("New logo mod")
        self.w.geometry("760x560")
        self.w.transient(app.root)
        self.rows = []          # dicts: png, var (component display), team (BooleanVar), frame, thumb
        self.choices = []       # display strings
        self.by_display = {}
        self._build()
        threading.Thread(target=self._load_components, daemon=True).start()

    # ---------- layout ----------
    def _build(self):
        w, pad = self.w, {"padx": 8, "pady": 4}
        intro = ("Each logo takes the place of one Mascot, Prop or Shape in the game's logo editor (the game can't "
                 "take extra ones). Pick components you don't use: teams already using one show your logo instead. "
                 "In the game: team > Edit Team Logos > Create Layer > Image > pick the component.")
        ttk.Label(w, text=intro, wraplength=730, foreground="#333").pack(anchor="w", **pad)
        top = ttk.Frame(w)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="Mod name:").pack(side="left")
        self.name = tk.StringVar(value="My logos")
        ttk.Entry(top, textvariable=self.name, width=40).pack(side="left", padx=6)
        self.state = tk.StringVar(value="Reading the game's logo components...")
        ttk.Label(top, textvariable=self.state, foreground="#777").pack(side="right")

        box = ttk.Frame(w)
        box.pack(fill="both", expand=True, padx=8)
        self.canvas = tk.Canvas(box, highlightthickness=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.list = ttk.Frame(self.canvas)
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.list, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.empty = ttk.Label(self.list, text="No logos yet: click 'Add logo PNG...'", foreground="#777")
        self.empty.pack(anchor="w", pady=20)

        bot = ttk.Frame(w)
        bot.pack(fill="x", **pad)
        self.add_btn = ttk.Button(bot, text="Add logo PNG...", command=self.add_pngs)
        self.add_btn.pack(side="left")
        self.create_btn = ttk.Button(bot, text="Create mod", command=self.create)
        self.create_btn.pack(side="right")
        ttk.Button(bot, text="Close", command=self.w.destroy).pack(side="right", padx=6)
        for b in (self.add_btn, self.create_btn):
            b.state(["disabled"])

    def _load_components(self):
        try:
            comps = logotool.picker_components(assets=self.app.manager().assets)
            err = None
        except Exception as e:  # noqa: BLE001  (shown in the window)
            comps, err = [], str(e)
        self.w.after(0, lambda: self._components_ready(comps, err))

    def _components_ready(self, comps, err):
        if err:
            self.state.set("Could not read the game's logo components")
            messagebox.showerror("New logo mod", f"Could not read the game's logo components: {err}", parent=self.w)
            return
        sugg = [s.lower() for s in logotool.SUGGESTED]
        comps = sorted(comps, key=lambda c: (sugg.index(c[1].lower()) if c[1].lower() in sugg else len(sugg),
                                             ORDER[c[0]], c[1].lower()))
        for kind, name, _ in comps:
            d = f"{KIND[kind]}: {name}" + ("  (suggested)" if name.lower() in sugg else "")
            self.choices.append(d)
            self.by_display[d] = name
        self.state.set(f"{len(comps)} components")
        for b in (self.add_btn, self.create_btn):
            b.state(["!disabled"])

    # ---------- rows ----------
    def _taken(self):
        return {self.by_display.get(r["var"].get(), "").lower() for r in self.rows}

    def add_pngs(self):
        ps = filedialog.askopenfilenames(parent=self.w, title="Pick logo PNG(s)", filetypes=[("PNG image", "*.png")])
        for p in ps:
            if len(self.rows) >= logotool.MAX_LOGOS:
                messagebox.showinfo("New logo mod", f"At most {logotool.MAX_LOGOS} logos per mod.", parent=self.w)
                break
            self._add_row(p)

    def _add_row(self, png):
        try:
            thumb = self._thumb(png)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("New logo mod", f"Can't read {os.path.basename(png)}: {e}", parent=self.w)
            return
        self.empty.pack_forget()
        taken = self._taken()
        free = next((d for d in self.choices if d.endswith("(suggested)") and self.by_display[d].lower() not in taken),
                    self.choices[0])
        f = ttk.Frame(self.list, padding=4)
        f.pack(fill="x", anchor="w")
        row = {"png": png, "var": tk.StringVar(value=free), "team": tk.BooleanVar(value=False), "frame": f,
               "thumb": thumb}
        tk.Label(f, image=thumb).pack(side="left")
        mid = ttk.Frame(f)
        mid.pack(side="left", padx=8)
        ttk.Label(mid, text=os.path.basename(png), font=("Segoe UI", 9, "bold")).pack(anchor="w")
        line = ttk.Frame(mid)
        line.pack(anchor="w", pady=2)
        ttk.Label(line, text="replaces").pack(side="left")
        ttk.Combobox(line, textvariable=row["var"], values=self.choices, state="readonly", width=34).pack(side="left", padx=4)
        ttk.Checkbutton(mid, text="Tint with the team colour (leave off to keep your own colours)",
                        variable=row["team"]).pack(anchor="w")
        ttk.Button(f, text="Remove", command=lambda: self._remove(row)).pack(side="right")
        self.rows.append(row)

    def _thumb(self, png):
        from PIL import ImageTk
        return ImageTk.PhotoImage(logotool.preview(png, 96))

    def _remove(self, row):
        row["frame"].destroy()
        self.rows.remove(row)
        if not self.rows:
            self.empty.pack(anchor="w", pady=20)

    # ---------- create ----------
    def create(self):
        if not self.rows:
            messagebox.showinfo("New logo mod", "Add at least one logo PNG first.", parent=self.w)
            return
        name = self.name.get().strip() or "My logos"
        mid = logotool.slug(name)
        out = os.path.join(logotool.default_mods_dir(), mid)
        logos = [{"png": r["png"], "component": self.by_display[r["var"].get()],
                  "tint": "team" if r["team"].get() else "none"} for r in self.rows]
        try:
            mm = self.app.manager()
            logos = logotool.assign(logos, list(self.by_display.values()))
            if os.path.exists(os.path.join(out, "mod.json")):
                if not messagebox.askyesno("New logo mod", f"A mod already exists in {out}. Replace it?", parent=self.w):
                    return
                if mid in mm.state["enabled"]:
                    mm.disable(mid)
                logotool.remove_package(out)
            logotool.make_package(out, mid, name, logos)
            mm.add(out)
            mm.enable(mid)
        except (ValueError, OSError) as e:
            messagebox.showerror("New logo mod", str(e), parent=self.w)
            return
        except Exception as e:  # noqa: BLE001  (ModError and anything unexpected)
            messagebox.showerror("New logo mod", str(e), parent=self.w)
            return
        self.app.log(f"Made logo mod '{name}' in {out}: " +
                     "; ".join(f"{os.path.basename(lg['png'])} -> {lg['component']}" for lg in logos))
        self.app.refresh()
        messagebox.showinfo("New logo mod", f"Made '{name}' and turned it on.\n\nClick 'Apply changes' to install it "
                            "(game closed). In the game: a team's Edit Team Logos > Create Layer > Image, then pick "
                            + ", ".join(lg["component"] for lg in logos) + ".", parent=self.w)
        self.w.destroy()
