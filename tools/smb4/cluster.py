"""PhyreEngine cluster reader (SMB4, D3D12). The one shared parser every format tool builds on.

Layout (see knowledge-base/formats/cluster.md):
  0x00 'RYHP'  0x04 header size (0x58)  0x08 namespace size  0x0C platform '21XD'  0x10 instance-list count N
  0x14..0x34 fixup table counts/sizes  0x38 total data size  0x44 physics engine id
  0x48 index-buffer size  0x4C vertex-buffer size  0x54 texture size
  0x58 namespace: u32 endian marker, u32 size, u32 typeCount, classCount, memberCount, stringTableSize, ...
       0x78 types (u32 name offsets) | classes (9 u32) | members (6 u32) | string table
  then N instance-list headers (10 u32: classID(1-based), count, size, objectsSize, arraysSize, ?,
       arrayFixups, pointerFixups, ?, ?), then the data (each list: packed objects then arrays),
  then fixup tables, then GPU buffers (index, vertex, textures) at the very end.
"""
import struct
from dataclasses import dataclass, field


@dataclass
class InstanceList:
    index: int
    class_id: int        # 1-based index into Cluster.classes
    class_name: str
    count: int
    size: int
    objects: int         # file offset of the packed objects
    arrays: int          # file offset of the list's array data
    end: int
    header: tuple = field(repr=False, default=())

    @property
    def object_bytes(self):
        return self.arrays - self.objects


class Cluster:
    def __init__(self, data: bytes):
        if data[:4] != b"RYHP":
            raise ValueError("not a Phyre cluster")
        self.data = data
        u = lambda o: struct.unpack_from("<I", data, o)[0]
        self.namespace_size = u(0x08)
        self.list_count = u(0x10)
        self.total_data = u(0x38)
        self.index_buffer_size, self.vertex_buffer_size = u(0x48), u(0x4C)
        self.texture_size = u(0x54)
        self._namespace()
        self._lists()

    # --- namespace -------------------------------------------------------------------------
    def _namespace(self):
        b = self.data
        nt, nc, nm, ss = struct.unpack_from("<4I", b, 0x60)
        p = 0x78 + 4 * nt
        self.class_records = [struct.unpack_from("<9I", b, p + 36 * i) for i in range(nc)]
        mp = p + 36 * nc
        self.member_records = [struct.unpack_from("<6I", b, mp + 24 * i) for i in range(nm)]
        st = mp + 24 * nm
        self._strings = b[st:st + ss]
        self.types = [self.string(struct.unpack_from("<I", b, 0x78 + 4 * i)[0]) for i in range(nt)]
        self.classes = [self.string(c[2]) for c in self.class_records]
        self._member_start, s = [], 0
        for c in self.class_records:
            self._member_start.append(s); s += c[3]

    def string(self, off):
        S = self._strings
        return S[off:S.index(b"\0", off)].decode("ascii", "replace")

    def type_name(self, tid):
        allt = self.types + self.classes
        return allt[tid - 1] if 0 < tid <= len(allt) else f"#{tid}"

    def members(self, class_name, inherited=True):
        """[(member name, type name, raw record)] in declaration order (base classes first if inherited)."""
        i = self.classes.index(class_name)
        rec = self.class_records[i]
        out = []
        sup = rec[0]
        if inherited and sup and 0 < sup <= len(self.classes):
            out += self.members(self.classes[sup - 1])
        s = self._member_start[i]
        out += [(self.string(m[0]), self.type_name(m[1]), m) for m in self.member_records[s:s + rec[3]]]
        return out

    def superclass(self, class_name):
        sup = self.class_records[self.classes.index(class_name)][0]
        return self.classes[sup - 1] if sup and 0 < sup <= len(self.classes) else None

    # --- instance lists --------------------------------------------------------------------
    def _lists(self):
        b = self.data
        h = 0x58 + self.namespace_size
        off = h + 40 * self.list_count
        self.data_start = off
        self.lists = []
        for i in range(self.list_count):
            e = struct.unpack_from("<10I", b, h + 40 * i)
            name = self.classes[e[0] - 1] if 0 < e[0] <= len(self.classes) else f"#{e[0]}"
            self.lists.append(InstanceList(i, e[0], name, e[1], e[2], off, off + e[3], off + e[2], e))
            off += e[2]
        self.data_end = off
        if off - self.data_start != self.total_data:
            raise ValueError("instance list sizes don't add up to the header's data size")

    def lists_of(self, class_name):
        return [l for l in self.lists if l.class_name == class_name]

    def list_of(self, class_name):
        ls = self.lists_of(class_name)
        if len(ls) != 1:
            raise KeyError(f"{class_name}: {len(ls)} lists")
        return ls[0]

    def summary(self):
        """{class name: (objects, object bytes, array bytes)} over all lists."""
        agg = {}
        for l in self.lists:
            a = agg.setdefault(l.class_name, [0, 0, 0])
            a[0] += l.count; a[1] += l.object_bytes; a[2] += l.end - l.arrays
        return agg


# Back-compat helpers used by older lab scripts (lab/stadium/fence/ns.py re-exports these).
def namespace(b):
    c = Cluster(b) if not isinstance(b, Cluster) else b
    return c.types, c.class_records, c.member_records, c.string


def lists(b):
    c = Cluster(b) if not isinstance(b, Cluster) else b
    return [dict(cid=l.class_id, count=l.count, size=l.size, objects=l.objects, arrays=l.arrays, end=l.end,
                 hdr=l.header) for l in c.lists], c.data_end
