"""Characters.mac reader (see knowledge-base/formats/characters_mac.md). Uses the decoded fixup tables (smb4.fixups).

Option (packed 28 B): u32 @1 = mCategoryID (= save optionKey), u32 @6 = mOptionID (= stored value). Names come from
array fixups (count, offset into the Option list's array area): source 0 = category name, source 5 = option name.
Condition nodes (9 B): u32 code, u32 size (= node count of the subtree, prefix order), u8 option-pointer placeholder.
  6 = option leaf, 7 = "is NOT this option" leaf (HeadGear, FieldingPosition, PlayerState), 3 = AND, 4 = OR, 5 = NOT.
  Leaf -> Option via pointer fixups of the node list (all point into the Option list).
A ConditionExpression (part mesh @21, material argument @6) is a pointer fixup into the node list: target = first
node, array_index = node count (= the root node's size). No pointer = no condition (always applies).

Usage: python -I tools/smb4/charmac.py <Characters.mac.phyre> <out.csv>   (writes the part-mesh/argument rule table)
"""
import csv, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from smb4.cluster import Cluster
from smb4 import fixups

OPS = {3: 'AND', 4: 'OR'}


class CharMac:
    def __init__(self, data: bytes):
        self.c = c = Cluster(data)
        self.d = data
        self.A = fixups.decode(c, 'array')
        self.P = fixups.decode(c, 'pointer')
        self.idx = {l.index: l for l in c.lists}
        self.node_list = c.list_of('ConditionExpressionNode').index
        self.option_list = c.list_of('Option').index
        self._options()
        L = c.lists[self.node_list]
        self.nodes = [struct.unpack_from('<II', data, L.objects + 9 * k) for k in range(L.count)]
        self.leaf = {f['object']: f['target'] for f in self.P[self.node_list]}

    def strings(self, li, obj_source=None):
        """{(object, source): text} for the array fixups of list li that look like strings."""
        l = self.c.lists[li]; out = {}
        for f in self.A[li]:
            out[(f['object'], f['source'])] = self.d[l.arrays + f['offset']:l.arrays + f['offset'] + f['count']]
        return out

    def _options(self):
        li = self.option_list; l = self.c.lists[li]; s = self.strings(li)
        self.options = []
        for k in range(l.count):
            self.options.append(dict(
                index=k,
                category_id=struct.unpack_from('<I', self.d, l.objects + 28 * k + 1)[0],
                option_id=struct.unpack_from('<I', self.d, l.objects + 28 * k + 6)[0],
                category=s[(k, 0)].decode('ascii'), option=s[(k, 5)].decode('ascii')))

    def condition_of(self, li):
        """{object index: (first node, node count)} for the conditioned objects of list li."""
        return {f['object']: (f['target'], f['array_index'])
                for f in self.P[li] if f['list'] == self.node_list and f['user'] is None}

    def inline_option(self, li):
        """{object index: Option index} for the one-node conditions kept inside the objects of list li."""
        at = {f['source'] for f in self.P[li] if f['list'] == self.node_list and f['user'] is None}
        return {f['object']: f['target'] for f in self.P[li] if f['user'] is None and f['member_flag'] == 1
                and f['list'] == self.option_list and f['source'] - 8 in at}

    def expr(self, first, count=None):
        """Condition as text, e.g. '(Physique=Skinny AND NOT(Pants=KneeCut))'."""
        def go(i):
            code, size = self.nodes[i]
            if code in (6, 7):
                o = self.options[self.leaf[i]]
                return ('' if code == 6 else 'state:') + f"{o['category']}={o['option']}"
            if code == 5:
                return f"NOT({go(i + 1)})"
            parts, j, end = [], i + 1, i + size
            while j < end:
                parts.append(go(j)); j += self.nodes[j][1]
            return '(' + f' {OPS.get(code, f"op{code}")} '.join(parts) + ')'
        return go(first)

    def rules(self):
        """Yield rows: list class, object index, mesh/argument name, extra, condition text."""
        c = self.c
        for l in c.lists:
            name = l.class_name
            if name != 'CharacterPartMesh' and not name.endswith('CharacterMaterialArgument'):
                continue
            s = self.strings(l.index)
            cond = self.condition_of(l.index)
            one = {k: '%(category)s=%(option)s' % self.options[o] for k, o in self.inline_option(l.index).items()}
            for k in range(l.count):
                if name == 'CharacterPartMesh':
                    label, extra = s.get((k, 0), b''), s.get((k, 2), b'')     # mName, mFilePath
                else:
                    label, extra = s.get((k, 0), b''), s.get((k, 15), b'')    # mMeshName, mFilePath/mColorName
                fc = cond.get(k)
                yield dict(list=name, object=k, name=label.decode('ascii', 'replace'),
                           extra=extra.decode('ascii', 'replace'),
                           condition=self.expr(fc[0]) if fc else one.get(k, 'ALWAYS'))


def options(c_or_bytes):
    """Back-compat: list of option dicts (index, category_id, option_id, category, option)."""
    data = c_or_bytes.data if isinstance(c_or_bytes, Cluster) else c_or_bytes
    return CharMac(data).options


def condition_nodes(c: Cluster):
    d = c.data
    L = c.list_of('ConditionExpressionNode')
    return [struct.unpack_from('<II', d, L.objects + 9 * k) for k in range(L.count)]


if __name__ == '__main__':
    m = CharMac(open(sys.argv[1], 'rb').read())
    with open(sys.argv[2], 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, ['list', 'object', 'name', 'extra', 'condition'])
        w.writeheader()
        n = 0
        for r in m.rules():
            w.writerow(r); n += 1
    print(n, 'rows ->', sys.argv[2])
