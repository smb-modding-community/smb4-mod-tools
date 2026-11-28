"""smb4logo: make your own PNG logos pickable in Super Mega Baseball 4's logo editor (offline play only).

Each logo replaces the art of one existing Mascot, Prop or Shape (the game can't take extra ones). The result is a
normal smb4mm mod: turn it on in the mod manager and Apply, then in the game open a team's logo editor >
Create Layer > Image and pick that component. Turn the mod off (or Restore originals) to undo.

Usage (run with `python -I`):
  smb4logo.py list [mascot|prop|shape]          components you can replace (name, layers); * = suggested
  smb4logo.py preview <png> [<out.png>]         how the logo will be trimmed and fitted (default <png>_preview.png)
  smb4logo.py new <name> <png>[=<component>] ... [options]
        Each PNG goes into the named component, or the next free suggested Prop if none is given.
        --out <folder>     where to write the mod (default: %USERPROFILE%\\SMB4 Mods\\<id>)
        --id <id>          mod id (default: from the name)
        --tint team        multiply the logos by the team colour (default: none = your own colours)
        --pad <0..0.4>     margin around the logo (default 0.04)
        --author <text>    optional
        --add              also add it to the mod manager library and turn it on (then run smb4mm apply)
Options for smb4mm (before the command): --home <dir>, --assets <dir>.

Example:
  python -I tools\\smb4logo.py new "Club logos" crest.png=Toilet badge.png --add
  python -I tools\\smb4mm.py apply
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site  # noqa: E402

sys.path.append(site.getusersitepackages())
from smb4 import logotool  # noqa: E402
from smb4.modmgr import Manager, ModError  # noqa: E402


def _opt(a, name, default=None):
    if name in a:
        i = a.index(name)
        if i + 1 >= len(a):
            raise SystemExit(f"{name} needs a value")
        v = a[i + 1]
        del a[i:i + 2]
        return v
    return default


def _flag(a, name):
    if name in a:
        a.remove(name)
        return True
    return False


def main(argv):
    a = list(argv)
    kw = {}
    while a and a[0] in ("--home", "--assets"):
        kw[a[0][2:]] = a[1]
        a = a[2:]
    if not a or a[0] in ("-h", "--help", "help", "/?"):
        print(__doc__)
        return 0
    cmd, a = a[0], a[1:]
    if cmd == "list":
        kinds = set(a) or {"mascot", "prop", "shape"}
        comps = logotool.picker_components(assets=kw.get("assets"))
        sugg = {s.lower() for s in logotool.SUGGESTED}
        for kind, name, layers in comps:
            if kind in kinds:
                print(f"{kind:7} {'*' if name.lower() in sugg else ' '} {name}  ({layers} layer{'s' * (layers > 1)})")
        return 0
    if cmd == "preview":
        if not a:
            raise SystemExit("preview <png> [<out.png>]")
        out = a[1] if len(a) > 1 else os.path.splitext(a[0])[0] + "_preview.png"
        logotool.preview(a[0], 512).save(out)
        print(f"wrote {out}")
        return 0
    if cmd == "new":
        out = _opt(a, "--out")
        mod_id = _opt(a, "--id")
        tint = _opt(a, "--tint", "none")
        pad = float(_opt(a, "--pad", "0.04"))
        author = _opt(a, "--author", "")
        add = _flag(a, "--add")
        if len(a) < 2:
            raise SystemExit("new <name> <png>[=<component>] ...")
        name, specs = a[0], a[1:]
        logos = []
        for s in specs:
            png, _, comp = s.partition("=")
            logos.append({"png": png, "component": comp, "tint": tint})
        if not 0 <= pad < 0.4:
            raise SystemExit("--pad must be from 0 to 0.4")
        mod_id = mod_id or logotool.slug(name)
        out = out or os.path.join(logotool.default_mods_dir(), mod_id)
        try:
            names = [n for _, n, _ in logotool.picker_components(assets=kw.get("assets"))]
            logos = logotool.assign(logos, names)
            logotool.make_package(out, mod_id, name, logos, author=author, pad=pad)
        except ValueError as e:
            raise SystemExit(f"error: {e}") from None
        for lg in logos:
            print(f"  {os.path.basename(lg['png'])} -> {lg['component']} ({'team colour' if lg['tint'] == 'team' else 'own colours'})")
        print(f"wrote mod '{mod_id}' to {out} (preview.png shows the fitted logos)")
        if add:
            try:
                mm = Manager(**kw)
                mm.add(out)
                mm.enable(mod_id)
            except ModError as e:
                raise SystemExit(f"error: {e}") from None
            print("added to the mod manager and turned on: run 'smb4mm apply' (or Apply changes in the window)")
        return 0
    raise SystemExit(f"unknown command {cmd!r} (try --help)")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
