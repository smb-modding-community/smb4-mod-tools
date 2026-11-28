# Release notes

## 1.1.0 (2026-11-28): first public release
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Mod manager** (`smb4mm`, window app and `SMB4ModManager.exe`): add mods from a folder or `.zip`, turn them on
  and off, set their order, Apply, Restore. Backs up every game file it changes and snapshots your saves first;
  re-applies after game updates. A red bar warns while mods are installed; closing asks to restore; a desktop
  shortcut restores in one click (`SMB4ModManager.exe --restore`).
- **What mods can change:** textures (`texture`, `loose`), embedded and streamed sounds (`wwise`, `stream`), menu
  text (`strings`), park fence distances (`fence`), creator logos (`logo_slot`). Images and sounds can be the
  modder's own files or **edit steps** applied to the player's own copy, so mods never ship game files.
- **Making mods:** `smb4assets` (catalog of 88,000+ items in your install, search, export), `smb4mm check`
  (valid and shareable?), a step-by-step first-mod guide, a mod template and two example mods.
- **Guides:** `docs/guide/players.md` (install mods, no typing), `docs/guide/first_mod.md` (make one).
