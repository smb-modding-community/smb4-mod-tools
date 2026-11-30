"""SMB4 modding library. Formats: cluster (Phyre), archive (.mt), textures, stadium physics/visuals,
character parts, saves, Wwise. See knowledge-base/README.md. Run tests: python -I tests/run.py"""
import os, sys
_here = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(_here)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)   # lets smb4 modules use the existing tools (mtarchive, phyretex, ...)
import smb4paths as paths  # noqa: E402  (game / save / test-league detection: tools/smb4paths.py)
GAME = paths.GAME or r"C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4"
ASSETS = os.path.join(GAME, "D3D12", "assets")
