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
Verified on every call: the new chunk list inflates to exactly the edited archive, and each new chunk's name
matches its data.
"""
import base64
import hashlib
import zlib
from dataclasses import dataclass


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


@dataclass
class Rebuilt:
    names: list          # new chunk file names, in order
    index: bytes         # new <archive>.mt.index
    added: dict          # {chunk name: deflated bytes} for chunks not in the original list
    blob: bytes          # the new inflated archive


def rebuild(archive, names, raws, edits=None, append=()):
    """names/raws: the ORIGINAL chunk names and file bytes (index order). edits: {offset: (old_len, new_bytes)} of
    non-overlapping ranges of the inflated archive; append: cluster bytes added at the end."""
    blob, spans = inflate_chunks(raws)
    for n, (p, ln) in zip(names, spans):
        if n != chunk_name(archive, blob[p:p + ln]):
            raise ValueError(f'{archive}: chunk {n} does not match its name')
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

    out = bytearray()
    pos = 0
    for o, (ln, new) in edits.items():
        out += blob[pos:o] + new
        pos = o + ln
    out += blob[pos:] + tail
    out = bytes(out)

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

    new_names, added = [], {}
    for k, (a, b) in enumerate(keep):
        data = out[bounds[k]:bounds[k + 1]]
        last = k == len(keep) - 1
        if a == b and data == blob[spans[a][0]:spans[a][0] + spans[a][1]] and not (last and tail):
            new_names.append(names[a])
            continue
        raw = deflate_chunk(data, last)
        n = chunk_name(archive, data)
        if n not in names:
            added[n] = raw
        new_names.append(n)
    # verify the whole new chunk list
    src = dict(zip(names, raws)); src.update(added)
    full, _ = inflate_chunks([src[n] for n in new_names])
    if full != out:
        raise ValueError(f'{archive}: rebuilt archive failed verification')
    index = b''.join(bytes([len(e)]) + e for e in (f'assets\\{n}'.encode() for n in new_names))
    return Rebuilt(new_names, index, added, out)
