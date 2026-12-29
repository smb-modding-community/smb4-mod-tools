"""The SMB4 Logo Tool window's API (2.1): every button of the page (tools/ui/logo.html) as a method here.

The page calls `pywebview.api.<method>(...)` and gets {"ok": value} or {"error": text} back (smb4.uiapi.Bridge).
Each logo row replaces one Mascot/Prop/Shape of the game's logo editor (logotool.assign), gets a name in the game and
keeps its own colours ("own") or is coloured in the game ("game": each of its colours -> colour1 / colour2 / keep).
load() is a job (progress lines, then a 'catalog' event {count}); everything else answers at once.
Library: smb4.logotool. The window: smb4logo_app.py.
"""
import base64
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import logotool, modmgr  # noqa: E402
from smb4.modmgr import ModError  # noqa: E402
from smb4.uiapi import Bridge  # noqa: E402
from smb4texture_api import find_game_dir  # noqa: E402

VERSION = "2.16.1"
TITLE = f"SMB4 Logo Tool {VERSION}"
KIND = {"prop": "Prop", "mascot": "Mascot", "shape": "Shape"}
AREA_TXT = {"colour1": "Colour 1", "colour2": "Colour 2", "keep": "Keep as is"}
NOT_FOUND = "Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder."


def png_url(img):
    out = io.BytesIO()
    img.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def roles_text(roles):
    n = sum(r != "keep" for r in roles)
    return ("2 colours" if n >= 2 else "1 colour") + (" + kept outline" if "keep" in roles else "")


class LogoApi(Bridge):
    def __init__(self, home=None, game="find"):
        super().__init__(TITLE)
        self._home = home or modmgr.state_home(say=None)
        self._game = find_game_dir(self._home) if game == "find" else game
        self._pieces, self._by_name, self._urls = [], {}, {}
        self._rows, self._next_id = [], 1
        self._name, self._dirty = "My logos", False

    # ---------- internals ----------
    def _assets(self):
        if not self._game or not os.path.isdir(os.path.join(self._game, "D3D12", "assets")):
            raise ModError(NOT_FOUND)
        return os.path.join(self._game, "D3D12", "assets")

    def _ready(self):
        if not self._pieces:
            raise ModError("The game's logo pieces are not read yet - wait until it says how many there are.")

    def _url(self, piece, size=None):
        k = (piece["name"], size)
        if k not in self._urls:
            from PIL import Image
            img = piece["image"] if not size else piece["image"].resize((size, size), Image.LANCZOS)
            self._urls[k] = png_url(img)
        return self._urls[k]

    def _row(self, rid):
        r = next((r for r in self._rows if r["id"] == rid), None)
        if r is None:
            raise ModError("That logo is not in the list any more.")
        return r

    def _taken(self, but=None):
        return {r["piece"]["name"].lower() for r in self._rows if r is not but}

    def _next_free(self):
        taken = self._taken()
        for s in logotool.SUGGESTED:
            if s.lower() in self._by_name and s.lower() not in taken:
                return self._by_name[s.lower()]
        return next((p for p in self._pieces if p["name"].lower() not in taken and "keep" in p["roles"]), None)

    @staticmethod
    def _check_own(piece, mode):
        if mode == "own" and "keep" not in piece["roles"]:
            raise ModError(f"{piece['label']} {logotool.OWN_COLOURS_NEED}")

    def _game_view(self, r):
        """Preview with example colours + the note, for a row coloured in the game."""
        roles = r["piece"]["roles"]
        layers = logotool.split_layers(r["png"], r["areas"], roles)
        c1, c2 = logotool.PREVIEW_COLOURS
        img = logotool.render_game_colours(layers, roles, c1, c2, 96)
        have = [x for x in ("colour1", "colour2", "keep") if x in roles]
        note = ("Preview with example colours (Colour 1 green, Colour 2 gold); in the game you pick them like for any "
                "piece. This piece has " + ", ".join(AREA_TXT[x] if x != "keep" else "a kept layer" for x in have) + ".")
        used = set(r["areas"])
        if "colour2" in used and "colour2" not in roles:
            note += " It has no Colour 2: those parts use Colour 1 (choose a piece with 3 layers for two colours)."
        if "keep" in used and "keep" not in roles:
            note += " It has no kept layer: 'Keep as is' parts use Colour 1."
        return png_url(img), note

    def _view(self, r):
        p = r["piece"]
        v = {"id": r["id"], "file": os.path.basename(r["png"]), "thumb": r["thumb"], "label": r["label"],
             "mode": r["mode"], "piece": {"name": p["name"], "label": p["label"], "type": KIND[p["type"]],
                                          "image": self._url(p, 40), "roles": roles_text(p["roles"])},
             "colours": [], "game_preview": None, "note": ""}
        if r["mode"] == "game":
            v["colours"] = [{"rgb": "#%02x%02x%02x" % tuple(c["rgb"][:3]), "area": a}
                            for c, a in zip(r["cols"], r["areas"])]
            v["game_preview"], v["note"] = self._game_view(r)
        return v

    def _edit_row(self, rid, fn):
        def go():
            r = self._row(rid)
            fn(r)
            self._dirty = True
            return self._view(r)
        return self._call(go)

    # ---------- what the page shows ----------
    def state(self):
        return self._call(lambda: {
            "version": VERSION, "title": TITLE, "areas": AREA_TXT,
            "game": self._game if self._game and os.path.isdir(os.path.join(self._game, "D3D12", "assets")) else None,
            "count": len(self._pieces), "name": self._name, "rows": [self._view(r) for r in self._rows],
            "busy": self._busy})

    def load(self):
        """Read the game's logo pieces (job; progress lines, then a 'catalog' event)."""
        try:
            a = self._assets()
        except ModError as e:
            return {"error": str(e)}

        def run(say):
            say("Reading the game's logo pieces...")
            cat = logotool.catalog(a, on_progress=lambda i, n: say(f"Reading the game's logo pieces... {i}/{n}"))
            self._pieces, self._by_name, self._urls = cat, {p["name"].lower(): p for p in cat}, {}
            for r in self._rows:                     # rows made before a game folder change: same piece by name
                r["piece"] = self._by_name.get(r["piece"]["name"].lower(), r["piece"])
            self._emit("catalog", {"count": len(cat)})
        return self._start_job("Read the logo pieces", run)

    def pick_game(self):
        def go():
            import webview
            r = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not p:
                return None
            if not os.path.isdir(os.path.join(p, "D3D12", "assets")):
                raise ModError("That folder has no D3D12\\assets inside. Pick the game's main folder.")
            self._game = os.path.normpath(p)
            return self._game
        r = self._call(go)
        if r.get("ok"):
            self.load()
        return r

    def pieces(self):
        """The piece picker: [{name, label, type, roles, image, taken}] (taken = used by another logo here)."""
        def go():
            self._ready()
            taken = self._taken()
            return [{"name": p["name"], "label": p["label"], "type": KIND[p["type"]], "roles": roles_text(p["roles"]),
                     "image": self._url(p), "taken": p["name"].lower() in taken} for p in self._pieces]
        return self._call(go)

    def set_name(self, name):
        self._name = str(name or "").strip()
        return {"ok": True}

    # ---------- logo rows ----------
    def add_pngs(self, paths=None):
        """Add logo PNGs (the file dialog asks when paths is None). Returns the new rows and the files skipped."""
        def go():
            self._ready()
            ps = paths
            if ps is None:
                import webview
                ps = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
                                                     file_types=("PNG image (*.png)",)) or []
            added, skipped = [], []
            for p in ps:
                piece = self._next_free()
                if piece is None:
                    skipped.append(f"{os.path.basename(p)} (every piece is used already)")
                    continue
                try:
                    thumb = png_url(logotool.preview(p, 96))
                except Exception as e:  # noqa: BLE001  (a file PIL can't read is the player's message)
                    skipped.append(f"{os.path.basename(p)} ({e})")
                    continue
                r = {"id": self._next_id, "png": p, "thumb": thumb, "piece": piece, "label": piece["label"],
                     "auto_label": piece["label"], "mode": "own"}
                self._next_id += 1
                self._rows.append(r)
                added.append(self._view(r))
            self._dirty = self._dirty or bool(added)
            return {"rows": added, "skipped": skipped}
        return self._call(go)

    def remove(self, rid):
        def go():
            self._rows.remove(self._row(rid))
            self._dirty = True
            return True
        return self._call(go)

    def set_piece(self, rid, name):
        def fn(r):
            self._ready()
            p = self._by_name.get(str(name).lower())
            if p is None:
                raise ModError("That piece is not in the game's logo editor.")
            if p["name"].lower() in self._taken(but=r):
                raise ModError(f"{p['label']} is already used by another logo in this mod.")
            self._check_own(p, r["mode"])
            if r["label"].strip() in ("", r["auto_label"]):   # name not typed by the player: follow the piece
                r["label"] = p["label"]
            r["piece"], r["auto_label"] = p, p["label"]
        return self._edit_row(rid, fn)

    def set_label(self, rid, label):
        def fn(r):
            r["label"] = str(label or "")
        return self._edit_row(rid, fn)

    def set_mode(self, rid, mode):
        """'own' (keep my logo's colours) or 'game' (colour it in the game, like the built-in pieces)."""
        def fn(r):
            if mode not in ("own", "game"):
                raise ModError(f"Unknown colour choice: {mode}")
            self._check_own(r["piece"], mode)
            if mode == "game" and "cols" not in r:
                try:
                    r["cols"], _ = logotool.palette(r["png"])
                except Exception as e:  # noqa: BLE001
                    raise ModError(f"Can't read the colours of {os.path.basename(r['png'])}: {e}") from None
                r["areas"] = list(logotool.default_areas(r["cols"]))
            r["mode"] = mode
        return self._edit_row(rid, fn)

    def set_area(self, rid, index, area):
        """Colour number `index` of the logo -> colour1 / colour2 / keep."""
        def fn(r):
            if r["mode"] != "game" or area not in AREA_TXT or not 0 <= int(index) < len(r["areas"]):
                raise ModError("Pick 'Colour it in the game' first.")
            r["areas"][int(index)] = area
        return self._edit_row(rid, fn)

    # ---------- save ----------
    def save(self, name=None, add=True, replace=False):
        """Save the logo mod in SMB4 Mods (+ a .zip to share); add: also into the mod manager, turned on.
        {"ask": "replace", "path", "old_form"} when a mod of that name exists and replace is False."""
        def go():
            from smb4mm_api import make_manager
            if not self._rows:
                raise ModError("Add at least one logo PNG first.")
            if name is not None:
                self.set_name(name)
            nm = self._name or "My logos"
            mid = logotool.slug(nm)
            out = os.path.join(logotool.default_mods_dir(), mid)
            logos = []
            for r in self._rows:
                label = r["label"].strip()
                lg = {"png": r["png"], "component": r["piece"]["name"], "tint": "none",
                      "label": None if label in ("", r["piece"]["label"]) else label}
                if r["mode"] == "game":
                    lg["areas"] = list(r["areas"])
                logos.append(lg)
            try:
                logos = logotool.assign(logos, {p["name"]: p["roles"] for p in self._pieces})
                if os.path.exists(os.path.join(out, "mod.json")):
                    if not replace:
                        return {"ask": "replace", "name": nm, "path": out, "old_form": logotool.is_old_form(out)}
                    logotool.remove_package(out)
                logotool.make_package(out, mid, nm, logos)
                z = logotool.zip_package(out)
                if add:
                    mm = make_manager(self._home, self._game)
                    mm.add(out)
                    mm.enable(mid)
            except (ValueError, OSError) as e:
                raise ModError(str(e)) from None
            self._dirty = False
            picks = [f"{KIND[self._by_name[lg['component'].lower()]['type']]} "
                     f"'{lg.get('label') or self._by_name[lg['component'].lower()]['label']}'" for lg in logos]
            return {"name": nm, "folder": out, "zip": z, "added": bool(add), "picks": picks}
        return self._call(go)

    # ---------- closing ----------
    def close_request(self):
        """Closing the window: 'ask_unsaved' or 'close'."""
        return {"ok": "ask_unsaved" if self.has_changes()["ok"] else "close"}

    def close_answer(self, choice):
        if choice == "close":
            self._destroy()
        return {"ok": True}

    def has_changes(self):
        return {"ok": bool(self._rows) and self._dirty}
