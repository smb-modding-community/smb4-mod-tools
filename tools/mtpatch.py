"""Patch textures inside an SMB4 `.mt` archive in place.

Every chunk listed in `<Archive>.mt.index` inflates on its own (it ends on a flush boundary), and its
file name is `<Archive>.<base32(md5(uncompressed chunk))[:26]>.mt`. This tool swaps texture pixels
(same format and size, so no offsets move), re-deflates only the chunks that changed, names them by
their new MD5 and writes a new index. Untouched chunks are reused byte for byte.

Usage (run with `python -I`):
  mtpatch.py build <Archive> <out_dir> <assetPath=replacement.stream> [...]
     e.g. assets/characters/baseball/Props/maps/Bat_Wood_ALB.png=mods/legacy/aluminum-bat/v1/Bat_Wood_ALB.stream
  -> out_dir/<Archive>.mt.index + the new chunk files (copy them into D3D12/assets to install).
"""
import base64
import hashlib
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(__file__))
import mtarchive  # noqa: E402
import phyretex  # noqa: E402


def chunk_name(archive, data):
    return f"{archive}.{base64.b32encode(hashlib.md5(data).digest()).decode().lower().rstrip('=')[:26]}.mt"


def deflate_chunk(data, last):
    c = zlib.compressobj(1, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_FINISH if last else zlib.Z_FULL_FLUSH)


def build(archive, out_dir, repl):
    files = mtarchive.chunk_files(archive)
    raws = [open(f, "rb").read() for f in files]
    spans, pos, d = [], 0, zlib.decompressobj(-15)
    parts = []
    for r in raws:
        x = d.decompress(r)
        parts.append(x)
        spans.append((pos, len(x)))
        pos += len(x)
    blob = bytearray(b"".join(parts) + d.flush())
    # sanity: names really are md5 of the uncompressed span
    for f, (p, n) in zip(files, spans):
        assert os.path.basename(f) == chunk_name(archive, bytes(blob[p : p + n])), f"name scheme mismatch: {f}"
    changed = set()
    clusters = list(mtarchive.clusters(bytes(blob)))
    for asset, src in repl.items():
        hit = [(o, n) for o, n, nm in clusters if nm == asset]
        if len(hit) != 1:
            raise SystemExit(f"{asset}: {len(hit)} matches")
        o, n = hit[0]
        if src.endswith(".phyre"):  # whole-cluster swap (e.g. edited physics), same size only
            new = open(src, "rb").read()
            if len(new) != n:
                raise SystemExit(f"{asset}: replacement is {len(new)} bytes, original {n}")
            blob[o : o + n] = new
            changed |= {i for i, (p, ln) in enumerate(spans) if p < o + n and o < p + ln}
            print(f"replaced cluster {asset} ({n} bytes) in chunk(s) {sorted(changed)}")
            continue
        old = phyretex.parse(bytes(blob[o : o + n]))
        new = phyretex.parse(phyretex.load(src)[1])
        if (old["format"], old["width"], old["height"]) != (new["format"], new["width"], new["height"]):
            raise SystemExit(f"{asset}: format/size differs")
        px_off = o + n - len(old["pixels"])
        blob[px_off : o + n] = new["pixels"]
        changed |= {i for i, (p, ln) in enumerate(spans) if p < o + n and px_off < p + ln}
        print(f"patched {asset} ({old['format']} {old['width']}x{old['height']}) in chunk(s) {sorted(changed)}")
    os.makedirs(out_dir, exist_ok=True)
    names = []
    for i, (f, (p, n)) in enumerate(zip(files, spans)):
        if i in changed:
            data = bytes(blob[p : p + n])
            raw = deflate_chunk(data, last=(i == len(files) - 1))
            assert zlib.decompressobj(-15).decompress(raw) == data
            nm = chunk_name(archive, data)
            open(os.path.join(out_dir, nm), "wb").write(raw)
            print(f"chunk {i}: {os.path.basename(f)} -> {nm} ({len(raw)} bytes)")
        else:
            nm = os.path.basename(f)
        names.append(f"assets\\{nm}".encode())
    idx = b"".join(bytes([len(n)]) + n for n in names)
    open(os.path.join(out_dir, archive + ".mt.index"), "wb").write(idx)
    # verify: whole new archive inflates to the patched blob
    d = zlib.decompressobj(-15)
    full = b"".join(
        d.decompress(open(os.path.join(out_dir, n.decode().split("\\")[-1]) if os.path.exists(os.path.join(out_dir, n.decode().split("\\")[-1])) else os.path.join(mtarchive.ASSETS, n.decode().split("\\")[-1]), "rb").read())
        for n in names
    ) + d.flush()
    assert full == bytes(blob), "rebuilt archive does not inflate to the patched data"
    print(f"verified: rebuilt {archive} inflates to the patched {len(full)} bytes; index -> {out_dir}")


if __name__ == "__main__":
    a = sys.argv
    if len(a) < 5 or a[1] != "build":
        raise SystemExit(__doc__)
    build(a[2], a[3], dict(x.split("=", 1) for x in a[4:]))
