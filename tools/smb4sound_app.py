"""SMB4 Sound Tool: the window (pywebview + Edge WebView2) over smb4sound_api.SoundApi.

The page is tools/ui/sound.html. Sound packs only change sounds: fine for online play.
Run: python -I tools/smb4sound_app.py [--open <pack.zip>]     Built into SMB4ModManager.exe (--sound)
     --selftest <file>: write the tool's title and the number of sound groups per tab (for checking a built exe)
"""
import os
import site
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(site.getusersitepackages())
from smb4 import sounds  # noqa: E402
from smb4sound_api import TITLE, VERSION, SoundApi  # noqa: E402,F401  (build_exe.ps1 reads VERSION)


def selftest(out):
    api = SoundApi()
    lines = [TITLE]
    try:
        api._load_index()
        lines += ["%s: %d" % (lab, len(api._ix["tabs"][t])) for t, lab, _ in sounds.TABS]
    except Exception as e:  # noqa: BLE001  (written to the file: that is the check)
        lines.append("index: %s: %s" % (type(e).__name__, e))
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def parse_args(argv):
    """{"selftest": file} | {"open": pack zip} | {} from the command line (after the program name)."""
    if len(argv) > 1 and argv[0] in ("--selftest", "--open"):
        return {argv[0][2:]: argv[1]}
    return {}


def open_window(argv=()):
    """The Sound Tool window (first window here, or one more window of the mod manager); returns its API."""
    from smb4mm_gui import open_window as window
    api = SoundApi()
    api._open_at_start = parse_args(list(argv)).get("open")    # opened once start() has read the sounds
    window(api, "sound.html", TITLE, 1280, 820, (1060, 660))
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
