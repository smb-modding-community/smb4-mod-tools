"""Extract the files the regression tests read into `lab/`, from YOUR OWN installed copy of SMB4.

Nothing from the game is shipped with this project; this script makes the local copies the tests need.
It only reads the game folder. Usage (game closed or open, both fine; read-only):
  python -I tools/setup_lab.py            # extract what's missing, check hashes
  python -I tools/setup_lab.py --check    # report only, write nothing
  python -I tools/setup_lab.py --force    # re-extract everything

A hash mismatch means your game build differs from the one the tests were written against (17068112): the files
are still written, and the tests will tell you which facts changed.
"""
import hashlib
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import smb4paths  # noqa: E402

ROOT = smb4paths.ROOT
BUILD = "17068112"
# lab path -> (archive or loose file, asset name, sha1 on build 17068112)
FILES = {
    "lab/stadium/geo/phys05.phyre": ("Stadium05", "assets/scenes/baseball/Stadium05/export/Stadium05_Physics.DAE",
                                     "ccbaf918503412f337188b7486bd7010200109fd"),
    "lab/stadium/fence/vis05.phyre": ("Stadium05", "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
                                      "ed47c36c21b3e9811687b6bd34abbb6340c54216"),
    "lab/stadium/crowd/extras05.phyre": ("Stadium05", "assets/scenes/baseball/Stadium05/export/Stadium05Extras.agx",
                                         "b44f3b11dedef93ffc5415e93f42a51f1b920f72"),
    "lab/stadium/fence/lvl05A.phyre": ("Stadium05A", "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
                                       "f4db0c16983c7ae31e244bf21378fe3e42349772"),
    "lab/structure/Characters.mac.phyre": ("FrontEndShared", "assets/characters/baseball/Characters.mac",
                                           "2bf58a4123087add2f9c77529e2b886cdbecbdfe"),
    "lab/logo/agx.phyre": ("FrontEndShared", "assets/gui/baseball/logoeditor/TeamLogoComponents.agx",
                           "3deadbf9dd49d4ce463e4ce152db12f5f33f609b"),
    "lab/work/b1/orig.phyre": ("@localization/localization.en-US.mt", None,
                               "8982d2815ad5c84af27ec61a4d1d8341ca27759d"),
}


def sha1(b):
    return hashlib.sha1(b).hexdigest()


def extract(src, asset, cache):
    import mtarchive
    if src.startswith("@"):
        from smb4 import localization as L
        return L.inflate(open(os.path.join(smb4paths.ASSETS, *src[1:].split("/")), "rb").read())
    if src not in cache:
        cache[src] = mtarchive.inflate_archive(src)
    blob = cache[src]
    for o, n, nm in mtarchive.clusters(blob):
        if nm == asset:
            return blob[o:o + n]
    raise SystemExit(f"{asset} not found in {src} (game update?)")


def main(argv):
    check, force = "--check" in argv, "--force" in argv
    if not smb4paths.ASSETS or not os.path.isdir(smb4paths.ASSETS):
        raise SystemExit("SMB4 not found. Set SMB4_GAME to the game folder (the one holding D3D12) "
                         "or put {\"game\": \"...\"} in smb4.local.json.")
    bid = smb4paths.build_id(smb4paths.MANIFEST)
    print(f"game: {smb4paths.GAME} (build {bid or '?'}{'' if bid == BUILD else ', tests written for ' + BUILD})")
    cache, bad = {}, 0
    for rel, (src, asset, want) in FILES.items():
        out = os.path.join(ROOT, *rel.split("/"))
        have = sha1(open(out, "rb").read()) if os.path.exists(out) else None
        if have == want and not force:
            print(f"  ok       {rel}")
            continue
        if check:
            print(f"  {'missing ' if have is None else 'differs '} {rel}")
            bad += 1
            continue
        b = extract(src, asset, cache)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(b)
        tag = "written " if sha1(b) == want else "WRITTEN (hash differs from build " + BUILD + ")"
        bad += sha1(b) != want
        print(f"  {tag} {rel} ({len(b):,} B)")
    print("done" if not bad else f"{bad} file(s) missing or different")
    return 1 if bad and check else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
