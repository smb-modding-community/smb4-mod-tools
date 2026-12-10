"""SMB4 stadium physics: `StadiumNN_Physics.DAE` clusters (Bullet triangle meshes).

Layout (verified on Stadium05, 2026-11-25):
  header 0x58 bytes: u32 @0x08 namespace size, @0x10 instance-list count N, @0x38 total data size
  namespace, then N instance-list headers of 10 u32:
      classID, count, size, objectsSize, arraysSize, ?, arrayFixups, pointerFixups, ?, ?
  data = the lists back to back (objects then arrays), then the packed fixup tables.
  Mesh list (PPhysicsMeshBullet): packed 20-byte objects
      u32 indexCount, u32 indexBytes, u8 indexFormat, u32 vertexCount, u32 vertexBytes, u8 x3
  and its arrays: per mesh, u16 indices then float32 xyz vertices, each array padded to 4 bytes.
  Vertices are WORLD coordinates in metres, z up, home plate at the origin, 1B along +x, 3B along +y.
  Names: one LEB128 pointer-fixup block holds (rigidBodyN name, shape name) string offsets in
  rigid-body order, and rigid body k uses mesh k.

Usage (run with `python -I`):
  phyrephys.py info  <src>                       # shapes: index, name, vertices, triangles, bbox
  phyrephys.py obj   <src> <out.obj> [regex]     # export (Y-up OBJ, metres; Blender's default import)
  phyrephys.py fence <src> [step_deg]            # fence distance/height by spray angle
  phyrephys.py objin <src> <in.obj> <out.phyre>  # write edited vertices back (same counts, in place)
  <src> is a .phyre cluster file or an archive name such as Stadium05.
"""
import math
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtarchive  # noqa: E402

FEET = 3.28084
HOMERUN = re.compile(r"^P_Home ?run\d*$", re.I)  # P_Homerun, P_HomeRun, P_Homerun01
NOT_FENCE = re.compile(r"Home ?run|Void|OutOfPlay|PlayerClip|FoulPole|HomePlate|Base\d|Mound|Grass|Dirt", re.I)


def read_src(src):
    p = Path(src)
    if p.suffix.lower() == ".phyre" or p.is_file():
        return p.read_bytes()
    blob = mtarchive.inflate_archive(src)
    for o, n, nm in mtarchive.clusters(blob):
        if nm.endswith("_Physics.DAE"):
            return blob[o:o + n]
    raise SystemExit(f"{src}: no *_Physics.DAE cluster")


def leb(b, p):
    v = s = 0
    while True:
        c = b[p]
        p += 1
        v |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return v, p


def parse(b):
    if b[:4] != b"RYHP":
        raise ValueError("not a Phyre cluster")
    ns, nlists, total = struct.unpack_from("<I", b, 8)[0], struct.unpack_from("<I", b, 0x10)[0], struct.unpack_from("<I", b, 0x38)[0]
    hdr = 0x58 + ns
    lists, off = [], hdr + 40 * nlists
    for i in range(nlists):
        e = struct.unpack_from("<10I", b, hdr + 40 * i)
        lists.append({"class": e[0], "count": e[1], "size": e[2], "objects": off, "arrays": off + e[3], "end": off + e[2]})
        off += e[2]
    if off - (hdr + 40 * nlists) != total:
        raise ValueError("instance list sizes don't add up to the data size")
    data_end = off
    strings = lists[0]["arrays"]  # list 0 = the IString pool

    meshes = None
    for L in lists:
        if L["arrays"] - L["objects"] != 20 * L["count"] or L["arrays"] == L["end"]:
            continue
        try:
            meshes = walk_meshes(b, L)
            break
        except ValueError:
            continue
    if meshes is None:
        raise ValueError("no PPhysicsMeshBullet list found")

    def string_at(o):
        a = strings + o
        if a >= data_end or (o and b[a - 1] != 0):
            return None
        e = b.find(b"\0", a, data_end)
        return b[a:e].decode("ascii", "replace") if e > a else None

    names = find_names(b, data_end, len(meshes), string_at) or names_from_fixups(b, len(meshes))
    for k, m in enumerate(meshes):
        m["name"] = names[k] if names else f"mesh{k:02d}"
    return {"lists": lists, "meshes": meshes}


def walk_meshes(b, L):
    out, p = [], L["arrays"]
    for k in range(L["count"]):
        ic, ib, ifm, vc, vb = struct.unpack_from("<IIBII", b, L["objects"] + 20 * k)
        if ib not in (2 * ic, 4 * ic) or vb != 12 * vc or ic % 3:
            raise ValueError("not a mesh list")
        fmt = "H" if ib == 2 * ic else "I"
        idx = struct.unpack_from(f"<{ic}{fmt}", b, p)
        idx_off = p
        p = (p + ib + 3) & ~3
        vtx = p
        p = (p + vb + 3) & ~3
        if max(idx, default=0) >= vc:
            raise ValueError("index out of range")
        out.append({"index": k, "indices": idx, "vtx_off": vtx, "count": vc, "idx_off": idx_off, "idx_fmt": fmt,
                    "verts": [struct.unpack_from("<3f", b, vtx + 12 * i) for i in range(vc)]})
    if not 0 <= L["end"] - p < 16:  # the list itself is padded at the end (0 or 4 bytes seen)
        raise ValueError("mesh arrays don't end at the list end")
    return out


def find_names(b, start, n, string_at):
    """Scan the fixup tables for the (rigidBody name, shape name) LEB128 block."""
    for p0 in range(start, len(b) - 2 * n):
        try:
            p, vals = p0, []
            for _ in range(2 + 2 * n):
                v, p = leb(b, p)
                vals.append(v)
        except IndexError:
            return None
        shapes = [string_at(v) for v in vals[3::2]]
        if all(s and s.endswith("-PhysicsShape") for s in shapes):
            return [s.split("#")[-1].removesuffix("-PhysicsShape").removesuffix("-mesh") for s in shapes]
    return None


def names_from_fixups(b, n):
    """Shape names read through the fixup tables (PAssetReference m_asset -> PShape k). Needed once a file was
    re-written by our cluster writer (its pack-type-5 tables defeat find_names' byte scan), e.g. after
    smb4.clustergraph.add_physics_shape."""
    try:
        from smb4 import clusterwrite as W, clustergraph as G
        d = W.decode(b)
        sh = G._cls(d, 'PShape')
        ids = G._id_strings(d, G._cls(d, 'PAssetReference'))
        out = {t: ids[o][2] for o, li, t in G._asset_refs(d) if li == sh}
        if sorted(out) != list(range(n)):
            return None
        return [out[k].split("#")[-1].removesuffix("-PhysicsShape").removesuffix("-mesh") for k in range(n)]
    except Exception:
        return None


def tris(m):
    v, i = m["verts"], m["indices"]
    return [(v[i[t]], v[i[t + 1]], v[i[t + 2]]) for t in range(0, len(i), 3)]


def cmd_info(P):
    for m in P["meshes"]:
        xs, ys, zs = zip(*m["verts"])
        print(f"{m['index']:>3} {m['name']:<48} v{m['count']:>6} t{len(m['indices']) // 3:>6}  "
              f"x {min(xs):7.1f}..{max(xs):7.1f}  y {min(ys):7.1f}..{max(ys):7.1f}  z {min(zs):6.1f}..{max(zs):6.1f}")


def cmd_obj(P, out, rx=None):
    r = re.compile(rx) if rx else None
    lines, base = ["# SMB4 physics export: metres, Y-up (game z-up: x, z, -y). Group = shape name."], 1
    for m in P["meshes"]:
        if r and not r.search(m["name"]):
            continue
        lines.append(f"o {m['index']:02d}_{m['name']}")
        lines += [f"v {x!r} {z!r} {-y!r}" for x, y, z in m["verts"]]
        i = m["indices"]
        lines += [f"f {i[t] + base} {i[t + 1] + base} {i[t + 2] + base}" for t in range(0, len(i), 3)]
        base += m["count"]
    Path(out).write_text("\n".join(lines) + "\n")
    print(f"wrote {out}")


def ray_hits(tri_list, ang):
    """Horizontal distances where a ray from home plate at angle `ang` crosses the triangles' xy edges."""
    dx, dy = math.cos(ang), math.sin(ang)
    hits = []
    for t in tri_list:
        for a, c in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ex, ey = c[0] - a[0], c[1] - a[1]
            den = dx * ey - dy * ex
            if abs(den) < 1e-9:
                continue
            s = (a[0] * ey - a[1] * ex) / den        # distance along the ray
            u = (a[0] * dy - a[1] * dx) / den        # position along the edge
            if s > 1 and 0 <= u <= 1:
                hits.append((s, a[2] + u * (c[2] - a[2])))
    return hits


def cmd_fence(P, step=7.5):
    hr = [t for m in P["meshes"] if HOMERUN.search(m["name"]) for t in tris(m)]
    walls = [t for m in P["meshes"] if not NOT_FENCE.search(m["name"]) for t in tris(m)]
    print("angle  = degrees from the 3B line (+y, LF) to the 1B line (+x, RF); 45 = straight-away center")
    print("HR z   = lowest point of the home-run trigger there; wall top = highest solid surface within 2.5 m in front")
    print(f"{'angle':>5} {'HR line ft':>10} {'HR m':>7} {'HR z m':>7} {'wall top m':>10}")
    a = 0.0
    while a <= 90.0001:
        ang = math.radians(90 - min(max(a, 0.5), 89.5))  # the curtain ends exactly on the foul lines
        h = ray_hits(hr, ang)
        if h:
            d = min(s for s, _ in h)
            z = min(zz for s, zz in h if s < d + 3)
            w = [zz for s, zz in ray_hits(walls, ang) if d - 2.5 < s < d + 0.5]
            print(f"{a:5.1f} {d * FEET:10.0f} {d:7.1f} {z:7.2f} {max(w) if w else float('nan'):10.2f}")
        else:
            print(f"{a:5.1f}  (no P_Homerun hit)")
        a += step


def cmd_objin(b, P, src_obj, out):
    groups, cur = {}, None
    for line in Path(src_obj).read_text().splitlines():
        if line.startswith("o "):
            cur = groups.setdefault(line[2:].strip(), [])
        elif line.startswith("v ") and cur is not None:
            x, z, ny = map(float, line.split()[1:4])
            cur.append((x, -ny, z))
    by_name = {f"{m['index']:02d}_{m['name']}": m for m in P["meshes"]}
    out_b, changed = bytearray(b), 0
    for g, verts in groups.items():
        m = by_name.get(g)
        if m is None:
            raise SystemExit(f"unknown group {g}")
        if len(verts) != m["count"]:
            raise SystemExit(f"{g}: {len(verts)} vertices, the game file has {m['count']} (same count needed)")
        for i, v in enumerate(verts):
            o = m["vtx_off"] + 12 * i
            new = struct.pack("<3f", *v)
            if out_b[o:o + 12] != new:
                out_b[o:o + 12] = new
                changed += 1
    Path(out).write_bytes(bytes(out_b))
    print(f"{changed} vertices changed -> {out} ({len(out_b)} bytes, same size as the original)")


def main(a):
    if len(a) < 3 or a[1] not in ("info", "obj", "fence", "objin"):
        raise SystemExit(__doc__)
    b = read_src(a[2])
    P = parse(b)
    if a[1] == "info":
        cmd_info(P)
    elif a[1] == "obj":
        cmd_obj(P, a[3], a[4] if len(a) > 4 else None)
    elif a[1] == "fence":
        cmd_fence(P, float(a[3]) if len(a) > 3 else 7.5)
    elif a[1] == "objin":
        cmd_objin(b, P, a[3], a[4])


if __name__ == "__main__":
    main(sys.argv)
