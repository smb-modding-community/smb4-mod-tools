# Archives (`.mt`) 🔬
- `<Name>.mt.index` = repeated `u8 len` + `assets\<Name>.<26 chars>.mt`. The chunks, in order, form **one raw-DEFLATE
  stream**; each chunk also inflates on its own (flush boundary). **Chunk name = base32(md5(inflated chunk))[:26].**
- Single-file `<Name>.mt` = one raw-DEFLATE stream (except `IMGUI.mt`, which is stored uncompressed).
- Loose `*.mt.stream` = raw DEFLATE of one cluster (zlib level 1, so re-compressing is byte-exact).
- Inflated archives are back-to-back clusters, each named by an `…#ClusterName` string.
- ✅ The game re-reads park archives on every game load (menu hot-swap works) and holds no file locks in menus.

Tools: `mtarchive.py list|find|extract`; `mtpatch.py build <Archive> <out> <asset>=<file.stream|file.phyre>`
re-deflates only the changed chunks, renames them, writes a new index and verifies the whole archive. Install = copy the
new chunks plus the index; uninstall = restore the index and delete the added chunks (see `mods/*/…Mod.ps1`).
`tools/smb4/mtedit.py` `rebuild()` 🔬 handles clusters that change size and new clusters appended at the end
(unchanged chunks keep their names; the whole new chunk list is verified). Used by the smb4mm `logo` op.
