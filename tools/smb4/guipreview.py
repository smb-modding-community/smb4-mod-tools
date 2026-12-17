"""Previews of GUI screens (S5, 2026-12-17): the score bug, the in-game player card and the jumbotron's batter vs
pitcher screen, drawn from the game's own layout (where each part sits) plus the pictures and colours being edited.

Layout facts (knowledge-base/formats/gui_layouts.md): a mesh's screen rectangle = its node's world matrix (local 4x4
matrices, PNode +4, chained up the parents) x its local box (PMeshInstanceBounds m_min/m_size, floats at +0/+13 of a
26-byte object). Text spots are the TextHook_* nodes. Some parts are filled in by the game while you play (player
pictures, team logos, the jumbotron background quad); the preview draws a stand-in for them and sample text.

    pv = Previews(lambda name: picture or None, layout_bytes)   # layout_bytes(asset) -> cluster bytes
    img = pv.render("bug", tints={"GUI_HUD_MatchSummary1/Arrow*": (r, g, b)})   # PIL RGBA
"""
import struct

from . import clusterwrite as W
from . import guicolour
from .cluster import Cluster

HUD = "assets/gui/baseball/scenes/Layouts/export/GUI_HUD/GUI_HUD.DAE"
PLAYER_INFO = "assets/gui/baseball/scenes/Layouts/export/GUI_Jumbotron_PlayerInfo/GUI_Jumbotron_PlayerInfo.DAE"
JUMBO_BG = "GUI_JumboTron_BG01.png"

# id, name, layout, root (path part), pixels wide, clip to this mesh (path end), base text height (layout units),
# sample text {TextHook name: (text, anchor[, size factor])}; anchor l = left, m = centre, r = right
SCENES = [
    dict(id="bug", name="Score bug", layout=HUD, root="GUI_HUD_MatchSummary1/", width=900, clip=None, text=0.03,
         texts={"TextHook_TeamAway": ("AWAY TEAM", "l"), "TextHook_TeamHome": ("HOME TEAM", "l"),
                "TextHook_ScoreAway": ("3", "m"), "TextHook_ScoreHome": ("1", "m"), "TextHook_Balls": ("B", "m"),
                "TextHook_Strikes": ("S", "m"), "TextHook_Outs": ("O", "m"), "TextHook_Inning": ("5", "l"),
                "TextHook_Pressure": ("PRESSURE:", "r")},
         lit=("_B01/", "_S01/", "_O01/"), hide=("/ArrowDown",)),
    dict(id="card", name="Player card", layout=PLAYER_INFO, root="WidgetHook_PlayerCard_01/", width=420, clip=None,
         text=0.03, texts={"TextHook_PlayerNameFirst": ("FIRST", "m"), "TextHook_PlayerNameLast01": ("LASTNAME", "m"),
                           "TextHook_PlayerNumber": ("#33", "m"), "TextHook_PlayerPosition": ("LF", "m"),
                           "TextHook_Grades": ("B+", "m")}),
    dict(id="bvp", name="Batter vs pitcher (jumbotron)", layout=PLAYER_INFO, root="GUI_Jumbotron_PlayerInfo1/",
         width=960, clip="GUI_Jumbotron_PlayerInfo1/BG", text=0.03,
         texts={"TextHook_PlayerNameFirst": ("FIRST", "m"), "TextHook_PlayerNameLast01": ("LASTNAME", "m"),
                "TextHook_PlayerNumber": ("#33", "m"), "TextHook_PlayerPosition": ("LF", "m"),
                "TextHook_Grades": ("B+", "m"), "TextHook_PitchStatLabel01": ("PIT:", "r", 2.2),
                "TextHook_PitchStat01": ("8", "l", 2.2), "TextHook_PitchStatLabel02": ("K:", "r", 2.2),
                "TextHook_PitchStat02": ("0", "l", 2.2), "TextHook_PitchStatLabel03": ("BB:", "r", 2.2),
                "TextHook_PitchStat03": ("0", "l", 2.2), "TextHook_PitchStatLabel04": ("H:", "r", 2.2),
                "TextHook_PitchStat04": ("0", "l", 2.2), "TextHook_BatterStat01": ("FIRST AT-BAT", "l", 2.2)}),
]
SCENE = {s["id"]: s for s in SCENES}


def _layout(data):
    """Meshes (guicolour rows + 'corners' = 4 world (x, y) points, 'z') and text spots [(name, path, x, y, scale)]."""
    import numpy as np
    c = Cluster(bytes(data))
    d = W.decode(c)
    names = [l.class_name for l in d.lists]
    mname = lambda i: c.string(c.member_records[i][0])
    nli = names.index("PNode")
    L = d.lists[nli]
    N = bytes(L.objects)
    st = len(N) // L.count
    nn = {f["object"]: bytes(L.arrays[f["offset"]:f["offset"] + f["count"]]).decode("utf-8", "replace")
          for f in d.fixups["array"][nli]}
    par = {f["object"]: f["target"] for f in d.fixups["pointer"][nli] if mname(f["source"]) == "m_parent"}

    def chain(n):
        out = []
        while n is not None and n not in out:
            out.append(n)
            n = par.get(n)
        return out

    def world(n):
        m = np.eye(4)
        for k in chain(n):
            m = np.array(struct.unpack_from("<16f", N, k * st + 4)).reshape(4, 4).T @ m
        return m

    bli = names.index("PMeshInstanceBounds")
    B = bytes(d.lists[bli].objects)
    bst = len(B) // d.lists[bli].count
    box = {f["target"]: f["object"] for f in d.fixups["pointer"][bli] if mname(f["source"]) == "m_meshInstance"}
    meshes = []
    for r in guicolour.meshes(data):
        if r["instance"] not in box or r["node"] is None:
            continue
        o = box[r["instance"]] * bst
        mn, sz = struct.unpack_from("<3f", B, o), struct.unpack_from("<3f", B, o + 13)
        M = world(r["node"])
        pts = [M @ np.array([mn[0] + dx * sz[0], mn[1] + dy * sz[1], 0.0, 1.0]) for dx in (0, 1) for dy in (0, 1)]
        meshes.append(dict(r, corners=[(float(p[0]), float(p[1])) for p in pts], z=float(M[2, 3])))
    texts = []
    for n, name in nn.items():
        if name.startswith("TextHook_"):
            M = world(n)
            path = "/".join(nn[k] for k in reversed(chain(n)) if k in nn)
            texts.append((name, path, float(M[0, 3]), float(M[1, 3]), float(np.linalg.norm(M[:3, 0]))))
    return meshes, texts


def _font(px):
    from PIL import ImageFont
    for f, var in (("bahnschrift.ttf", b"Bold Condensed"), ("arialbd.ttf", None)):
        try:
            font = ImageFont.truetype(f, max(6, int(px)))
            if var:
                font.set_variation_by_name(var)
            return font
        except (OSError, ValueError, AttributeError):
            continue
    return ImageFont.load_default()


def _stand_in(kind, w, h):
    """Grey stand-ins for what the game draws itself: a player (head and shoulders) or a team logo."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    if kind == "player":
        g = (150, 150, 160, 235)
        dr.ellipse([w * .33, h * .10, w * .67, h * .48], fill=g)
        dr.ellipse([w * .12, h * .50, w * .88, h * 1.25], fill=g)
    else:
        dr.ellipse([1, 1, w - 2, h - 2], fill=(180, 180, 180, 220))
        dr.text((w / 2, h / 2), "LOGO", fill=(60, 60, 60, 255), font=_font(h * .3), anchor="mm")
    return img


class Previews:
    """picture(name) -> upright RGBA PIL image (the edited one when edited) or None; layout(asset) -> bytes."""

    def __init__(self, picture, layout):
        self._picture, self._layout_bytes, self._layouts = picture, layout, {}

    def _scene_parts(self, sid):
        s = SCENE[sid]
        if s["layout"] not in self._layouts:
            self._layouts[s["layout"]] = _layout(self._layout_bytes(s["layout"]))
        meshes, texts = self._layouts[s["layout"]]
        keep = lambda p: s["root"] in p
        return [m for m in meshes if keep(m["path"])], [t for t in texts if keep(t[1])]

    def pictures(self, sid):
        """File names of the pictures a scene draws (what a piece needs to be previewed there)."""
        names = {(m["picture"] or "").split("/")[-1] for m in self._scene_parts(sid)[0] if m["opacity"] > 0.01}
        if sid == "bvp":
            names.add(JUMBO_BG)
        return names

    def scene_of(self, picture=None, layout=None, node=None):
        """The first scene that shows this picture (file name), or this colour (layout asset + node pattern)."""
        for s in SCENES:
            if layout is not None:
                if s["layout"] == layout and any(guicolour.matches(m, node) for m in self._scene_parts(s["id"])[0]):
                    return s["id"]
            elif picture in self.pictures(s["id"]):
                return s["id"]
        return None

    def render(self, sid, tints=None):
        """The scene as a PIL RGBA picture. tints: {node pattern: linear (r, g, b)} for edited colours."""
        import numpy as np
        from PIL import Image, ImageDraw
        s = SCENE[sid]
        meshes, texts = self._scene_parts(sid)
        meshes = [m for m in meshes if m["opacity"] > 0.01 and m["picture"]
                  and not any(m["path"].endswith(h) for h in s.get("hide", ()))]
        clip = next((m for m in meshes if s["clip"] and m["path"].endswith(s["clip"])), None)
        area = clip["corners"] if clip else [p for m in meshes for p in m["corners"]]
        x0, x1 = min(p[0] for p in area), max(p[0] for p in area)
        y0, y1 = min(p[1] for p in area), max(p[1] for p in area)
        k = s["width"] / max(1e-6, x1 - x0)
        out = Image.new("RGBA", (s["width"], max(1, int(round((y1 - y0) * k)))), (38, 52, 44, 255))
        for m in sorted(meshes, key=lambda m: m["z"]):
            px = [(p[0] - x0) * k for p in m["corners"]]
            py = [(y1 - p[1]) * k for p in m["corners"]]
            w, h = int(round(max(px) - min(px))), int(round(max(py) - min(py)))
            if w < 1 or h < 1:
                continue
            name = m["picture"].split("/")[-1]
            colour = m["colour"]
            for pat, rgb in (tints or {}).items():
                if guicolour.matches(m, pat):
                    colour = rgb
            if "RenderView" in m["path"]:
                src, colour = _stand_in("player", w, h), (1, 1, 1)
            elif "TeamLogo" in name:
                src, colour = _stand_in("logo", w, h), (1, 1, 1)
            elif "/Band00" in m["path"]:                  # the stat bands: drawn black by the game
                src, colour = Image.new("RGBA", (4, 4), (0, 0, 0, 230)), (1, 1, 1)
            else:
                if sid == "bvp" and m is clip:
                    name = JUMBO_BG
                src = self._picture(name)
                if src is None:
                    continue
            if s.get("lit") and any(t in m["path"] for t in s["lit"]):
                colour = (1, 1, 1)
            a = np.asarray(src.convert("RGBA").resize((w, h))).astype(np.float32)
            a[..., :3] *= np.clip(np.array(colour, np.float32), 0, 1) ** (1 / 2.2)
            a[..., 3] *= min(1.0, m["opacity"])
            if m["corners"][0][0] > m["corners"][2][0]:
                a = a[:, ::-1]
            if m["corners"][0][1] > m["corners"][1][1]:
                a = a[::-1]
            out.alpha_composite(Image.fromarray(a.clip(0, 255).astype(np.uint8)), (int(min(px)), int(min(py))))
        dr = ImageDraw.Draw(out)
        for name, path, x, y, sc in texts:
            t = s["texts"].get(name)
            if not t:
                continue
            f = _font(s["text"] * sc * k * (t[2] if len(t) > 2 else 1))
            dr.text(((x - x0) * k, (y1 - y) * k), t[0], fill=(255, 255, 255, 255), font=f, anchor=t[1] + "m",
                    stroke_width=1, stroke_fill=(0, 0, 0, 255))
        return out
