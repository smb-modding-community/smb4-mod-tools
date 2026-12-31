"""smb4mm: mod manager for Super Mega Baseball 4 (offline play only).

Usage (run with `python -I`):
  smb4mm.py list                     mods in the library, enabled ones marked with their load order
  smb4mm.py catalog                  released mods you can get (the repo's mods/catalog.json)
  smb4mm.py get <id> [...]           download released mods, check them and add them to the library
  smb4mm.py add <folder|zip>         put a mod package in the library
  smb4mm.py remove <id>              delete a (disabled) mod from the library
  smb4mm.py enable <id> [...]        mark mods to install (later ones win conflicts)
  smb4mm.py disable <id> [...]
  smb4mm.py profile list             profiles (own on/off list each, shared library); the active one is marked *
  smb4mm.py profile new <name> [--copy <from>]
  smb4mm.py profile use <name>       switch to a profile and apply it (game must be closed)
  smb4mm.py profile rename <old> <new>
  smb4mm.py profile delete <name>    (not the active or the last one)
  smb4mm.py packs list               texture and sound packs: the on ones (top wins) then the others in the pack folder
  smb4mm.py packs on <id>            turn a pack on, at the top (active profile)
  smb4mm.py packs off <id>
  smb4mm.py packs folder             print the pack folder (%USERPROFILE%\\SMB4 Texture Packs, or SMB4_TEXTURE_PACKS)
  smb4mm.py look export|add|list|remove|code ...    a team's looks as one file to share with an opponent (look = help)
  smb4mm.py uniform plan|apply|list|undo|packs|update ...    hidden change in a custom league save so two uniforms of a
                                     team can have different gear (uniform = help)
  smb4mm.py apply                    make the game match the enabled list (game must be closed)
  smb4mm.py build <out_dir>          compose + verify into a folder without touching the game
  smb4mm.py restore                  put every original file back (e.g. before online play); the enabled list is kept
  smb4mm.py status                   game build + state of every file smb4mm manages (+ warns about add-ons)
  smb4mm.py check <folder>           is the package valid AND shareable (no game data, no personal data)?
  smb4mm.py saves [label|list]       snapshot the save folder now (apply/restore do this automatically)

Options (before the command): --home <dir> (default %USERPROFILE%\\SMB4 Mod Manager\\state, or SMB4MM_HOME;
the first run adopts the old %LOCALAPPDATA%\\smb4mm state), --assets <dir>.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import addonop  # noqa: E402
from smb4.modmgr import KEEP_SAVE_BACKUPS, Manager, ModError, load_mod, player_saves, state_home  # noqa: E402


def main(argv):
    if not argv or any(a in ("-h", "--help", "help", "/?") for a in argv):
        print(__doc__)
        return
    kw = {}
    while argv and argv[0].startswith("--"):
        if len(argv) < 2:
            raise SystemExit(__doc__)
        kw[argv[0][2:]] = argv[1]
        argv = argv[2:]
    if not argv:
        raise SystemExit(__doc__)
    cmd, args = argv[0], argv[1:]
    try:
        home = kw.get("home") or state_home()
        mm = Manager(home=home, assets=kw.get("assets"), saves=player_saves(home) if cmd in ("saves", "uniform") else None)
    except ModError as e:
        raise SystemExit(f"error: {e}") from None
    if cmd == "list":
        for mid, m in mm.library().items():
            on = mm.state["enabled"].index(mid) + 1 if mid in mm.state["enabled"] else None
            print(f"{'[' + str(on) + ']' if on else '[ ]':>5} {mid} {m['version']}  {m['name']}  ({len(m['ops'])} ops)")
    elif cmd == "catalog" and not args:
        from smb4 import catalog
        try:
            cat = catalog.load()
        except catalog.CatalogError as e:
            raise SystemExit(f"error: {e}") from None
        lib = mm.library()
        for e in catalog.entries(cat):
            st = catalog.state_of(e, lib)
            tag = {"installed": "[have]", "update": "[update]"}.get(st, "")
            print(f"{e['id']:<16} {e.get('version', '?'):<7} {tag:<8} {e.get('name', '')}")
            print(f"{'':<16} {e.get('description', '')}")
            if e.get("kind") != "mod":
                print(f"{'':<16} (add-on, installed by hand: see {e.get('page', 'its guide')})")
        print("get one: smb4mm get <id>, then enable it and apply")
    elif cmd == "get" and args:
        from smb4 import catalog
        try:
            cat = catalog.load()
            for a in args:
                catalog.get(mm, catalog.find(cat, a))
        except catalog.CatalogError as e:
            raise SystemExit(f"error: {e}") from None
        print("now: smb4mm enable <id>, then apply")
    elif cmd == "add" and len(args) == 1:
        mm.add(args[0])
    elif cmd == "remove" and len(args) == 1:
        mm.remove(args[0])
    elif cmd in ("enable", "disable") and args:
        for a in args:
            getattr(mm, cmd)(a)
        print("enabled (load order):", ", ".join(mm.state["enabled"]) or "none", "- run 'apply' to install")
    elif cmd == "profile" and args:
        sub, rest = args[0], args[1:]
        if sub == "list" and not rest:
            for p in mm.profiles():
                print(f"{'*' if p == mm.active_profile() else ' '} {p}  ({len(mm.state['profiles'][p])} mods)")
        elif sub == "new" and len(rest) in (1, 3) and (len(rest) == 1 or rest[1] == "--copy"):
            mm.new_profile(rest[0], rest[2] if len(rest) == 3 else None)
        elif sub == "use" and len(rest) == 1:
            mm.switch_profile(rest[0])
        elif sub == "rename" and len(rest) == 2:
            mm.rename_profile(rest[0], rest[1])
        elif sub == "delete" and len(rest) == 1:
            mm.delete_profile(rest[0])
        else:
            raise SystemExit(__doc__)
    elif cmd == "packs" and args:
        from smb4 import packs
        sub, rest = args[0], args[1:]
        if sub == "folder" and not rest:
            print(packs.default_dir())
        elif sub == "list" and not rest:
            rows, on = packs.scan(), mm.texture_packs()
            by = {r["id"]: r for r in rows if r["ok"]}
            lib = mm.library()
            for i, mid in enumerate(on, 1):
                note = "   (file missing: using the copy in the mod manager)" if mm.pack_file_missing(mid) else ""
                print(f"[{i}] {mid}  {lib.get(mid, {}).get('name', by.get(mid, {}).get('name', ''))}{note}")
            for r in rows:
                if r["ok"] and r["id"] not in on:
                    print(f"[ ] {r['id']}  {r['name']}")
            for r in rows:
                if not r["ok"]:
                    print(f"skipped {os.path.basename(r['file'])}: {r['why']}")
        elif sub == "on" and len(rest) == 1:
            mm.set_texture_packs([rest[0]] + [m for m in mm.texture_packs() if m != rest[0]])
        elif sub == "off" and len(rest) == 1:
            mm.set_texture_packs([m for m in mm.texture_packs() if m != rest[0]])
        else:
            raise SystemExit(__doc__)
    elif cmd == "look":
        from smb4 import teamlook
        teamlook.main(mm, args)
    elif cmd == "uniform":
        from smb4 import uniformtag
        uniformtag.main(mm, args)
    elif cmd == "apply" and not args:
        mm.apply()
    elif cmd == "build" and len(args) == 1:
        mm.apply(out_dir=args[0])
    elif cmd == "restore" and not args:
        mm.restore()
    elif cmd == "status" and not args:
        print(f"game build {mm.build_id()} (last apply on {mm.state.get('build', 'never')})")
        print("enabled:", ", ".join(mm.state["enabled"]) or "none")
        rows = mm.status()
        for rel, s in rows:
            print(f"  {s:<16} {rel}")
        if any(s == addonop.OUTDATED for _, s in rows):
            print("  the game was updated and uniform stains no longer fit it: get a newer version of that mod, or turn it off and apply")
        if not rows:
            print("  no game files changed by smb4mm")
        for n in mm.extras():
            print(f"  WARNING: '{n}' next to the game exe is not a game file (runtime add-on?). Remove it before "
                  f"online play (hex colour box: delete version.dll and smb4hexbox, or python -I tools/hexbox.py uninstall).")
    elif cmd == "saves" and len(args) <= 1:
        if args[:1] != ["list"]:
            if not mm.backup_saves(args[0] if args else "manual") and mm.saves:      # without a folder it said why
                print(f"no save folder found: {mm.saves}")
        snaps = mm.save_snapshots()
        print(f"{len(snaps)} save snapshot(s) in {mm.save_backups} (newest first; {KEEP_SAVE_BACKUPS} automatic and {KEEP_SAVE_BACKUPS} others kept):")
        for p in snaps[:10]:
            print(f"  {os.path.basename(p)}  {os.path.getsize(p):,} B")
    elif cmd == "check" and len(args) == 1:
        from smb4 import modcheck, modmgr
        game_ok = os.path.isdir(mm.assets) and os.path.exists(os.path.join(mm.assets, "localization"))
        rep = modcheck.check(args[0], mm if game_ok else None)
        print("\n".join(rep.lines()))
        if not rep.shareable:
            sys.exit(1)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except ModError as e:
        raise SystemExit(f"error: {e}")
