"""Export SMB4 parks as reference models (visual OBJ + textures, collision OBJ, dimensions sheet).

  python -I tools/stadiumexport.py <park number> [<park number> ...] [--out "Default stadiums"] [--tex 1024]

Each park goes to <out>/<NN Name>/. Reads your install only. Library: smb4/parkexport.py.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smb4 import parkexport as PE  # noqa: E402


def main(a):
    out, tex, parks = "Default stadiums", 1024, []
    i = 0
    while i < len(a):
        if a[i] == "--out":
            out = a[i + 1]; i += 2
        elif a[i] == "--tex":
            tex = int(a[i + 1]); i += 2
        else:
            parks.append(int(a[i])); i += 1
    if not parks:
        raise SystemExit(__doc__)
    for n in parks:
        t0 = time.time()
        d = os.path.join(out, PE.folder_name(n))
        rep = PE.export_park(n, d, max_tex=tex)
        rep["seconds"] = round(time.time() - t0, 1)
        print(PE.folder_name(n), json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
