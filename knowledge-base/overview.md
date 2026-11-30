# Overview: how SMB4 is laid out
Key points:
- 🔬 Everything is **Phyre clusters** ([formats/cluster.md](formats/cluster.md)) inside **175 chunked `.mt` archives**
  ([formats/archives.md](formats/archives.md)) or loose `*.mt.stream` files (characters, GUI fonts and atlases).
- 🔬 Parks: `StadiumNN` (geometry, physics, extras) + `StadiumNN{A,B,C}` (level, lighting) + `…Sky`.
  ✅ Home-run line = physics `P_Homerun` mesh; the fence can be moved
  (physics + visual wall) and works in game.
- 🔬 Players: part meshes (`characters/baseball/Bodies|Heads`) chosen by rules in **Characters.mac**
  ([formats/characters_mac.md](formats/characters_mac.md)), then baked at runtime.
- 🔬 Data: SQLite, shipped in `assets/database`; saves = zlib(SQLite) ([data/saves_and_dbs.md](data/saves_and_dbs.md)).
- 🔬 Audio: Wwise v140 banks + loose `.wem` (`wwbank.py`, `wwpatch.py`). Text: `localization.<lang>.mt` (7,364 keys).
