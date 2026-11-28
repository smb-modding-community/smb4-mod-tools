"""Build the two step-B1 test packages for the cluster writer (text only; no game files).

  writer-repack     localization.en-US.mt decoded and re-written by OUR writer, content unchanged
                    (fixup tables re-encoded with pack type 5, cluster 1,208,969 B vs the game's 1,165,023 B)
  writer-longname   same, plus Motor Yard's display name -> a longer debug-obvious name (size-changing edit)

Run: python -I mods/packages/make_writer_tests.py [out_dir]   (default lab/work/b1/packages)
Also writes lab/work/b1/{orig,repack,longname}.phyre for offline inspection (from the installed game, read-only).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import smb4  # noqa: E402
from smb4 import clusterwrite as W, localization as L  # noqa: E402

PATH = "localization/localization.en-US.mt"
KEY = "StadiumNames/Stadium05"
LONG = "MOTOR YARD XL WRITER TEST"
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "lab", "work", "b1", "packages")

PKGS = {
    "writer-repack": ("Writer test: re-pack (unchanged)", {},
                      "Re-packs the English localization through the project's cluster writer. Nothing should look different."),
    "writer-longname": ("Writer test: long park name", {KEY: LONG},
                        f"Renames Motor Yard to '{LONG}' (longer string: shifts data and fixups)."),
}

for pid, (name, mapping, desc) in PKGS.items():
    d = os.path.join(OUT, pid)
    os.makedirs(d, exist_ok=True)
    mod = {"id": pid, "name": name, "version": "0.1.0", "game_build": "17068112", "author": "SMB4 modding project",
           "description": desc, "ops": [{"op": "strings", "path": PATH, "set": mapping}]}
    with open(os.path.join(d, "mod.json"), "w", encoding="utf-8") as f:
        json.dump(mod, f, indent=2)
    print("wrote", d)

# offline inspection copies (lab/work is gitignored: game-derived)
raw = open(os.path.join(smb4.GAME, "D3D12", "assets", *PATH.split("/")), "rb").read()
orig = L.inflate(raw)
work = os.path.join(ROOT, "lab", "work", "b1")
os.makedirs(work, exist_ok=True)
for nm, mapping in (("orig", None), ("repack", {}), ("longname", {KEY: LONG})):
    if mapping is None:
        data = orig
    else:
        data = L.inflate(L.edit_mt(raw, mapping))
    open(os.path.join(work, nm + ".phyre"), "wb").write(data)
    s, _ = L.strings(W.decode(data))
    print(f"{nm}.phyre {len(data)} B  {KEY} = {s[KEY]!r}")
