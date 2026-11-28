"""Replace embedded media in a Wwise v140 soundbank with PCM .wem built from WAV files.

- PCM wem = RIFF/WAVE, 'fmt ' (0x18 bytes: 0xFFFE, ch, rate, avg, align, 16 bit, cbSize 6, valid bits 16,
  channel config 0x4101 for mono) + 'data'.
- DATA is rebuilt with every media entry 16-byte aligned (as Wwise does); DIDX offsets/sizes are rewritten.
- Every Sound (HIRC type 2) whose source is a replaced media id gets plugin id 0x00010001 (PCM) and the new
  in-memory size. All other bytes are preserved.

Usage (run with `python -I`):
  wwpatch.py <in.bnk> <out.bnk> <wav_dir>        # every <mediaId>.wav in wav_dir replaces that media id
"""
import os
import struct
import sys
import wave

sys.path.insert(0, os.path.dirname(__file__))
import wwbank  # noqa: E402

PCM_PLUGIN = 0x00010001


def pcm_wem(path):
    with wave.open(path) as f:
        ch, sw, sr, n = f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()
        data = f.readframes(n)
    assert sw == 2, "16-bit only"
    cfg = {1: 0x4101, 2: 0x3102}[ch]
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, ch, sr, sr * ch * 2, ch * 2, 16, 6, 16, cfg)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def patch_bytes(src, repl):
    """src: bank bytes; repl: {mediaId: wem bytes}. Returns the new bank bytes (verified)."""
    bank = wwbank.parse(src)
    raw = bytearray(bank["raw"])
    missing = [m for m in repl if m not in bank["didx"]]
    if missing:
        raise ValueError(f"not embedded in this bank: {missing}")

    # rebuild DATA in the original (offset) order
    order = sorted(bank["didx"], key=lambda k: bank["didx"][k][0])
    data, didx = bytearray(), []
    for mid in order:
        blob = repl.get(mid) or wwbank.media(bank, mid)
        data += b"\0" * (-len(data) % 16)
        didx.append((mid, len(data), len(blob)))
        data += blob

    # patch Sound objects in HIRC in place
    hits = 0
    for ty, oid, o, n in bank["hirc"]:
        if ty != 2:
            continue
        plug, st, srcid, mem = struct.unpack_from("<IBII", raw, o)
        if srcid in repl:
            struct.pack_into("<I", raw, o, PCM_PLUGIN)
            struct.pack_into("<I", raw, o + 9, len(repl[srcid]))
            hits += 1

    out = bytearray()
    for tag in ("BKHD", "DIDX", "DATA", "HIRC"):
        if tag not in bank["secs"]:
            continue
        o, n = bank["secs"][tag]
        if tag == "DIDX":
            payload = b"".join(struct.pack("<III", *e) for e in didx)
        elif tag == "DATA":
            payload = bytes(data)
        else:
            payload = bytes(raw[o : o + n])
        out += tag.encode() + struct.pack("<I", len(payload)) + payload
    # keep any other trailing sections untouched, in order
    for tag, (o, n) in sorted(bank["secs"].items(), key=lambda kv: kv[1][0]):
        if tag not in ("BKHD", "DIDX", "DATA", "HIRC"):
            out += raw[o - 8 : o + n]
    out = bytes(out)

    # verify
    chk = wwbank.parse(out)
    for mid, blob in repl.items():
        assert wwbank.media(chk, mid) == blob
    for mid in order:
        if mid not in repl:
            assert wwbank.media(chk, mid) == wwbank.media(bank, mid)
    return out, hits


def stream_sources(bank):
    """-> [(hirc type, source offset, plugin, stream type, source id)] for Sound (2) and MusicTrack (11) sources.
    Both use the 14-byte AkBankSourceData record (plugin u32, stream type u8, source id u32, mem size u32, bits u8);
    a MusicTrack starts with u8 flags + u32 source count (v140)."""
    raw = bank["raw"]
    out = []
    for ty, oid, o, n in bank["hirc"]:
        if ty == 2:
            offs = [o]
        elif ty == 11:
            cnt = struct.unpack_from("<I", raw, o + 1)[0]
            offs = [o + 5 + 14 * k for k in range(cnt)] if cnt < 256 else []
        else:
            continue
        for so in offs:
            plug, st, src = struct.unpack_from("<IBI", raw, so)
            out.append((ty, so, plug, st, src))
    return out


def retarget_stream(src, ids):
    """Point every fully streamed source (stream type 2) whose id is in `ids` at PCM. -> (bank bytes, {id: hits}).
    The audio itself is the loose <id>.wem the caller replaces."""
    bank = wwbank.parse(src)
    raw = bytearray(bank["raw"])
    hits = {}
    for ty, so, plug, st, sid in stream_sources(bank):
        if sid in ids and st == 2:
            struct.pack_into("<I", raw, so, PCM_PLUGIN)
            hits[sid] = hits.get(sid, 0) + 1
    out = bytes(raw)
    assert len(out) == len(src)
    return out, hits


def patch(src, dst, wav_dir):
    repl = {int(f[:-4]): pcm_wem(os.path.join(wav_dir, f)) for f in os.listdir(wav_dir) if f.endswith(".wav")}
    before = open(src, "rb").read()
    out, hits = patch_bytes(before, repl)
    open(dst, "wb").write(out)
    print(f"replaced {len(repl)} media, retargeted {hits} Sound objects to PCM; {len(before)} -> {len(out)} bytes; verified")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    patch(*sys.argv[1:])
