"""hexbox: build, install and remove the SMB4 hex colour box (addon/hexbox -> proxy version.dll). OFFLINE ONLY.

  python -I tools/hexbox.py build                 # zig cc -> build/hexbox/version.dll (winget install zig.zig)
  python -I tools/hexbox.py install [version.dll] # game closed: copy it next to the game exe (default: the build)
  python -I tools/hexbox.py uninstall             # game closed: remove it again (only if it is ours)
  python -I tools/hexbox.py status                # installed? last log lines
  python -I tools/hexbox.py hex RRGGBB            # same as typing it in the in-game box (game running)

In game: team's Color Palette > middle-click a swatch > click any colour in PICK A COLOR, then Ctrl+Shift+H, type
the hex, Enter. Reopen the palette to check, BACK > YES to save. Guide: tutorials/hex_colours.md.
Remove it before any online or ranked play (uninstall, or delete version.dll and the smb4hexbox folder).
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import smb4paths  # noqa: E402

ROOT = smb4paths.ROOT
SRC = os.path.join(ROOT, "addon", "hexbox")
OUT = os.path.join(ROOT, "build", "hexbox", "version.dll")
EXE = "supermegabaseball.exe"
LIBS = ["-luser32", "-lgdi32"]


def home():
    if not smb4paths.GAME:
        raise SystemExit("game not found (set SMB4_GAME to the folder with SuperMegaBaseball.exe)")
    return os.path.join(smb4paths.GAME, "smb4hexbox")


def sha1(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None


def game_running():
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/NH"], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return EXE.lower() in r.stdout.lower()


def find_zig():
    z = shutil.which("zig")
    if z:
        return z
    hits = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "zig.zig*",
                                  "*", "zig.exe"))
    if not hits:
        raise SystemExit("zig not found (winget install zig.zig)")
    return hits[0]


def build_cmd(zig, out):
    return [zig, "cc", "-target", "x86_64-windows-gnu", "-shared", "-O2", "-s", "-Wall", "-o", out,
            os.path.join(SRC, "hexbox.c"), os.path.join(SRC, "version.def"), *LIBS]


def build():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    r = subprocess.run(build_cmd(find_zig(), OUT), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    for junk in glob.glob(os.path.splitext(OUT)[0] + ".lib") + glob.glob(os.path.splitext(OUT)[0] + ".pdb"):
        os.remove(junk)
    print(f"built {OUT} ({os.path.getsize(OUT):,} B, sha1 {sha1(OUT)})")


def _state():
    p = os.path.join(home(), "state.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def install(src=None):
    if game_running():
        raise SystemExit("close the game first")
    if not src:
        if not os.path.exists(OUT):
            build()
        src = OUT
    t = os.path.join(smb4paths.GAME, "version.dll")
    have = sha1(t)
    if have and have != _state().get("installed_sha1"):
        raise SystemExit(f"{t} exists and is not the hex box: not touching it")
    shutil.copyfile(src, t)
    os.makedirs(home(), exist_ok=True)
    json.dump({"installed_sha1": sha1(t), "time": time.strftime("%Y-%m-%d %H:%M:%S")},
              open(os.path.join(home(), "state.json"), "w"), indent=1)
    print(f"installed {t}. OFFLINE ONLY: run `uninstall` before any online or ranked play.")


def uninstall():
    if game_running():
        raise SystemExit("close the game first")
    t = os.path.join(smb4paths.GAME or "", "version.dll")
    have = sha1(t)
    if not have:
        print("not installed")
    elif have != _state().get("installed_sha1"):
        raise SystemExit(f"{t} is not the file we installed: not deleting it")
    else:
        os.remove(t)
        print(f"removed {t}")
    if os.path.isdir(home()):
        shutil.rmtree(home())
        print(f"removed {home()}")


def status():
    t = os.path.join(smb4paths.GAME or "", "version.dll")
    have = sha1(t)
    print("hex box: " + ("NOT installed" if not have else "INSTALLED (offline only!)"
                         if have == _state().get("installed_sha1") else "a version.dll that is NOT the hex box is present"))
    log = os.path.join(home(), "hexbox.txt")
    if os.path.exists(log):
        print("\n".join(open(log, encoding="utf-8", errors="replace").read().splitlines()[-12:]))


def main(a):
    cmd = a[0] if a else "status"
    if cmd == "build" and len(a) == 1:
        build()
    elif cmd == "install" and len(a) <= 2:
        install(a[1] if len(a) == 2 else None)
    elif cmd == "uninstall" and len(a) == 1:
        uninstall()
    elif cmd == "status" and len(a) <= 1:
        status()
    elif cmd == "hex" and len(a) == 2:
        from smb4 import hexcolour
        rgb = hexcolour.parse(a[1])
        os.makedirs(home(), exist_ok=True)
        open(os.path.join(home(), "hex.now"), "w").write(f"{rgb:06X}")
        st = hexcolour.stored(rgb)
        print(f"asked the box for #{rgb:06X} (stored 0x{st:08X}, the game shows #{hexcolour.display(st):06X}); "
              "result: `status` in ~1-5 s")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
