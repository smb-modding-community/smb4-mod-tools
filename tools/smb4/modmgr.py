"""smb4mm core: an op-based mod manager for Super Mega Baseball 4.

A mod is a folder (or zip) holding `mod.json` plus its OWN assets (PNG, WAV). It never ships game files.
At apply time the manager backs up the user's own originals, composes every enabled mod at once from those
originals, verifies the result and installs it. Uninstalling = recompose without that mod; `restore` puts every
original back. Format of mod.json and design: mod-manager/mod_json_reference.md.

Ops (paths are relative to D3D12/assets, forward slashes):
  {"op": "texture", "archive": "StaticAssetsStadiumShared", "asset": "assets/.../Bat_Wood_ALB.png", "png": "tex/a.png"}
  {"op": "loose",   "path": "characters/baseball/Props/maps/X.png.mt.stream", "png": "tex/x.png"}
  {"op": "wwise",   "bank": "audio/wwise/sb_sfx_foley.bnk", "media": 75067524, "wav": "audio/75067524.wav"}
  {"op": "cluster", "archive": "StadiumNN", "asset": "assets/...", "file": "x.phyre"}   # same size only
  {"op": "mesh", "archive": "Stadium05", "asset": "assets/.../Stadium05.DAE", "mesh": "JumbotronBigSurface",
   "obj": "geo/shape.obj"}   # new geometry (own OBJ, world metres, Y up) for one park mesh, any vertex count
      # (smb4/stadiumvis.py); optional "same_size": true (pad, keep the cluster size), "grow_bounds": true (the
      # mesh may leave its old culling box; then add a mesh_bounds op for every level archive of the park):
  {"op": "mesh_bounds", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
   "mesh": "JumbotronBigSurface", "obj": "geo/shape.obj"}   # grow the level's own culling box for that mesh
      # mesh op + "lightmap_uv": "geo/shape_lm.obj" (same mesh, vt = own non-overlapping lightmap UVs) writes the
      # lightmap UV set from it instead of borrowing the old mesh's lighting; then ship the baked textures with:
  {"op": "lightmap", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
   "mesh": "Statue", "direct": "light/direct_A.png", "direct_scale": 1.0, "ao": "light/ao.png"}
      # re-encodes that mesh instance's BakedDirect_NNNN (BC6H, levels) / BakedAO_NNNN (BC4, park .DAE + levels)
      # from the mod's own PNGs (rows as Blender saves a bake; texel = PNG value x direct_scale); same size
  {"op": "mesh_add", "archive": "Stadium05", "asset": "assets/.../Stadium05.DAE", "template": "WallHigh_02",
   "mesh": "Fenway_PoleL"}   # a NEW park mesh (copy of the template's mesh, instance and GPU data; give it its own
      # geometry with a mesh op on the new name); in a level .plv the same op adds the level's instance of it
      # (optional "albedo": a texture asset path for its own material; "plain": true = its NRM/RGH/AO detail maps
      # become flat stubs; "light_from": "FieldGrass" = the instance (park .DAE and level) takes that mesh's
      # lightmap / Enlighten ids and GI maps, with the mesh op's "light_from" sampling its baked UVs: a sticker
      # lit like the surface under it; "maps": {"_RGH.png": "<texture>"} = its own detail map, e.g. a white
      # roughness map = matte; "shader": "assets/shaders2/PBR_Lightmapped_AT.fx" = another PBR_Lightmapped effect,
      # e.g. alpha-tested + opaque so blended grass draws over it; "tint": [r, g, b] = its MaterialColour, a
      # per-level multiplier on the picture); in StadiumNN_Physics.DAE a new collision
      # shape (copy of the template shape; reshape it with physics_shape). Runs before every other op of the
      # archive (smb4/clustergraph.py).
  {"op": "camera", "stadium": "Stadium05", "camera": "Camera_Static08", "offset": [0, -20, 0]}
      # move a cinematic camera (StadiumNNExtras.agx; "to": [x, y, z] instead of "offset"), smb4/parkcams.py
  {"op": "mesh_place", "archive": "Stadium05", "asset": "assets/.../Stadium05.DAE", "mesh": "Buildings_05",
   "move": [-300, 120, -10], "turn": 30}
      # move / turn (deg about z) / "scale" a park mesh's instance around "pivot" [x, y] (default: its box centre);
      # in the park .DAE it first puts back the ORIGINAL shape (undoes mesh_cut/mesh_hide; "source": the original
      # mesh for a mesh_add copy; "restore": false = keep the current shape). One op per level .plv too (same
      # move; levels place meshes with their own matrices). smb4/stadiumvis.py place_mesh
      # crowd op + "capacity": N raises the park's seat count to N first (smb4/crowd.py grow; offline-proven only)
  {"op": "gui_colour", "archive": "StadiumShared", "asset": "assets/.../GUI_HUD/GUI_HUD.DAE",
   "node": "GUI_HUD_MatchSummary1/ArrowUp", "colour": "#FFD700"}
      # tint colour (sRGB hex) of the GUI layout meshes whose node path ends with "node" (smb4/guicolour.py; same size)
  {"op": "strings", "path": "localization/localization.en-US.mt", "set": {"StadiumNames/Stadium05": "New name"}}
  {"op": "team_picture", "path": "characters/baseball/Bodies/maps/X_MSK.png.mt.stream", "png": "tex/x.png",
   "uniform": {"JerseyStyle": 0, "PantPattern": 0, "SockPattern": 3, "Stirrups": 0}}   (a player picture for one team's
   uniform only: a new file + rules, smb4/charrules.py; optional "like": another player picture whose size it takes)
  {"op": "sleeve_logo", "side": "left", "png": "logo.png", "uniform": {...}, "size": 0.1, "up": 0, "across": 0, "turn": 0}
   (your picture on that sleeve of one team's uniform, full colour, metres and degrees; baked for every body type at apply)
  {"op": "patch", "place": "cap_left", "png": "logo.png", "uniform": {...}, "size": 0.05, "up": 0, "across": 0, "turn": 0}
   (your picture on any part of the jersey, cap, helmet or pants, smb4/patches.py; "hide_logo": true = without the game's logo there)
  {"op": "gear_style", "piece": "catcher_mask", "style": "hockey", "uniform": {...}}   (a ready-made shape, smb4/gearshape.py; batting_helmet: "matte")
  {"op": "gear_colour", "piece": "catcher_mask", "colours": {"cap": "#FF6A00"}, "uniform": {...}}   (exact colours per part)
  {"op": "clothes", "piece": "pants", "style": "short", "colours": {}, "uniform": {...}}   (short pants, waistband, smb4/clothes.py)
   (both: player options (charrules.PLAYER) next to the team's values in "uniform" make it one player's; that one wins, and style
   "game" / colours {} keep the game's own there)
      # UI text, any length (cluster writer); "set": {} re-packs the file unchanged through our writer
  {"op": "logo", "name": "My Logo", "type": "prop", "layers": [{"png": "tex/logo.png"}, {"texture": "assets/..."}]}
      # new logo-editor component in FrontEndShared (TeamLogoComponents.agx via the cluster writer); a png layer
      # becomes a new texture cluster appended to the archive; optional "team_tint": "TeamColor1" per layer

  {"op": "stains", "file": "version.dll", "numbers": {...}, "game": {...}}   # the uniform stains add-on (addonop.py), next to
      # the game's program; only a version.dll whose sha256 this program knows is taken

State lives in SMB4MM_HOME (default %USERPROFILE%\\SMB4 Mod Manager\\state; until 2026-11-28 %LOCALAPPDATA%\\smb4mm,
adopted once by state_home): mods\\<id>\\, originals\\<rel>, state.json, settings.json (the window's game folder).
Per touched file the state records the original's sha1 and the sha1 we wrote. On every apply/restore:
  game file == written  -> our install, the backup is still the original
  game file == original -> untouched
  anything else         -> the game (Steam update / verify) replaced it: that is the new original
While files are being written, state["writing"] = {rel: the sha1 it is getting}: after a crash the next start knows
which files are ours (_recover).
This is what makes re-applying after a game update automatic.
"""
import base64
import contextlib
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
import zlib

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import mtarchive  # noqa: E402
import phyretex  # noqa: E402
import wwpatch  # noqa: E402
from . import mtedit  # noqa: E402  (size-changing archive rebuild: logo op)
from . import applycache  # noqa: E402  (what makes a second apply quick)
from . import addonop  # noqa: E402  (op stains)

APPID = "1487210"
EXE = "supermegabaseball.exe"


import smb4paths  # noqa: E402
from smb4paths import find_game  # noqa: E402  (shared detection; smb4mm_gui calls modmgr.find_game)


GAME, MANIFEST = find_game()
GAME = GAME or r"C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4"
MANIFEST = MANIFEST or r"C:\Program Files (x86)\Steam\steamapps\appmanifest_1487210.acf"
ORIGINAL_ROOT = {"d3d12", "game.cfg", "steam_api64.dll", EXE}   # the game folder's own entries (build 17068112)
SAVE_BASE = smb4paths.SAVE_BASE           # %LOCALAPPDATA%\Metalhead\Super Mega Baseball 4 (all accounts + Config.ini)
KEEP_SAVE_BACKUPS = 20


def default_save_backups():
    """%USERPROFILE%\\SMB4 Mod Manager\\save-backups: easy for the player to find, and none of the traps hit on
    2026-11-27: AppData (a Store Python's writes there are virtualized, invisible to other apps) and Documents
    (Windows Defender Controlled Folder Access blocks unknown apps; it surfaces as WinError 2)."""
    return os.path.join(os.path.expanduser("~"), "SMB4 Mod Manager", "save-backups")


def _same_or_inside(path, folder):
    path, folder = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _same(a, b):
    return _same_or_inside(a, b) and _same_or_inside(b, a)


def is_real_install(home, assets):
    """True only when it is certain that this is the player's own game with the normal home: the folder Steam names (not one
    set by hand with SMB4_GAME, which may be a copy) and default_home()."""
    return (not smb4paths._setting("SMB4_GAME", "game") and os.path.isfile(MANIFEST)
            and _same(assets, os.path.join(GAME, "D3D12", "assets")) and _same(home, default_home()))


def player_saves(home):
    """Manager's saves= for what is about the player's saves and no game folder (`smb4mm saves`, the hidden uniform change):
    the real ones with the normal home, whatever the game folder. None (saves_for decides) with any other home."""
    return SAVE_BASE if _same(home, default_home()) else None


def saves_for(home, assets):
    """The saves folder apply and restore back up: the real one for the real install only. Anything else (a test home, a copy
    of the game) gets SMB4_SAVES when that is a folder of its own, away from the real saves, or None."""
    if is_real_install(home, assets):
        return SAVE_BASE
    own = os.environ.get("SMB4_SAVES")
    return own if own and not _same_or_inside(own, SAVE_BASE) and not _same_or_inside(SAVE_BASE, own) else None


# ---------- where the state lives (one place for the CLI, the window and the Logo Tool) ----------
STORE_PYTHON_COPIES = os.path.join("Packages", "PythonSoftwareFoundation.Python.*", "LocalCache", "Local", "smb4mm")


def default_home():
    """%USERPROFILE%\\SMB4 Mod Manager\\state. Until 2026-11-28 (exes 1.1-1.4) it was %LOCALAPPDATA%\\smb4mm, but
    Windows virtualizes a Microsoft Store app's AppData writes: the Store-Python command line kept its own copy under
    %LOCALAPPDATA%\\Packages\\PythonSoftwareFoundation.Python.*\\LocalCache\\Local\\smb4mm while the exe used the real
    folder, so the two disagreed about what was installed. The profile folder is the same for every program."""
    return os.path.join(os.path.expanduser("~"), "SMB4 Mod Manager", "state")


def in_store_python():
    """True in a Microsoft Store Python, whose own reads of %LOCALAPPDATA% show its virtualized copy first."""
    return not getattr(sys, "frozen", False) and "windowsapps" in (sys.executable + sys.prefix).lower()


def old_homes():
    """[(path, read_via_child)] for every folder an older smb4mm kept its state in, the exes' one first:
    the real %LOCALAPPDATA%\\smb4mm and each Store Python's virtualized copy. From inside a Store Python the real
    folder can only be read by a child process (cmd/robocopy are not virtualized; checked 2026-11-28)."""
    la = os.environ.get("LOCALAPPDATA")
    if not la:
        return []
    import glob
    return [(os.path.join(la, "smb4mm"), in_store_python())] + \
        [(p, False) for p in sorted(glob.glob(os.path.join(la, STORE_PYTHON_COPIES)))]


def _tree(root):
    """{rel: sha1} of mods/, originals/ and settings.json under an smb4mm home."""
    out = {}
    for top in ("mods", "originals"):
        for dp, _, fns in os.walk(os.path.join(root, top)):
            for fn in fns:
                if fn.endswith(".tmp"):
                    continue
                p = os.path.join(dp, fn)
                out[os.path.relpath(p, root).replace(os.sep, "/")] = sha1_file(p)
    if os.path.isfile(os.path.join(root, "settings.json")):
        out["settings.json"] = sha1_file(os.path.join(root, "settings.json"))
    return out


def _installed_key(state):
    return json.dumps({"files": state.get("files", {}), "added": state.get("added", {})}, sort_keys=True)


def _child_copy(src, dst):
    """Copy a folder with robocopy (a child process, so a Store Python reads the REAL folder). False if absent."""
    r = subprocess.run(["robocopy", src, dst, "/E", "/R:0", "/W:0", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode < 8 and os.path.isfile(os.path.join(dst, "state.json"))


def migrate_home(new, olds, say=print):
    """Adopt an older smb4mm state into `new` once (when `new` has no state.json). Returns what was done, or None.
    Several old states must agree about installed game files, else ModError: never guess which one is right, since
    applying from a state that missed an install would back up modded files as originals. The first old home that
    has a state is the base (state, originals, settings); mods only the others have join the library turned off.
    Every copied file is checked by sha1, and the originals of installed files against the state."""
    if os.path.isfile(os.path.join(new, "state.json")):
        return None
    parent = os.path.dirname(os.path.abspath(new))
    staged, found = [], []
    try:
        for i, (path, via_child) in enumerate(olds):
            src = path
            if via_child:
                src = os.path.join(parent, f".smb4mm-migrate-{i}")
                shutil.rmtree(src, ignore_errors=True)
                os.makedirs(src)
                staged.append(src)
                if not _child_copy(path, src):
                    continue
            sp = os.path.join(src, "state.json")
            if not os.path.isfile(sp):
                continue
            try:
                st = json.load(open(sp))
            except ValueError as e:
                raise ModError(f"the old mod manager state {sp} is unreadable ({e}); nothing was moved") from None
            found.append((path, src, st))
        if not found:
            return None
        if len({_installed_key(st) for _, _, st in found}) > 1:
            lines = [f"  {p}: {len(st.get('files', {}))} game files, {len(st.get('added', {}))} added chunks"
                     for p, _, st in found]
            raise ModError(
                "SMB4 Mod Manager now keeps its list in one place (" + new + "), but found older lists that disagree "
                "about which game files are installed:\n" + "\n".join(lines) + "\nNothing was moved. Open the OLD "
                "version that installed mods (SMB4ModManager.exe 1.4 or older, or the old command line `smb4mm "
                "restore`) and click Restore, so every original is back; then start this version again.")
        base_path, base, st = found[0]
        os.makedirs(new, exist_ok=True)
        copies = {}                                          # rel -> source file
        for rel in _tree(base):
            copies[rel] = os.path.join(base, *rel.split("/"))
        have = {r.split("/")[1] for r in copies if r.startswith("mods/")}
        extra = []
        for _, src, _ in found[1:]:
            for rel in _tree(src):
                parts = rel.split("/")
                if parts[0] == "mods" and parts[1] not in have:
                    copies[rel] = os.path.join(src, *parts)
                    if parts[1] not in extra:
                        extra.append(parts[1])
                elif rel == "settings.json" and rel not in copies:
                    copies[rel] = os.path.join(src, "settings.json")
            have |= set(extra)
        for rel, srcf in copies.items():
            dst = os.path.join(new, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(srcf, dst)
            if sha1_file(dst) != sha1_file(srcf):
                raise ModError(f"moving the mod manager state: copy of {rel} failed verification; nothing changed")
        for rel, rec in st.get("files", {}).items():
            if rec.get("written") != rec.get("orig") and \
                    sha1_file(os.path.join(new, "originals", *rel.split("/"))) != rec.get("orig"):
                raise ModError(f"the old state's backup of {rel} does not match its record; nothing was moved. "
                               "Restore with the old version first.")
        tmp = os.path.join(new, "state.json.tmp")
        json.dump(st, open(tmp, "w"), indent=1, sort_keys=True)
        os.replace(tmp, os.path.join(new, "state.json"))     # written last: its presence means "moved"
        msg = f"moved the mod manager state from {base_path} to {new}"
        if extra:
            msg += f" (also added, turned off: {', '.join(extra)})"
        with open(os.path.join(new, "MOVED_FROM.txt"), "w") as f:
            f.write(msg + "\nOlder versions (1.4 and before) still use the old folder: don't use them any more.\n")
        if say:
            say(msg)
        return msg
    finally:
        for s in staged:
            shutil.rmtree(s, ignore_errors=True)


def state_home(say=print, olds=None):
    """The home every smb4mm front end uses: SMB4MM_HOME if set (no migration), else default_home(), adopting an
    older state there the first time (migrate_home)."""
    env = os.environ.get("SMB4MM_HOME")
    if env:
        return env
    home = default_home()
    migrate_home(home, old_homes() if olds is None else olds, say=say)
    return home


FORMAT = 2   # mod.json "format": bump only for changes an older smb4mm would get wrong (2: logo_component "layers")
SOURCE = {"texture": ("png", "edit"), "loose": ("png", "edit"), "wwise": ("wav", "edit"), "stream": ("wav", "edit"),
          "team_picture": ("png", "edit")}   # exactly one of these
OPS = {"texture": ("archive", "asset"), "loose": ("path",), "wwise": ("bank", "media"),
       "cluster": ("archive", "asset", "file"), "strings": ("path", "set"), "logo": ("name", "layers"),
       "fence": ("stadium",), "logo_slot": ("slot", "png"), "stream": ("media",), "logo_component": ("component",),
       "mesh": ("archive", "asset", "mesh", "obj"), "mesh_bounds": ("archive", "asset", "mesh", "obj"),
       "lightmap": ("archive", "asset", "mesh"), "mesh_hide": ("archive", "asset", "mesh"),
       "physics_shape": ("stadium", "shape"), "mesh_cut": ("archive", "asset", "mesh", "region"),
       "crowd": ("stadium",), "mesh_add": ("archive", "asset", "template", "mesh"),
       "camera": ("stadium", "camera"), "mesh_place": ("archive", "asset", "mesh"),
       "gui_colour": ("archive", "asset", "node", "colour"), "texture_add": ("archive", "asset", "template", "png"),
       "sticker_wall": ("stadium", "mesh", "texture", "panel", "place", "picture"),
       "team_picture": ("path", "uniform"), "sleeve_logo": ("side", "png", "uniform"),
       "patch": ("place", "png", "uniform"),
       "gear_style": ("piece", "style", "uniform"), "gear_colour": ("piece", "colours", "uniform"),
       "clothes": ("piece", "style", "uniform"), "stains": ("file", "numbers", "game")}
# Ops that only change how the game looks or sounds (no gameplay data): mods made of these only are fine online.
LOOKS_ONLY = frozenset({"texture", "loose", "logo", "logo_slot", "logo_component", "strings", "wwise", "stream",
                        "gui_colour",
                        "team_picture", "sleeve_logo", "patch", "gear_style", "gear_colour", "clothes",   # user, 2026-12-23: worked online (patch, clothes: not tried)
                        "stains"})                                                                # user, 2026-12-28
PROGRAM = re.compile(r"\.(dll|exe|asi)[. ]*$", re.I)     # what no op may name as a game file
LOGO_ARCHIVE = "FrontEndShared"
LOGO_LABEL = "LogoEditor/LogoComponent/*/"   # + component name: resolved to its Mascot/Prop/Shape text key
LOGO_LABEL_ALIAS = {"Baloon": "Balloon"}      # component names whose text key is spelled differently


def logo_slot_asset(slot):
    """The 13 full-colour creator logo layers (in the logo editor's Creator section)."""
    return f"assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_CreatorLogos{int(slot):03d}_L01.png"


class ModError(Exception):
    pass


class Cancelled(ModError):
    """Apply was cancelled: the game is as it was before."""


# What the Texture Tool writes: pictures, tints, one team's pictures, sleeve logos and gear looks
TEXTURE_PACK_OPS = frozenset({"texture", "loose", "gui_colour", "team_picture", "sleeve_logo", "patch", "gear_style", "gear_colour", "clothes"})
SOUND_PACK_OPS = frozenset({"wwise", "stream"})                     # what the Sound Tool writes
SOUND_MADE_WITH = "SMB4 Sound Tool"


STICKER_RX = re.compile(r"[A-Za-z0-9_]+_Sticker\d+")       # Texture Tool sticker meshes: <packid>_Sticker<n>


def _sticker_op(op, own):
    """A sticker op of a mod whose own sticker meshes are `own`: new pictures (texture_add), wall stickers, and
    mesh_add / mesh / mesh_bounds / mesh_hide of the mod's own sticker meshes on a park visual .DAE or level .plv."""
    if op.get("op") in ("texture_add", "sticker_wall"):
        return True
    return (op.get("op") in ("mesh_add", "mesh", "mesh_bounds", "mesh_hide") and op.get("mesh") in own
            and "_Physics" not in str(op.get("asset", "")))


def _own_stickers(mod):
    return {op["mesh"] for op in mod["ops"] if op.get("op") == "mesh_add" and isinstance(op.get("mesh"), str)
            and STICKER_RX.fullmatch(op["mesh"]) and "_Physics" not in str(op.get("asset", ""))}


def is_texture_pack(mod):
    """True when the loaded mod only swaps or edits pictures (TEXTURE_PACK_OPS) and adds stickers, like Texture Tool
    packs."""
    own = _own_stickers(mod)
    return bool(mod["ops"]) and all(op.get("op") in TEXTURE_PACK_OPS or _sticker_op(op, own) for op in mod["ops"])


def is_sound_pack(mod):
    """True for Sound Tool packs: made_with says so and every op swaps a sound. Ordinary mods with sound ops (e.g.
    aluminum-bat) stay mods."""
    return (mod.get("made_with") == SOUND_MADE_WITH and bool(mod["ops"]) and
            all(op.get("op") in SOUND_PACK_OPS for op in mod["ops"]))


def is_pack(mod):
    """A texture pack or a sound pack (what the pack folder and the Packs window take)."""
    return is_texture_pack(mod) or is_sound_pack(mod)


# Park ops that only change what the player's own PC draws (the server and the opponent play by the stock
# StadiumNN_Physics.DAE). Not fence / physics_shape / cluster (gameplay) and not camera (changes the batting view).
VISUAL_PARK_OPS = frozenset({"mesh", "mesh_bounds", "lightmap", "mesh_hide", "mesh_cut", "mesh_add", "mesh_place",
                             "texture_add", "sticker_wall", "crowd"})


def _visual_park_op(op):
    return op.get("op") in VISUAL_PARK_OPS and "_Physics" not in str(op.get("asset", ""))


def looks_only(mod):
    """True when every op of the loaded mod is in LOOKS_ONLY or is a visual-only park op (user's rule, widened
    2026-12-21 from own stickers only to any park mesh/crowd change that leaves *_Physics.DAE stock)."""
    return all(op.get("op") in LOOKS_ONLY or _visual_park_op(op) for op in mod["ops"])


# What the mod manager window shows (2.0): a category per mod and the filter chip it falls under. mod.json may set
# "category" to one of CATEGORIES; otherwise mod_category works it out from the ops.
CATEGORIES = ("Stadium", "Team", "Logo", "Equipment", "Sound", "Gameplay", "Texture Pack", "Sound Pack", "Debug",
              "Other")
FILTER_OF = {c: "Gameplay" for c in CATEGORIES}
FILTER_OF.update({"Stadium": "Stadiums", "Team": "Uniforms & Logos", "Logo": "Uniforms & Logos",
                  "Texture Pack": "Packs", "Sound Pack": "Packs"})
STADIUM_OPS = frozenset({"fence", "physics_shape", "mesh", "mesh_bounds", "lightmap", "mesh_hide", "mesh_cut",
                         "mesh_add", "mesh_place", "crowd", "camera"})
_STADIUM_RX = re.compile(r"Stadium(\d\d)")


def stadium_of(name):
    """'Stadium05A' -> 'Stadium05'; None for anything that isn't one park (e.g. 'StadiumShared')."""
    m = _STADIUM_RX.match(name or "")
    return f"Stadium{m.group(1)}" if m else None


def mod_parks(mod):
    """Sorted park ids (StadiumNN) the mod's ops touch."""
    return sorted({p for op in mod["ops"] for p in [stadium_of(op.get("archive") or op.get("stadium"))] if p})


def mod_category(mod, texture_pack=False):
    if mod.get("category") in CATEGORIES:
        return mod["category"]
    if texture_pack:
        return "Sound Pack" if is_sound_pack(mod) else "Texture Pack"
    kinds = {op.get("op") for op in mod["ops"]}
    if kinds & STADIUM_OPS or mod_parks(mod):
        return "Stadium"
    if kinds and kinds <= {"logo", "logo_slot", "logo_component"}:
        return "Logo"
    if kinds and kinds <= {"wwise", "stream"}:
        return "Sound"
    if kinds == {"stains"}:
        return "Team"
    gear = {"texture", "loose", "team_picture", "sleeve_logo", "patch", "gear_style", "gear_colour", "clothes"}
    if kinds & gear and kinds <= gear | {"wwise", "stream"}:
        return "Equipment"
    return "Other"


def sha1(b):
    return hashlib.sha1(b).hexdigest()


def sha1_file(p):
    if not os.path.exists(p):
        return None
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def chunk_name(archive, data):
    return f"{archive}.{base64.b32encode(hashlib.md5(data).digest()).decode().lower().rstrip('=')[:26]}.mt"


def deflate_chunk(data, last):
    c = zlib.compressobj(1, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_FINISH if last else zlib.Z_FULL_FLUSH)


def parse_index(b):
    out, i = [], 0
    while i < len(b):
        n = b[i]
        out.append(b[i + 1 : i + 1 + n].decode().replace("\\", "/").split("/")[-1])
        i += 1 + n
    return out


def safe_rel(p):
    p = p.replace("\\", "/")
    if p.startswith("/") or ":" in p or any(s in ("..", "") for s in p.split("/")):
        raise ModError(f"bad path in mod: {p!r}")
    return p


def load_mod(folder):
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8-sig") as f:
            m = json.load(f)
    except FileNotFoundError:
        raise ModError(f"{folder}: no mod.json") from None
    except json.JSONDecodeError as e:
        raise ModError(f"mod.json is not valid JSON: {e.msg} at line {e.lineno}, column {e.colno} "
                       f"(look for a missing quote or comma, or an extra comma before ] or }})") from None
    if not isinstance(m, dict):
        raise ModError("mod.json must be one { ... } object")
    for k in ("id", "name", "version", "ops"):
        if k not in m:
            raise ModError(f"mod.json: missing '{k}'")
    if not m["id"].replace("-", "").replace("_", "").isalnum():
        raise ModError(f"mod id must be letters, digits, - or _: {m['id']!r}")
    fmt = m.get("format", 1)
    if not isinstance(fmt, int) or fmt < 1:
        raise ModError(f"mod.json: 'format' must be a whole number (this smb4mm reads format {FORMAT})")
    if fmt > FORMAT:
        raise ModError(f"mod.json: format {fmt} needs a newer smb4mm (this one reads format {FORMAT})")
    for i, op in enumerate(m["ops"]):
        need = OPS.get(op.get("op"))
        if need is None:
            raise ModError(f"op {i}: unknown op {op.get('op')!r} (known: {', '.join(OPS)})")
        for k in need:
            if k not in op:
                raise ModError(f"op {i} ({op['op']}): missing '{k}'")
        if op["op"] in SOURCE:
            a, b = SOURCE[op["op"]]
            if (a in op) == (b in op):
                raise ModError(f"op {i} ({op['op']}): needs exactly one of '{a}' (your own file) or '{b}' "
                               f"(steps applied to the player's original)")
        if op["op"] == "stream" and not (isinstance(op["media"], int) and op["media"] > 0):
            raise ModError(f"op {i} (stream): 'media' must be the streamed sound's id (the number in <id>.wem)")
        if "edit" in op:
            from . import edits
            try:
                edits.check_steps(op["edit"], "audio" if op["op"] in ("wwise", "stream") else "texture")
            except edits.EditError as e:
                raise ModError(f"op {i} ({op['op']}): {e}") from None
            for f in edits.files_of(op["edit"]):
                if not os.path.isfile(os.path.join(folder, safe_rel(f))):
                    raise ModError(f"op {i}: file not in mod: {f}")
        if op["op"] == "stains":
            addonop.check(op, i, folder)
            if any(o.get("op") == "stains" for o in m["ops"][:i]):
                raise ModError(f"op {i} (stains): a mod can have only one of these")
        for k in ("png", "wav", "file", "obj", "lightmap_uv", "direct", "ao", "seats"):
            if k in op:
                f = os.path.join(folder, safe_rel(op[k]))
                if not os.path.isfile(f):
                    raise ModError(f"op {i}: file not in mod: {op[k]}")
        if op["op"] in ("team_picture", "sleeve_logo", "patch", "gear_style", "gear_colour", "clothes"):
            from .charrules import PLAYER, TEAM, UNIFORM
            u = op["uniform"]
            may = set(UNIFORM + TEAM + (PLAYER if op["op"].startswith("gear_") or op["op"] in ("patch", "clothes") else ()))
            if not (isinstance(u, dict) and set(UNIFORM) <= set(u) <= may and all(type(v) is int and v >= 0 for v in u.values())):
                raise ModError(f"op {i} ({op['op']}): 'uniform' must give a number for each of {', '.join(UNIFORM)}")
            if op["op"].startswith("gear_") or op["op"] in ("patch", "clothes"):
                if op["op"] == "patch":
                    from . import patches as look
                elif op["op"] == "clothes":
                    from . import clothes as look
                else:
                    from . import gearlook as look
                wrong = look.check(op)
                if wrong:
                    raise ModError(f"op {i} ({op['op']}): {wrong}")
            if op["op"] == "sleeve_logo":
                if op["side"] not in ("left", "right"):
                    raise ModError(f"op {i} (sleeve_logo): 'side' must be left or right")
                for k, lo, hi in (("size", 0.01, 0.3), ("up", -0.2, 0.2), ("across", -0.2, 0.2), ("turn", -360, 360)):
                    v = op.get(k, lo)
                    if type(v) not in (int, float) or not lo <= v <= hi:
                        raise ModError(f"op {i} (sleeve_logo): '{k}' must be a number from {lo} to {hi}")
            for k in ("path", "like") if op["op"] == "team_picture" else ():
                if k in op and not re.fullmatch(r"characters/[\w/]+_[A-Za-z0-9]+\.png\.mt\.stream", str(op[k])):
                    raise ModError(f"op {i} (team_picture): '{k}' must be a player picture (characters/... .png.mt.stream)")
        for k in ("path", "bank", "like"):
            if k in op and PROGRAM.search(safe_rel(op[k])):
                raise ModError(f"op {i} ({op['op']}): a mod can't change programs: {op[k]}")
        if op["op"] == "strings" and not (isinstance(op["set"], dict) and
                                         all(isinstance(k, str) and isinstance(v, str) for k, v in op["set"].items())):
            raise ModError(f"op {i} (strings): 'set' must map text keys to text values")
        if op["op"] == "logo":
            _check_logo(op, i, folder)
        if op["op"] == "fence":
            _check_fence(op, i)
        if op["op"] == "physics_shape":
            if not (isinstance(op["stadium"], str) and re.fullmatch(r"Stadium(0[1-9]|1\d|2[0-3])", op["stadium"])):
                raise ModError(f"op {i} (physics_shape): 'stadium' must be Stadium01 .. Stadium23")
            if not (isinstance(op["shape"], str) and op["shape"].strip()):
                raise ModError(f"op {i} (physics_shape): 'shape' must be the collision shape's name (e.g. P_WallAd)")
            if ("obj" in op) + bool(op.get("hide")) + ("cut" in op) != 1:
                raise ModError(f"op {i} (physics_shape): needs exactly one of 'obj' (new shape), \"hide\": true or "
                               f"'cut' (a region)")
            if "cut" in op and not (isinstance(op["cut"], dict) and op["cut"] and set(op["cut"]) <= {"angles", "r", "z"}):
                raise ModError(f"op {i} (physics_shape): 'cut' must be {{\"angles\": [..], \"r\": [..], \"z\": [..]}}")
        if op["op"] == "crowd":
            if not (isinstance(op["stadium"], str) and re.fullmatch(r"Stadium(0[1-9]|1\d|2[0-3])", op["stadium"])):
                raise ModError(f"op {i} (crowd): 'stadium' must be Stadium01 .. Stadium23")
            if "remove" not in op and "seats" not in op:
                raise ModError(f"op {i} (crowd): needs 'remove' (\"all\" or a region) and/or 'seats' (a seats file)")
            for k, hi in (("capacity", 100000), ("cubes", 10000)):
                v = op.get(k)
                if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and 0 < v <= hi):
                    raise ModError(f"op {i} (crowd): '{k}' must be a whole number from 1 to {hi:,}")
            rg = op.get("remove", "all")
            if rg != "all" and not (isinstance(rg, dict) and rg and set(rg) <= {"angles", "r", "z"} and all(
                    isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and v[0] < v[1]
                    for v in rg.values())):
                raise ModError(f"op {i} (crowd): 'remove' must be \"all\" or {{\"angles\": [from, to], \"r\": [m, m], "
                               f"\"z\": [m, m]}}")
        if op["op"] == "mesh_add":
            for k in ("template", "mesh"):
                if not (isinstance(op[k], str) and re.fullmatch(r"[A-Za-z0-9_]+", op[k])):
                    raise ModError(f"op {i} (mesh_add): '{k}' must be a mesh / shape name (letters, digits, _)")
            a = str(op["asset"])
            if not (a.endswith(".DAE") or a.endswith(".plv")):
                raise ModError(f"op {i} (mesh_add): 'asset' must be a park .DAE, its _Physics.DAE or a level .plv")
            if "albedo" in op and not (a.endswith(".plv") and isinstance(op["albedo"], str) and
                                       op["albedo"].lower().endswith(".png")):
                raise ModError(f"op {i} (mesh_add): 'albedo' (level .plv only) must be a texture asset path (.png)")
            if not isinstance(op.get("plain", False), bool) or (op.get("plain") and not a.endswith(".plv")):
                raise ModError(f"op {i} (mesh_add): 'plain' (level .plv only) must be true or false")
            mp = op.get("maps", {})
            if "maps" in op and not (a.endswith(".plv") and isinstance(mp, dict) and mp and all(
                    k in ("_MTL.png", "_RGH.png", "_NRM.png", "_AO.png", "_EM.png") and isinstance(v, str)
                    and v.lower().endswith(".png") for k, v in mp.items())):
                raise ModError(f"op {i} (mesh_add): 'maps' (level .plv only) must map slots _MTL/_RGH/_NRM/_AO/_EM.png "
                               f"to texture asset paths (.png)")
            if "shader" in op and not (a.endswith(".plv") and isinstance(op["shader"], str) and re.fullmatch(
                    r"assets/shaders2/PBR_Lightmapped(_A[CLT])?(_DS|_SM)?\.fx", op["shader"])):
                raise ModError(f"op {i} (mesh_add): 'shader' (level .plv only) must be a PBR_Lightmapped effect, e.g. "
                               f"assets/shaders2/PBR_Lightmapped_AT.fx")
            tn = op.get("tint")
            if "tint" in op and not (a.endswith(".plv") and isinstance(tn, list) and len(tn) == 3 and all(
                    isinstance(c, (int, float)) and not isinstance(c, bool) and 0 <= c <= 4 for c in tn)):
                raise ModError(f"op {i} (mesh_add): 'tint' (level .plv only) must be [r, g, b], numbers 0..4")
            if "light_from" in op and (a.endswith(("_Physics.DAE", "_Physics_Duplicate.DAE")) or not (
                    isinstance(op["light_from"], str) and re.fullmatch(r"[A-Za-z0-9_]+", op["light_from"]))):
                raise ModError(f"op {i} (mesh_add): 'light_from' (park .DAE / level .plv) must be a mesh name")
        if op["op"] == "texture_add":
            a = op["asset"]
            if not (isinstance(a, str) and a.startswith("assets/") and a.endswith(".png") and "#" not in a
                    and all(ch.isalnum() or ch in "/_-." for ch in a)):
                raise ModError(f"op {i} (texture_add): 'asset' must be a new texture path 'assets/....png' "
                               f"(letters, digits, / _ - .)")
            if not (isinstance(op["template"], str) and op["template"].endswith(".png")):
                raise ModError(f"op {i} (texture_add): 'template' must be a texture of the archive (its .png path)")
        if op["op"] == "sticker_wall":
            from . import stickers
            if not re.fullmatch(r"Stadium\d\d", str(op["stadium"])):
                raise ModError(f"op {i} (sticker_wall): 'stadium' must be Stadium00 .. Stadium23")
            if not (isinstance(op["mesh"], str) and STICKER_RX.fullmatch(op["mesh"])):
                raise ModError(f"op {i} (sticker_wall): 'mesh' must be a new sticker's name, <pack>_Sticker<n>")
            for k in ("place", "spot"):
                v = op.get(k, 0)
                if not (isinstance(v, int) and not isinstance(v, bool) and v >= 0):
                    raise ModError(f"op {i} (sticker_wall): '{k}' must be a number from 0")
            if not (isinstance(op["texture"], str) and isinstance(op["panel"], str)):
                raise ModError(f"op {i} (sticker_wall): 'texture' (the wall picture) and 'panel' must be text")
            try:
                stickers.panel_box(op["texture"], op["panel"])
            except stickers.StickerError as e:
                raise ModError(f"op {i} (sticker_wall): {e}") from None
            if not os.path.isfile(os.path.join(folder, safe_rel(op["picture"]))):
                raise ModError(f"op {i}: file not in mod: {op['picture']}")
        if op["op"] == "mesh_place":
            num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
            a = str(op["asset"])
            if not (a.endswith(".plv") or (a.endswith(".DAE") and "_Physics" not in a)):
                raise ModError(f"op {i} (mesh_place): 'asset' must be a park .DAE or a level .plv")
            for k in ("mesh", "source"):
                if k in op and not (isinstance(op[k], str) and re.fullmatch(r"[A-Za-z0-9_]+", op[k])):
                    raise ModError(f"op {i} (mesh_place): '{k}' must be a mesh name (letters, digits, _)")
            if a.endswith(".plv") and ("source" in op or "restore" in op):
                raise ModError(f"op {i} (mesh_place): 'source' / 'restore' are for the park .DAE (levels only move)")
            if not isinstance(op.get("restore", True), bool):
                raise ModError(f"op {i} (mesh_place): 'restore' must be true or false")
            mv = op.get("move", [0, 0, 0])
            if not (isinstance(mv, list) and len(mv) == 3 and all(num(x) and abs(x) < 5000 for x in mv)):
                raise ModError(f"op {i} (mesh_place): 'move' must be [x, y, z] metres")
            pv = op.get("pivot")
            if pv is not None and not (isinstance(pv, list) and len(pv) == 2 and all(num(x) and abs(x) < 5000 for x in pv)):
                raise ModError(f"op {i} (mesh_place): 'pivot' must be [x, y] metres")
            if not (num(op.get("turn", 0)) and abs(op.get("turn", 0)) <= 360):
                raise ModError(f"op {i} (mesh_place): 'turn' must be degrees (-360 to 360)")
            if not (num(op.get("scale", 1)) and 0.1 <= op.get("scale", 1) <= 10):
                raise ModError(f"op {i} (mesh_place): 'scale' must be 0.1 to 10")
        if op["op"] == "gui_colour":
            from .hexcolour import parse
            try:
                parse(op["colour"]) if isinstance(op["colour"], str) else parse("")
            except ValueError:
                raise ModError(f"op {i} (gui_colour): 'colour' must be a hex colour like #1E5AA8") from None
            if not (isinstance(op["node"], str) and op["node"].strip()):
                raise ModError(f"op {i} (gui_colour): 'node' must be a layout node path")
        if op["op"] == "camera":
            if not (isinstance(op["stadium"], str) and re.fullmatch(r"Stadium(0[1-9]|1\d|2[0-3])", op["stadium"])):
                raise ModError(f"op {i} (camera): 'stadium' must be Stadium01 .. Stadium23")
            if not (isinstance(op["camera"], str) and op["camera"].startswith("Camera_")):
                raise ModError(f"op {i} (camera): 'camera' must be a camera name (e.g. Camera_Static08)")
            v = [op.get(k) for k in ("offset", "to") if k in op]
            if len(v) != 1 or not (isinstance(v[0], list) and len(v[0]) == 3 and all(
                    isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 2000 for x in v[0])):
                raise ModError(f"op {i} (camera): needs exactly one of 'offset' or 'to': [x, y, z] metres")
            fd = op.get("fade")
            if fd is not None and not (isinstance(fd, (int, float)) and not isinstance(fd, bool) and 0 < fd <= 1):
                raise ModError(f"op {i} (camera): 'fade' must be a share of the clip, above 0 up to 1")
        if op["op"] in ("mesh", "mesh_hide") and "segment" in op:
            sg = op["segment"]
            if op["op"] == "mesh_hide":
                sg = sg if isinstance(sg, list) else [sg]
                ok = bool(sg) and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 64 for x in sg)
            else:
                ok = isinstance(sg, int) and not isinstance(sg, bool) and 0 <= sg < 64
            if not ok:
                raise ModError(f"op {i} ({op['op']}): 'segment' must be a segment number (0-based)"
                               + (" or a list of them" if op["op"] == "mesh_hide" else ""))
        if op["op"] == "mesh_cut":
            rg = op["region"]
            ok = isinstance(rg, dict) and rg and set(rg) <= {"angles", "r", "z"} and all(
                isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and v[0] < v[1]
                for v in rg.values())
            if not ok:
                raise ModError(f"op {i} (mesh_cut): 'region' must be {{\"angles\": [from, to], \"r\": [m, m], "
                               f"\"z\": [m, m]}} (any of them; game degrees from the RF line, metres)")
            sg = op.get("segment")
            if sg is not None and not (isinstance(sg, list) and sg and all(isinstance(x, int) and 0 <= x < 64 for x in sg)):
                raise ModError(f"op {i} (mesh_cut): 'segment' must be a list of segment numbers")
        if op["op"] == "mesh_hide" and not (isinstance(op["mesh"], str) and op["mesh"].strip()):
            raise ModError(f"op {i} (mesh_hide): 'mesh' must be the mesh's name")
        if op["op"] in ("mesh", "mesh_bounds"):
            if not (isinstance(op["mesh"], str) and op["mesh"].strip()):
                raise ModError(f"op {i} ({op['op']}): 'mesh' must be the mesh's name (e.g. JumbotronBigSurface)")
            for k in ("same_size", "grow_bounds"):
                if not isinstance(op.get(k, False), bool):
                    raise ModError(f"op {i} ({op['op']}): '{k}' must be true or false")
            me = op.get("max_edge")
            if me is not None and not (isinstance(me, (int, float)) and not isinstance(me, bool) and 0 <= me <= 100):
                raise ModError(f"op {i} ({op['op']}): 'max_edge' must be metres from 0 (off) to 100")
            if op.get("bake", "chart") not in ("chart", "vertex"):
                raise ModError(f"op {i} ({op['op']}): 'bake' must be \"chart\" or \"vertex\"")
            if op.get("gi_uv", "sample") not in ("sample", "flat") or (op["op"] != "mesh" and "gi_uv" in op):
                raise ModError(f"op {i} ({op['op']}): 'gi_uv' (mesh op only) must be \"sample\" or \"flat\"")
            if "light_from" in op and (op["op"] != "mesh" or not (isinstance(op["light_from"], str) and
                                                                    op["light_from"].strip())):
                raise ModError(f"op {i} ({op['op']}): 'light_from' (mesh op only) must be a mesh name")
            if "lightmap_uv" in op and (op["op"] != "mesh" or not str(op["lightmap_uv"]).lower().endswith(".obj")):
                raise ModError(f"op {i} ({op['op']}): 'lightmap_uv' (mesh op only) must be an OBJ of the same mesh "
                               f"whose vt are its lightmap UVs")
        if op["op"] == "lightmap":
            if not (isinstance(op["mesh"], str) and op["mesh"].strip()):
                raise ModError(f"op {i} (lightmap): 'mesh' must be the mesh's name (e.g. Statue)")
            if "direct" not in op and "ao" not in op:
                raise ModError(f"op {i} (lightmap): needs 'direct' (baked light, RGB PNG) and/or 'ao' (grey PNG)")
            for k in ("direct", "ao"):
                if k in op and not (isinstance(op[k], str) and op[k].lower().endswith(".png")):
                    raise ModError(f"op {i} (lightmap): '{k}' must be a PNG file in the mod")
            sc = op.get("direct_scale", 1.0)
            if not (isinstance(sc, (int, float)) and not isinstance(sc, bool) and 0 < sc <= 1000):
                raise ModError(f"op {i} (lightmap): 'direct_scale' must be a number above 0 (texel = PNG value x scale)")
        if op["op"] == "logo_slot":
            if not (isinstance(op["slot"], int) and 1 <= op["slot"] <= 13):
                raise ModError(f"op {i} (logo_slot): 'slot' must be 1 .. 13")
            if not (isinstance(op.get("pad", 0.04), (int, float)) and 0 <= op.get("pad", 0.04) < 0.4):
                raise ModError(f"op {i} (logo_slot): 'pad' must be a fraction from 0 to 0.4")
        if op["op"] == "logo_component":
            if not (isinstance(op["component"], str) and op["component"].strip()):
                raise ModError(f"op {i} (logo_component): 'component' must be the name of a Mascot, Prop or Shape")
            if ("png" in op) == ("layers" in op):
                raise ModError(f"op {i} (logo_component): needs exactly one of 'png' (one picture, own colours) or "
                               f"'layers' (one picture per piece layer, coloured by the game)")
            if "layers" in op:
                if not (isinstance(op["layers"], list) and 1 <= len(op["layers"]) <= 3 and
                        all(x is None or isinstance(x, str) for x in op["layers"])):
                    raise ModError(f"op {i} (logo_component): 'layers' must list 1-3 PNG files (null = empty layer)")
                for x in op["layers"]:
                    if x and not os.path.isfile(os.path.join(folder, safe_rel(x))):
                        raise ModError(f"op {i}: file not in mod: {x}")
            if op.get("tint", "none") not in ("none", "team"):
                raise ModError(f"op {i} (logo_component): 'tint' must be \"none\" (own colours) or \"team\"")
            if not (isinstance(op.get("pad", 0.04), (int, float)) and 0 <= op.get("pad", 0.04) < 0.4):
                raise ModError(f"op {i} (logo_component): 'pad' must be a fraction from 0 to 0.4")
            if "label" in op and not (isinstance(op["label"], str) and 0 < len(op["label"].strip()) <= 40):
                raise ModError(f"op {i} (logo_component): 'label' (the name shown in the game) must be 1-40 characters")
    m["_dir"] = folder
    return m


def _check_logo(op, i, folder):
    from .logoagx import TYPES
    if op.get("research_only") is not True:
        raise ModError(f"op {i} (logo): adding logo components crashes the game when the new logo is hovered in the "
                       "picker (the exe has a fixed list of component names; B3 in game, 2026-11-26). Research only: "
                       "set \"research_only\": true to build it anyway")
    if not (isinstance(op["name"], str) and op["name"].strip()):
        raise ModError(f"op {i} (logo): 'name' must be text")
    if op.get("type", "prop") not in TYPES:
        raise ModError(f"op {i} (logo): 'type' must be one of {', '.join(TYPES)}")
    if not (isinstance(op["layers"], list) and op["layers"]):
        raise ModError(f"op {i} (logo): 'layers' must be a non-empty list")
    for j, layer in enumerate(op["layers"]):
        if not isinstance(layer, dict) or ("png" in layer) == ("texture" in layer):
            raise ModError(f"op {i} (logo): layer {j} needs exactly one of 'png' or 'texture'")
        if "png" in layer and not os.path.isfile(os.path.join(folder, safe_rel(layer["png"]))):
            raise ModError(f"op {i}: file not in mod: {layer['png']}")


def _check_fence(op, i):
    import re
    if not (isinstance(op["stadium"], str) and re.fullmatch(r"Stadium(0[1-9]|1\d|2[0-3])", op["stadium"])):
        raise ModError(f"op {i} (fence): 'stadium' must be Stadium01 .. Stadium23")
    if sum(k in op for k in ("scale", "distances_ft", "profile_ft")) != 1:
        raise ModError(f"op {i} (fence): needs exactly one of 'scale', 'distances_ft' or 'profile_ft'")
    if "profile_ft" in op:
        pr = op["profile_ft"]
        if not (isinstance(pr, list) and len(pr) >= 2 and all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p)
                and 0 <= p[0] <= 90 and 150 <= p[1] <= 700 for p in pr)
                and min(p[0] for p in pr) <= 1 and max(p[0] for p in pr) >= 89):
            raise ModError(f"op {i} (fence): 'profile_ft' must be [[degrees, feet], ...] from the right-field line "
                           f"(0) to the left-field line (90), feet 150-700")
    if "scale" in op and not (isinstance(op["scale"], (int, float)) and 0.5 <= op["scale"] <= 1.5):
        raise ModError(f"op {i} (fence): 'scale' must be a number from 0.5 to 1.5")
    if "distances_ft" in op:
        d = op["distances_ft"]
        if not (isinstance(d, dict) and set(d) == {"left", "center", "right"} and
                all(isinstance(v, (int, float)) and 150 <= v <= 700 for v in d.values())):
            raise ModError(f"op {i} (fence): 'distances_ft' must be {{\"left\", \"center\", \"right\"}} in feet (150-700)")
    if "wall_ft" in op:
        w = op["wall_ft"]
        ok = isinstance(w, list) and w and all(
            isinstance(x, dict) and set(x) == {"from", "to", "height"}
            and all(isinstance(x[k], (int, float)) for k in x) and 0 <= x["from"] < x["to"] <= 90
            and 6 <= x["height"] <= 60 for x in w)
        if ok:
            spans = sorted((x["from"], x["to"]) for x in w)
            ok = all(spans[k][1] <= spans[k + 1][0] for k in range(len(spans) - 1))
        if not ok:
            raise ModError(f"op {i} (fence): 'wall_ft' must be [{{\"from\": deg, \"to\": deg, \"height\": ft}}, ...] "
                           f"(0-90 degrees from the right-field line, not overlapping, 6-60 ft)")
    if not isinstance(op.get("allow_partial_visuals", False), bool):
        raise ModError(f"op {i} (fence): 'allow_partial_visuals' must be true or false")


def fit_logo(png, W, H, pad=0.04):
    """Creator logo layer from any PNG: trim the transparent border, fit (keep aspect) inside the slot with `pad`
    margin, centre, flip vertically (logo layers are stored upside down). Same steps as tools/logoimport.py (✅ 2026-11-24)."""
    from PIL import Image
    img = Image.open(png).convert("RGBA")
    if img.getbbox():
        img = img.crop(img.getbbox())
    iw, ih = int(W * (1 - 2 * pad)), int(H * (1 - 2 * pad))
    s = min(iw / img.width, ih / img.height)
    img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(img, ((W - img.width) // 2, (H - img.height) // 2))
    return canvas.transpose(Image.FLIP_TOP_BOTTOM)


def op_key(op):
    if op["op"] == "stains":
        return addonop.KEY
    if op["op"] in ("texture", "cluster"):
        return ("archive", op["archive"], op["asset"])
    if op["op"] == "logo_slot":   # same key as a texture op on that slot: the later mod wins
        return ("archive", LOGO_ARCHIVE, logo_slot_asset(op["slot"]))
    if op["op"] == "logo_component":
        return ("archive", LOGO_ARCHIVE, "component:" + op["component"].strip().lower())
    if op["op"] == "loose":
        return ("loose", op["path"])
    if op["op"] == "team_picture":   # one picture per team uniform: a later mod's wins
        return ("archive", LOGO_ARCHIVE, f"team:{op['path']}:{json.dumps(op['uniform'], sort_keys=True)}")
    if op["op"] == "sleeve_logo":    # one logo per sleeve of a uniform
        return ("archive", LOGO_ARCHIVE, f"sleeve:{op['side']}:{json.dumps(op['uniform'], sort_keys=True)}")
    if op["op"] == "patch":          # one per place and offset of a uniform: moved ones sit next to each other
        return ("archive", LOGO_ARCHIVE, f"patch:{op['place']}:{op.get('up', 0)}:{op.get('across', 0)}:{json.dumps(op['uniform'], sort_keys=True)}")
    if op["op"] in ("gear_style", "gear_colour", "clothes"):      # one shape / one set of colours per piece of a uniform
        return ("archive", LOGO_ARCHIVE, f"{op['op']}:{op['piece']}:{json.dumps(op['uniform'], sort_keys=True)}")
    if op["op"] == "logo":
        from .logoagx import ARCHIVE
        return ("archive", ARCHIVE, "logo:" + op["name"])
    if op["op"] == "fence":
        return ("archive", op["stadium"], "fence")
    if op["op"] == "physics_shape":
        return ("archive", op["stadium"], "physics:" + op["shape"] + (json.dumps(op["cut"], sort_keys=True) if "cut" in op else ""))
    if op["op"] == "crowd":       # every crowd op runs (in load order): removes, then fills freed seats
        return ("archive", op["stadium"], "crowd:" + json.dumps(op, sort_keys=True))
    if op["op"] == "mesh_add":
        return ("archive", op["archive"], op["asset"] + "#add:" + op["mesh"])
    if op["op"] == "texture_add":  # one new texture per path: a later mod's picture wins
        return ("archive", op["archive"], "texture_add:" + op["asset"])
    if op["op"] == "sticker_wall":  # becomes ordinary ops at compose time (Manager._stickers)
        return ("archive", op["stadium"], "sticker_wall:" + op["mesh"])
    if op["op"] == "mesh_place":  # one placement per mesh: a later mod's placement of the same mesh wins
        return ("archive", op["archive"], op["asset"] + "#place:" + op["mesh"])
    if op["op"] == "gui_colour":  # one colour per mesh path: a later mod's colour wins
        return ("archive", op["archive"], op["asset"] + "#colour:" + op["node"])
    if op["op"] == "camera":      # one move per camera: a later mod's move of the same camera wins
        return ("archive", op["stadium"], "camera:" + op["camera"])
    if op["op"] == "mesh_cut":
        return ("archive", op["archive"], op["asset"] + "#cut:" + op["mesh"] + json.dumps(op["region"], sort_keys=True))
    if op["op"] in ("mesh", "mesh_bounds", "lightmap", "mesh_hide"):
        sg = op.get("segment")
        tag = op["mesh"] + ("" if sg is None else "/" + ",".join(map(str, sg if isinstance(sg, list) else [sg])))
        if op["op"] == "mesh_bounds":     # boxes only grow: several shapes for one mesh (its segments) all count
            tag += "@" + op["obj"]
        return ("archive", op["archive"], op["asset"] + f"#{'mesh' if op['op'] == 'mesh_hide' else op['op']}:" + tag)
    if op["op"] == "stream":
        return ("stream", int(op["media"]))
    if op["op"] == "strings":
        return ("strings", op["path"], tuple(sorted(op["set"])))
    return ("wwise", op["bank"], int(op["media"]))


class Manager:
    def __init__(self, home=None, assets=None, manifest=MANIFEST, check_running=True, on_log=print, saves=None,
                 save_backups=None):
        self.cancel_event = threading.Event()        # set from another thread (request_cancel) to stop apply before it writes
        self.writing = self.finished = False
        self._gate = threading.Lock()                # a cancel and the start of writing never cross
        self.home = home or state_home(say=on_log)
        self.assets = assets or os.path.join(GAME, "D3D12", "assets")
        self.saves = saves if saves is not None else saves_for(self.home, self.assets)      # False: never
        # a test never pushes the player's own backups out
        self.save_backups = save_backups or os.environ.get("SMB4MM_SAVE_BACKUPS") or (
            default_save_backups() if self.saves == SAVE_BASE else os.path.join(self.home, "save-backups"))
        self.manifest = manifest
        self.check_running = check_running
        os.makedirs(os.path.join(self.home, "mods"), exist_ok=True)
        self.state_path = os.path.join(self.home, "state.json")
        self.state = json.load(open(self.state_path)) if os.path.exists(self.state_path) else {}
        self.state.setdefault("enabled", [])
        self.state.setdefault("files", {})   # rel -> {"orig": sha1, "written": sha1}
        self.state.setdefault("added", {})   # rel -> sha1 (chunk files we created)
        # profiles (shared library, own on/off list each); state["enabled"] always mirrors the active profile
        # (exes <= 1.7.0 only know "enabled": when it differs from the active profile's list on load, such an exe
        # changed and applied it, so it is kept and becomes the active profile's list)
        if not self.state.get("profiles") or self.state.get("profile") not in self.state["profiles"]:
            self.state["profiles"] = {"Default": list(self.state["enabled"])}
            self.state["profile"] = "Default"
        self.state["profiles"][self.state["profile"]] = self.state["enabled"]
        self.log = []
        self.on_log = on_log
        self.hashes = applycache.hashes(self.home)
        self.cache = None                            # applycache.Cache while composing
        self._recover()

    # ---------- helpers ----------
    def sha(self, path):
        """sha1 of a file, remembered while its size, time and id stay the same."""
        return self.hashes.sha(path)

    def _recover(self, clean=False):
        """An apply that crashed while writing: the files it got to are ours (without this they would count as the
        game's new originals). clean (an apply or restore follows): also delete its half-written temporary files."""
        for rel, h in self.state.get("writing", {}).items():
            if clean and os.path.exists(self.game(rel) + ".smb4mm.tmp"):
                os.remove(self.game(rel) + ".smb4mm.tmp")
            if sha1_file(self.game(rel)) == h:
                if rel in self.state["files"]:
                    self.state["files"][rel]["written"] = h
                else:
                    self.state["added"][rel] = h
        if clean:
            self.state.pop("writing", None)
            shutil.rmtree(self._old, ignore_errors=True)

    def say(self, msg):
        self.log.append(msg)
        if self.on_log:
            self.on_log(msg)

    def save(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=1, sort_keys=True)
        for wait in (0.05, 0.1, 0.2, 0.5, 1, 2, None):   # Windows (virus scanner, indexer) can hold the file for a moment
            try:
                return os.replace(tmp, self.state_path)
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)

    def game(self, rel):
        return os.path.join(self.assets, *rel.split("/"))

    def backup(self, rel):
        return os.path.join(self.home, "originals", *rel.split("/"))

    def build_id(self):
        try:
            return open(self.manifest).read().split('"buildid"')[1].split('"')[1]
        except (OSError, IndexError):
            return "unknown"

    def ensure_closed(self):
        if not self.check_running:
            return
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/NH"], capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        if EXE.lower() in out.lower():
            raise ModError("the game is running: close Super Mega Baseball 4 first")

    # ---------- save snapshots ----------
    def backup_saves(self, label="manual"):
        """Zip the whole save folder (every account + Config.ini) into save_backups; keep the newest
        KEEP_SAVE_BACKUPS automatic ones and as many others. Read-only on the saves. Returns the zip path, or None when there is nothing to back up."""
        import time
        if self.saves is None:
            self.say("your saves were not backed up: this is not " + (
                "the game folder Steam names, or it was set by hand" if player_saves(self.home) else "the usual mod manager folder"))
        if not self.saves or not os.path.isdir(self.saves):
            return None
        self.say("backing up your saves...")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out = os.path.join(self.save_backups, f"saves_{stamp}_{label}.zip")
        k = 1
        while os.path.exists(out):
            k += 1
            out = os.path.join(self.save_backups, f"saves_{stamp}_{label}_{k}.zip")
        n = 0
        try:
            os.makedirs(self.save_backups, exist_ok=True)
            with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
                for d, _, fs in os.walk(self.saves):
                    for f in fs:
                        p = os.path.join(d, f)
                        z.write(p, os.path.relpath(p, self.saves))
                        n += 1
            os.replace(out + ".part", out)
        except (OSError, ValueError) as e:
            with contextlib.suppress(OSError):
                os.remove(out + ".part")
            raise ModError(f"could not back up your saves to {self.save_backups} ({e}); nothing was changed. "
                           f"Set SMB4MM_SAVE_BACKUPS to a folder you can write to.") from e
        snaps = self.save_snapshots()
        auto = [z for z in snaps if re.search(r"_before-(apply|restore)(_\d+)?\.zip$", z)]
        for old in auto[KEEP_SAVE_BACKUPS:] + [z for z in snaps if z not in auto][KEEP_SAVE_BACKUPS:]:
            with contextlib.suppress(OSError):       # held open: next time
                os.remove(old)
        self.say(f"saves backed up: {n} files -> {out}")
        return out

    def save_snapshots(self):
        """Newest first."""
        if not os.path.isdir(self.save_backups):
            return []
        zs = [os.path.join(self.save_backups, f) for f in os.listdir(self.save_backups)
              if f.startswith("saves_") and f.endswith(".zip")]
        return sorted(zs, key=os.path.getmtime, reverse=True)

    # ---------- library ----------
    def mod_dir(self, mid):
        return os.path.join(self.home, "mods", mid)

    def library(self):
        out = {}
        for mid in sorted(os.listdir(os.path.join(self.home, "mods"))):
            try:
                out[mid] = load_mod(self.mod_dir(mid))
            except ModError as e:
                self.say(f"!! {mid}: {e}")
        return out

    def add(self, src, texture_pack=False):
        """Install a mod package (folder or .zip) into the library. Replaces an older copy with the same id.
        texture_pack=True refuses anything that changes more than pictures (the window's 'Add texture pack')."""
        stage = os.path.join(self.home, "_incoming")
        shutil.rmtree(stage, ignore_errors=True)
        if os.path.isdir(src):
            shutil.copytree(src, stage)
        else:
            with zipfile.ZipFile(src) as z:
                for n in z.namelist():
                    safe_rel(n.rstrip("/"))
                z.extractall(stage)
            inner = [d for d in os.listdir(stage) if os.path.isdir(os.path.join(stage, d))]
            if not os.path.exists(os.path.join(stage, "mod.json")) and len(inner) == 1:
                stage = os.path.join(stage, inner[0])
        m = load_mod(stage)
        if texture_pack and not is_pack(m):
            shutil.rmtree(os.path.join(self.home, "_incoming"), ignore_errors=True)
            other = sorted({op.get("op") for op in m["ops"]} - TEXTURE_PACK_OPS)
            raise ModError(f"'{m['name']}' is not a texture or sound pack: it also changes "
                           f"{', '.join(other) or 'nothing'}. Use 'Add mod (.zip)...' for it.")
        dst = self.mod_dir(m["id"])
        shutil.rmtree(dst, ignore_errors=True)
        shutil.move(stage, dst)
        shutil.rmtree(os.path.join(self.home, "_incoming"), ignore_errors=True)
        self.say(f"added {m['id']} {m['version']} ({len(m['ops'])} ops)")
        return m["id"]

    def remove(self, mid):
        if mid in self.state["enabled"]:
            raise ModError(f"{mid} is enabled: disable it and apply first")
        users = [p for p, ids in self.state["profiles"].items() if mid in ids]
        if users:
            raise ModError(f"{mid} is used by profile(s) {', '.join(users)}: take it out of them first")
        shutil.rmtree(self.mod_dir(mid))
        if self.state.get("texture_packs", {}).pop(mid, None) is not None:   # else a later mod with this id counts as a pack
            self.save()
        self.say(f"removed {mid} from the library")

    def enable(self, mid):
        load_mod(self.mod_dir(mid))
        en = self.state["enabled"]
        if mid not in en:                      # later in the list wins conflicts; texture packs stay last (on top)
            at = next((i for i, m in enumerate(en) if self.is_texture_pack_id(m)), len(en))
            en.insert(len(en) if self.is_texture_pack_id(mid) else at, mid)
        self.save()

    def disable(self, mid):
        if mid in self.state["enabled"]:
            self.state["enabled"].remove(mid)
        self.save()

    # ---------- texture packs (the pack folder, Minecraft style) ----------
    # Selected packs sit at the END of the profile's enabled list, bottom-to-top, so "later wins" = the top pack
    # wins. state["texture_packs"]: pack id -> {"file": its file in the pack folder, "sig": packs.sig of it}.
    def is_texture_pack_id(self, mid):
        return mid in self.state.get("texture_packs", {})

    def texture_packs(self):
        """Selected texture packs of the active profile, top (wins) first."""
        return [m for m in reversed(self.state["enabled"]) if self.is_texture_pack_id(m)]

    def pack_file_missing(self, mid):
        e = self.state.get("texture_packs", {}).get(mid)
        return bool(e) and not os.path.exists(e["file"])

    def set_texture_packs(self, ids, folder=None):
        """Select these packs (top first) in the active profile. Each is copied from the pack folder into the
        library when new or changed there; a selected pack whose file is gone keeps its library copy."""
        from . import packs
        tp = self.state.setdefault("texture_packs", {})
        found = {r["id"]: r["file"] for r in packs.scan(folder) if r["ok"]}
        lib = self.library()
        for mid in ids:
            if mid in lib and mid not in tp and not is_pack(lib[mid]):
                raise ModError(f"'{mid}' is already in your mod manager as an ordinary mod; that texture pack needs "
                               "another id (another name in the Texture Tool).")
            if mid in found:
                s = packs.sig(found[mid])
                if mid not in lib or tp.get(mid, {}).get("sig") != s or tp[mid]["file"] != found[mid]:
                    self.add(found[mid], texture_pack=True)
                    tp[mid] = {"file": found[mid], "sig": s}
            elif not (mid in lib and mid in tp):
                raise ModError(f"texture pack {mid!r} is not in the pack folder")
        others = [m for m in self.state["enabled"] if not self.is_texture_pack_id(m) and m not in ids]
        self.state["enabled"][:] = others + list(reversed(ids))   # same list object as the profile's
        for en in self.state["profiles"].values():             # packs stay last (on top) in every profile
            en[:] = [m for m in en if m not in tp] + [m for m in en if m in tp]
        self.save()

    # ---------- profiles ----------
    def profiles(self):
        return list(self.state["profiles"])

    def active_profile(self):
        return self.state["profile"]

    def _profile_name(self, name):
        name = (name or "").strip()
        if not name:
            raise ModError("a profile needs a name")
        return name

    def _known_profile(self, name):
        name = (name or "").strip()
        if name not in self.state["profiles"]:
            raise ModError(f"there is no profile called {name!r}")
        return name

    def new_profile(self, name, copy_from=None):
        name = self._profile_name(name)
        if name in self.state["profiles"]:
            raise ModError(f"a profile called {name!r} already exists")
        src = self.state["profiles"][self._known_profile(copy_from)] if copy_from is not None else []
        self.state["profiles"][name] = list(src)
        self.save()

    def use_profile(self, name):
        """Make a profile the active one (its list becomes "enabled"). Does not apply."""
        name = self._known_profile(name)
        self.state["profile"] = name
        self.state["enabled"] = self.state["profiles"][name]
        self.save()

    def switch_profile(self, name):
        """Close-check, activate, apply. Nothing changes when the game is running."""
        name = self._known_profile(name)
        have = set(os.listdir(os.path.join(self.home, "mods")))
        missing = [m for m in self.state["profiles"][name] if m not in have]
        if missing:
            raise ModError(f"profile {name!r} needs mods that are not in the library: {', '.join(missing)}")
        self.ensure_closed()
        prev = self.state["profile"]
        self.use_profile(name)
        try:
            return self.apply()
        except BaseException:
            self.use_profile(prev)
            raise

    def rename_profile(self, old, new):
        old = self._known_profile(old)
        new = self._profile_name(new)
        if new != old and new in self.state["profiles"]:
            raise ModError(f"a profile called {new!r} already exists")
        self.state["profiles"] = {(new if k == old else k): v for k, v in self.state["profiles"].items()}
        if self.state["profile"] == old:
            self.state["profile"] = new
        self.save()

    def delete_profile(self, name):
        name = self._known_profile(name)
        if name == self.state["profile"]:
            raise ModError("switch to another profile before deleting this one")
        if len(self.state["profiles"]) <= 1:
            raise ModError("the last profile cannot be deleted")
        del self.state["profiles"][name]
        self.save()

    # ---------- planning ----------
    def plan(self):
        """Ops from every enabled mod, by target. Later mods win; conflicts are reported."""
        from . import teamlook
        targets, conflicts = {}, []
        build = self.build_id()
        for mid in self.state["enabled"]:
            m = load_mod(self.mod_dir(mid))
            if m.get("game_build") and m["game_build"] != build:
                self.say(f"note: {mid} was made for build {m['game_build']}, game is {build} (ops are by name; usually fine)")
            for op in teamlook.unclaimed(self, m) if teamlook.is_look(m) else m["ops"]:   # an opponent's look leaves my uniforms alone
                for o in [op] + self._label_ops(op):
                    k = op_key(o)
                    if o["op"] == "crowd":    # every mod's crowd op runs, even with the same text (seats files are per mod)
                        k = k + (mid,)
                    if k in targets:
                        conflicts.append((k, targets[k][0], mid))
                    targets[k] = (mid, o, m["_dir"])
        return targets, conflicts

    def overlaps(self):
        """{mid: [(other_mid, what)]} for enabled mods that change the same thing (plan()'s conflicts), quietly."""
        log_fn, n = self.on_log, len(self.log)
        self.on_log = None
        try:
            _, conflicts = self.plan()
        finally:
            self.on_log = log_fn
            del self.log[n:]
        out = {}
        for k, a, b in conflicts:
            what = str(k[-1]).split("#")[0].rstrip("/").split("/")[-1]
            for x, y in ((a, b), (b, a)):
                if (y, what) not in out.setdefault(x, []):
                    out[x].append((y, what))
        return out

    def _label_ops(self, op):
        """logo_component "label": a strings op per game language that renames the component in the logo editor."""
        if op["op"] != "logo_component" or not op.get("label"):
            return []
        loc = os.path.join(self.assets, "localization")
        langs = sorted(f for f in os.listdir(loc) if f.startswith("localization.") and f.endswith(".mt"))             if os.path.isdir(loc) else []
        return [{"op": "strings", "path": f"localization/{f}",
                 "set": {LOGO_LABEL + op["component"].strip(): op["label"].strip()}} for f in langs]

    # ---------- originals ----------
    def original(self, rel, read=True):
        """The original bytes of a game file, backing it up the first time (read=False: only that, no bytes). See the
        module docstring."""
        t = applycache.trace()
        if t:
            t.deps.setdefault("orig " + rel)
            t.taken.append(rel)
            t.paused += 1
        try:
            cur = self.game(rel)
            cur_sha = self.sha(cur)
            if cur_sha is None:
                raise ModError(f"game file missing: {rel}")
            rec = self.state["files"].get(rel)
            bk = self.backup(rel)
            if rec and cur_sha == rec["written"] and cur_sha != rec["orig"]:
                if self.sha(bk) != rec["orig"]:
                    raise ModError(f"backup of {rel} is damaged; run Steam 'Verify integrity of game files', then apply")
                return open(bk, "rb").read() if read else None
            if not rec or cur_sha != rec["orig"]:
                if rec:
                    self.say(f"{rel}: changed by the game (update or verify): taking it as the new original")
                os.makedirs(os.path.dirname(bk), exist_ok=True)
                shutil.copyfile(cur, bk + ".tmp")
                if sha1_file(bk + ".tmp") != cur_sha:
                    raise ModError(f"backup copy of {rel} failed verification")
                os.replace(bk + ".tmp", bk)
                self.state["files"][rel] = {"orig": cur_sha, "written": cur_sha}
            return open(cur, "rb").read() if read else None
        finally:
            if t:
                t.paused -= 1

    def original_path(self, rel):
        """Where the original of a game file is, without taking a backup: smb4mm's backup if our install is in
        place, else the game file."""
        t = applycache.trace()
        if t:
            t.deps.setdefault("orig " + rel)
        cur = self.game(rel)
        rec = self.state["files"].get(rel)
        if rec and rec["written"] != rec["orig"]:
            if t:
                t.paused += 1
            try:
                ours = self.sha(cur) == rec["written"]
            finally:
                if t:
                    t.paused -= 1
            if ours:
                return self.backup(rel)
        return cur

    def original_readonly(self, rel):
        """The original bytes of a game file without taking a backup (for checks)."""
        return open(self.original_path(rel), "rb").read()

    # ---------- composing ----------
    def changing(self):
        """True from the first file apply writes until it is done or everything is put back."""
        return "writing" in self.state

    def request_cancel(self):
        """From another thread. True: the job stops with Cancelled. False: too late, it is writing or through."""
        with self._gate:
            if self.writing or self.finished:
                return False
            self.cancel_event.set()
            return True

    def start_writing(self):
        """The last cancel point: from here on request_cancel says no (files stay whole)."""
        with self._gate:
            self._cancel_point()
            self.writing = True

    def _finish(self):
        with self._gate:
            self.writing, self.finished = False, True

    def _cancel_point(self):
        if self.cancel_event.is_set():
            if self.changing():                      # apply puts everything back before this reaches the player
                raise Cancelled("Cancelled: your game is as it was before.")
            raise Cancelled("Cancelled: nothing was written to the game.")

    def compose(self, targets):
        """-> (files {rel: bytes}, added {rel: bytes}). Nothing is written to the game here."""
        import tempfile
        self.cache = applycache.Cache(self.home)
        with tempfile.TemporaryDirectory(prefix="smb4mm_stickers_") as work:
            self.work = work
            return self._compose(self._stickers(targets, work))

    # ---------- the cache (smb4/applycache.py) ----------
    def _trace(self):
        return applycache.Trace({"game": self.assets, "orig": os.path.join(self.home, "originals"),
                                 "mod": os.path.join(self.home, "mods"), "work": self.work})

    def _dep_sha(self, name):
        """What a thing on a Trace's list is now (the original for "orig", as original() would hand it out)."""
        tag, _, rel = name.partition(" ")
        if tag == "list":
            tag, _, rel = rel.partition(" ")
            try:
                return sha1("\n".join(sorted(os.listdir(self._dep_path(tag, rel)))).encode())
            except OSError:
                return None
        return self.sha(self._dep_path(tag, rel))

    def _dep_path(self, tag, rel):
        return (self.original_path(rel) if tag == "orig" else self.game(rel) if tag == "game" else
                self.mod_dir(rel) if tag == "mod" else os.path.join(self.work, rel) if tag == "work" else rel)

    def _group_key(self, kind, items, extra=None):
        """Names a group: our code, the game build (shapes kept in memory are not traced), its ops in order, and the names (not the content: that is traced) of the files of
        the mods they are from. The stickers' work folder has another name every time."""
        names = {}
        for d in sorted({d for *_, d in items}):
            names[os.path.basename(d)] = sorted(
                os.path.relpath(os.path.join(dp, f), d) for dp, _, fs in os.walk(d) for f in fs)
        plain = json.loads(json.dumps([[mid, op] for *_, mid, op, _ in items]).replace(json.dumps(self.work)[1:-1], "<work>"))
        return self.cache.key(kind, plain, names, [self.build_id(), extra])

    def _cached(self, key):
        """-> (files, added, log) of an earlier compose of this group with the same inputs, or None."""
        e = self.cache.get(key) if key else None
        try:
            if not e or any(self._dep_sha(n) != h for n, h in e["deps"].items()):
                return None
            out = []
            for part in ("files", "added"):
                got = {}
                for rel, h in e[part].items():
                    if part == "added" and "/" in rel and rel not in self.state["added"] and os.path.exists(self.game(rel)):
                        return None                   # not ours: composing says so
                    got[rel] = applycache.InPlace(self.game(rel), h) if self.sha(self.game(rel)) == h else self.cache.blob(h)
                    if got[rel] is None:
                        return None
                out.append(got)
            for rel in e["taken"]:
                self.original(rel, read=False)
            return out[0], out[1], e["log"], e["result"]
        except (KeyError, TypeError, AttributeError):   # an entry that isn't what we write
            return None

    def _made(self, key, t, files, added, log, result):
        """Remember a group just composed. Its small files are kept now; new chunks only by a dry run (an apply puts
        them in the game folder, and _drop_added moves them here when they leave it)."""
        for part, keep in ((files, True), (added, self.dry)):
            for b in part.values() if keep else ():
                self.cache.keep(b, sha1(b))
        self.cache.put(key, {"deps": {n: h or self._dep_sha(n) for n, h in t.deps.items()}, "taken": sorted(set(t.taken)),
                             "files": {r: sha1(b) for r, b in files.items()},
                             "added": {r: sha1(b) for r, b in added.items()}, "log": log, "result": result})

    def _group(self, kind, items, make, extra=None):
        """One group from the cache, or composed by make(files, added) -> (files, added, log or None: it was said, what
        make returned)."""
        self._cancel_point()
        key = self._group_key(kind, items, extra)
        hit = self._cached(key)
        if hit:
            return hit
        files, added, n = {}, {}, len(self.log)
        with self._trace() as t:
            result = make(files, added)
        self._made(key, t, files, added, self.log[n:], result)
        return files, added, None, result

    dry = True                                       # composing only: nothing goes to the game (see _made)
    _shape_sha = {}                                  # (assets, rel) -> the sha1 of what gear3d has in memory

    def _saw_shapes(self):
        """The shapes gear3d reads from the game folder stay in its memory, so a later compose in this program opens
        nothing: put all it holds on the list."""
        t, g3 = applycache.trace(), sys.modules.get(__package__ + ".gear3d")
        if not (t and g3):
            return
        t.paused += 1
        for assets, name in list(g3._cache):
            rel = (g3.HEADS if name.startswith("Head_") else g3.gearuv.BODY) + name + ".DAE.mt.stream"
            if name.startswith("Props_") or not os.path.isfile(os.path.join(assets, *rel.split("/"))):
                a = "StaticAssetsStadiumShared" if name.startswith("Props_") else "StaticAssetsCharacterShared"
                rels = [a + ".mt.index"] + [os.path.basename(f) for f in mtarchive.chunk_files(a, assets)]
            else:
                rels = [rel]
            for r in rels:
                t.deps["game " + r] = self._shape_sha.setdefault((assets, r), self.sha(os.path.join(assets, *r.split("/"))))
        t.paused -= 1

    def _wall_ops(self, mid, op, d, work):
        """stickers.wall_ops, or what it gave last time (it reads the whole park: seconds per sticker)."""
        from . import park3d, stickers
        key, there = self._group_key("wall", [(mid, op, d)]), os.path.join(work, mid)
        e = self.cache.get(key) if key else None
        try:
            if e and all(self._dep_sha(n) == h for n, h in e["deps"].items()):
                if e["why"]:
                    raise stickers.StickerError(e["why"])
                os.makedirs(there, exist_ok=True)
                for f, b in e["work"].items():
                    with open(os.path.join(there, f), "wb") as out:
                        out.write(base64.b64decode(b))
                return json.loads(json.dumps(e["ops"]).replace("<work>", json.dumps(work)[1:-1]))
        except stickers.StickerError:
            raise
        except (KeyError, TypeError, AttributeError, ValueError):   # an entry that isn't what we write
            pass
        idx = lambda a: (self.original_path(a + ".mt.index")
                         if os.path.exists(self.game(a + ".mt.index")) else None)
        why, ops = None, None
        with self._trace() as t:
            try:
                ops = stickers.wall_ops(op, d, self.assets, there, index=idx)
            except stickers.StickerError as x:
                why = str(x)
            for a in park3d.archives(int(op["stadium"][-2:])):       # stickers remembers its last walks round a park
                for f in mtarchive.chunk_files(a, self.assets, idx(a)):
                    t.deps.setdefault("game " + os.path.basename(f))
        if key:
            made = {f: base64.b64encode(open(os.path.join(there, f), "rb").read()).decode()
                    for f in (os.listdir(there) if ops else ()) if f.startswith(op["mesh"] + ".")}
            self.cache.put(key, {"deps": {n: self._dep_sha(n) for n in t.deps}, "work": made, "why": why,
                                 "ops": json.loads(json.dumps(ops).replace(json.dumps(work)[1:-1], "<work>"))})
        if why:
            raise stickers.StickerError(why)
        return ops

    def _stickers(self, targets, work):
        """Stickers (Texture Tool packs): sticker_wall ops become ordinary ops built from the player's original park
        (smb4/stickers.py wall_ops; their quad OBJs go to `work`), and a sticker whose template, light source or wall
        another op changes (hides, cuts, reshapes, moves) is left out with a message: stickers are made for the parks
        as the game ships them. The rest of every mod still applies."""
        from . import stickers
        out = {}
        for k, (mid, op, d) in targets.items():
            if op["op"] != "sticker_wall":
                out[k] = (mid, op, d)
                continue
            self._cancel_point()
            try:
                ops = self._wall_ops(mid, op, d, work)
            except (stickers.StickerError, KeyError, ValueError) as e:
                self.say(f"{mid}: sticker {op['mesh']} left out: {e}")
                continue
            for o in ops:
                out[op_key(o)] = (mid, o, d)
        need = {}                     # (mid, sticker mesh) -> {(archive, asset, piece)}: what the sticker copies/reads
        for k, (mid, op, d) in out.items():
            if op["op"] == "mesh_add" and STICKER_RX.fullmatch(op["mesh"]) and op["asset"].endswith(".DAE"):
                need.setdefault((mid, op["mesh"]), set()).update(
                    (op["archive"], op["asset"], p) for p in (op["template"], op.get("light_from")) if p)
        changes = {}                  # (archive, asset, mesh) -> mod changing that park piece
        for k, (mid, op, d) in out.items():
            if op["op"] in ("mesh", "mesh_hide", "mesh_cut", "mesh_place", "lightmap") and \
                    (mid, op["mesh"]) not in need:
                changes.setdefault((op["archive"], op["asset"], op["mesh"]), mid)
            elif op["op"] == "cluster":
                changes.setdefault((op["archive"], op["asset"], None), mid)
        drop = {}
        for (mid, mesh), pieces in need.items():
            for a, asset, piece in sorted(pieces):
                who = changes.get((a, asset, piece)) or changes.get((a, asset, None))
                if who:
                    self.say(f"{mid}: sticker {mesh} at {stadium_of(a)} left out: {piece} is changed by {who} "
                             f"(stickers need that park piece as the game ships it)")
                    drop[(mid, mesh)] = True
                    break
        if not drop:
            return out
        gone = {(mid, op["albedo"]) for k, (mid, op, d) in out.items() if op["op"] == "mesh_add"
                and (mid, op["mesh"]) in drop and op.get("albedo")}
        return {k: v for k, v in out.items() if (v[0], v[1].get("mesh")) not in drop
                and not (v[1]["op"] == "texture_add" and (v[0], v[1]["asset"]) in gone)}

    def _compose(self, targets):
        """Every group (an archive, a loose picture, a text file, a sound, a bank) stands alone, so each comes from the
        cache or is composed by itself."""
        groups = {}
        for k, (mid, op, d) in targets.items():
            groups.setdefault(k[:2], []).append((k, mid, op, d))
        out, retarget = [], {}
        for g, items in sorted(groups.items()):
            if g[0] == "wwise":
                continue                             # banks are written last: stream ops also patch them
            out.append(self._group(list(g), items, lambda files, added: self._compose_group(g, items, files, added)))
            if g[0] == "stream":
                for b in out[-1][3]:                 # the banks that play it
                    retarget.setdefault(b, set()).add(int(g[1]))
        for bank in sorted({g[1] for g in groups if g[0] == "wwise"} | set(retarget)):
            items = groups.get(("wwise", bank), [])
            out.append(self._group(["wwise", bank], items, lambda files, added: self._compose_bank(
                bank, items, retarget.get(bank), files), sorted(retarget.get(bank, ()))))
        files, added = {}, {}
        for f, a, *_ in out:
            files.update(f)
            added.update(a)
        if not all(isinstance(b, applycache.InPlace) for b in [*files.values(), *added.values()]):
            for _, _, log, _ in out:                    # what the groups from the cache said when they were composed
                for line in log or ():
                    self.say(line)
        return files, added

    def _compose_group(self, g, items, files, added):
        kind = g[0]
        if kind == "stream":
            (k, mid, op, d), = items
            rel, files[rel], banks = self._stream_audio(int(op["media"]), op, d, mid)
            return banks
        elif kind == "archive":
            self._compose_archive(g[1], items, files, added)
        elif kind == "loose":
            (k, mid, op, d), = items
            orig = self.original(op["path"])
            t = phyretex.parse(phyretex.inflate(orig))
            new = t["header"] + self._pixels(t, self._tex_source(t, op, d, mid), mid)
            raw = phyretex.deflate(new)
            assert phyretex.inflate(raw) == new
            files[op["path"]] = raw
        elif kind == "strings":
            from . import localization
            mapping = {}
            for k, mid, op, d in items:              # enabled order: a later mod's value for the same key wins
                for key, v in op["set"].items():
                    if key in mapping and mapping[key][1] != v:
                        self.say(f"conflict: {mapping[key][0]} and {mid} both set {key} - {mid} wins")
                    mapping[key] = (mid, v)
            if any(k.startswith(LOGO_LABEL) for k in mapping):
                mapping = self._resolve_labels(g[1], mapping)
            try:
                files[g[1]] = localization.edit_mt(self.original(g[1]), {k: v for k, (_, v) in mapping.items()})
            except (KeyError, ValueError) as e:
                raise ModError(f"{g[1]}: {e}") from None

    def _compose_bank(self, bank, items, retarget, files):
        data = self.original(bank)
        repl = {}
        for k, mid, op, d in items:
            repl[int(op["media"])] = (wwpatch.pcm_wem(os.path.join(d, op["wav"])) if "wav" in op else
                                      self._edited_sound(bank, op, d, mid))
        try:
            if repl:
                data, _ = wwpatch.patch_bytes(data, repl)
            if retarget:
                data, hits = wwpatch.retarget_stream(data, retarget)
                missing = retarget - set(hits)
                if missing:
                    raise ValueError(f"streamed sound(s) {sorted(missing)} not retargeted")
        except ValueError as e:
            raise ModError(f"{bank}: {e}") from None
        files[bank] = data

    def stream_refs(self):
        """{streamed id: [(bank rel, hirc type, stream type)]} over every bank (cached per Manager)."""
        if getattr(self, "_stream_refs", None) is None:
            import wwbank
            refs = {}
            wdir = self.game("audio/wwise")
            for f in sorted(os.listdir(wdir)) if os.path.isdir(wdir) else []:
                if f.endswith(".bnk"):
                    rel = "audio/wwise/" + f
                    for ty, so, plug, st, sid in wwpatch.stream_sources(wwbank.parse(self.original_readonly(rel))):
                        if st in (1, 2):
                            refs.setdefault(sid, []).append((rel, ty, st))
            self._stream_refs = refs
        elif applycache.trace():                     # remembered: the group that asks still depends on every bank
            t, wdir = applycache.trace(), self.game("audio/wwise")
            for f in os.listdir(wdir):
                if f.endswith(".bnk"):
                    t.deps.setdefault("orig audio/wwise/" + f)
        return self._stream_refs

    def _stream_audio(self, media, op, d, mid):
        """-> (loose rel, new PCM .wem bytes, banks to retarget). Music-track sounds keep the original length."""
        import tempfile
        from . import edits
        np = edits.np
        rel = f"audio/wwise/{media}.wem"
        refs = self.stream_refs().get(media)
        if not refs:
            raise ModError(f"{mid}: no bank plays a streamed sound {media} (smb4assets.py find {media})")
        if any(st == 1 for _, _, st in refs):
            raise ModError(f"{mid}: streamed sound {media} is prefetched (its start is stored in the bank): "
                           f"not supported yet")
        orig = self.original(rel)
        try:
            x, sr = edits.decode_wem(orig)
            if "wav" in op:
                y, ysr = edits.read_wav(os.path.join(d, op["wav"]))
            else:
                y, ysr = edits.apply_audio(x, sr, op["edit"], d), sr
            if any(ty == 11 for _, ty, _ in refs):
                # music tracks play their clip for the original's length: fit ours to it (pad with silence / cut)
                y = edits._match(y, ysr, x.shape[1], sr)
                n = len(x)
                if len(y) != n:
                    self.say(f"{mid}: {media}.wem is a music track: fitted to its original length "
                             f"({n / sr:.1f} s; yours {len(y) / sr:.1f} s)")
                y = y[:n] if len(y) >= n else np.concatenate([y, np.zeros((n - len(y), y.shape[1]), np.float32)])
                ysr = sr
        except edits.EditError as e:
            raise ModError(f"{mid}: {e}") from None
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            edits.write_wav(tmp, y, ysr)
            data = wwpatch.pcm_wem(tmp)
        finally:
            os.remove(tmp)
        return rel, data, sorted({b for b, _, _ in refs})

    def _tex_source(self, t, op, d, mid):
        """The image to encode: the mod's own PNG, or the player's original run through the op's edit steps."""
        if op["op"] == "logo_slot":
            return fit_logo(os.path.join(d, op["png"]), t["width"], t["height"], op.get("pad", 0.04))
        if "png" in op:
            return os.path.join(d, op["png"])
        from . import edits
        try:
            return edits.apply_texture(phyretex.to_image(t), op["edit"], d)
        except (edits.EditError, ValueError) as e:
            raise ModError(f"{mid}: {e}") from None

    def _edited_sound(self, bank_rel, op, d, mid):
        import tempfile
        import wwbank
        from . import edits
        bank = wwbank.parse(self.original(bank_rel))
        media = int(op["media"])
        if media not in bank["didx"]:
            raise ModError(f"{mid}: media {media} is not embedded in {bank_rel}")
        try:
            x, sr = edits.decode_wem(wwbank.media(bank, media))
            y = edits.apply_audio(x, sr, op["edit"], d)
        except edits.EditError as e:
            raise ModError(f"{mid}: {e}") from None
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            edits.write_wav(tmp, y, sr)
            return wwpatch.pcm_wem(tmp)
        finally:
            os.remove(tmp)

    def _fence_edits(self, op, mid, archive, blob, where):
        from . import stadium as S
        if op["stadium"] != archive:
            raise ModError(f"{mid}: fence op for {op['stadium']} landed in {archive}")
        ph, du, vi = S.cluster_names(archive, list(where))
        if not ph:
            raise ModError(f"{mid}: {archive} has no {archive}_Physics.DAE")
        spans = {k: where[k][0] for k in (ph, du, vi) if k}
        get = lambda k: bytes(blob[where[k][0][0]: where[k][0][0] + where[k][0][1]]) if k else None
        key = next(k for k in ("scale", "distances_ft", "profile_ft") if k in op)
        target = {key: op[key]}
        if "wall_ft" in op:
            target["wall_ft"] = op["wall_ft"]
        try:
            r = S.edit_park(get(ph), get(du), get(vi), target)
        except (ValueError, KeyError) as e:
            raise ModError(f"{mid}: {archive} fence edit failed: {e}") from None
        cov = S.coverage(r["vis_after"])
        if cov < S.MIN_COVER and not op.get("allow_partial_visuals"):
            raise ModError(f"{mid}: in {archive} the visible wall would only follow over {cov:.0%} of the outfield "
                           f"(home runs would still be right, but the wall you see would not match). Set "
                           f"\"allow_partial_visuals\": true to install it anyway")
        b, a = r["before"], r["after"]
        self.say(f"{mid}: {archive} fence L/C/R {b['left']:.0f}/{b['center']:.0f}/{b['right']:.0f} ft -> "
                 f"{a['left']:.0f}/{a['center']:.0f}/{a['right']:.0f} ft; {len(r['shapes'])} physics shapes, "
                 f"{r['vis_vertices']} wall vertices ({cov:.0%} of the outfield)")
        if "profile_ft" in op:
            self.say(f"{mid}: {archive} home-run line within {S.profile_error_ft(r['R_after'], target):.1f} ft of "
                     f"profile_ft ({len(op['profile_ft'])} points; its straight panels within "
                     f"{r['hr_chord_err_ft']:.1f} ft)")
        for a_, b_, hn, ho, _ in r["walls"]:
            self.say(f"{mid}: {archive} wall {a_:g}-{b_:g} deg {'raised' if hn > ho else 'lowered'} from "
                     f"{ho * S.FEET:.0f} to {hn * S.FEET:.0f} ft (home-run line follows it)")
        if min(a.values()) < S.MIN_SAFE_FT:
            self.say(f"{mid}: note: under {S.MIN_SAFE_FT} ft the outfielders' compiled positions can end up behind "
                     f"the wall (knowledge-base/limits.md)")
        out = {}
        for k, new in ((ph, r["phys"]), (du, r["dup"]), (vi, r["vis"])):
            if k and new is not None:
                o, n = spans[k]
                if len(new) != n:
                    raise ModError(f"{mid}: fence edit changed the size of {k}")
                out[o] = (n, new)
        return out

    def _physics_shape_edit(self, op, mid, d, archive, blob, where, edits):
        """physics_shape: one collision shape replaced by the mod's OBJ (must fit its counts) or hidden (dropped
        500 m), in the park's physics and its duplicate. Built on top of fence edits of the same clusters."""
        from . import stadium as S
        from . import stadiumvis as SV
        if op["stadium"] != archive:
            raise ModError(f"{mid}: physics_shape op for {op['stadium']} landed in {archive}")
        ph, du, _ = S.cluster_names(archive, list(where))
        if not ph:
            raise ModError(f"{mid}: {archive} has no {archive}_Physics.DAE")
        geo = SV.read_obj(os.path.join(d, op["obj"])) if "obj" in op else None
        out = {}
        for k in (ph, du):
            if not k:
                continue
            o, n = where[k][0]
            cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
            try:
                new, rep = S.edit_physics_shape(cur, op["shape"], None if geo is None else geo.P,
                                                None if geo is None else geo.T, hide=bool(op.get("hide")),
                                                cut=op.get("cut"))
            except ValueError as e:
                raise ModError(f"{mid}: physics_shape: {e}") from None
            if len(new) != n:
                raise ModError(f"{mid}: physics_shape changed the size of {k}")
            out[o] = (n, new)
        what = f"cut: {rep['cut'][0]}/{rep['cut'][1]} triangles removed" if "cut" in rep else             "hidden (dropped 500 m)" if rep["hidden"] else (f"replaced: {rep['vertices'][0]}/{rep['vertices'][1]} "
                                                               f"vertices, {rep['triangles'][0]}/{rep['triangles'][1]} triangles")
        self.say(f"{mid}: {archive} collision shape {op['shape']} {what}")
        return out

    def _crowd_edit(self, op, mid, d, archive, blob, where, edits):
        """crowd: park the seats in 'remove' ("all" or a region), then put the mod's 'seats' (x, y, z, back_x,
        back_y per seat; smb4/crowd.py) into free slots of StadiumNNExtras.agx. Same size, light-cull volumes
        rebuilt."""
        from . import crowd as CR
        if op["stadium"] != archive:
            raise ModError(f"{mid}: crowd op for {op['stadium']} landed in {archive}")
        hit = where.get(CR.asset_name(archive), [])
        if len(hit) != 1:
            raise ModError(f"{mid}: {CR.asset_name(archive)} found {len(hit)} times in {archive}")
        o, n = hit[0]
        cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
        try:
            seats = CR.read_seats(os.path.join(d, op["seats"])) if "seats" in op else None
            cap = op.get("capacity")
            if cap:                                  # raise the seat count first (new slots start parked)
                C0 = CR.Crowd(cur)
                if cap > len(C0.pos):
                    extra = cap - len(C0.pos)
                    cur, g = CR.grow(cur, seats=extra, cubes=op.get("cubes", -(-extra // 20)))
                    self.say(f"{mid}: {archive} crowd capacity {g['seats'][0]:,} -> {g['seats'][1]:,} seats, "
                             f"{g['cubes'][0]} -> {g['cubes'][1]} light-cull cubes")
            new, rep = CR.edit(cur, remove=op.get("remove"), add=seats)
        except (ValueError, KeyError, OSError) as e:
            raise ModError(f"{mid}: crowd: {e}") from None
        self.say(f"{mid}: {archive} crowd: {rep['removed']} seats removed, {rep['added']} added -> {rep['after']} of "
                 f"{rep['seats']} in use ({rep['volumes_used']} light-cull cubes)")
        return {o: (n, new)}

    def _add_edit(self, op, mid, blob, where, edits):
        """mesh_add: a new park mesh (.DAE), a level instance of it (.plv) or a new collision shape (_Physics.DAE),
        copied from the template (smb4/clustergraph.py)."""
        from . import clustergraph as CG
        hit = where.get(op["asset"], [])
        if len(hit) != 1:
            raise ModError(f"{mid}: {op['asset']} found {len(hit)} times in {op['archive']}")
        o, n = hit[0]
        cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
        try:
            if op["asset"].endswith(("_Physics.DAE", "_Physics_Duplicate.DAE")):   # list both: smb4 edits both
                new, rep = CG.add_physics_shape(cur, op["template"], op["mesh"])
            elif op["asset"].endswith(".plv"):
                new, rep = CG.add_level_instance(cur, op["template"], op["mesh"], albedo=op.get("albedo"),
                                                 light_from=op.get("light_from"), plain=op.get("plain", False),
                                                 maps=op.get("maps"), shader=op.get("shader"),
                                                 tint=op.get("tint"))
            else:
                new, rep = CG.add_mesh(cur, op["template"], op["mesh"], light_from=op.get("light_from"))
        except (KeyError, ValueError, NotImplementedError) as e:
            raise ModError(f"{mid}: mesh_add {op['mesh']}: {e}") from None
        self.say(f"{mid}: {op['archive']} added {op['mesh']} (copy of {op['template']}, {rep['objects']} objects), "
                 f"cluster {len(cur):,} -> {len(new):,} bytes"
                 + (f"; lighting of {op['light_from']} (lightmap {rep['light'][0]}, Enlighten {rep['light'][1]})"
                    if rep.get("light") else "") + (f"; slots {rep['swapped']}" if rep.get("swapped") else ""))
        return {o: (n, new)}

    def _texture_add(self, op, mid, d, archive, blob, where):
        """texture_add: a NEW texture cluster (appended to the archive): a copy of the template texture renamed to
        op['asset'], with the mod's PNG (the template's size) encoded in its format and mip count."""
        from . import logoagx
        if op["asset"] in where:
            raise ModError(f"{mid}: texture_add: {op['asset']} already exists in {archive}")
        hit = where.get(op["template"], [])
        if len(hit) != 1:
            raise ModError(f"{mid}: texture_add template {op['template']} found {len(hit)} times in {archive}")
        o, n = hit[0]
        tpl = bytes(blob[o:o + n])
        px = self._pixels(phyretex.parse(tpl), os.path.join(d, op["png"]), mid)
        try:
            new = logoagx.texture_cluster(tpl, op["asset"], px)
        except ValueError as e:
            raise ModError(f"{mid}: texture_add {op['asset']}: {e}") from None
        self.say(f"{mid}: {archive} new texture {op['asset']} ({len(new):,} bytes, like {op['template']})")
        return new

    def _camera_edit(self, op, mid, archive, blob, where, edits):
        """camera: move one cinematic camera of StadiumNNExtras.agx (smb4/parkcams.py; same size)."""
        from . import parkcams as PC
        if op["stadium"] != archive:
            raise ModError(f"{mid}: camera op for {op['stadium']} landed in {archive}")
        hit = where.get(PC.asset_name(archive), [])
        if len(hit) != 1:
            raise ModError(f"{mid}: {PC.asset_name(archive)} found {len(hit)} times in {archive}")
        o, n = hit[0]
        cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
        try:
            new, rep = PC.move(cur, op["camera"], offset=op.get("offset"), to=op.get("to"), fade=op.get("fade"))
        except (KeyError, ValueError) as e:
            raise ModError(f"{mid}: camera {op['camera']}: {e}") from None
        self.say(f"{mid}: {archive} camera {op['camera']} moved by "
                 f"({', '.join(f'{v:+.1f}' for v in rep['offset'])}) m in {rep['clips']} clips"
                 + (f", fading out over {rep['fade']:.0%} of each clip" if rep.get('fade') else ""))
        return {o: (n, new)}

    def _team_edit(self, ops, blob, where, edits, added):
        """team_picture: a new loose picture per op (into `added`) and the rules that give it to one team's uniform."""
        from . import charrules, clusterwrite, logoagx
        hit = where.get(charrules.ASSET, [])
        if len(hit) != 1:
            raise ModError(f"{charrules.ASSET} found {len(hit)} times")
        o, n = hit[0]
        rules = clusterwrite.decode(edits[o][1] if o in edits else bytes(blob[o:o + n]))
        shapes = {}                                    # (stock file, style) -> its new shape, the same for every uniform
        sleeve = {}                                    # uniform -> its logos (one layer holds both sleeves)
        for mid, op, d in ops:
            if op["op"] == "sleeve_logo":
                sleeve.setdefault(json.dumps(op["uniform"], sort_keys=True), []).append(
                    (mid, op["uniform"], dict(op, png=os.path.join(d, op["png"]))))
        if any(op["op"] == "patch" for _, op, _ in ops):    # patches share the sleeve logos' layer: one picture for both
            from . import patches
            patches.apply(self, rules, [(mid, dict(op, png=os.path.join(d, op["png"]))) for mid, op, d in ops
                                        if op["op"] in ("patch", "sleeve_logo")], added)
            sleeve = {}
        for uni, logos in sorted(sleeve.items()):
            self._sleeve_logos(rules, uni, logos, added)
        worn = [(mid, op) for mid, op, _ in ops if op["op"] == "clothes"]
        stuck = [(mid, dict(op, png=os.path.join(d, op["png"]))) for mid, op, d in ops
                 if op["op"] == "patch" and op["place"].startswith("collar_")]
        if worn or stuck:
            from . import clothes
            try:
                clothes.apply(self, rules, worn, added, stuck)
            except (OSError, KeyError, ValueError) as e:
                raise ModError(f"{(worn or stuck)[0][0]}: clothes: {e}") from None
        # shortcut: an old pack's 4-option uniform also fits a new pack's team. Pictures: the exact one goes first, so it
        # wins; sleeve logos: the game picks one. Give sleeve_layer a NOT if anyone mixes such packs.
        for mid, op, d in sorted(ops, key=lambda o: -len(o[1]["uniform"])):
            self._cancel_point()
            if op["op"] in ("gear_style", "gear_colour"):
                try:
                    own = [o["uniform"] for _, o, _ in ops if (o["op"], o.get("piece")) == (op["op"], op["piece"])
                           and o["uniform"].items() > op["uniform"].items()]
                    if op["op"] == "gear_style":
                        self._gear_style(rules, op, mid, added, own, shapes)
                    else:
                        self._gear_colour(rules, op, mid, added, own)
                except (KeyError, ValueError) as e:
                    raise ModError(f"{mid}: {op['op']} {op['piece']}: {e}") from None
            if op["op"] != "team_picture":
                continue
            tag = sha1(json.dumps([op["path"], op["uniform"]], sort_keys=True).encode())[:6]
            new = re.sub(r"(_[A-Za-z0-9]+\.png\.mt\.stream)$", rf"_T{tag}\1", op["path"])
            if os.path.exists(self.game(new)) and new not in self.state["added"]:
                raise ModError(f"{mid}: {new} is already in the game folder and is not ours")
            stock = phyretex.parse(phyretex.inflate(open(self.original_path(op["path"]), "rb").read()))
            tpl = phyretex.inflate(open(self.original_path(op.get("like", op["path"])), "rb").read())
            t = phyretex.parse(tpl)
            if "png" in op:
                src = os.path.join(d, op["png"])
            else:
                from . import edits as steps
                img = phyretex.to_image(stock).resize((t["width"], t["height"]))
                try:
                    src = steps.apply_texture(img, op["edit"], d)
                except (steps.EditError, ValueError) as e:
                    raise ModError(f"{mid}: {e}") from None
            try:
                pic = logoagx.texture_cluster(tpl, "assets/" + new[:-len(charrules.STREAM)], self._pixels(t, src, mid))
                k = charrules.team_picture(rules, "assets/" + op["path"], "assets/" + new, op["uniform"])
            except ValueError as e:
                raise ModError(f"{mid}: team_picture {op['path']}: {e}") from None
            added[new] = phyretex.deflate(pic)
            self.say(f"{mid}: {op['path'].rsplit('/', 1)[-1]} for one team's uniform ({k} rule{'s' if k != 1 else ''})")
        return {o: (n, clusterwrite.write(rules))}

    def _new_file(self, new, mid):
        if os.path.exists(self.game(new)) and new not in self.state["added"]:
            raise ModError(f"{mid}: {new} is already in the game folder and is not ours")
        return new

    def _gear_style(self, rules, op, mid, added, own, shapes):
        """gear_style: the piece's own shape files with a ready-made shape in them, for one team's uniform. own: uniforms
        inside it (a player) with a gear_style of their own; style "game" does nothing but be such an own."""
        from . import charrules, gearshape
        if op["style"] == "game":
            return
        tag = sha1(json.dumps([op["style"], op["uniform"]], sort_keys=True).encode())[:4].upper()
        if op["piece"] == "batting_helmet":
            return self._helmet_finish(rules, op, mid, added, own, tag)
        stocks, pairs, heads = gearshape.files(op["piece"], op["style"]), [], gearshape.REGULAR
        mask = op["piece"] == "catcher_mask"
        one = (charrules.head if mask else charrules.body)(rules, op["uniform"])
        if one:                                        # one player: only that player's head or body
            stocks, heads = [s for s in stocks if f"/{one}_" in s], [one]
            if not stocks:
                raise ValueError(f"{one} keeps the game's own shape")
        for stock in stocks:
            self._cancel_point()
            new = self._new_file(gearshape.renamed(stock, tag), mid)
            if (stock, op["style"]) not in shapes:
                shapes[stock, op["style"]] = gearshape.restyle(phyretex.inflate(open(self.original_path(stock), "rb").read()), op["style"], stock)
            blob = shapes[stock, op["style"]].replace(stock[:-len(charrules.STREAM)].encode(), new[:-len(charrules.STREAM)].encode())
            pairs.append(("assets/" + stock, "assets/" + new))
            added[new] = phyretex.deflate(blob)
        charrules.team_shapes(rules, pairs, op["uniform"], own)
        if mask:
            charrules.hide_hair(rules, heads, op["uniform"], own)
        self.say(f"{mid}: {op['piece']} style {op['style']} for {self._who(op)} ({len(stocks)} shapes)")

    def _helmet_finish(self, rules, op, mid, added, own, tag):
        """A matte batting helmet: the uniform gets its own roughness pictures, made from the installed game's."""
        from . import charrules, gearshape, logoagx
        read = lambda rel: phyretex.inflate(open(self.original_path(rel), "rb").read())
        for stock in gearshape.files(op["piece"], op["style"]):
            self._cancel_point()
            tpl = read(stock)
            t = phyretex.parse(tpl)
            metal = phyretex.to_image(phyretex.parse(read(gearshape.HELMET_METAL))) if "_02_" in stock else None
            new = self._new_file(stock.replace("_RGH.png", f"_G{tag}_RGH.png"), mid)
            pic = self._pixels(t, gearshape.matte(phyretex.to_image(t), metal), mid)
            added[new] = phyretex.deflate(logoagx.texture_cluster(tpl, "assets/" + new[:-len(charrules.STREAM)], pic))
            charrules.team_picture(rules, "assets/" + stock, "assets/" + new, op["uniform"], own)
        self.say(f"{mid}: matte batting helmets for {self._who(op)}")

    @staticmethod
    def _who(op):
        from .charrules import PLAYER
        return "one player" if set(PLAYER) & set(op["uniform"]) else "one team's uniform"

    def _gear_colour(self, rules, op, mid, added, own=()):
        """gear_colour: exact colours for the parts of a piece, as a full-colour picture on a layer the game leaves free."""
        from . import charrules, gearshape, logoagx
        if not op["colours"]:                          # a player who keeps the game's colours: only the team's look skips them
            return
        read = lambda rel: phyretex.inflate(open(self.original_path(rel), "rb").read())
        piece = gearshape.PIECES[op["piece"]]
        img = gearshape.colour_picture(piece, op["colours"], lambda rel: phyretex.to_image(phyretex.parse(read(rel))))
        tpl = read("characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream")   # a see-through 1024 picture
        t = phyretex.parse(tpl)
        tag = sha1(json.dumps(op["uniform"], sort_keys=True).encode())[:6]
        new = self._new_file(f"characters/baseball/Bodies/maps/Gear_{op['piece']}_T{tag}_ALB.png.mt.stream", mid)
        added[new] = phyretex.deflate(logoagx.texture_cluster(tpl, "assets/" + new[:-len(charrules.STREAM)],
                                                              self._pixels(t, img, mid)))
        for mesh in piece["meshes"]:
            charrules.picture_layer(rules, mesh, "assets/" + new, op["uniform"], piece["layer"], own)
        self.say(f"{mid}: {op['piece']} colours for {self._who(op)}")

    def _sleeve_logos(self, rules, uni, logos, added):
        from . import charrules, logoagx, sleeves
        rel = "characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream"     # a see-through 1024 picture
        tpl = phyretex.inflate(open(self.original_path(rel), "rb").read())
        t, files, mid = phyretex.parse(tpl), {}, logos[-1][0]
        for body in sleeves.BODIES:
            self._cancel_point()
            new = f"characters/baseball/Bodies/maps/SleeveLogo_{body}_T{sha1(uni.encode())[:6]}_ALB.png.mt.stream"
            if os.path.exists(self.game(new)) and new not in self.state["added"]:
                raise ModError(f"{mid}: {new} is already in the game folder and is not ours")
            try:
                img = sleeves.bake([o for _, _, o in logos], body, self.assets)
                pic = logoagx.texture_cluster(tpl, "assets/" + new[:-len(charrules.STREAM)], self._pixels(t, img, mid))
            except (OSError, ValueError) as e:
                raise ModError(f"{mid}: sleeve_logo: {e}") from None
            added[new] = phyretex.deflate(pic)
            files[body] = "assets/" + new
        try:
            charrules.sleeve_layer(rules, files, logos[0][1])
        except ValueError as e:
            raise ModError(f"{mid}: sleeve_logo: {e}") from None
        self.say(f"{mid}: logo on the {' and '.join(sorted(o['side'] for _, _, o in logos))} sleeve of one team's uniform")

    def _colour_edit(self, op, mid, archive, blob, where, edits):
        """gui_colour: tint colour of GUI layout meshes (smb4/guicolour.py; same size)."""
        from . import guicolour as GC
        from .hexcolour import parse
        hit = where.get(op["asset"], [])
        if len(hit) != 1:
            raise ModError(f"{mid}: {op['asset']} found {len(hit)} times in {archive}")
        o, n = hit[0]
        cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
        try:
            new, k = GC.set_colour(cur, op["node"], parse(op["colour"]))
        except KeyError as e:
            raise ModError(f"{mid}: gui_colour: {e.args[0]}") from None
        self.say(f"{mid}: {archive} {op['node']} tint {op['colour']} ({k} material{'s' if k != 1 else ''})")
        return {o: (n, new)}

    def _mesh_edit(self, op, mid, d, blob, where, edits):
        """mesh: the mod's OBJ replaces one park mesh's geometry (any vertex count; smb4/stadiumvis.py); mesh_bounds:
        a level's culling box for that mesh grows to hold it. Built on top of earlier edits of the same cluster."""
        from . import stadiumvis as SV
        hit = where.get(op["asset"], [])
        if len(hit) != 1:
            raise ModError(f"{mid}: {op['asset']} found {len(hit)} times in {op['archive']}")
        o, n = hit[0]
        cur = edits[o][1] if o in edits else bytes(blob[o:o + n])
        if op["op"] == "lightmap":
            return {o: (n, self._lightmap_edit(op, mid, d, cur))}   # same size as cur (may already be resized)
        if op["op"] == "mesh_cut":
            try:
                new, rep = SV.cut_mesh(cur, op["mesh"], op["region"], op.get("segment"))
            except (KeyError, ValueError) as e:
                raise ModError(f"{mid}: mesh_cut {op['mesh']}: {e}") from None
            self.say(f"{mid}: {op['archive']} cut {op['mesh']}: "
                     + ", ".join(f"segment {k} {g}/{n} triangles" for k, g, n in rep["segments"])
                     + f", cluster {rep['size'][0]:,} -> {rep['size'][1]:,} bytes")
            return {o: (n, new)}
        if op["op"] == "mesh_place":
            kw = dict(move=op.get("move", (0, 0, 0)), turn=op.get("turn", 0.0), pivot=op.get("pivot"),
                      scale=op.get("scale", 1.0))
            try:
                if op["asset"].endswith(".plv"):
                    new, rep = SV.place_level_mesh(cur, op["mesh"], **kw)
                    rep = dict(t=rep[0]["t"], restored=[])
                else:
                    new, rep = SV.place_mesh(cur, op["mesh"], restore_from=bytes(blob[o:o + n])
                                             if op.get("restore", True) else None, source=op.get("source"), **kw)
            except (KeyError, ValueError) as e:
                raise ModError(f"{mid}: mesh_place {op['mesh']}: {e}") from None
            self.say(f"{mid}: {op['archive']} placed {op['mesh']}: {rep['t'][0]} -> {rep['t'][1]}"
                     + (f", original shape back ({sum(r[2] for r in rep['restored'])} triangles)" if rep['restored'] else ""))
            return {o: (n, new)}
        if op["op"] == "mesh_hide":
            sg = op.get("segment")
            try:
                new, rep = SV.hide_mesh(cur, op["mesh"], None if sg is None else (sg if isinstance(sg, list) else [sg]))
            except (KeyError, ValueError) as e:
                raise ModError(f"{mid}: mesh_hide {op['mesh']}: {e}") from None
            self.say(f"{mid}: {op['archive']} hid {op['mesh']} (segments {rep['segments']} of {rep['of']}), cluster "
                     f"{rep['size'][0]:,} -> {rep['size'][1]:,} bytes")
            return {o: (n, new)}
        try:
            lm = op.get("lightmap_uv")
            geo = SV.read_obj(os.path.join(d, op["obj"]), lightmap=os.path.join(d, lm) if lm else None)
            if op["op"] == "mesh_bounds":
                new, rep = SV.grow_level_bounds(cur, op["mesh"], geo)
            else:
                new, rep = SV.replace_mesh(cur, op["mesh"], geo, same_size=op.get("same_size", False),
                                           grow_bounds=op.get("grow_bounds", False), max_edge=op.get("max_edge"),
                                           bake=op.get("bake", "chart"), segment=op.get("segment"),
                                           bake_from=bytes(blob[o:o + n]) if o in edits else None,
                                           gi_uv=op.get("gi_uv", "sample"), light_from=op.get("light_from"))
        except (KeyError, ValueError, OSError) as e:
            raise ModError(f"{mid}: {op['op']} {op['mesh']}: {e}") from None
        if op["op"] == "mesh_bounds":
            if len(new) != len(cur):                # (cur may already be larger: mesh_add)
                raise ModError(f"{mid}: mesh_bounds changed the size of {op['asset']}")
            self.say(f"{mid}: {op['archive']} culling box of {op['mesh']} ({len(rep)} instance(s)): "
                     + "; ".join(f"{r['old']} -> {r['new']}" for r in rep))
            return {o: (n, new)}
        self.say(f"{mid}: {op['archive']} mesh {op['mesh']}: {rep['vertices'][0]} -> {rep['vertices'][1]} vertices, "
                 f"{rep['indices'][0]} -> {rep['indices'][1]} indices ({rep['used'][0]} vertices used), cluster "
                 f"{rep['size'][0]:,} -> {rep['size'][1]:,} bytes")
        return {o: (n, new)}

    def _lightmap_edit(self, op, mid, d, cur):
        """lightmap: the mod's baked PNGs -> the mesh instance's BakedDirect/BakedAO chains (same size)."""
        from . import lightmap as LMP
        try:
            direct = ao = None
            if "direct" in op:
                a = LMP.read_png(os.path.join(d, op["direct"]))
                direct = LMP.from_blender_rows(a[..., :3] if a.shape[2] >= 3 else a[..., :1].repeat(3, 2)) \
                    * float(op.get("direct_scale", 1.0))
            if "ao" in op:
                ao = LMP.from_blender_rows(LMP.read_png(os.path.join(d, op["ao"]))[..., 0])
            new, rep = LMP.replace_lightmaps(cur, op["mesh"], direct=direct, ao=ao)
        except (KeyError, ValueError, OSError) as e:
            raise ModError(f"{mid}: lightmap {op['mesh']}: {e}") from None
        if len(new) != len(cur):
            raise ModError(f"{mid}: lightmap changed the size of {op['asset']}")
        missing = rep["skipped"]
        if missing and not rep["written"]:
            raise ModError(f"{mid}: {op['archive']} holds no {'/'.join(missing)} lightmap for {op['mesh']} "
                           f"(a park .DAE holds only BakedAO; levels hold both)")
        self.say(f"{mid}: {op['archive']} lightmap {rep['lightmap_id']:04d} of {op['mesh']}: "
                 + "; ".join(rep["written"]) + (f" (not in this file: {', '.join(missing)})" if missing else ""))
        return new

    def _pixels(self, t, png, mid):
        try:
            px = phyretex.from_image(t, png)
        except SystemExit as e:  # phyretex reports size/format problems this way
            raise ModError(f"{mid}: {e}") from None
        if len(px) != len(t["pixels"]):
            raise ModError(f"{mid}: {png} encodes to {len(px)} bytes, texture needs {len(t['pixels'])}")
        return px

    def _compose_single(self, archive, items, files):
        """A single-file archive (`<Name>.mt`, no index, e.g. Root: shared GUI pictures): one raw-DEFLATE stream of
        clusters. Only same-size texture/cluster swaps; the whole file is re-deflated."""
        rel = f"{archive}.mt"
        blob = bytearray(phyretex.inflate(self.original(rel)))
        where = {}
        for o, ln, nm in mtarchive.clusters(bytes(blob)):
            where.setdefault(nm, []).append((o, ln))
        for k, mid, op, d in items:
            self._cancel_point()
            if op["op"] not in ("texture", "cluster"):
                raise ModError(f"{mid}: {op['op']} ops can't change the single-file archive {archive}")
            hit = where.get(op["asset"], [])
            if len(hit) != 1:
                raise ModError(f"{mid}: {op['asset']} found {len(hit)} times in {archive}")
            o, n = hit[0]
            if op["op"] == "cluster":
                new = open(os.path.join(d, op["file"]), "rb").read()
                if len(new) != n:
                    raise ModError(f"{mid}: {op['file']} is {len(new)} bytes, cluster is {n}")
                blob[o:o + n] = new
            else:
                t = phyretex.parse(bytes(blob[o:o + n]))
                px = self._pixels(t, self._tex_source(t, op, d, mid), mid)
                blob[o + n - len(px):o + n] = px
        raw = phyretex.deflate(bytes(blob))
        assert phyretex.inflate(raw) == bytes(blob)
        files[rel] = raw

    def _compose_archive(self, archive, items, files, added):
        idx_rel = f"{archive}.mt.index"
        if not os.path.exists(self.game(idx_rel)) and os.path.exists(self.game(f"{archive}.mt")):
            return self._compose_single(archive, items, files)
        names = parse_index(self.original(idx_rel))
        raws = []
        for n in names:
            p = self.game(n)
            if not os.path.exists(p):
                raise ModError(f"{archive}: chunk {n} missing (run Steam 'Verify integrity of game files')")
            raws.append(open(p, "rb").read())
        try:
            blob, spans = mtedit.read_chunks(archive, names, raws)
        except ValueError as ex:
            raise ModError(f"{ex} (damaged? verify game files)") from None
        where = {}
        for o, ln, nm in mtarchive.clusters(blob):
            where.setdefault(nm, []).append((o, ln))
        edits, logo_ops, logo_dirs, comp_ops, mesh_ops, phys_ops, crowd_ops = {}, [], [], [], [], [], []
        add_ops, cam_ops, col_ops, tex_adds, team_ops = [], [], [], [], []
        for k, mid, op, d in items:
            self._cancel_point()
            if op["op"] == "logo":
                logo_ops.append(op); logo_dirs.append(d)
                continue
            if op["op"] == "logo_component":
                comp_ops.append((mid, op, d))
                continue
            if op["op"] == "fence":
                edits.update(self._fence_edits(op, mid, archive, blob, where))
                continue
            if op["op"] == "physics_shape":
                phys_ops.append((mid, op, d))
                continue
            if op["op"] == "crowd":
                crowd_ops.append((mid, op, d))
                continue
            if op["op"] == "mesh_add":
                add_ops.append((mid, op, d))
                continue
            if op["op"] == "camera":
                cam_ops.append((mid, op, d))
                continue
            if op["op"] == "gui_colour":
                col_ops.append((mid, op, d))
                continue
            if op["op"] == "texture_add":
                tex_adds.append((mid, op, d))
                continue
            if op["op"] in ("team_picture", "sleeve_logo", "patch", "gear_style", "gear_colour", "clothes"):
                team_ops.append((mid, op, d))
                continue
            if op["op"] in ("mesh", "mesh_bounds", "lightmap", "mesh_hide", "mesh_cut", "mesh_place"):
                mesh_ops.append((mid, op, d))
                continue
            asset = logo_slot_asset(op["slot"]) if op["op"] == "logo_slot" else op["asset"]
            hit = where.get(asset, [])
            if len(hit) != 1:
                raise ModError(f"{mid}: {asset} found {len(hit)} times in {archive}")
            o, n = hit[0]
            if op["op"] == "cluster":
                new = open(os.path.join(d, op["file"]), "rb").read()
                if len(new) != n:
                    raise ModError(f"{mid}: {op['file']} is {len(new)} bytes, cluster is {n}")
                edits[o] = (n, new)
            else:
                t = phyretex.parse(bytes(blob[o : o + n]))
                px = self._pixels(t, self._tex_source(t, op, d, mid), mid)
                edits[o + n - len(px)] = (len(px), px)
        for mid, op, d in add_ops:         # new meshes / instances / shapes first: later ops may reshape them
            edits.update(self._add_edit(op, mid, blob, where, edits))
        for mid, op, d in phys_ops:        # after fence edits: they may touch the same physics clusters
            edits.update(self._physics_shape_edit(op, mid, d, archive, blob, where, edits))
        for mid, op, d in mesh_ops:        # after fence edits: they may touch the same visual cluster
            edits.update(self._mesh_edit(op, mid, d, blob, where, edits))
        for mid, op, d in crowd_ops:       # in load order: a later mod fills the seats an earlier one removed
            edits.update(self._crowd_edit(op, mid, d, archive, blob, where, edits))
        for mid, op, d in cam_ops:
            edits.update(self._camera_edit(op, mid, archive, blob, where, edits))
        for mid, op, d in col_ops:
            edits.update(self._colour_edit(op, mid, archive, blob, where, edits))
        if team_ops:
            edits.update(self._team_edit(team_ops, blob, where, edits, added))
            self._saw_shapes()
        if comp_ops:
            if logo_ops:
                raise ModError(f"{comp_ops[0][0]}: logo_component and the research-only logo op can't be applied together")
            edits.update(self._component_edits(comp_ops, blob, where))
        append = []
        if logo_ops:
            from . import logoagx
            try:
                # in-place edits first (a texture op may repaint a slot a logo layer uses); logo_edits reads the agx
                patched = bytearray(blob)
                for o, (n, new) in edits.items():
                    patched[o : o + n] = new
                e, append = logoagx.logo_edits(bytes(patched), logo_ops, logo_dirs)
            except (KeyError, ValueError) as ex:
                raise ModError(f"{archive}: logo op: {ex}") from None
            edits.update(e)
        for mid, op, d in tex_adds:
            append.append(self._texture_add(op, mid, d, archive, blob, where))
        try:
            r = mtedit.rebuild(archive, names, raws, edits, append, (blob, spans))   # verifies the new chunks
        except ValueError as ex:
            raise ModError(f"{archive}: {ex}") from None
        files[idx_rel] = r.index
        for n, raw in r.added.items():
            added[n] = raw

    def _resolve_labels(self, rel, mapping):
        """LOGO_LABEL + name -> the real text key (LogoEditor/LogoComponent/<Mascot|Prop|Shape>/<name>)."""
        from . import localization, clusterwrite
        have, _ = localization.strings(clusterwrite.decode(localization.inflate(self.original(rel))))
        low = {k.lower(): k for k in have}
        out = {}
        for k, v in mapping.items():
            if k.startswith(LOGO_LABEL):
                name = k[len(LOGO_LABEL):]
                name = LOGO_LABEL_ALIAS.get(name, name)
                hit = [low[c] for c in (f"logoeditor/logocomponent/{t}/{name.lower()}" for t in ("mascot", "prop", "shape"))
                       if c in low]
                if len(hit) != 1:
                    raise ModError(f"{v[0]}: can't rename '{name}': no text for it in {rel}")
                k = hit[0]
            out[k] = v
        return out

    def _component_edits(self, comp_ops, blob, where):
        """logo_component: the component's first layer = the fitted PNG, other layers transparent, and (tint "none")
        the first layer's default team tint off in TeamLogoComponents.agx (rewritten by the cluster writer)."""
        from PIL import Image
        from . import logoagx, clusterwrite
        (ao, an), = where[logoagx.AGX]
        try:
            dd, plan = logoagx.component_plan(bytes(blob[ao:ao + an]), [op for _, op, _ in comp_ops])
        except ValueError as ex:
            raise ModError(f"{comp_ops[0][0]}: logo_component: {ex}") from None
        out, retint = {}, False
        for (mid, op, d), (_, c) in zip(comp_ops, plan):
            layers = op.get("layers")
            if layers and len(layers) > len(c["entries"]):
                raise ModError(f"{mid}: '{c['name']}' has {len(c['entries'])} layer(s), the mod gives {len(layers)}")
            for j, e in enumerate(c["entries"]):
                (o, n), = where[e["texture"]]
                t = phyretex.parse(bytes(blob[o:o + n]))
                if layers:                       # game colours: ready-made layer images (upright), the game's tints
                    if j < len(layers) and layers[j]:
                        src = Image.open(os.path.join(d, layers[j])).convert("RGBA").resize(
                            (t["width"], t["height"]), Image.LANCZOS).transpose(Image.FLIP_TOP_BOTTOM)
                    else:
                        src = Image.new("RGBA", (t["width"], t["height"]), (0, 0, 0, 0))
                elif j == 0:
                    src = fit_logo(os.path.join(d, op["png"]), t["width"], t["height"], op.get("pad", 0.04))
                else:
                    src = Image.new("RGBA", (t["width"], t["height"]), (0, 0, 0, 0))
                px = self._pixels(t, src, mid)
                out[o + n - len(px)] = (len(px), px)
            if not layers and op.get("tint", "none") != "team":
                logoagx.set_entry_tint(dd, c["entries"][0]["index"], op.get("tint", "none"))
                retint = True
            what = f"{len(layers)} colour layer(s), game colours" if layers else f"{op['png']}, tint {op.get('tint', 'none')}"
            self.say(f"{mid}: logo editor {logoagx.PICKER_TYPES[c['type']]} '{c['name']}' -> {what} "
                     f"({len(c['entries'])} layer(s))")
        if retint:
            out[ao] = (an, clusterwrite.write(dd))
        return out

    # ---------- install / restore ----------
    @contextlib.contextmanager
    def _swap_in(self, p):
        """with self._swap_in(p) as tmp: write tmp -> it takes p's place. When that fails (disk full) tmp is gone again."""
        tmp = p + ".smb4mm.tmp"
        try:
            yield tmp
            os.replace(tmp, p)
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise

    def _write(self, rel, data):
        p = self.game(rel)
        with self._swap_in(p) as tmp, open(tmp, "wb") as f:
            f.write(data)
        if sha1_file(p) != sha1(data):
            raise ModError(f"write verification failed: {rel}")

    def apply(self, dry_run=False, out_dir=None):
        """Make the game match the enabled mod list. dry_run/out_dir: compose and verify only."""
        self.finished = False
        self.ensure_closed()
        self._recover(clean=True)
        self.dry = bool(dry_run or out_dir)
        targets, conflicts = self.plan()
        stains = addonop.wanted(self, targets, conflicts)
        for k, a, b in conflicts:
            self.say(f"conflict: {a} and {b} both change {k[-1]} - {b} wins (later in the list)")
        try:
            files, added = self.compose(targets)
            self._cancel_point()
        except Cancelled:
            self.save()  # backups taken during compose are real and recorded
            raise
        finally:
            self.hashes.save()
        in_place = lambda b: isinstance(b, applycache.InPlace)
        if self.dry:
            files, added = ({r: b.read() if in_place(b) else b for r, b in d.items()} for d in (files, added))
        if out_dir:
            for rel, b in {**files, **added}.items():
                p = os.path.join(out_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(b)
            self.say(f"wrote {len(files)} files + {len(added)} new chunks to {out_dir}")
        if dry_run or out_dir:
            self.save()  # backups taken during compose are real and recorded
            self.cache and self.cache.prune()
            return files, added
        new = {r: b.sha if in_place(b) else sha1(b) for r, b in {**added, **files}.items()}
        addon = addonop.todo(self, stains, new)
        if not addon and self.state.get("build") == self.build_id() and set(files) == set(self.state["files"]) and \
                set(added) == set(self.state["added"]) and all(self.sha(self.game(r)) == h for r, h in new.items()):
            self.start_writing()
            self._applied(new, added)
            self.say("nothing to do: the game already has these mods")
            self._finish()
            return files, added
        self.backup_saves("before-apply")
        try:
            self.start_writing()
        except Cancelled:
            self.save()  # as above
            raise
        if addon == "out":                           # first: when it can't go, nothing has changed yet
            addonop.take_out(self)
        try:
            before = self._keep_old([r for r in self.state["files"] if r not in files] + list(new), new) if addon == "in" else None
            self.state["writing"] = new              # a crash from here on: _recover knows our files by these
            self.save()
        except BaseException:
            shutil.rmtree(self._old, ignore_errors=True)      # a full disk: don't keep it full
            raise
        try:
            # 1) files we installed before that are no longer wanted -> original
            for rel in list(self.state["files"]):
                if rel not in files:
                    self._restore_one(rel)
            # 2) new content
            for rel, b in {**added, **files}.items():  # chunks first, then the indexes that point at them
                if not in_place(b) and self.sha(self.game(rel)) != new[rel]:
                    self._write(rel, b)
            if addon == "in":                        # reads the parks and clothes just written
                addonop.put_in(self, stains, new)
        except BaseException:
            if before:
                self._put_back(*before, new)
                self.writing = False
            raise
        # 3) chunks we added before that nothing points at any more
        self._drop_added(keep=set(added))
        self._applied(new, added)
        self.say(f"applied {len(self.state['enabled'])} mod(s): {len(files)} files changed, {len(added)} chunks added")
        self._finish()
        shutil.rmtree(self._old, ignore_errors=True)
        if self.cache:
            self.cache.drop(new[r] for r in added)   # they are in the game folder now
            self.cache.prune()
        return files, added

    # Putting an add-on in takes a minute after the game's files are written and may fail or be cancelled: until it is in,
    # the files it replaces wait in <home>/before.
    @property
    def _old(self):
        return os.path.join(self.home, "before")

    def _keep_old(self, rels, new):
        """-> (the state, {rel: copy}, the add-on's files) as they are before this apply writes."""
        kept = {}
        for rel in rels:
            if self.sha(self.game(rel)) not in (None, new.get(rel)):
                kept[rel] = os.path.join(self._old, *rel.split("/"))
                os.makedirs(os.path.dirname(kept[rel]), exist_ok=True)
                shutil.copyfile(self.game(rel), kept[rel])
        state = copy.deepcopy(self.state)
        self.state.pop("stains", None)               # what its data was made from: not said again until that is true
        os.makedirs(self._old, exist_ok=True)
        with open(os.path.join(self._old, "state.json"), "w") as f:      # for _put_back, which may find the disk full
            json.dump({**self.state, "writing": new}, f)
        return state, kept, addonop.files(self)

    def _put_back(self, state, kept, addon, new):
        """The game and the state as _keep_old saw them. What can't be done doesn't stop the rest, and then "writing" stays in
        the saved state: _recover sorts it out."""
        keep, key, wrong = set(state["added"]), state.pop("stains", None), []
        self.state.clear()
        self.state.update(state, writing=new)
        try:                                         # no file before the state is saved: it could later count as the game's own
            try:
                os.replace(os.path.join(self._old, "state.json"), self.state_path)      # needs no room on the disk
            except OSError:
                self.save()
        except OSError as e:                         # the state saved while applying fits the files as they are now
            wrong.append(e)
        for rel, old in () if wrong else kept.items():
            try:
                try:
                    with open(old, "rb") as f:
                        self._write(rel, f.read())
                except (OSError, ModError):          # a full disk. Only then: a moved file keeps the permissions of the player's own folder
                    os.replace(old, self.game(rel))
            except OSError as e:
                wrong.append(e)
        try:
            addonop.put_back(self, addon)
        except OSError as e:
            wrong.append(e)
        if wrong:
            shutil.rmtree(self._old, ignore_errors=True)
            raise ModError(f"Not everything could be put back ({wrong[0]}). Close the game, then click Apply or Restore.") from wrong[0]
        self._recover(clean=True)
        if key:
            self.state["stains"] = key
        with contextlib.suppress(OSError):           # unused chunks and a saved "writing" do no harm: the next start finds them
            self._drop_added(keep)
        with contextlib.suppress(OSError):
            self.save()

    def _applied(self, new, added):
        """Record that the game has these files (new: rel -> sha1) and the enabled mods."""
        was = json.dumps(self.state, sort_keys=True)
        for rel, h in new.items():
            if rel in added:
                self.state["added"][rel] = h
            else:
                self.state["files"][rel]["written"] = h
        self.state.pop("writing", None)
        self.state["build"] = self.build_id()
        self.state["applied"] = list(self.state["enabled"])
        self.state["applied_looks"] = self._all_looks_only(self.state["applied"])   # what the online bar trusts
        if json.dumps(self.state, sort_keys=True) != was:   # (the window reloads its list when the file changes)
            self.save()
        self.hashes.save()

    def _restore_one(self, rel):
        rec = self.state["files"][rel]
        cur = sha1_file(self.game(rel))
        if cur == rec["orig"]:
            pass
        elif cur == rec["written"]:
            bk = self.backup(rel)
            if sha1_file(bk) != rec["orig"]:
                raise ModError(f"backup of {rel} is damaged; use Steam 'Verify integrity of game files'")
            with self._swap_in(self.game(rel)) as tmp:
                shutil.copyfile(bk, tmp)
            if sha1_file(self.game(rel)) != rec["orig"]:
                raise ModError(f"restore verification failed: {rel}")
        else:
            self.say(f"{rel}: replaced by the game since we installed (update?) - leaving the game's version")
        del self.state["files"][rel]
        self.save()

    def _drop_added(self, keep=()):
        cache = applycache.Cache(self.home)
        for rel, h in list(self.state["added"].items()):
            if rel in keep:
                continue
            p = self.game(rel)
            if self.sha(p) == h and not cache.take(p, h):
                os.remove(p)
            del self.state["added"][rel]
            self.save()

    def restore(self):
        """Put every original back and delete every chunk we added. Leaves the enabled list alone. Returns the save backup
        (its path) or None: it doesn't touch the saves, so it goes on without one."""
        self.finished = False
        self.ensure_closed()
        self._recover(clean=True)
        try:
            zipped = self.backup_saves("before-restore")
        except ModError as e:
            zipped = None
            self.say(f"your saves could not be backed up ({e.__cause__}). Restore goes on: it doesn't touch your saves.")
        self.start_writing()
        for rel in list(self.state["files"]):
            self._restore_one(rel)
        self._drop_added()
        self.state["applied"] = []
        self.state.pop("applied_looks", None)
        self.save()
        if addonop.todo(self, None, {}):
            addonop.take_out(self)
        self._finish()
        applycache.Cache(self.home).prune()
        self.say("restored: the game has no smb4mm changes")
        return zipped

    def extras(self):
        """DLLs next to the exe that the game doesn't ship (e.g. a runtime add-on's proxy version.dll). smb4mm installs only
        the uniform stains, which are left out here; the others count as 'modded' for online-play safety. Other stray files and folders (another tool's
        lock files or backups, an add-on's log folder) can't run in the game, so they don't count."""
        root = os.path.dirname(os.path.dirname(os.path.normpath(self.assets)))
        try:
            names = os.listdir(root)
        except OSError:
            return []
        return sorted(n for n in names if n.lower() not in ORIGINAL_ROOT and n.lower().endswith((".dll", ".asi"))
                      and not (n.lower() == "version.dll" and addonop.is_known(os.path.join(root, n))))

    def _all_looks_only(self, mids):
        """True when every mod in mids loads and is looks-only; False when any is not or doesn't load."""
        try:
            return all(looks_only(load_mod(self.mod_dir(mid))) for mid in mids)
        except (ModError, OSError, ValueError, KeyError):
            return False

    def looks_outdated(self):
        """True when the last apply() recorded 'not looks-only' but the same mods count as looks-only now (the rule was
        widened, or the library changed): applying again brings the bar up to date."""
        applied = self.state.get("applied", [])
        return bool(applied) and self.state.get("applied_looks") is False and self._all_looks_only(applied)

    def online_state(self):
        """'original' (nothing installed), 'looks' (only looks-only mods, nothing next to the exe) or 'offline'.
        Trusts what apply() recorded (`applied_looks`), so editing the library afterwards can't turn the bar green;
        states written by older versions fall back to reading the applied mods now."""
        applied = self.state.get("applied", [])
        if self.extras():
            return "offline"
        if not applied:                      # (the stains can have been put in by hand)
            return "looks" if addonop.row(self) else "original"
        ok = self.state.get("applied_looks")
        if ok is None:
            ok = self._all_looks_only(applied)
        return "looks" if ok else "offline"

    def status(self):
        rows = []
        for rel, rec in sorted(self.state["files"].items()):
            cur = self.sha(self.game(rel))
            s = "modded" if cur == rec["written"] and cur != rec["orig"] else "original" if cur == rec["orig"] else \
                "missing" if cur is None else "CHANGED BY GAME"
            rows.append((rel, s))
        for rel, h in sorted(self.state["added"].items()):
            rows.append((rel, "added" if self.sha(self.game(rel)) == h else "MISSING"))
        rows += filter(None, [addonop.row(self)])
        self.hashes.save()
        return rows
