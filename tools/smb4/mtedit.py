"""Size-changing edits of a chunked `.mt` archive: replace clusters with bytes of ANY size and append new clusters.

mtpatch / smb4mm's archive ops only swap bytes in place (same size). This module rebuilds the chunk list when the
inflated stream changes length (knowledge-base/formats/archives.md):
- the inflated archive = the chunks' data back to back; every chunk inflates on its own and is named
  base32(md5(its inflated data))[:26], so a chunk whose data changes gets a new name, the others are reused;
- each original chunk boundary that is NOT inside an edited range is kept (shifted by the size changes before it);
  a boundary inside an edited range is dropped (the two chunks merge);
- appended clusters go at the end of the last chunk (the only one deflated with Z_FINISH).

    r = rebuild(archive, names, raws, edits={offset: (old_len, new_bytes)}, append=[cluster bytes, ...])
    r.index (bytes of the new .mt.index), r.added {chunk name: deflated bytes}, r.blob (new inflated archive)
Verified on every call: every original chunk inflates on its own to the data it is named after (read_chunks), and so
does every new one, so the new chunk list inflates to exactly the edited archive.
"""
import base64
import hashlib
import zlib
from dataclasses import dataclass

from phyretex import POOL     # numpy and zlib work side by side in threads


def chunk_name(archive, data):
    return f"{archive}.{base64.b32encode(hashlib.md5(data).digest()).decode().lower().rstrip('=')[:26]}.mt"


def deflate_chunk(data, last):
    c = zlib.compressobj(1, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_FINISH if last else zlib.Z_FULL_FLUSH)


def inflate_chunks(raws):
    d = zlib.decompressobj(-15)
    parts, spans, pos = [], [], 0
    for r in raws:
        x = d.decompress(r)
        parts.append(x)
        spans.append((pos, len(x)))
        pos += len(x)
    tail = d.flush()
    if not d.eof:
        raise ValueError('deflate stream incomplete')
    return b''.join(parts) + tail, spans


def _inflate_one(raw, last):
    d = zlib.decompressobj(-15)
    try:
        x = d.decompress(raw)
    except zlib.error as e:
        raise ValueError(f'damaged data ({e})') from None
    if d.eof != last or d.unused_data:
        raise ValueError('deflate stream incomplete')
    return x


def read_chunks(archive, names, raws):
    """-> (inflated archive, [(position, length)]). Each chunk is inflated by itself and checked against its name."""
    def one(i):
        try:
            x = _inflate_one(raws[i], i == len(raws) - 1)
        except ValueError as e:
            raise ValueError(f'{archive}: chunk {names[i]}: {e}') from None
        if names[i] != chunk_name(archive, x):
            raise ValueError(f'{archive}: chunk {names[i]} does not match its name')
        return x
    parts, spans, pos = list(POOL.map(one, range(len(raws)))), [], 0
    for x in parts:
        spans.append((pos, len(x)))
        pos += len(x)
    return b''.join(parts), spans


@dataclass
class Rebuilt:
    names: list          # new chunk file names, in order
    index: bytes         # new <archive>.mt.index
    added: dict          # {chunk name: deflated bytes} for chunks not in the original list
    blob: bytes          # the new inflated archive


def rebuild(archive, names, raws, edits=None, append=(), read=None):
    """names/raws: the ORIGINAL chunk names and file bytes (index order). edits: {offset: (old_len, new_bytes)} of
    non-overlapping ranges of the inflated archive; append: cluster bytes added at the end; read: read_chunks' answer if you have it."""
    blob, spans = read or read_chunks(archive, names, raws)
    edits = dict(sorted((edits or {}).items()))
    prev = 0
    for o, (ln, _) in edits.items():
        if o < prev or o + ln > len(blob):
            raise ValueError('edits overlap or run past the archive')
        prev = o + ln
    tail = b''.join(append)

    def moved(q):                       # new position of original position q (None: q inside an edit)
        sh = 0
        for o, (ln, new) in edits.items():
            if o < q < o + ln:
                return None
            if o + ln <= q:
                sh += len(new) - ln
        return q + sh

    parts, pos, old = [], 0, memoryview(blob)
    for o, (ln, new) in edits.items():
        parts += [old[pos:o], new]
        pos = o + ln
    out = b''.join(parts + [old[pos:], tail])

    bounds = [0]
    keep = []                           # (original chunk index range start..end) per new chunk
    start = 0
    for i, (p, ln) in enumerate(spans):
        end = p + ln
        if i == len(spans) - 1:
            bounds.append(len(out)); keep.append((start, i)); break
        m = moved(end)
        if m is None:
            continue                    # merge with the next chunk
        bounds.append(m); keep.append((start, i)); start = i + 1

    def chunk(k):                       # -> (name, deflated bytes or None: an original chunk)
        a, b = keep[k]
        data = out[bounds[k]:bounds[k + 1]]
        last = k == len(keep) - 1
        if a == b and not (last and tail) and data == blob[spans[a][0]:spans[a][0] + spans[a][1]]:
            return names[a], None
        raw = deflate_chunk(data, last)
        if _inflate_one(raw, last) != data:
            raise ValueError(f'{archive}: rebuilt archive failed verification')
        return chunk_name(archive, data), raw
    new_names, added = [], {}
    for n, raw in POOL.map(chunk, range(len(keep))):
        new_names.append(n)
        if raw is not None and n not in names:
            added[n] = raw
    index = b''.join(bytes([len(e)]) + e for e in (f'assets\\{n}'.encode() for n in new_names))
    return Rebuilt(new_names, index, added, out)
