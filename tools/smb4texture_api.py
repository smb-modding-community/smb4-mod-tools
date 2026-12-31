"""The SMB4 Texture Tool window's API (2.1): every button of the page (tools/ui/texture.html) as a method here.

The page calls `pywebview.api.<method>(...)` and gets {"ok": value} or {"error": text} back (smb4.uiapi.Bridge).
Pictures go to the page as PNG data URLs; the page never reads files. Boxes and panels are in picture pixels.
Questions the page must ask first come back as {"ok": {"ask": kind, ...}}; the page asks, then calls again with
the answer (drop=True / confirmed=True).
Slow steps (reading a park, opening a pack, saving) are jobs: log lines, then their own event, then done/error.
Equipment packs use the same piece calls (undo/reset/editor/save) with gear keys; the paint is red/green/blue
zones (gear.zones_from_paint). A version of a piece for one team has its own key ("chest_protector@1", gear_for_team);
sleeve logos, patches (smb4/patches.py) and gear or clothes looks (gearlook.py, clothes.py) are records like stickers. Teams come
from the league saves, read only; only tag_apply / tag_undo write one, after the player said yes (smb4/uniformtag.py). Events: pieces {park, pieces}, thumb {key, url}, opened {state, select}, piece_updated {key, image, modified, note},
status <text>, saved {name, zip, added, profile, clashes, warn},
park3d {park, state: building|ready|error, done, total, unused, message} (3D view: smb4.park3d, own thread),
whole3d {the same} (the "Whole park" view, own thread; its shapes and pictures: whole3d(), whole3d_shapes(), whole3d_pictures()).
Library: smb4.texturetool. The window: smb4texture_app.py.
"""
import base64
import io
import json
import math
import os
import sys
import threading
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import errorlog, gear, gear3d, guicolour, logotool, modmgr, packs, park3d, texturetool as T  # noqa: E402
from smb4 import guipreview as GP  # noqa: E402
from smb4 import clothes as CL, gearlook as GL, patches as P, sleeves as SL, uniformtag as U  # noqa: E402
from smb4 import stickers as S  # noqa: E402
from smb4 import teams  # noqa: E402
from smb4.modmgr import ModError  # noqa: E402
from smb4.uiapi import Bridge  # noqa: E402

VERSION = "2.17.0"
TITLE = f"SMB4 Texture Tool {VERSION}"
THUMB = 48
GEAR_TILE = 92
PREVIEW = 256
MAX_SLEEVES = 60
FIELD = {"Grass": "The grass", "Dirt": "The dirt"}      # the whole park's names for what isn't a piece of the list
MAX_LOOKS = MAX_PATCHES = 40
LOOKS = {**GL.PIECES, **CL.PIECES}               # everything a gear look can be made for
NO_BUTTONS = "This jersey has no buttons: pick a uniform with a buttoned jersey."
WHOLE_TEAM = "A %s is part of the uniform: pick the whole team, not one player."
# where the camera of the patch view stands: seen from -> (round the player, down from above)
PATCH_VIEW = {P.FRONT: (0.15, 1.45), P.BACK: (3.3, 1.45), P.LEFT: (1.45, 1.35), P.RIGHT: (-1.45, 1.35), P.TOP: (0.2, 0.7)}
CLOTH = (176, 186, 204, 255)                     # the plain jersey of the sleeve logo preview
GEAR_GROUPS = [("Catcher's gear and guards", lambda k: k in ("chest_protector", "shin_guards", "elbow_guard",
                                                             "ankle_guard")),
               ("Batting gloves", lambda k: k.startswith("batting_glove")),
               ("Cleats", lambda k: k.startswith("cleats")),
               ("Bats", lambda k: k.startswith("bat_")),
               ("Ball", lambda k: k == "ball")]
SLOT_NOTE = "Replaces this style for every player who wears it."
UNDO_DEPTH = 12
NOT_FOUND = "Super Mega Baseball 4 was not found. Use 'Change...' to pick its folder."


def png_url(img):
    out = io.BytesIO()
    img.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def _yup(q):
    """Game-frame corners (x = RF line, y = LF line, z up) -> the 3D view's Y-up frame (x, z, -y); None stays None."""
    return None if q is None else [[round(float(x), 4), round(float(z), 4), round(-float(y), 4)] for x, y, z in q]


def safe_name(label):
    return "".join(c if c.isalnum() or c in " -" else "_" for c in label).strip() or "piece"


def find_game_dir(home):
    """The mod manager's chosen game folder if it has one, else the auto-detected one."""
    try:
        g = json.load(open(os.path.join(home, "settings.json"))).get("game")
        if g and os.path.isdir(os.path.join(g, "D3D12", "assets")):
            return g
    except (OSError, ValueError):
        pass
    return modmgr.find_game()[0]


def base_key(k):
    """The piece of a gear key: 'chest_protector@1' (a version for one team) -> 'chest_protector'."""
    return k.split("@")[0]


def key_of(ref):
    return ref["container"] + "|" + ref["asset"]


class TextureApi(Bridge):
    def __init__(self, home=None, game="find"):
        super().__init__(TITLE)
        self._home = home or modmgr.state_home(say=None)
        self._game = find_game_dir(self._home) if game == "find" else game
        self._edit = threading.RLock()          # page calls, jobs and the editor watcher all touch the pieces
        self._names = None
        self._mode = None                        # None (start), "stadium", "equipment"
        self._saving = False
        self._watch = {}                         # key -> T.FileWatcher of the photo editor round trip
        self._watching = False
        self._open_at_start = None               # --open <zip>: the page asks start_pack() once it is ready
        self._p3d = None                         # (park, park3d data) of the last park read for the 3D view
        self._p3d_run = None                     # park whose 3D data is being read now
        self._w3d = None                         # (park, park3d.whole data) of the last park shown whole
        self._w3d_run = None
        self._wardrobe, self._dress = None, threading.Lock()     # player3d.Wardrobe, once a player was shown
        self._pv = None                          # score bug previews (smb4/guipreview.py) once the list is read
        self._pv_scene, self._pv_pics, self._pv_refs = {}, {}, {}
        self._plan = self._change = None         # hidden uniform change: the one asked about, the last one made or undone
        self._reset_pack()

    def _reset_pack(self):
        self._park, self._adv = None, False
        self._by_key = {}                        # key -> ref (all pieces listed + edited ones)
        self._orig = {}                          # key -> upright original (edited pieces + the shown one)
        self._hist = {}                          # key -> [(image, replace)]; [-1] is the current state
        self._cur = None
        self._gcache = {}                        # gear key -> {"which", "guide", "hint", "game"} (equipment)
        self._which = 0                          # 0 male / 1 female pictures for two-guide gear
        self._opened = None                      # {"file", "id", "version"} of a pack being edited
        self._saved_id = self._work_key = None
        self._name, self._author = "", ""
        self._watch = {}
        self._stk, self._stk_hist = [], []       # sticker records (picture = PIL image); snapshots for undo
        self._slv, self._slv_hist = [], []       # sleeve logo records (smb4/sleeves.py + "n"); snapshots for undo
        self._pat, self._pat_hist = [], []       # patch records (smb4/patches.py); snapshots for undo
        self._looks, self._looks_hist = [], []   # gear and clothes looks (smb4/gearlook.py, clothes.py); snapshots for undo
        self._targets = {}                       # gear key with "@" -> the team it is for (None until picked)
        self._leagues = None                     # teams.read(), kept for this pack
        self._rosters = {}                       # (league, team id) -> teams.players()
        self._look_pics = {}                     # game picture -> PIL image, for the 3D view of gear looks
        self._clean = frozenset()                # (key, picture) pairs at the last save: what 'saved' means

    # ---------- internals ----------
    def _assets(self):
        if not self._game or not os.path.isdir(os.path.join(self._game, "D3D12", "assets")):
            raise ModError(NOT_FOUND)
        return os.path.join(self._game, "D3D12", "assets")

    def _park_names(self):
        if self._names is None:
            try:
                self._names = T.park_names(self._assets())
            except ModError:
                return {**{p: p for p in T.PARKS}, T.SCOREBOARD: T.SCOREBOARD_NAME}
            except Exception:  # noqa: BLE001  (names are cosmetic: fall back to the ids)
                self._names = {**{p: p for p in T.PARKS}, T.SCOREBOARD: T.SCOREBOARD_NAME}
        return self._names

    def _edited(self):
        return [k for k, h in self._hist.items() if h]

    def _image(self, k):
        return self._hist[k][-1][0] if self._hist.get(k) else self._orig[k]

    def _not_saving(self):
        if self._saving:
            raise ModError("Saving the pack - wait until it says done.")

    def _default_name(self):
        return "My equipment pack" if self._mode == "equipment" else "My stadium pack"

    def _label(self, k):
        if self._mode == "equipment":
            if base_key(k) not in gear.ITEMS:
                return "a piece"
            t = self._targets.get(k)
            return gear.ITEMS[base_key(k)]["label"] + ("" if "@" not in k else " - " + (t["team"] if t else "one team"))
        return self._by_key[k]["label"] if k in self._by_key else "a piece"

    def _not_busy(self):
        if self._busy:
            raise ModError("Still working on the last step - wait until it says done.")

    def _stamp(self):
        logo = lambda r: (id(r["picture"]), json.dumps({a: b for a, b in r.items() if a != "picture"}))
        return frozenset([(k, id(self._hist[k][-1][0])) for k in self._edited()] +
                         [(("sticker", st["n"]), (id(st["picture"]), tuple(sorted((a, b) for a, b in st.items() if a != "picture"))))
                          for st in self._stk] +
                         [(("sleeve", r["n"]), logo(r)) for r in self._slv] + [(("patch", r["n"]), logo(r)) for r in self._pat] +
                         [(("look", r["n"]), json.dumps(r, sort_keys=True)) for r in self._looks] +
                         [(("for", k), json.dumps(self._targets[k])) for k in self._edited() if k in self._targets])

    def _ask_drop(self, drop, why):
        """None when nothing unsaved is lost (or drop=True), else the question for the page."""
        n = len(self._edited()) + len(self._stk) + len(self._slv) + len(self._pat) + len(self._looks)
        if not drop and self._stamp() != self._clean:
            return {"ask": "drop", "count": n, "why": why}
        return None

    def _piece_row(self, r):
        k = key_of(r)
        return {"key": k, "label": r["label"], "group": r["group"], "editable": r["editable"],
                "modified": bool(self._hist.get(k)), "width": r["width"], "height": r["height"],
                "colour": T.is_colour(r)}

    def _list_park(self, say):
        """Read the park's pieces (job thread): pieces event, then thumbnails, then preload the archive."""
        a, park, adv = self._assets(), self._park, self._adv
        say(f"Reading {self._park_names().get(park, park)} (the first time takes a few seconds)...")
        refs = T.park_textures(park, assets=a, advanced=adv)
        with self._edit:
            for r in refs:
                if key_of(r) not in self._hist:      # an edited piece keeps the name it had when changed
                    self._by_key[key_of(r)] = r
            rows = [self._piece_row(self._by_key.get(key_of(r), r)) for r in refs]
        first = ("Score bug", "Player cards")        # above the ~120 jumbotron show pictures
        groups = sorted({r["group"] for r in rows},
                        key=lambda g: (g == "Other", first.index(g) if g in first else len(first), g))
        rows.sort(key=lambda r: groups.index(r["group"]))
        self._emit("pieces", {"park": park, "pieces": rows})
        from PIL import Image
        for r, im in T.thumbnails(refs, THUMB, a):
            tile = Image.new("RGBA", (THUMB, THUMB), (90, 90, 90, 255))
            if im is not None:
                tile.alpha_composite(im, ((THUMB - im.width) // 2, (THUMB - im.height) // 2))
            self._emit("thumb", {"key": key_of(r), "url": png_url(tile)})
        if park == T.SCOREBOARD:                     # previews draw more pictures than the list: keep them too
            every = T.park_textures(park, assets=a, advanced=True)
            T.remember(every + [{"container": park, "asset": GP.HUD}, {"container": park, "asset": GP.PLAYER_INFO}])
        try:
            T.preload(refs, a)                       # pieces open at once after this
        except Exception:  # noqa: BLE001  (a piece click reads the archive itself and reports errors)
            pass
        if park == T.SCOREBOARD:
            self._preview_setup(every, a)
        else:
            self.park3d_start()                      # after the list: greys unused pieces, readies the 3D tab
        say(f"{len(refs)} pieces." + ("" if adv else " Turn on 'Show every piece' for more."))

    # ---------- score bug previews ----------
    def _preview_setup(self, every, a):
        """Which listed piece shows in which preview (smb4/guipreview.py); the Root pictures the previews need."""
        try:
            pv = GP.Previews(self._preview_picture, lambda asset: T._cluster(T.SCOREBOARD, asset, a))
            scene = {}
            for k, r in list(self._by_key.items()):
                scene[k] = (pv.scene_of(layout=r["layout"], node=r["node"]) if T.is_colour(r)
                            else pv.scene_of(picture=r["asset"].split("/")[-1]))
            refs = {r["asset"].split("/")[-1]: r for r in every if not T.is_colour(r)}
            need = set().union(*(pv.pictures(s["id"]) for s in GP.SCENES)) - set(refs)
            root = T.decode_aside("Root", need, a)
        except Exception as e:  # noqa: BLE001  (no preview is not an error worth stopping the list for)
            errorlog.write(TITLE + " (preview)", type(e), e, e.__traceback__)
            return
        with self._edit:
            self._pv, self._pv_scene, self._pv_refs, self._pv_pics = pv, scene, refs, dict(root)

    def _preview_picture(self, name):
        """A preview's picture by file name: the edited one when this pack changes it, else the game's."""
        with self._edit:
            for k in self._edited():
                r = self._by_key.get(k)
                if r and not T.is_colour(r) and r["asset"].split("/")[-1] == name:
                    return self._image(k)
            if name in self._pv_pics:
                return self._pv_pics[name]
            ref = self._pv_refs.get(name)
        img = T.load_original(ref, self._assets()) if ref else None
        with self._edit:
            self._pv_pics[name] = img
        return img

    def preview(self, key):
        """The preview the piece shows in ({"image", "scene"}), with every edit of this pack; None when it has none."""
        def go():
            sid = self._pv_scene.get(key)
            if not sid or self._pv is None:
                return None
            with self._edit:
                tints = {r["node"]: guicolour.linear_of(T.swatch_colour(self._image(k)))
                         for k in self._edited() for r in [self._by_key.get(k)] if r and T.is_colour(r)}
            return {"image": png_url(self._pv.render(sid, tints)), "scene": GP.SCENE[sid]["name"]}
        return self._call(go)

    def _panels(self, k):
        """The piece's snap panels in picture pixels: [{label, box, visible}] ([] when it has no map)."""
        r = self._by_key[k]
        m = T.panel_map(r)
        if not m:
            return []
        mw, mh = m.get("size", [r["width"], r["height"]])
        sx, sy = r["width"] / mw, r["height"] / mh
        return [{"label": p["label"], "visible": bool(p["visible"]),
                 "box": [round(p["box"][0] * sx), round(p["box"][1] * sy),
                         round(p["box"][2] * sx), round(p["box"][3] * sy)]} for p in m["panels"]]

    def _piece(self, k):
        """What the page shows for one piece."""
        if self._mode == "equipment":
            return self._gear_piece(k)
        r = self._by_key[k]
        out = {"key": k, "label": r["label"], "width": r["width"], "height": r["height"],
               "image": png_url(self._image(k)), "panels": self._panels(k), "modified": bool(self._hist.get(k)),
               "edited": len(self._edited())}
        if T.is_colour(r):                       # a tint colour, shown and edited as a plain square
            out["colour"] = "#%06X" % T.swatch_colour(self._image(k))
        if self._pv_scene.get(k):
            out["preview"] = GP.SCENE[self._pv_scene[k]]["name"]
        return out

    def _open_piece(self, k):
        if self._mode == "equipment":
            return self._open_gear(k)
        if k not in self._by_key:
            raise ModError("That piece is not in this park.")
        r = self._by_key[k]
        if not r["editable"]:
            raise ModError(f"{r['label']}: not editable yet (the tool can't write this kind of picture).")
        if k not in self._orig:
            img = T.load_original(r, self._assets())
            with self._edit:
                self._orig[k] = img
        return r

    def _push(self, k, img, replace=False):
        with self._edit:
            h = self._hist.setdefault(k, [])
            h.append((img.convert("RGBA"), replace or bool(h and h[-1][1])))
            del h[:-UNDO_DEPTH]

    def _taken_ids(self):
        lib = os.path.join(self._home, "mods")
        taken = set(os.listdir(lib)) if os.path.isdir(lib) else set()
        d = logotool.default_mods_dir()
        taken |= set(os.listdir(d)) if os.path.isdir(d) else set()
        return taken | {r["id"] for r in packs.scan() if r["id"]}

    def _work_folder(self):
        if not self._work_key:
            root = os.path.dirname(os.path.dirname(T.work_dir("x")))
            taken = set(os.listdir(root)) if os.path.isdir(root) else set()
            self._work_key = T.pack_id(self._name or self._default_name(), taken)
        d = T.work_dir(self._work_key)
        os.makedirs(d, exist_ok=True)
        return d

    # ---------- what the page shows ----------
    def state(self):
        return self._call(self._state)

    def _state(self):
        names = self._park_names() if self._game else {**{p: p for p in T.PARKS}, T.SCOREBOARD: T.SCOREBOARD_NAME}
        o = self._opened
        return {"version": VERSION, "title": TITLE, "game": self._game if self._game_ok() else None,
                "mode": self._mode, "park": self._park, "advanced": self._adv,
                "parks": [{"id": p, "name": names.get(p, p)} for p in T.PIECE_SETS],
                "name": self._name, "author": self._author, "current": self._cur,
                "opened": {"id": o["id"], "version": o["version"], "file": o["file"]} if o else None,
                "stickers": self._sticker_rows(), "sleeves": self._sleeve_rows(), "patches": self._patch_rows(), "looks": self._look_rows(),
                "tags": self._tag_rows(), "changed": self._edited(), "busy": self._busy, "saving": self._saving}

    def _game_ok(self):
        return bool(self._game) and os.path.isdir(os.path.join(self._game, "D3D12", "assets"))

    def pick_game(self):
        def go():
            import webview
            r = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not p:
                return None
            if not os.path.isdir(os.path.join(p, "D3D12", "assets")):
                raise ModError("That folder has no D3D12\\assets inside. Pick the game's main folder.")
            with self._edit:
                self._game, self._names = os.path.normpath(p), None
                self._reset_pack()
            return self._state()
        return self._call(go)

    def set_mode(self, mode, drop=False):
        """Stadium / Equipment tab. Switching drops the unsaved pack (asks first)."""
        def go():
            if mode not in ("stadium", "equipment"):
                raise ModError(f"Unknown kind of pack: {mode}")
            if mode == self._mode:
                return self._state()
            ask = self._ask_drop(drop, "switching kind of pack")
            if ask:
                return ask
            self._not_saving()
            with self._edit:
                self._reset_pack()
                self._mode = mode
            return self._state()
        return self._call(go)

    def set_info(self, name, author):
        """Pack name and author as typed (used for the work folder and the save)."""
        self._name, self._author = str(name or "").strip(), str(author or "").strip()
        return {"ok": True}

    # ---------- packs in the pack folder ----------
    def list_local_packs(self):
        def go():
            from smb4mm_api import _thumb_url
            rows = packs.scan()
            ok = [{"file": r["file"], "id": r["id"], "name": r["name"], "author": r["author"],
                   "version": r["version"], "description": r["description"], "preview": _thumb_url(r["preview"])}
                  for r in rows if r["ok"]]
            return {"folder": packs.default_dir(), "packs": ok,
                    "skipped": [f"{os.path.basename(r['file'])} ({r['why']})" for r in rows if not r["ok"]]}
        return self._call(go)

    def open_pack(self, path=None, drop=False):
        """Open a pack .zip to edit it (job; 'opened' event). Without a path the page's file dialog asks."""
        def pick():
            import webview
            r = self._window.create_file_dialog(webview.OPEN_DIALOG, directory=packs.default_dir(),
                                                file_types=("Texture pack (*.zip)",))
            return (r[0] if isinstance(r, (list, tuple)) else r) if r else None
        try:
            self._assets()
            ask = self._ask_drop(drop, "opening another pack")
            if ask:
                return {"ok": ask}
            self._not_saving()
            self._not_busy()
            p = path or pick()
        except ModError as e:
            return {"error": "Can't open a pack: " + str(e)}
        if not p:
            return {"ok": None}

        def run(say):
            a = self._assets()
            say(f"Opening {os.path.basename(p)} (the first time takes a few seconds)...")
            try:
                pk = T.read_pack(p, assets=a)
            except (ValueError, ModError) as e:
                raise ModError(f"Can't open that pack: {e}") from None
            if pk["kind"] == "equipment":
                with self._edit:
                    self._reset_pack()
                    self._mode = "equipment"
                    self._opened = {"file": pk["file"], "id": pk["id"], "version": pk["version"]}
                    self._saved_id = self._work_key = pk["id"]
                    self._name, self._author = pk["name"], pk["author"]
                    for it in pk["items"]:
                        k = it["key"]
                        if it["target"]:
                            k = self._new_version(k)
                            self._targets[k] = self._find_team(it["target"])
                        self._hist[k] = [(it["paint"].convert("RGBA"), False)]
                    self._slv = [dict(r, target=self._find_team(r["target"])) for r in pk["sleeves"]]
                    self._pat = [dict(r, target=self._find_team(r["target"])) for r in pk["patches"]]
                    self._looks = [dict(r, target=self._find_team(r["target"])) for r in pk["looks"]]
                    self._clean = self._stamp()
                    first = next(iter(self._edited()), None)
                self._gear_thumbs(say)
                n = lambda rows: rows[0]["n"] if rows else None
                self._emit("opened", {"state": self._state(), "select": first, "look": n(self._looks), "sleeve": n(self._slv), "patch": n(self._pat)})
                return
            for it in pk["items"]:
                it["orig"] = T.load_original(it["ref"], a)
            with self._edit:
                self._reset_pack()
                self._mode, self._park, self._adv = "stadium", pk["park"], pk["advanced"]
                self._opened = {"file": pk["file"], "id": pk["id"], "version": pk["version"]}
                self._saved_id = self._work_key = pk["id"]
                self._name, self._author = pk["name"], pk["author"]
                for it in pk["items"]:
                    k = key_of(it["ref"])
                    self._by_key[k], self._orig[k], self._hist[k] = it["ref"], it["orig"], [(it["image"], it["replace"])]
                self._stk = [dict(r) for r in pk.get("stickers", [])]
                self._clean = self._stamp()
            self._list_park(say)
            self._emit("opened", {"state": self._state(), "select": key_of(pk["items"][0]["ref"]) if pk["items"] else None})
        return self._start_job("Open a pack", run)

    # ---------- parks and pieces ----------
    def load_park(self, park, advanced=False, drop=False):
        """List a park's pieces (job; 'pieces' and 'thumb' events). A pack covers one park: another park drops the
        unsaved changes (asks first). The same park again only changes 'Show every piece'."""
        try:
            self._assets()
            if park not in T.PIECE_SETS:
                raise ModError(f"Unknown park: {park}")
            if park != self._park:
                ask = self._ask_drop(drop, "a pack covers one park")
                if ask:
                    return {"ok": ask}
            self._not_saving()
            self._not_busy()
        except ModError as e:
            return {"error": str(e)}
        with self._edit:
            if park != self._park:
                keep = self._name, self._author
                self._reset_pack()
                self._name, self._author = keep
            self._mode, self._park, self._adv = "stadium", park, bool(advanced)
        return self._start_job("Read the park", self._list_park)

    def select_piece(self, key):
        def go():
            self._open_piece(key)
            with self._edit:
                self._cur = key
                for o in [o for o in self._orig if o not in self._hist and o != key]:
                    del self._orig[o]                # keep memory small: only edited pieces + this one
            return self._piece(key)
        return self._call(go)

    # ---------- 3D view ----------
    def _unused(self, data):
        return [k for k, r in self._by_key.items() if park3d.tex_name(r["asset"]) not in data["textures"]]

    def _p3d_ready(self, park, data):
        self._emit("park3d", {"park": park, "state": "ready", "unused": self._unused(data)})

    def park3d_start(self):
        """Read the park's 3D data on its own thread (not the one-job slot: the Flat tab keeps working). Events
        'park3d' building (done/total) -> ready (unused piece keys) or error. Cached in <home>/park3d."""
        def go():
            park = self._park
            if self._mode != "stadium" or not park:
                raise ModError("Pick a park first.")
            if park == T.SCOREBOARD:
                raise ModError("The score bug and jumbotron screens have no 3D view.")
            if self._p3d and self._p3d[0] == park:
                self._p3d_ready(park, self._p3d[1])
                return True
            if self._p3d_run == park:
                return True
            self._p3d_run, a = park, self._assets()

            def say(done, total):
                self._emit("park3d", {"park": park, "state": "building", "done": done, "total": total})

            def work():
                try:
                    data = park3d.load(int(park[-2:]), a, os.path.join(self._home, "park3d"), say)
                    self._p3d = (park, data)
                    if self._park == park:           # the player may have moved on: drop a late result
                        self._p3d_ready(park, data)
                except Exception as e:  # noqa: BLE001  (shown in the 3D tab + errors.log)
                    self._emit("park3d", {"park": park, "state": "error", "message": self._report(e)})
                finally:
                    if self._p3d_run == park:
                        self._p3d_run = None
            threading.Thread(target=work, daemon=True).start()
            return True
        return self._call(go)

    def _data3d(self):
        if not self._p3d or self._p3d[0] != self._park:
            raise ModError("The park's 3D view is still being read - wait a moment.")
        return self._p3d[1]

    @staticmethod
    def _b64(a):
        return base64.b64encode(a.tobytes()).decode()

    def park3d_outline(self):
        """The grey park: {"pos": base64 float32 xyz, "tri": base64 uint32}."""
        def go():
            pos, tri = self._data3d()["outline"]
            return {"pos": self._b64(pos), "tri": self._b64(tri)}
        return self._call(go)

    def piece3d(self, key):
        """Every place the piece's picture is used: {"key", "unused", "places": [{"pos", "uv", "tri"} base64]}. UVs
        point into the upright picture the page shows (the game stores it flipped / mirrored, see texturetool)."""
        def go():
            if key not in self._by_key:
                raise ModError("That piece is not in this park.")
            r = self._by_key[key]
            out = []
            for pos, uv, tri in park3d.places(self._data3d(), r["asset"]):
                uv = uv.copy()
                if T.stored_flipped(r):
                    uv[:, 1] = 1 - uv[:, 1]
                if T.stored_mirrored(r):
                    uv[:, 0] = 1 - uv[:, 0]
                out.append({"pos": self._b64(pos), "uv": self._b64(uv.astype("<f4")), "tri": self._b64(tri)})
            return {"key": key, "unused": not out, "places": out}
        return self._call(go)

    # ---------- the whole park ----------
    def whole3d_start(self):
        """Read every visible piece of the park for the "Whole park" view (events 'whole3d'); quick once cached."""
        def go():
            park = self._park
            if self._mode != "stadium" or not park or park == T.SCOREBOARD:
                raise ModError("Pick a park first (the score bug screens have no 3D view).")
            if self._w3d and self._w3d[0] == park:
                self._emit("whole3d", {"park": park, "state": "ready"})
                return True
            if self._w3d_run == park:
                return True
            self._w3d_run, a = park, self._assets()

            def say(done, total):
                self._emit("whole3d", {"park": park, "state": "building", "done": done, "total": total})

            def work():
                try:
                    data = park3d.whole(int(park[-2:]), a, os.path.join(self._home, "park3d"), say)
                    if self._park == park:           # the player may have moved on: drop a late result
                        self._w3d = (park, data)
                        self._emit("whole3d", {"park": park, "state": "ready"})
                except Exception as e:  # noqa: BLE001  (shown in the view + errors.log)
                    self._emit("whole3d", {"park": park, "state": "error", "message": self._report(e)})
                finally:
                    if self._w3d_run == park:
                        self._w3d_run = None
            threading.Thread(target=work, daemon=True).start()
            return True
        return self._call(go)

    def _whole(self):
        if not self._w3d or self._w3d[0] != self._park:
            raise ModError("The park is still being read - wait a moment.")
        return self._w3d[1]

    def _edits_by_picture(self):
        """{picture name as park3d has it: key} of this pack's edited pieces."""
        return {park3d.tex_name(self._by_key[k]["asset"]): k for k in self._edited() if k in self._by_key}

    def whole3d(self):
        """What the park is made of: {"groups": [{"tex", "tint", "mode", "double", "name", "tris"}] nearest first, "pictures":
        [{"key": the piece it is in the list or None, "label", "edited"}]}."""
        def go():
            d, listed, mine = self._whole(), {}, self._edits_by_picture()
            for k, r in self._by_key.items():
                listed.setdefault(park3d.tex_name(r["asset"]), k)
            pics = []
            for t in d["textures"]:
                k = None if t["field"] == "Dirt" else mine.get(t["name"], listed.get(t["name"]))
                pics.append({"key": k, "label": self._label(k) if k else FIELD.get(t["field"]), "edited": t["name"] in mine})
            return {"park": self._park, "pictures": pics,
                    "groups": [{**g, "tris": len(s[2])} for g, s in zip(d["groups"], d["shapes"])]}
        return self._call(go)

    def whole3d_shapes(self, numbers):
        """The shapes of these groups: [{"pos", "uv", "tri"} base64]."""
        def go():
            sh = self._whole()["shapes"]
            return [dict(zip(("pos", "uv", "tri"), map(self._b64, sh[int(i)]))) for i in numbers]
        return self._call(go)

    def whole3d_pictures(self, numbers):
        """These pictures (upright data addresses), with this pack's edits in place."""
        def go():
            d, mine = self._whole(), self._edits_by_picture()
            out = []
            for i in map(int, numbers):
                t, data = d["textures"][i], d["pictures"][i]
                kind, k = t["kind"], mine.get(t["name"])
                if k and t["field"] != "Dirt":
                    img, r = self._image(k).convert("RGBA"), self._by_key[k]
                    if t["field"]:
                        raw = T.to_upright(T._decode(r, self._assets()).convert("RGBA"), r)
                        img = park3d.field_picture(T.mow_merge(raw, img), t["field"])
                    img.thumbnail((2048, 2048) if t["field"] else (park3d.SHARP, park3d.SHARP))
                    kind, data = park3d.packed(img)
                out.append(f"data:image/{kind};base64," + base64.b64encode(data).decode())
            return out
        return self._call(go)

    # ---------- a whole player ----------
    def player3d(self, league=None, team=None, player=None, uniform="Home", situation="batting", have=None):
        """A player dressed by the game's own rules, with this pack's gear on top: {"name", "parts": [{"id", "name", "pos",
        "nrm", "uv", "tri" base64, "image", "normal"}], "missing": what the view can't draw}. No team: a made-up player.
        have: ids the page still has, whose parts come without their shapes and pictures."""
        def go():
            from smb4 import player3d as D
            if self._mode != "equipment":
                raise ModError("Switch to Equipment first.")
            if situation not in D.SITUATIONS or uniform not in D.SLOTS:
                raise ModError(f"Unknown choice: {situation}, {uniform}")
            a = self._assets()
            who = D.person(league, team, player, uniform) if league and team else D.sample()
            if who is None:
                raise ModError("Can't read that player from your league saves.")
            with self._dress:                        # one at a time: the shapes and pictures read so far are shared
                if self._wardrobe is None or self._wardrobe.key != D._key(a):
                    self._wardrobe = D.Wardrobe(a, os.path.join(self._home, "park3d"))
                w = self._wardrobe
                st = w.state(who, situation)
                paints = []
                with self._edit:
                    painted = [(k, self._image(k), self._targets.get(k)) for k in self._edited()]
                    looks, logos, patches = ([dict(r) for r in rows] for rows in (self._looks, self._slv, self._pat))
                for k, img, target in painted:
                    self._open_gear(k)
                    g = gear.ITEMS[base_key(k)]
                    if not g["fixed"]:
                        paints.append((base_key(k), target, self._zones(k, img), gear.painted_mask(img, self._gcache[k]["guide"])))

                def read(rel):
                    if rel not in self._look_pics:
                        self._look_pics[rel] = T.gear_image(rel, a)
                    return self._look_pics[rel]
                pack = D.changes(st, paints, looks, logos, patches, read)
                parts = w.dress(st, who["colours"], who["slot"], pack, set(have or ()))
            send = lambda p: {k: self._b64(v) if hasattr(v, "tobytes") else v for k, v in p.items()}
            return {"id": who["id"], "name": who["name"], "parts": [send(p) for p in parts], "missing": D.MISSING}
        return self._call(go)

    # ---------- changes ----------
    def put_picture(self, key, box, mode="fit", path=None):
        """Your picture into box [x, y, w, h] (picture pixels): fit / fill / stretch. Without a path the file
        dialog asks; None back when it was cancelled."""
        def go():
            self._not_saving()
            self._stadium_only("Put a picture")
            self._open_piece(key)
            b = [int(v) for v in (box or [])]
            if len(b) != 4 or b[2] < 1 or b[3] < 1:
                raise ModError("First click a panel or drag a box on the picture to show where your picture goes.")
            if mode not in ("fit", "fill", "stretch"):
                raise ModError(f"Unknown fit: {mode}")
            p = path
            if not p:
                import webview
                r = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=(
                    "Pictures (*.png;*.jpg;*.jpeg;*.bmp)", "All files (*.*)"))
                p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
                if not p:
                    return None
            try:
                img = T.place_picture(self._image(key), p, tuple(b), mode)
            except Exception as e:  # noqa: BLE001  (a picture PIL can't read is the player's message)
                raise ModError(f"Can't use that picture: {e}") from None
            self._push(key, img)
            return self._piece(key)
        return self._call(go)

    def set_colour(self, key, colour):
        """A colour piece (score bug tints) to this '#RRGGBB'."""
        def go():
            from smb4.hexcolour import parse
            self._not_saving()
            self._stadium_only("Pick a colour")
            r = self._open_piece(key)
            if not T.is_colour(r):
                raise ModError(f"{r['label']} is a picture, not a colour.")
            try:
                c = parse(str(colour))
            except ValueError:
                raise ModError(f"Not a colour: {colour}") from None
            if c != T.swatch_colour(self._image(key)):
                self._push(key, T.swatch(c))
            return self._piece(key)
        return self._call(go)

    def blank_piece(self, key):
        def go():
            from PIL import Image
            self._not_saving()
            self._stadium_only("Start from blank")
            self._open_piece(key)
            self._push(key, Image.new("RGBA", self._image(key).size, (255, 255, 255, 255)), replace=True)
            return self._piece(key)
        return self._call(go)

    def undo_piece(self, key):
        def go():
            self._not_saving()
            with self._edit:
                if not self._hist.get(key):
                    raise ModError("Nothing to undo on this piece.")
                self._hist[key].pop()
            self._open_piece(key)
            return self._piece(key)
        return self._call(go)

    def reset_piece(self, key):
        def go():
            self._not_saving()
            with self._edit:
                if not self._hist.get(key):
                    raise ModError("This piece is already the game's original.")
                self._hist[key] = []
                self._watch.pop(key, None)
            self._open_piece(key)
            return self._piece(key)
        return self._call(go)

    # ---------- stickers (stadium packs; smb4/stickers.py) ----------
    def _sticker_rows(self):
        out = []
        for st in self._stk:
            t = st["picture"].copy()
            t.thumbnail((48, 48))
            out.append({**{k: v for k, v in st.items() if k != "picture"}, "thumb": png_url(t)})
        return out

    def _stk_ready(self):
        """The stadium and its stock-park reading helpers for the sticker calls."""
        self._not_saving()
        self._stadium_only("Stickers")
        if self._mode != "stadium" or not self._park or self._park == T.SCOREBOARD:
            raise ModError("Pick a park first (the score bug screens take no stickers).")
        return self._assets(), os.path.join(self._home, "park3d")

    def _stk_find(self, n):
        for st in self._stk:
            if st["n"] == n:
                return st
        raise ModError("That sticker is not in the pack.")

    def _stk_change(self, new):
        with self._edit:
            self._stk_hist.append(self._stk)
            del self._stk_hist[:-UNDO_DEPTH]
            self._stk = new
        return self._state()

    def _stk_new(self, rec, path):
        """The records plus rec (picture read from path or the file dialog; None when cancelled)."""
        if len(self._stk) >= S.MAX_STICKERS:
            raise ModError(f"At most {S.MAX_STICKERS} stickers per park in one pack.")
        p = path
        if not p:
            import webview
            r = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=(
                "Pictures (*.png;*.jpg;*.jpeg;*.bmp)", "All files (*.*)"))
            p = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not p:
                return None
        from PIL import Image
        try:
            with Image.open(p) as im:
                pic = im.convert("RGBA")
        except Exception as e:  # noqa: BLE001  (a picture PIL can't read is the player's message)
            raise ModError(f"Can't use that picture: {e}") from None
        n = next(i for i in range(1, S.MAX_STICKERS + 2) if all(st["n"] != i for st in self._stk))
        return [*self._stk, dict(rec, n=n, picture=pic)]

    def add_sticker(self, path=None):
        """A field sticker (picture from path or the file dialog) on shallow centre field, 6 x 6 m, paint look on.
        None back when the dialog was cancelled."""
        def go():
            a, cache = self._stk_ready()
            for d in (65, 60, 70, 55, 75, 50):               # along the line to centre field: the first spot on grass
                x = round(d / 2 ** .5, 1)
                rec = {"kind": "field", "paint": True, "x": x, "y": x, "w": 6.0, "h": 6.0, "turn": 0.0}
                if not S.check_field_spot(self._park, rec, a, cache, index=S.original_index(a)):
                    break
            else:
                raise ModError("No free grass spot found towards centre field. Is another mod applied that changes the field?")
            new = self._stk_new(rec, path)
            return None if new is None else self._stk_change(new)
        return self._call(go)

    def update_sticker(self, n, x, y, w, h, turn, paint):
        """Move, size, turn or re-paint a field sticker; refused (error = the reason) when it would not lie on grass."""
        def go():
            a, cache = self._stk_ready()
            st = self._stk_find(n)
            if st["kind"] != "field":
                raise ModError("Only field stickers can be moved: a wall sticker sits on its wall spot.")
            try:
                rec = dict(st, x=float(x), y=float(y), w=float(w), h=float(h), turn=float(turn) % 360, paint=bool(paint))
            except (TypeError, ValueError):
                raise ModError("The sticker's numbers have to be numbers.") from None
            if not (0.5 <= rec["w"] <= 60 and 0.5 <= rec["h"] <= 60):
                raise ModError("A sticker is between 0.5 and 60 metres wide and high.")
            why = S.check_field_spot(self._park, rec, a, cache, index=S.original_index(a))
            if why:
                raise ModError(why)
            return self._stk_change([rec if s is st else s for s in self._stk])
        return self._call(go)

    def remove_sticker(self, n):
        def go():
            self._stk_ready()
            st = self._stk_find(n)
            return self._stk_change([s for s in self._stk if s is not st])
        return self._call(go)

    def undo_sticker(self):
        """Back one sticker change (add, move, remove)."""
        def go():
            self._not_saving()
            with self._edit:
                if not self._stk_hist:
                    raise ModError("Nothing to undo on the stickers.")
                self._stk = self._stk_hist.pop()
            return self._state()
        return self._call(go)

    def field_map(self):
        """The field from above for placing stickers: {"png": data-url, "transform": [pixels per metre, x0, y0]}
        (pixel = (metre - x0) * scale in x, (metre - y0) * scale in y)."""
        def go():
            a, cache = self._stk_ready()
            img, t = S.field_map(self._park, a, cache, index=S.original_index(a))
            return {"png": png_url(img), "transform": [t.scale, t.x0, t.y0]}
        return self._call(go)

    def _wall_spots(self, key, place, panel):
        a, _ = self._stk_ready()
        if key not in self._by_key:
            raise ModError("That piece is not in this park.")
        tex = self._by_key[key]["asset"]
        try:
            S.panel_box(tex, panel)
            return tex, S.wall_spots(self._park, tex, panel, int(place), a, index=S.original_index(a))
        except S.StickerError as e:
            raise ModError(str(e)) from None

    def wall_spots_count(self, key, place, box_label):
        """How many spots the panel shows on this place (for Prev/Next and '2 of 3'); 0 = not on this part.
        "quads": each spot's corners for the 3D view (Y-up metres, as sticker_view)."""
        def go():
            spots = self._wall_spots(key, place, box_label)[1]
            return {"count": len(spots), "quads": [_yup(sp["quad"]) for sp in spots]}
        return self._call(go)

    def _wall_key(self, st):
        key = next((k for k, r in self._by_key.items() if r["asset"] == st["texture"]), None)
        if not key:
            raise ModError("That wall picture is not in this park.")
        return key

    def sticker_view(self):
        """The stickers for the Flat and 3D views: [{"n", "png": the picture as the game gets it (fitted, whites
        capped, paint look; 256 px), "quad": 4 corners [x, y, z] in the 3D view's frame (Y-up metres, the picture's
        bottom-left first, counter-clockwise from the front) or None when its spot can't be read}]."""
        def go():
            a, cache = self._stk_ready()
            out, z = [], None
            for st in self._stk:
                try:
                    if st["kind"] == "field":
                        z = S.field_z(self._park, a, cache, index=S.original_index(a)) if z is None else z
                        q = S.field_quad(st, z)
                    else:
                        q = self._wall_spots(self._wall_key(st), st["place"], st["panel"])[1][int(st.get("spot", 0))]["quad"]
                except (ModError, ValueError, IndexError):    # StickerError is a ValueError
                    q = None
                asp = S.quad_aspect(q) if st["kind"] == "wall" and q is not None else 1   # as the pack saves it
                pic = S.prepare_picture(st["picture"], bool(st.get("paint")), size=256, aspect=asp)
                out.append({"n": st["n"], "kind": st["kind"], "png": png_url(pic), "quad": _yup(q)})
            return out
        return self._call(go)

    def _wall_check(self, key, place, panel, spot):
        tex, spots = self._wall_spots(key, place, panel)
        if not spots:
            raise ModError("That panel does not show on this part of the wall.")
        if not 0 <= int(spot) < len(spots):
            raise ModError(f"This part of the wall shows the panel {len(spots)} time(s); there is no spot {int(spot) + 1}.")
        return tex

    def wall_sticker(self, key, place, box_label, path=None, spot=0):
        """'Only this spot': your picture on wall panel box_label of wall piece `key`, on its place (3D view
        order) and spot (RF to LF). None back when the dialog was cancelled."""
        def go():
            tex = self._wall_check(key, place, box_label, spot)
            rec = {"kind": "wall", "texture": tex, "panel": box_label, "place": int(place), "spot": int(spot)}
            new = self._stk_new(rec, path)
            return None if new is None else self._stk_change(new)
        return self._call(go)

    def move_wall_sticker(self, n, place, spot):
        """The Prev/Next buttons: the same wall sticker on another place or spot."""
        def go():
            st = self._stk_find(n)
            if st["kind"] != "wall":
                raise ModError("That is a field sticker.")
            self._wall_check(self._wall_key(st), place, st["panel"], spot)
            return self._stk_change([dict(st, place=int(place), spot=int(spot)) if s is st else s for s in self._stk])
        return self._call(go)

    # ---------- photo editor round trip ----------
    def edit_outside(self, key):
        """Write the piece as a work PNG, open it in the player's photo editor and watch it: each save there
        sends a 'piece_updated' event. Returns the work file's path."""
        def go():
            self._not_saving()
            r = self._open_piece(key)
            path = os.path.join(self._work_folder(), safe_name(r["label"]) + (" " + key.split("@")[1] if "@" in key else "")
                                + ".png")
            img = self._image(key)
            img.save(path)
            w = T.FileWatcher(path, (r["width"], r["height"]), keep_alpha_from=img)
            w.poll()                                 # our own write is not a change
            with self._edit:
                for k in [k for k, o in self._watch.items() if o.path == path and k != key]:
                    del self._watch[k]                   # its paint was moved to another team: this file is ours now
                self._watch[key] = w
            try:
                T.open_in_editor(path)
            except OSError as e:
                raise ModError(f"Could not open your photo editor: {e}") from None
            self._start_watching()
            return path
        return self._call(go)

    def _start_watching(self):
        if self._watching:
            return
        self._watching = True
        threading.Thread(target=self._watch_loop, daemon=True).start()

    def _watch_loop(self):
        import time
        while True:
            time.sleep(1)
            self._poll_editor()

    def _poll_editor(self):
        """One look at every watched work PNG (each second from the watcher thread)."""
        for k, w in list(self._watch.items()):
            label = self._label(k)
            try:
                st = w.poll()
                if st == "changed" and not self._saving:
                    with self._edit:
                        if self._watch.get(k) is not w or k not in self._orig:
                            continue                 # reset or another park meanwhile
                        if T.differs(self._image(k), w.image):
                            self._push(k, w.image)
                    note = ("; " + "; ".join(w.notes)) if w.notes else ""
                    self._emit("piece_updated", {"key": k, "image": png_url(self._image(k)), "modified": True,
                                                 "edited": len(self._edited()),
                                                 "note": f"{label}: updated from your photo editor{note}."})
                elif st == "changed":
                    w.sig = None                     # take it after the save
                elif st == "unreadable":
                    self._emit("status", f"{label}: waiting for your photo editor to finish saving...")
                elif st == "missing" and getattr(w, "_said", None) != "missing":
                    self._emit("status", f"{label}: the picture in the work folder is gone ({w.path}). Click 'Edit "
                                         "in my photo editor' again to start over from what you see here.")
                w._said = st
            except Exception as e:  # noqa: BLE001  (keep watching; say what went wrong)
                self._emit("status", f"Could not take the picture from your photo editor: {e}")

    # ---------- saving ----------
    def _profile_question(self, pid):
        try:
            prof, others = T.manager_profile(home=self._home, skip=pid)
        except (ValueError, OSError, ModError):
            return None
        if not others:
            return None
        return {"ask": "profile", "profile": prof,
                "others": [{"id": m, "looks_only": bool(lo)} for m, lo in others]}

    def save_pack(self, name, author="", add=False, confirmed=False):
        """Save the pack in the pack folder (job; 'saved' event). add: also turn it on in the mod manager; when the
        active profile has other mods on, the page is asked first (confirmed=True after a yes)."""
        try:
            self._not_saving()
            if not self._edited() and not self._stk and not self._slv and not self._pat and not self._looks:
                raise ModError("Change at least one piece, or add gear, clothes, a sleeve logo or a patch first." if self._mode == "equipment" else
                               "Change at least one piece or add a sticker first.")
            for what, t in [(f"Sleeve logo {r['n']}", r["target"]) for r in self._slv] + \
                    [(f"Patch {r['n']}", r["target"]) for r in self._pat] + \
                    [(gear.ITEMS[base_key(k)]["label"] + " for one team", self._targets[k]) for k in self._edited()
                     if k in self._targets]:
                if not t:
                    raise ModError(f"{what}: pick the team first.")
                if not t["uniforms"]:
                    raise ModError(f"{what}: tick at least one uniform of the {t['team']}.")
            for r in self._looks:
                wrong = self._look_problem(r)
                if wrong:
                    raise ModError(f"Gear look {r['n']} ({LOOKS[r['piece']]['label'].lower()}): {wrong}")
            self.set_info(name, author)
            name_ = self._name or self._default_name()
            if self._opened:
                pid = self._opened["id"]
                out = T.pack_paths(pid, name_)[0]
                z = T.opened_zip_path(name_, self._opened["file"])
                version, replaces = T.next_version(self._opened["version"]), self._opened["file"]
            else:
                pid = self._saved_id or T.pack_id(name_, self._taken_ids())
                out, z = T.pack_paths(pid, name_)
                version, replaces = "1.0.0", None
            if add and not confirmed:
                ask = self._profile_question(pid)
                if ask:
                    return {"ok": ask}
            folder = os.path.join(self._work_folder(), "saved")
            os.makedirs(folder, exist_ok=True)
            with self._edit:
                items = [] if self._mode != "equipment" else self._gear_items(folder)
                for i, k in enumerate(self._edited() if self._mode != "equipment" else [], 1):
                    p = os.path.join(folder, "piece%02d.png" % i)
                    img, replace = self._hist[k][-1]
                    img.save(p)
                    items.append({"ref": self._by_key[k], "edited": p, "replace": replace})
                stamp = self._stamp()
                stickers = [dict(st) for st in self._stk]
                logos, patches, looks = ([dict(r) for r in rows] for rows in (self._slv, self._pat, self._looks))
        except ModError as e:
            return {"error": str(e)}
        except Exception as e:  # noqa: BLE001
            return {"error": self._report(e)}
        pack = {"id": pid, "name": name_, "author": self._author, "version": version, "items": items}
        pack.update({"kind": "equipment"} if self._mode == "equipment" else {"kind": "stadium", "park": self._park})
        if stickers:
            pack["stickers"] = stickers
        if logos:
            pack["sleeves"] = logos
        if patches:
            pack["patches"] = patches
        if looks:
            pack["looks"] = looks

        def saved():
            self._saved_id, self._clean = pid, stamp
            if self._opened:
                self._opened.update(file=z, version=version)
        return self._save_job(pack, out, z, add, replaces, saved)

    def test_pattern(self, key, add=False, confirmed=False):
        """A separate pack '<park> test pattern' covering this piece with a labelled grid (job; 'saved' event)."""
        try:
            self._not_saving()
            self._stadium_only("Test pattern")
            r = self._open_piece(key)
            name = f"{self._park_names().get(self._park, self._park)} test pattern"
            base, taken = T.pack_id(name, set()), self._taken_ids()
            mine = [p for p in packs.scan() if p["id"] == base]   # re-making it replaces our last one, never another
            if mine and all(p.get("made_with") == T.MADE_WITH for p in mine):
                taken.discard(base)
            lib = os.path.join(self._home, "mods", base, "mod.json")
            if os.path.isfile(lib):
                try:
                    with open(lib, encoding="utf-8-sig") as f:
                        if json.load(f).get("made_with") != T.MADE_WITH:
                            taken.add(base)
                except (OSError, ValueError):
                    taken.add(base)
            pid = base if mine and base not in taken else T.pack_id(name, taken)    # ours keeps its id
            if add and not confirmed:
                ask = self._profile_question(pid)
                if ask:
                    return {"ok": ask}
            folder = os.path.join(self._work_folder(), "pattern")
            os.makedirs(folder, exist_ok=True)
            p = os.path.join(folder, "pattern.png")
            T.test_pattern((r["width"], r["height"])).save(p)
        except ModError as e:
            return {"error": str(e)}
        except Exception as e:  # noqa: BLE001
            return {"error": self._report(e)}
        pack = {"id": pid, "name": name, "author": self._author, "version": "1.0.0", "kind": "stadium",
                "park": self._park, "items": [{"ref": r, "edited": p, "replace": True}]}
        out, z = T.pack_paths(pid, name)
        return self._save_job(pack, out, z, add, None, None)

    def _save_job(self, pack, out, z, add, replaces, on_saved):
        if os.path.isdir(out) and not os.path.isfile(os.path.join(out, "mod.json")) and os.listdir(out):
            return {"error": f"{out} is a folder that is not a pack; give the pack another name."}
        a, home = self._assets(), self._home
        labels = {r["asset"]: r["label"] for r in self._by_key.values()}
        if pack["kind"] == "equipment":
            labels = {p: g["label"] for g in gear.GEAR for z in g["zones"] for p in z["masks"] + g["base_flatten"]}
            labels[gear.BALL_ASSET] = "the ball"
            labels[None] = "the same gear, clothes, sleeve or patch of a team"    # overlaps() has no file for these

        def run(say):
            try:
                save(say)
            finally:
                self._saving = False             # before the page hears 'done', so its next click isn't refused

        def save(say):
            say("Saving the pack (each changed piece is compared with the game's own)...")
            warn, clashes, added, prof = [], [], False, None
            T.save_pack(pack, out, assets=a, home=home, zip_path=z, replaces=replaces)
            if on_saved:
                on_saved()
            if replaces and not add:                 # an opened pack that is on stays on, new pictures
                try:
                    T.refresh_if_on(pack["id"], z, home=home)
                except Exception as e:  # noqa: BLE001  (the pack IS saved: say so, then why the manager isn't)
                    warn.append(f"The mod manager still has the old copy of this pack: {e}")
            if add:
                clashes = [f"This pack and {mid} both change {labels.get(asset, 'the same piece')}; this pack wins "
                           "(it goes on top)." for mid, asset in T.overlaps(out, home=home)]
                try:
                    T.add_to_manager(out, home=home, zip_path=z)
                    added = True
                    prof = modmgr.Manager(home=home, check_running=False, on_log=lambda s: None).active_profile()
                except (ValueError, OSError, ModError) as e:
                    warn.append(f"Saved, but not added to the mod manager: {e}")
            self._emit("saved", {"name": pack["name"], "zip": z, "added": added, "profile": prof,
                                 "clashes": clashes, "warn": warn})

        self._saving = True
        r = self._start_job("Save the pack", run)
        if "error" in r:
            self._saving = False
        return r

    # ---------- equipment ----------
    def _stadium_only(self, what):
        if self._mode == "equipment":
            raise ModError(f"'{what}' is for stadium pieces; paint gear in your photo editor.")

    def _gear_thumbs(self, say):
        """Job body: a 'thumb' event per piece of gear (its look in sample team colours; the ball as it is)."""
        from PIL import Image
        a = self._assets()
        say("Drawing the gear pictures...")
        for g in gear.GEAR:
            try:
                img = gear.guide(g, assets=a).convert("RGBA") if g["fixed"] else \
                    gear.preview(g, gear.game_zones(g, assets=a), base=gear.guide(g, assets=a))
                img.thumbnail((GEAR_TILE, GEAR_TILE))
            except Exception:  # noqa: BLE001  (a plain tile instead)
                img = None
            tile = Image.new("RGBA", (GEAR_TILE, GEAR_TILE), (90, 90, 90, 255))
            if img is not None:
                tile.alpha_composite(img, ((GEAR_TILE - img.width) // 2, (GEAR_TILE - img.height) // 2))
            self._emit("thumb", {"key": g["key"], "url": png_url(tile)})
        say(f"{len(gear.GEAR)} pieces of gear. Click one to paint it.")

    def list_gear(self):
        """The gear grid: groups of {key, label, fixed, modified}. Starts a job that sends the tiles ('thumb')."""
        def go():
            self._assets()
            if self._mode != "equipment":
                raise ModError("Switch to Equipment first.")
            groups = [{"title": t, "items": [{"key": g["key"], "label": g["label"], "fixed": bool(g["fixed"]),
                                              "modified": any(self._hist.get(v) for v in self._versions(g["key"]))}
                                             for g in gear.GEAR if pick(g["key"])]} for t, pick in GEAR_GROUPS]
            self._start_job("Draw the gear", self._gear_thumbs)   # busy: the tiles simply come later
            return groups
        return self._call(go)

    def _open_gear(self, k, which=None):
        """Read a gear piece's guide (+ hint and the game's zones) for the current male/female choice."""
        if base_key(k) not in gear.ITEMS or ("@" in k and k not in self._targets):
            raise ModError("That is not a piece of gear.")
        g = gear.ITEMS[base_key(k)]
        w = self._which if g["guides"] == 2 else 0
        c = self._gcache.get(k)
        if not c or c["which"] != w:
            a = self._assets()
            gd = gear.guide(g, w, a)
            c = {"which": w, "guide": gd, "hint": None if g["fixed"] else gear.hint(g, w, a),
                 "game": None if g["fixed"] else gear.game_zones(g, w, a)}
            with self._edit:
                self._gcache[k] = c
                self._orig[k] = gd.convert("RGBA")
        return {"label": self._label(k), "width": g["size"][0], "height": g["size"][1]}

    def _zones(self, k, paint):
        g, c = gear.ITEMS[base_key(k)], self._gcache[k]
        return gear.zones_from_paint(paint, len(g["zones"]), guide=c["guide"], game=c["game"])

    def _gear_piece(self, k):
        g, c = gear.ITEMS[base_key(k)], self._gcache[k]
        paint, team = self._image(k), "@" in k
        prev = paint.copy() if g["fixed"] else gear.preview(g, self._zones(k, paint), base=c["guide"])
        prev.thumbnail((PREVIEW, PREVIEW))
        scope = "Only the team below wears this." if team and g["scope"] == "everyone" else \
            "Only players of the team below who pick this style wear it." if team else \
            g.get("note", "") + "." if g["scope"] == "everyone" else SLOT_NOTE
        return {"key": k, "label": self._label(k), "width": g["size"][0], "height": g["size"][1],
                "versions": [{"key": v, "team": (self._targets[v] or {}).get("team") if "@" in v else None,
                              "one": "@" in v, "modified": bool(self._hist.get(v))} for v in self._versions(k)],
                "target": self._target_view(self._targets.get(k)) if team else None,
                "image": png_url(paint), "hint": png_url(c["hint"]) if c["hint"] is not None else None,
                "preview": png_url(prev), "fixed": bool(g["fixed"]), "guides": g["guides"], "which": c["which"],
                "scope_note": scope,
                "colour_note": gear.COLOURS.get(g["colours"], ""), "mirror_note": g["mirror_note"],
                "zones": [{"colour": ("red", "green", "blue")[i], "label": z["label"]}
                          for i, z in enumerate(g["zones"])],
                "modified": bool(self._hist.get(k)), "edited": len(self._edited())}

    def select_gear(self, key, which=None):
        """Open a piece of gear; which (0 male, 1 female) switches the pictures of two-guide gear."""
        def go():
            if self._mode != "equipment":
                raise ModError("Switch to Equipment first.")
            if which is not None:
                self._which = 1 if which else 0
            self._open_gear(key)
            with self._edit:
                self._cur = key
            return self._gear_piece(key)
        return self._call(go)

    def gear3d(self, key, shapes=True):
        """The 3D tab of a piece of gear: {"key", "image" (your paint in sample team colours; the ball as it is)} and,
        with shapes, "places" [{"pos", "uv", "tri"} base64] and "body" {"pos", "tri"} (None for bat and ball)."""
        def go():
            if self._mode != "equipment":
                raise ModError("Switch to Equipment first.")
            self._open_gear(key)
            g, which = gear.ITEMS[base_key(key)], self._gcache[key]["which"]
            paint = self._image(key)
            out = {"key": key, "image": png_url(paint if g["fixed"] else gear.preview(g, self._zones(key, paint)))}
            if shapes:
                a = self._assets()
                out["places"] = [{"pos": self._b64(p), "uv": self._b64(uv), "tri": self._b64(t)}
                                 for p, uv, t in gear3d.places(g, which, a)]
                b = gear3d.body(g, which, a)
                out["body"] = b and {"pos": self._b64(b[0]), "tri": self._b64(b[1])}
            return out
        return self._call(go)

    def _gear_items(self, folder):
        """Pack items of every changed piece: zone pictures for gear, the picture itself for the ball."""
        out = []
        for k in self._edited():
            g, paint = gear.ITEMS[base_key(k)], self._hist[k][-1][0]
            if g["fixed"]:
                p = os.path.join(folder, k + ".png")
                paint.save(p)
                out.append({"ref": gear.ref(g), "edited": p, "replace": False})
                continue
            self._open_gear(k)
            zs = []
            for i, z in enumerate(self._zones(k, paint), 1):
                p = os.path.join(folder, "%s_zone%d.png" % (k, i))
                z.save(p)
                zs.append(p)
            painted = os.path.join(folder, "%s_painted.png" % k)
            gear.painted_mask(paint, self._gcache[k]["guide"]).save(painted)
            t = self._targets.get(k)
            out.append({"ref": gear.ref(g, k, t and t["team"]), "zones": zs, "painted": painted, "target": t})
        return out

    # ---------- teams (read from the league saves, never written) ----------
    def _teams(self):
        if self._leagues is None:
            self._leagues = teams.read()
        return self._leagues

    def list_teams(self):
        """[{"id", "name", "teams": [{"id", "name", "uniforms": [name, ...]}]}] of the player's leagues."""
        def go():
            self._leagues = None                 # as the saves are now
            return [{"id": g["id"], "name": g["name"],
                     "teams": [{"id": t["id"], "name": t["name"], "uniforms": [u["name"] for u in t["uniforms"]]}
                               for t in g["teams"]]} for g in self._teams()]
        return self._call(go)

    def _pick_team(self, league, team, uniforms):
        """The target for a team of a league and the names of its uniforms, with their values as the saves are now."""
        self._leagues = None
        t = self._team(league, team)
        if not t:
            raise ModError("That team is not in your leagues.")
        return {"league": league, "team_id": team, "team": t["name"],
                "uniforms": [{"name": u["name"], "values": u["values"]} for u in t["uniforms"] if u["name"] in (uniforms or [])]}

    def _find_team(self, target):
        """A target read from a pack ({"team", "uniforms"}) with the league and team it belongs to here, if any. A pack
        from 2.11.0 gets the team's other values too: saving it again makes it for that team only."""
        for g in self._teams():
            for t in g["teams"]:
                now = {x["name"]: x["values"] for x in t["uniforms"]}
                if t["name"] == target["team"] and all(u["values"].items() <= now.get(u["name"], {}).items()
                                                       for u in target["uniforms"]):
                    return dict(target, league=g["id"], team_id=t["id"],
                                uniforms=[dict(u, values=now[u["name"]]) for u in target["uniforms"]])
        return dict(target, league=None, team_id=None)

    def _team(self, league, team):
        return next((t for g in self._teams() if g["id"] == league for t in g["teams"] if t["id"] == team), None)

    def _target_view(self, t, sleeves=False):
        """What the page shows of a target. "twins": the team's other uniforms that the game can't tell from the ticked ones."""
        if not t:
            return t
        mine, on = self._team(t["league"], t["team_id"]), {u["name"] for u in t["uniforms"]}
        twins = [u["name"] for u in mine["uniforms"] if u["name"] not in on and any(u["values"] == v["values"] for v in t["uniforms"])] if mine else []
        warn = teams.warnings(self._teams(), t, sleeves)
        if twins:                                    # how to do it by hand: the page has a button for that
            warn = [w.split(" To keep them apart, ")[0] for w in warn]
        return {"league": t["league"], "team_id": t["team_id"], "team": t["team"], "uniforms": [u["name"] for u in t["uniforms"]],
                "colours": mine["colours"] if mine else [], "warn": warn, "twins": twins}

    # ---------- uniforms the game can't tell apart (smb4/uniformtag.py): the only calls that write a save ----------
    def _manager(self):
        return modmgr.Manager(home=self._home, on_log=lambda s: None, saves=modmgr.player_saves(self._home))

    def _tag_rows(self):
        try:
            rows = U.tags(types.SimpleNamespace(home=self._home))
        except ModError:                             # damaged list: tag_apply and tag_undo say so
            return []
        return [{"id": t["id"], "when": t["when"], "team": t["team"], "league": t["league_name"],
                 "uniforms": [x["uniform"] for x in t["changes"]],
                 "text": "; ".join(f"{x['uniform']}: {x['text']}" for x in t["changes"])} for t in rows]

    def tag_plan(self, league, team, uniforms):
        """What making these uniforms of a team different from its others would change: {"question"} for the player. Reads only.
        Already different: the pack takes the uniforms as they are now, {"state"}."""
        def go():
            self._not_saving()
            self._plan = None
            p = U.plan(league, team, uniforms)
            if not p["ok"]:
                t = self._team(league, team)
                same = [u["name"] for u in t["uniforms"] if any(u["values"] == v["values"] for v in t["uniforms"] if v is not u)] if t else []
                how = [f"{n}: {x}." for n, x in teams.tell_apart(t["uniforms"], [n for n in same if n not in uniforms]).items() if x] if t else []
                by_hand = how and "game's own" not in p["why"] and "team editor" not in p["why"]
                raise ModError(p["why"] + ("\n\nYou can still do it by hand in the game's team editor (Edit Uniforms). Save it there, "
                                           "then tick your uniforms here again.\n" + "\n".join(how) if by_hand else ""))
            if not p["changes"]:
                self._retag(league, team, p["after"])
                return {"question": None, "state": self._state()}
            self._plan = p
            return {"question": p["question"]}
        return self._call(go)

    def tag_apply(self, confirmed=False):
        """Make the change tag_plan asked about (game closed, saves backed up first). The state + "packs": other packs that
        were made for the uniforms as they were."""
        def go():
            self._not_saving()
            if not self._plan:
                raise ModError("Look at the change first.")
            rec = U.apply(self._plan, self._manager(), confirmed=confirmed)
            self._plan = None
            return self._tagged(rec)
        return self._call(go)

    def tag_undo(self, tag, confirmed=False):
        """Put an earlier change back: {"question"} first, then with confirmed=True as tag_apply + "left": uniforms left alone."""
        def go():
            self._not_saving()
            t = next((t for t in self._tag_rows() if t["id"] == tag), None)
            if t and confirmed is not True:
                return {"question": f"Put the {', '.join(t['uniforms'])} uniform of the {t['team']} in your save of \"{t['league']}\" back "
                                    "as it was? The team's uniforms are the same to the game again after that, so they share their gear. "
                                    "Your saves are backed up first."}
            mm = self._manager()
            rec = next((t for t in U.tags(mm) if t["id"] == tag), {})
            return self._tagged({**U.undo(tag, mm), "league": rec.get("league"), "team_id": rec.get("team_id")})
        return self._call(go)

    def _tagged(self, change):
        self._change = change
        self._retag(change["league"], change["team_id"], change["after"])
        warn, others = None, []
        try:
            others = [p for p in U.packs_for(self._manager(), change) if p["id"] != self._saved_id]
        except (OSError, ModError) as e:             # the save is changed: say that, too
            warn = f"The uniforms were changed, but your other packs could not be looked through: {e}"
        return dict(self._state(), packs=[{"id": p["id"], "name": p["name"]} for p in others], left=change.get("left", []), tag_warn=warn)

    def tag_update_packs(self, ids):
        """Rewrite these other packs for the uniforms as they are since the last change; their looks stay where they were."""
        def go():
            if not self._change:
                raise ModError("There is no uniform change to update packs for.")
            mm = self._manager()
            return sum(U.update_pack(mm, i, self._change) > 0 for i in ids)
        return self._call(go)

    def _retag(self, league, team, values):
        """Everything this pack has for a team follows its uniforms' new values ({name: values}), in the undo steps too."""
        def new(t):
            if not t or (t["league"], t["team_id"]) != (league, team):
                return t
            return dict(t, uniforms=[dict(u, values=values.get(u["name"], u["values"])) for u in t["uniforms"]])
        rows = lambda rs: [dict(r, target=new(r["target"])) for r in rs]
        with self._edit:
            self._leagues = None
            for name in ("_slv", "_pat", "_looks"):
                setattr(self, name, rows(getattr(self, name)))
                setattr(self, name + "_hist", [rows(h) for h in getattr(self, name + "_hist")])
            self._targets = {k: new(t) for k, t in self._targets.items()}

    # ---------- a piece of gear for one team ----------
    def _versions(self, k):
        b = base_key(k)
        return [b] + sorted((v for v in self._targets if base_key(v) == b), key=lambda v: int(v.split("@")[1]))

    def _new_version(self, k):
        b = base_key(k)
        v = f"{b}@{max([0] + [int(x.split('@')[1]) for x in self._versions(k)[1:]]) + 1}"
        self._targets[v] = None
        return v

    def gear_for_team(self, key, paint=None):
        """A new version of the piece for one team (pick it with set_gear_team). What you painted so far: "move" it
        there, "copy" it, or None = ask ({"ask": "paint"}) when there is any."""
        def go():
            self._not_saving()
            self._open_gear(key)
            if gear.ITEMS[base_key(key)]["fixed"]:
                raise ModError("The ball is the same for every team: the game has no rule for it.")
            if self._hist.get(key) and paint not in ("move", "copy"):
                return {"ask": "paint", "label": self._label(key)}
            with self._edit:
                v = self._new_version(key)
                self._gcache[v], self._orig[v] = self._gcache[key], self._orig[key]
                if self._hist.get(key):
                    self._hist[v] = list(self._hist[key])
                    if paint == "move":
                        self._hist[key] = []
                        if key in self._watch:               # the open photo editor follows the paint
                            self._watch[v] = self._watch.pop(key)
                self._cur = v
            return self._gear_piece(v)
        return self._call(go)

    def set_gear_team(self, key, league, team, uniforms):
        def go():
            self._not_saving()
            if key not in self._targets:
                raise ModError("That piece is for everyone.")
            t = self._pick_team(league, team, uniforms)
            with self._edit:
                self._targets[key] = t
            self._open_gear(key)
            return self._gear_piece(key)
        return self._call(go)

    # ---------- sleeve logos (smb4/sleeves.py) ----------
    def _sleeve_rows(self):
        out = []
        for r in self._slv:
            t = r["picture"].copy()
            t.thumbnail((56, 56))
            out.append({**{k: v for k, v in r.items() if k not in ("picture", "target")}, "thumb": png_url(t),
                        "target": self._target_view(r["target"], sleeves=True)})
        return out

    def _slv_ready(self, n=None):
        self._not_saving()
        if self._mode != "equipment":
            raise ModError("Switch to Equipment first.")
        self._assets()
        if n is None:
            return None
        r = next((r for r in self._slv if r["n"] == n), None)
        if not r:
            raise ModError("That sleeve logo is not in the pack.")
        return r

    def _slv_change(self, new):
        with self._edit:
            self._slv_hist.append(self._slv)
            del self._slv_hist[:-UNDO_DEPTH]
            self._slv = new
        return self._state()

    def _logo_picture(self, path):
        """The player's picture (RGBA) from path or the file dialog; None when cancelled."""
        if not path:
            import webview
            r = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Pictures (*.png)", "All files (*.*)"))
            path = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
            if not path:
                return None
        from PIL import Image
        try:
            with Image.open(path) as im:
                pic = im.convert("RGBA")
        except Exception as e:  # noqa: BLE001  (a picture PIL can't read is the player's message)
            raise ModError(f"Can't use that picture: {e}") from None
        if not pic.getchannel("A").getbbox():
            raise ModError("That picture is completely see-through.")
        pic = pic.crop(pic.getchannel("A").getbbox())    # empty edges would make the logo smaller than its size says
        pic.thumbnail((1024, 1024))                      # a sleeve shows far less
        return pic

    def add_sleeve(self, path=None):
        """A sleeve logo from your .png on both sleeves, team not picked yet. None back when cancelled."""
        def go():
            self._slv_ready()
            if len(self._slv) >= MAX_SLEEVES:
                raise ModError(f"At most {MAX_SLEEVES} sleeve logos in one pack.")
            pic = self._logo_picture(path)
            if pic is None:
                return None
            n = next(i for i in range(1, MAX_SLEEVES + 2) if all(r["n"] != i for r in self._slv))
            return self._slv_change([*self._slv, {"n": n, "picture": pic, "sides": list(SL.SIDES), "size": SL.LOGO,
                                                  "up": 0.0, "front": 0.0, "turn": 0.0, "target": None}])
        return self._call(go)

    @staticmethod
    def _sleeve_numbers(rec, new):
        """rec with new "sides" / "size" / "up" / "front" / "turn", checked."""
        rec, new = dict(rec), new or {}
        if "sides" in new:
            rec["sides"] = [s for s in SL.SIDES if s in (new["sides"] or [])]
            if not rec["sides"]:
                raise ModError("Pick the left sleeve, the right sleeve or both.")
        for k, (lo, hi) in SL.RANGES.items():
            if k in new:
                try:
                    v = float(new[k])
                except (TypeError, ValueError):
                    raise ModError("The logo's numbers have to be numbers.") from None
                if not lo <= v <= hi:                    # NaN too
                    raise ModError("A sleeve logo is 1 to 30 cm big and at most 20 cm from the middle of the sleeve.")
                rec[k] = round(v, 4) + 0.0
        return rec

    def update_sleeve(self, n, numbers):
        def go():
            r = self._slv_ready(n)
            new = self._sleeve_numbers(r, numbers)
            return self._state() if new == r else self._slv_change([new if x is r else x for x in self._slv])
        return self._call(go)

    def set_sleeve_team(self, n, league, team, uniforms):
        def go():
            r = self._slv_ready(n)
            new = dict(r, target=self._pick_team(league, team, uniforms))
            return self._slv_change([new if x is r else x for x in self._slv])
        return self._call(go)

    def sleeve_picture(self, n, path=None):
        """Another picture for the same logo (same team, place and size)."""
        def go():
            r = self._slv_ready(n)
            pic = self._logo_picture(path)
            return None if pic is None else self._slv_change([dict(r, picture=pic) if x is r else x for x in self._slv])
        return self._call(go)

    def remove_sleeve(self, n):
        def go():
            r = self._slv_ready(n)
            return self._slv_change([x for x in self._slv if x is not r])
        return self._call(go)

    def undo_sleeve(self):
        def go():
            self._slv_ready()
            with self._edit:
                if not self._slv_hist:
                    raise ModError("Nothing to undo on the sleeve logos.")
                self._slv = self._slv_hist.pop()
            return self._state()
        return self._call(go)

    def sleeve3d(self, n, body, shapes=True, numbers=None):
        """Sleeve logo n on a plain jersey of one of the 7 body types, with the pack's other logos of the same uniform:
        {"image"} and, with shapes, "places" (right sleeve, left sleeve, the rest of the jersey) and "body". numbers:
        try them without changing the logo (while a slider moves)."""
        def go():
            from PIL import Image
            r = self._slv_ready(n)
            if body not in SL.BODIES:
                raise ModError(f"Unknown player body: {body}")
            a, mine = self._assets(), [u["values"] for u in (r["target"] or {"uniforms": []})["uniforms"]]
            worn = [x for x in self._slv if x is not r and any(u["values"] in mine for u in (x["target"] or {"uniforms": []})["uniforms"])]
            logos = [dict(at, side=s, png=x["picture"]) for x in worn + [self._sleeve_numbers(r, numbers)]
                     for s, at in SL.placed(x)]
            pic = Image.new("RGBA", (SL.SIZE, SL.SIZE), CLOTH)
            pic.alpha_composite(SL.bake(logos, body, a))
            out = {"image": png_url(pic.transpose(Image.FLIP_TOP_BOTTOM))}   # the 3D view wants it upright
            if shapes:
                pl, (bp, bt) = SL.shapes(body, a)
                out["places"] = [{"pos": self._b64(p), "uv": self._b64(uv), "tri": self._b64(t)} for p, uv, t in pl]
                out["body"] = {"pos": self._b64(bp), "tri": self._b64(bt)}
            return out
        return self._call(go)

    # ---------- patches (smb4/patches.py): a picture on any part of the jersey, cap, helmet or pants, for a team or a player ----------
    def _patch_rows(self):
        out = []
        for r in self._pat:
            t = r["picture"].copy()
            t.thumbnail((56, 56))
            part, label, _, _, _, note = P.PLACES[r["place"]]
            view = self._who_view(r, r["place"].startswith("sleeve_"))
            if view and part == "collar" and not self._neck_of(r):
                view["warn"] = view["warn"] + ["Nobody here wears a turtleneck or mock neck yet: add one under Gear and clothes."]
            out.append({**{k: v for k, v in r.items() if k not in ("picture", "target")}, "thumb": png_url(t), "label": label, "note": note,
                        "part": part, "can_hide": part in P.STOCK_LOGO, "target": view})
        return out

    def patch_places(self):
        """[{"id", "label", "group"}] of the places a patch can sit."""
        return {"ok": [{"id": k, "label": p[1], "group": P.PARTS[p[0]]} for k, p in P.PLACES.items()]}

    def _pat_ready(self, n=None):
        self._not_saving()
        if self._mode != "equipment":
            raise ModError("Switch to Equipment first.")
        self._assets()
        r = next((r for r in self._pat if r["n"] == n), None)
        if n is not None and not r:
            raise ModError("That patch is not in the pack.")
        return r

    def _pat_change(self, old, new):
        """The patches with `old` replaced by `new` (None: added / taken out), one step to undo."""
        with self._edit:
            self._pat_hist.append(self._pat)
            del self._pat_hist[:-UNDO_DEPTH]
            self._pat = [new if x is old else x for x in self._pat if x is not old or new] + ([new] if old is None else [])
        return self._state()

    def add_patch(self, place, path=None, look=None):
        """A patch from your .png on one place, its usual size. look: for whoever wears that look, else the last team used.
        None back when the file dialog was cancelled."""
        def go():
            self._pat_ready()
            if place not in P.PLACES:
                raise ModError("Pick a place for the patch.")
            if len(self._pat) >= MAX_PATCHES:
                raise ModError(f"At most {MAX_PATCHES} patches in one pack.")
            pic = self._logo_picture(path)
            if pic is None:
                return None
            n = next(i for i in range(1, MAX_PATCHES + 2) if all(r["n"] != i for r in self._pat))
            return self._pat_change(None, {"n": n, "picture": pic, "place": place, "size": P.PLACES[place][4], "up": 0.0, "across": 0.0,
                                           "turn": 0.0, "hide_logo": False, "target": self._look_ready(look)["target"] if look else self._last_team()})
        return self._call(go)

    @staticmethod
    def _worn_with(r, x):
        """Is x (a look or patch) on the player and a uniform that r is for? A team's things are on its players too."""
        t, o = r["target"], x["target"]
        return bool(t and o and o.get("player") in (None, t.get("player")) and any(u["values"] in [v["values"] for v in t["uniforms"]] for u in o["uniforms"]))

    def _neck_of(self, r):
        """The turtleneck or mock neck under patch r, or None."""
        necks = [x for x in self._looks if x["piece"] == "neck" and self._worn_with(r, x)]
        neck = max(necks, key=lambda x: bool(x["target"].get("player")), default=None)
        return neck if neck and neck["style"] != "game" else None

    def _collar3d(self, neck, on):
        """A collar with patches on it, for the page: its cloth goes round them, so the shape comes with every change."""
        a, on = self._assets(), CL.logos([dict({k: x[k] for k in P.KEYS}, op="patch", png=x["picture"]) for x in on])
        pl, (bp, bt) = CL.places(neck, a, on)
        return {"image": png_url(CL.picture(neck, None, logos_=on)), "body": {"pos": self._b64(bp), "tri": self._b64(bt)},
                "places": [{"pos": self._b64(p), "uv": self._b64(uv), "tri": self._b64(t)} for p, uv, t in pl]}

    @staticmethod
    def _patch_numbers(rec, new):
        """rec with a new "place", "size", "up", "across", "turn" (metres, degrees) or "hide_logo", checked."""
        rec, new = dict(rec), new or {}
        if new.get("place", rec["place"]) != rec["place"]:
            if new["place"] not in P.PLACES:
                raise ModError("Pick a place for the patch.")
            if rec["size"] == P.size({**rec, "op": "patch", "size": None}):      # never changed: the new place's usual size
                rec["size"] = P.PLACES[new["place"]][4]
            rec.update(place=new["place"], up=0.0, across=0.0)
            rec["hide_logo"] = rec["hide_logo"] and P.PLACES[rec["place"]][0] in P.STOCK_LOGO
        for k in P.RANGES:
            if k in new:
                try:
                    rec[k] = round(float(new[k]), 4) + 0.0
                except (TypeError, ValueError):
                    raise ModError("The patch's numbers have to be numbers.") from None
        if "hide_logo" in new:
            rec["hide_logo"] = bool(new["hide_logo"])
        if P.check({**rec, "op": "patch"}):
            raise ModError("The pants have no team logo to hide." if rec["hide_logo"] and P.PLACES[rec["place"]][0] not in P.STOCK_LOGO else
                           "A patch is 1 to 40 cm big and at most 30 cm from its place.")
        return rec

    def update_patch(self, n, numbers):
        def go():
            r = self._pat_ready(n)
            new = self._patch_numbers(r, numbers)
            return self._state() if new == r else self._pat_change(r, new)
        return self._call(go)

    def set_patch_team(self, n, league, team, uniforms):
        def go():
            r = self._pat_ready(n)
            return self._pat_change(r, self._for_team(r, league, team, uniforms))
        return self._call(go)

    def set_patch_player(self, n, player):
        """Only this player of the team (an id of list_players), or None = the whole team."""
        def go():
            r = self._pat_ready(n)
            return self._pat_change(r, self._for_player(r, player))
        return self._call(go)

    def patch_picture(self, n, path=None):
        """Another picture for the same patch."""
        def go():
            r = self._pat_ready(n)
            pic = self._logo_picture(path)
            return None if pic is None else self._pat_change(r, dict(r, picture=pic))
        return self._call(go)

    def remove_patch(self, n):
        return self._call(lambda: self._pat_change(self._pat_ready(n), None))

    def undo_patch(self):
        def go():
            self._pat_ready()
            with self._edit:
                if not self._pat_hist:
                    raise ModError("Nothing to undo on the patches.")
                self._pat = self._pat_hist.pop()
            return self._state()
        return self._call(go)

    def patch3d(self, n, body, shapes=True, numbers=None):
        """Patch n on a plain piece of clothing, with the pack's other patches there: {"image"} and, with shapes, "places" (the
        spot to look at, the cloth), "view" (where the camera stands) and "body". body: one of the 7, used for jersey and pants
        (a picked player has his own). numbers: try them without changing the patch (while a slider moves)."""
        def go():
            from PIL import Image
            r = self._patch_numbers(self._pat_ready(n), numbers)
            if body not in SL.BODIES:
                raise ModError(f"Unknown player body: {body}")
            t, which = r["target"] or {"uniforms": []}, P.PLACES[r["place"]][0]
            mine, who = [u["values"] for u in t["uniforms"]], t.get("player")
            b = CL.BODIES[who["values"]["Body"]].replace("_", "") if who else body
            cut = "Sleeveless" if mine and mine[0]["JerseyStyle"] in teams.SLEEVELESS else "Classic"
            if which == "collar":
                neck = self._neck_of(r) or {"piece": "neck", "style": "turtle", "colours": {}}
                on = [x for x in self._pat if x["n"] != n and P.PLACES[x["place"]][0] == which and self._worn_with(r, x)] + [r]
                return dict(self._collar3d(dict(neck, target=r["target"]), on), view=(math.radians(P.PLACES[r["place"]][3][0]), 1.45))
            a = self._assets()
            name, (pos, uv, tri), (bp, bt) = P.shapes(which, b, cut, assets=a)
            op = lambda x: dict({k: x[k] for k in P.KEYS}, op="patch", png=x["picture"])
            there = lambda x: x["n"] != n and x["target"] and P.PLACES[x["place"]][0] == which and \
                x["target"].get("player") in (None, who) and any(u["values"] in mine for u in x["target"]["uniforms"])
            pic = Image.new("RGBA", (SL.SIZE, SL.SIZE), CLOTH)
            pic.alpha_composite(P.bake([op(x) for x in self._pat if there(x)] + [op(r)], name, a))
            out = {"image": png_url(pic.transpose(Image.FLIP_TOP_BOTTOM))}
            if shapes:
                near = P.lay({**op(r), "up": 0, "across": 0}, name, a)       # None: a sleeve patch on a sleeveless jersey
                parts = [(pos, uv, tri)]
                if near:                                                     # only for the camera: no triangle of it is drawn
                    p, w, q = gear3d._compact(pos, uv, near[3])
                    parts.insert(0, (p, w, q * 0))
                    out["view"] = (-1.35, 0.75) if r["place"] == "sleeve_right" else (1.35, 0.75) if r["place"] == "sleeve_left" else \
                        PATCH_VIEW[P.PLACES[r["place"]][2]]
                out["places"] = [{"pos": self._b64(p), "uv": self._b64(w), "tri": self._b64(q)}
                                 for p, w, q in parts]
                out["body"] = {"pos": self._b64(bp), "tri": self._b64(bt)}
            return out
        return self._call(go)

    # ---------- gear looks: a ready-made shape and exact colours for a team or one player (smb4/gearlook.py; clothes: clothes.py) ----------
    def _look_rows(self):
        out = []
        for r in self._looks:
            p, usual = LOOKS[r["piece"]], CL.SAMPLE.get(r["piece"], {})
            out.append({"n": r["n"], "piece": r["piece"], "label": p["label"], "note": p["note"], "style": r["style"],
                        "styles": [{"id": s, "label": x} for s, x in p["styles"]], "colours": r["colours"],
                        "parts": [{"id": k, "label": x, "usual": usual.get(k), "unset": "Sock colour" if k == "under" else None} for k, x, only in p["parts"] if only in (None, r["style"])],
                        "clothes": r["piece"] in CL.PIECES, "team_only": bool(p.get("team_only")), "closed": self._pullover(r), "rough": GL.rough(r),
                        "target": self._who_view(r)})
        return out

    def _who_view(self, r, sleeves=False):
        """_target_view with the player, for looks and patches."""
        view, who = self._target_view(r["target"], sleeves), (r["target"] or {}).get("player")
        if view:
            view.update(player=who and {"id": who.get("id"), "name": who["name"]}, warn=view["warn"] + self._look_warnings(r))
        return view

    def _last_team(self):
        """Who the newest look, patch or logo with a team is for: most packs are for one team."""
        rows = [r for rows in (self._looks, self._pat, self._slv) for r in reversed(rows) if r["target"]]
        if not rows:
            return None
        last, one = dict(rows[0]["target"], player=None), lambda r: LOOKS.get(r.get("piece"), {}).get("team_only")
        mine = self._team(last["league"], last["team_id"])
        if mine and one(rows[0]):                    # a waistband has a uniform of its own: go by the team's other things, else all uniforms
            last["uniforms"] = next((r["target"]["uniforms"] for r in rows if not one(r) and r["target"].get("team_id") == last["team_id"]),
                                    [{"name": u["name"], "values": u["values"]} for u in mine["uniforms"]])
        return last

    @staticmethod
    def _pullover(r):
        """Open buttons for uniforms that all have none?"""
        worn = (r["target"] or {}).get("uniforms")
        return bool(r.get("piece") == "jersey" and r["style"] != "game" and worn and not any(CL.buttons(u["values"]) for u in worn))

    def _look_problem(self, r):
        """Why a look can't be saved yet, or None."""
        if LOOKS[r["piece"]].get("team_only") and (r["target"] or {}).get("player"):
            return WHOLE_TEAM % LOOKS[r["piece"]]["label"].lower()
        if self._pullover(r):
            return NO_BUTTONS
        same = [x for x in self._looks if x is not r and x["piece"] == r["piece"]]
        return GL.problem(r, same)

    def _for_team(self, r, league, team, uniforms):
        """A look or patch for a team and uniforms; the picked player stays while the team does."""
        t, old = self._pick_team(league, team, uniforms), r["target"] or {}
        t["player"] = old.get("player") if old.get("team_id") == t["team_id"] else None
        return dict(r, target=t)

    def _next_uniform(self, r, t):
        """Target t for a piece that goes uniform by uniform: the team's first uniform without one in this pack."""
        mine = t and self._team(t["league"], t["team_id"])
        if not mine or not LOOKS[r["piece"]].get("team_only"):
            return t
        has = {u["name"] for x in self._looks if x is not r and x["piece"] == r["piece"] and x["target"] and x["target"].get("team_id") == t["team_id"]
               for u in x["target"]["uniforms"]}
        return dict(t, uniforms=[{"name": u["name"], "values": u["values"]} for u in mine["uniforms"] if u["name"] not in has][:1])

    def _for_player(self, r, player):
        if player and LOOKS.get(r.get("piece"), {}).get("team_only"):
            raise ModError(WHOLE_TEAM % LOOKS[r["piece"]]["label"].lower())
        if not r["target"]:
            raise ModError("Pick the team first.")
        p = next((p for p in self._players(r["target"]) if p["id"] == player), None)
        if player and not p:
            raise ModError("That player is not on the team now.")
        return dict(r, target=dict(r["target"], player=p and {"id": p["id"], "name": p["name"], "values": p["values"]}))

    def _players(self, target):
        k = (target["league"], target["team_id"])
        if k not in self._rosters:
            self._rosters[k] = teams.players(*k) if all(k) else []
        return self._rosters[k]

    def _look_warnings(self, r):
        who, out = r["target"].get("player"), []
        if r.get("piece") == "jersey" and r["style"] != "game":
            none = [u["name"] for u in r["target"]["uniforms"] if not CL.buttons(u["values"])]
            if self._pullover(r):
                out.append(NO_BUTTONS)
            elif none:
                out.append("No buttons on the " + " and ".join(none) + " jersey: it stays as it is.")
        if not who or not r["target"].get("team_id"):
            return out
        same = [p for p in self._players(r["target"]) if p["values"] == who["values"]]
        if not same:
            out.append(f"{who['name']} looks different now (or left the team): the game finds a player by face, hair, body "
                       "and hands. Pick the player again.")
        elif len(same) > 1:
            out.append("Also shows on " + ", ".join(p["name"] for p in same if p["name"] != who["name"]) +
                       ": the game can't tell them apart. Change the hair or face of one in the player editor.")
        elif r.get("piece") in ("elbow_guard", "ankle_guard") and r["piece"] not in same[0]["guards"]:
            out.append(f"{who['name']} wears no {GL.PIECES[r['piece']]['label'].lower()} now: turn it on in the player editor.")
        return out

    def _look_ready(self, n=None):
        self._not_saving()
        if self._mode != "equipment":
            raise ModError("Switch to Equipment first.")
        self._assets()
        if n is None:
            return None
        r = next((r for r in self._looks if r["n"] == n), None)
        if not r:
            raise ModError("That piece is not in the pack.")
        return r

    def _look_change(self, old, new):
        """The looks with `old` replaced by `new` (None: added / taken out), one step to undo."""
        with self._edit:
            self._looks_hist.append(self._looks)
            del self._looks_hist[:-UNDO_DEPTH]
            self._looks = [new if x is old else x for x in self._looks if x is not old or new] + ([new] if old is None else [])
        return self._state()

    def look_pieces(self):
        """[{"id", "label", "group"}] of the gear and clothes a look can be made for."""
        return {"ok": [{"id": k, "label": p["label"], "group": "Clothes" if k in CL.PIECES else "Gear"} for k, p in LOOKS.items()]}

    def add_look(self, piece="catcher_mask"):
        """A new look with the first ready-made shape of the piece, team not picked yet."""
        def go():
            self._look_ready()
            if piece not in LOOKS:
                raise ModError("That is not a piece of gear or clothing.")
            if len(self._looks) >= MAX_LOOKS:
                raise ModError(f"At most {MAX_LOOKS} pieces of gear and clothes in one pack.")
            n = next(i for i in range(1, MAX_LOOKS + 2) if all(r["n"] != i for r in self._looks))
            r = {"n": n, "piece": piece, "style": LOOKS[piece]["styles"][1 if piece in CL.PIECES else -1][0], "colours": {}}
            return self._look_change(None, dict(r, target=self._next_uniform(r, self._last_team())))
        return self._call(go)

    @staticmethod
    def _look_picks(rec, new):
        """rec with a new "style" and/or "colours" {part: "#RRGGBB", or None = the game's own}, checked."""
        new = new or {}
        rec = dict(rec, colours=dict(rec["colours"]))
        if "style" in new:
            rec["style"] = new["style"]
        for part, c in (new.get("colours") or {}).items():
            if c is None:
                rec["colours"].pop(part, None)
            else:
                rec["colours"][part] = str(c).strip().upper()
        for colours in ({}, rec["colours"]):         # the shape alone first, to say which of the two is wrong
            for op in ("clothes",) if rec["piece"] in CL.PIECES else ("gear_style", "gear_colour"):
                wrong = T.look_library(rec["piece"]).check({"op": op, "piece": rec["piece"], "style": rec["style"], "colours": colours})
                if wrong:
                    raise ModError("A colour looks like #FF6A00." if colours else "That shape is not there: " + wrong)
        return rec

    def update_look(self, n, picks):
        def go():
            r = self._look_ready(n)
            new = self._look_picks(r, picks)
            return self._state() if new == r else self._look_change(r, new)
        return self._call(go)

    def set_look_team(self, n, league, team, uniforms):
        """The team and uniforms; the picked player stays while the team does."""
        def go():
            r = self._look_ready(n)
            new = self._for_team(r, league, team, uniforms)
            if (r["target"] or {}).get("team_id") != team and len(uniforms or []) == len(self._team(league, team)["uniforms"]):   # a team picked: the page sends all its uniforms
                new["target"] = self._next_uniform(r, new["target"])
            return self._look_change(r, new)
        return self._call(go)

    def list_players(self, league, team):
        """[{"id", "name", "number", "position"}] of a team, as the saves are now."""
        def go():
            self._rosters.pop((league, team), None)
            return [{k: p[k] for k in ("id", "name", "number", "position")}
                    for p in self._players({"league": league, "team_id": team})]
        return self._call(go)

    def set_look_player(self, n, player):
        """Only this player of the team (an id of list_players), or None = the whole team."""
        def go():
            r = self._look_ready(n)
            return self._look_change(r, self._for_player(r, player))
        return self._call(go)

    def remove_look(self, n):
        return self._call(lambda: self._look_change(self._look_ready(n), None))

    def undo_look(self):
        def go():
            self._look_ready()
            with self._edit:
                if not self._looks_hist:
                    raise ModError("Nothing to undo on the gear and clothes.")
                self._looks = self._looks_hist.pop()
            return self._state()
        return self._call(go)

    def look3d(self, n, shapes=True, picks=None):
        """Look n on a player: {"image"} and, with shapes, "places" and "body". picks: try them without changing the
        look (while a colour box is open)."""
        def go():
            r = self._look_picks(self._look_ready(n), picks)
            a = self._assets()
            on = [x for x in self._pat if P.PLACES[x["place"]][0] == "collar" and self._worn_with(r, x)]
            if r["piece"] == "neck" and r["style"] != "game" and on:
                return self._collar3d(r, on)

            def read(rel):
                if rel not in self._look_pics:
                    self._look_pics[rel] = T.gear_image(rel, a)
                return self._look_pics[rel]
            if self._pullover(r):          # a pullover stays closed in the picture too
                r = dict(r, style="game")
            lib = T.look_library(r["piece"])
            out = {"image": png_url(lib.picture(r, read))}
            if shapes:
                pl, (bp, bt) = lib.places(r, a)
                out["places"] = [{"pos": self._b64(p), "uv": self._b64(uv), "tri": self._b64(t)} for p, uv, t in pl]
                out["body"] = {"pos": self._b64(bp), "tri": self._b64(bt)}
            return out
        return self._call(go)

    # ---------- closing ----------
    def start_pack(self):
        """The pack given with --open (once), or None: the page then calls open_pack(path)."""
        p, self._open_at_start = self._open_at_start, None
        return {"ok": p}

    def close_request(self):
        """Closing the window: 'busy' (a save is writing: wait), 'ask_unsaved' or 'close'."""
        if self._saving:
            return {"ok": "busy"}
        return {"ok": "ask_unsaved" if self.has_changes()["ok"] else "close"}

    def close_answer(self, choice):
        """The page's answer to 'ask_unsaved': 'close' closes, anything else stays."""
        if choice == "close":
            self._destroy()
        return {"ok": True}

    def has_changes(self):
        """For the close prompt: unsaved changes? (A saved pack counts as saved until it changes again.)"""
        return {"ok": self._stamp() != self._clean}   # undoing an opened pack's piece counts too
