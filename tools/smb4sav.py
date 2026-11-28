"""Super Mega Baseball 4 save tool: .sav files are a zlib stream wrapping a SQLite database.

Usage (run with `python -I`):
  smb4sav.py unpack  <in.sav>     <out.sqlite>
  smb4sav.py pack    <in.sqlite>  <out.sav>  [--level N]
  smb4sav.py check   <in.sav> ...            # decompress, verify SQLite, find the zlib level that recompresses byte-exact
  smb4sav.py schema  <in.sav|in.sqlite> [out.txt]

Never point `pack` at the live save folder while the game is running. Work on copies; back up first.
"""
import sqlite3
import sys
import tempfile
import zlib
from pathlib import Path

SQLITE_MAGIC = b"SQLite format 3\x00"
DEFAULT_LEVEL = 1  # SMB4 saves start 78 01. The game's deflate is not stock zlib, so output is
                   # never byte-identical; content is. Whether the game accepts it needs an in-game test.
# season-*.sav files are a different format (11 00 00 00 + u32 + opaque data) and are not supported.


def read_sav(path):
    raw = Path(path).read_bytes()
    d = zlib.decompressobj()
    db = d.decompress(raw) + d.flush()
    if not d.eof:
        raise ValueError(f"{path}: zlib stream is truncated")
    if d.unused_data:
        raise ValueError(f"{path}: {len(d.unused_data)} unexpected bytes after the zlib stream")
    if not db.startswith(SQLITE_MAGIC):
        raise ValueError(f"{path}: decompressed data is not SQLite")
    return raw, db


def compress(db, level):
    return zlib.compress(db, level)


def integrity(db_bytes):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.sqlite"
        p.write_bytes(db_bytes)
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            return con.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            con.close()


def cmd_unpack(src, dst):
    _, db = read_sav(src)
    Path(dst).write_bytes(db)
    print(f"{src} -> {dst} ({len(db)} bytes SQLite)")


def cmd_pack(src, dst, level=DEFAULT_LEVEL):
    db = Path(src).read_bytes()
    if not db.startswith(SQLITE_MAGIC):
        raise SystemExit(f"{src} is not a SQLite database")
    ok = integrity(db)
    if ok != "ok":
        raise SystemExit(f"{src} fails integrity_check: {ok}")
    out = compress(db, level)
    read_sav_bytes_ok = zlib.decompress(out) == db
    assert read_sav_bytes_ok
    Path(dst).write_bytes(out)
    print(f"{src} -> {dst} ({len(out)} bytes, zlib level {level})")


def cmd_check(paths):
    worst = 0
    for p in paths:
        try:
            raw, db = read_sav(p)
        except (zlib.error, ValueError) as e:
            head = Path(p).read_bytes()[:8].hex()
            print(f"{Path(p).name}: NOT a zlib/SQLite save (first bytes {head}); unsupported, leave untouched ({e})")
            continue
        ok = integrity(db)
        levels = [lv for lv in range(10) if compress(db, lv) == raw]
        exact = f"byte-exact at level {levels}" if levels else "NOT byte-exact at any level (content still round-trips)"
        print(f"{Path(p).name}: header {raw[:2].hex()}, {len(raw)} -> {len(db)} bytes, integrity={ok}, {exact}")
        if ok != "ok":
            worst = 1
    sys.exit(worst)


def cmd_schema(src, out=None):
    data = Path(src).read_bytes()
    db = data if data.startswith(SQLITE_MAGIC) else read_sav(src)[1]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.sqlite"
        p.write_bytes(db)
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        lines = []
        for name, sql in con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL ORDER BY name"
        ):
            n = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            lines.append(f"-- {name}: {n} rows\n{sql};\n")
        con.close()
    text = "\n".join(lines)
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"{len(lines)} tables -> {out}")
    else:
        print(text)


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    cmd, args = argv[1], argv[2:]
    if cmd == "unpack" and len(args) == 2:
        cmd_unpack(*args)
    elif cmd == "pack" and len(args) in (2, 4) and (len(args) == 2 or args[2] == "--level"):
        cmd_pack(args[0], args[1], int(args[3]) if len(args) == 4 else DEFAULT_LEVEL)
    elif cmd == "check" and args:
        cmd_check(args)
    elif cmd == "schema" and len(args) in (1, 2):
        cmd_schema(*args)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
