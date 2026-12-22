"""SMB4 Texture Tool 2.1: the window (pywebview + Edge WebView2) over smb4texture_api.TextureApi.

The page is tools/ui/texture.html. Texture packs only change looks: fine for online play.
Run: python -I tools/smb4texture_app.py [--open <pack.zip>]     Built into SMB4ModManager.exe (--texture): tools/build_exe.ps1
     --selftest <file>: write whether the bundled panel maps load (for checking a built exe)
The old Tk window (smb4texture_app_tk.py) stays until the user accepts 2.1.0.
"""
import os
import site
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(site.getusersitepackages())
from smb4 import gear, texturetool as T  # noqa: E402
from smb4texture_api import TITLE, TextureApi  # noqa: E402

VERSION = "2.11.0"   # same as smb4texture_api.VERSION (test texture_app_open_arg); build_exe.ps1 reads it here


def selftest(out):
    m = T.panel_map({"asset": "Detroit_FieldWall01_ALB.png", "container": "Stadium05"})
    n = sum(p["visible"] for p in m["panels"]) if m else 0
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"{TITLE}\nmaps folder: {T.MAPS}\nMotor Yard wall panels: {n}\nequipment pieces: {len(gear.GEAR)}\n")


def parse_args(argv):
    """{"selftest": file} | {"open": pack zip} | {} from the command line (after the program name)."""
    if len(argv) > 1 and argv[0] in ("--selftest", "--open"):
        return {argv[0][2:]: argv[1]}
    return {}


def open_window(argv=()):
    """The Texture Tool window (first window here, or one more window of the mod manager); returns its API."""
    from smb4mm_gui import open_window as window
    api = TextureApi()
    api._open_at_start = parse_args(list(argv)).get("open")   # the page opens it once it is ready (start_pack())
    window(api, "texture.html", TITLE, 1280, 820, (1060, 660))
    return api


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parse_args(argv)
    if "selftest" in args:
        selftest(args["selftest"])
        return
    from smb4mm_gui import run, webview2_ok
    if not webview2_ok(TITLE):
        sys.exit(1)
    api = open_window(argv)
    run(TITLE, os.path.join(api._home, "webview"))


if __name__ == "__main__":
    main()
