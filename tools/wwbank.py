"""Minimal Wwise soundbank (v140) reader for SMB4.

Sections: BKHD, DIDX (embedded media index: id, offset, size), DATA, HIRC (objects: u8 type, u32 len, u32 id, body).
HIRC types: 2 Sound, 3 Action, 4 Event, 5 RanSeqCntr, 6 SwitchCntr, 7 ActorMixer, 14 Attenuation ...
Names hash with FNV-1 32-bit over the lowercased name.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smb4paths  # noqa: E402

WW = os.path.join(smb4paths.ASSETS or r"C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4\D3D12\assets",
                  "audio", "wwise")


def fnv1(name):
    h = 2166136261
    for c in name.lower().encode():
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= c
    return h


def read(path):
    return parse(open(path, "rb").read())


def parse(b):
    secs, i = {}, 0
    while i + 8 <= len(b):
        t = b[i : i + 4].decode("latin1")
        n = struct.unpack_from("<I", b, i + 4)[0]
        secs[t] = (i + 8, n)
        i += 8 + n
    bank = {"raw": b, "secs": secs, "didx": {}, "hirc": []}
    if "DIDX" in secs:
        o, n = secs["DIDX"]
        for k in range(n // 12):
            mid, off, sz = struct.unpack_from("<III", b, o + 12 * k)
            bank["didx"][mid] = (off, sz)
    if "HIRC" in secs:
        o, n = secs["HIRC"]
        cnt = struct.unpack_from("<I", b, o)[0]
        p = o + 4
        for _ in range(cnt):
            ty = b[p]
            ln = struct.unpack_from("<I", b, p + 1)[0]
            oid = struct.unpack_from("<I", b, p + 5)[0]
            bank["hirc"].append((ty, oid, p + 9, ln - 4))  # body offset/len after the id
            p += 5 + ln
    return bank


def media(bank, mid):
    off, sz = bank["didx"][mid]
    o, _ = bank["secs"]["DATA"]
    return bank["raw"][o + off : o + off + sz]


def bank_path(name):
    return os.path.join(WW, name)


def node_parent(bank, ty, o):
    """DirectParentID of a v140 node (Sound=2 skips 14-byte source block; containers start at NodeBaseParams)."""
    raw = bank["raw"]
    p = o + (14 if ty == 2 else 0)
    p += 1  # bIsOverrideParentFX
    nfx = raw[p]
    p += 1
    if nfx:
        p += 1 + 7 * nfx  # bitsFXBypass + per-fx records
    p += 1  # bIsOverrideParentMetadata
    nmd = raw[p]
    p += 1 + 6 * nmd
    p += 1  # bOverrideAttachmentParams
    p += 4  # OverrideBusId
    return struct.unpack_from("<I", raw, p)[0]


def tree(bank):
    objs = {oid: (ty, o, n) for ty, oid, o, n in bank["hirc"]}
    kids = {}
    for oid, (ty, o, n) in objs.items():
        if ty in (2, 5, 6, 7, 9):
            par = node_parent(bank, ty, o)
            kids.setdefault(par, []).append(oid)
    return objs, kids


def sound_source(bank, o):
    plug, st, src, mem = struct.unpack_from("<IBII", bank["raw"], o)
    return plug, st, src, mem
