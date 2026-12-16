"""SMB4 `.mt` archives.

`<Name>.mt.index` = repeated (u8 length, "assets\\<Name>.<26-char base32>.mt"). The listed chunk files,
concatenated in order, form ONE raw-DEFLATE stream. Inflated, it is a run of PhyreEngine clusters
('RYHP' + u32 88 ...), each normally carrying an asset name ending in '#ClusterName'.
Single-file archives (e.g. CharacterBakingStaging.mt) have no index.

Usage (run with `python -I`):
  mtarchive.py list   <ArchiveName>            # clusters: offset, size, asset name
  mtarchive.py find   <regex> [ArchiveName..]  # which archives/clusters have an asset name matching regex
  mtarchive.py extract <ArchiveName> <asset-substring> <out.phyre>
"""
import glob
import os
import re
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smb4paths  # noqa: E402

ASSETS = smb4paths.ASSETS or r"C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4\D3D12\assets"
MAGIC = b"RYHPX\x00\x00\x00"


def chunk_files(name, assets=ASSETS, index=None):
    """Chunk paths in `assets`; `index` reads another copy of the .mt.index (e.g. smb4mm's backup of the original)."""
    idx = index or os.path.join(assets, name + ".mt.index")
    if not os.path.exists(idx):
        p = os.path.join(assets, name + ".mt")
        return [p] if os.path.exists(p) else []
    data = open(idx, "rb").read()
    out, i = [], 0
    while i < len(data):
        n = data[i]
        out.append(os.path.join(assets, data[i + 1 : i + 1 + n].decode().replace("\\", "/").split("/")[-1]))
        i += 1 + n
    return out


def inflate_archive(name, assets=ASSETS, index=None):
    d = zlib.decompressobj(-15)
    parts = [d.decompress(open(f, "rb").read()) for f in chunk_files(name, assets, index)]
    parts.append(d.flush())
    if not d.eof:
        raise ValueError(f"{name}: deflate stream incomplete")
    return b"".join(parts)


def _cluster_name(blob, o, end):
    """Same result as searching the cluster for `assets/<printable>#ClusterName`, without copying the cluster or
    letting the regex rescan long texture data: find each '#ClusterName', take the printable run before it, and the
    first 'assets/' in that run."""
    i = blob.find(b"#ClusterName", o, end)
    while i != -1:
        j = i
        while j > o and 0x20 <= blob[j - 1] <= 0x7e:
            j -= 1
        a = blob.find(b"assets/", j, i)
        if a != -1 and a + 7 < i:
            return blob[a:i].decode()
        i = blob.find(b"#ClusterName", i + 1, end)
    return "?"


def clusters(blob):
    offs = [m.start() for m in re.finditer(re.escape(MAGIC), blob)]
    for k, o in enumerate(offs):
        end = offs[k + 1] if k + 1 < len(offs) else len(blob)
        yield o, end - o, _cluster_name(blob, o, end)


def archive_names(assets=ASSETS):
    names = {os.path.basename(p)[: -len(".mt.index")] for p in glob.glob(os.path.join(assets, "*.mt.index"))}
    singles = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(assets, "*.mt")) if not re.search(r"\.[a-z0-9]{26}\.mt$", p)}
    return sorted(names | singles)


def main(a):
    if len(a) < 3:
        raise SystemExit(__doc__)
    if a[1] == "list":
        for o, n, nm in clusters(inflate_archive(a[2])):
            print(f"{o:>11} {n:>10} {nm}")
    elif a[1] == "find":
        rx = re.compile(a[2])
        for arc in a[3:] or archive_names():
            try:
                blob = inflate_archive(arc)
            except Exception as e:  # noqa: BLE001
                print(f"!! {arc}: {e}")
                continue
            for o, n, nm in clusters(blob):
                if rx.search(nm):
                    print(f"{arc}\t{o}\t{n}\t{nm}")
            del blob
    elif a[1] == "extract" and len(a) == 5:
        blob = inflate_archive(a[2])
        for o, n, nm in clusters(blob):
            if a[3] in nm:
                open(a[4], "wb").write(blob[o : o + n])
                print(f"{nm} ({n} bytes) -> {a[4]}")
                return
        raise SystemExit("not found")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
