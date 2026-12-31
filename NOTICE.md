# Notice

**Not affiliated with, endorsed by or supported by Electronic Arts or Metalhead Software.** Super Mega Baseball is a
trademark of its owners. This is an unofficial fan project.

**Gameplay mods: offline play only.** Mods that change gameplay (fences, physics, stadium shapes) and runtime add-ons
(other than the uniform stains mod, which counts as looks-only) are for offline modes only: remove them (`smb4mm restore`)
before playing online or ranked. Looks-only mods (textures, texture packs, logos, sounds, menu text, uniform stains) change nothing about how the game plays; the mod manager shows a
green bar for them. You use these tools at your own risk; back up your saves first.

**EA's terms don't authorize mods for this game.** EA's User Agreement doesn't allow modifying the game unless EA
authorizes it, and no mod policy exists for Super Mega Baseball 4. The game connects to EA's servers by itself, even
in offline modes, so the risk of a warning, suspension or ban sits with **your EA account**. Safest: play modded
games with the PC disconnected or Steam in offline mode, and restore the original files before reconnecting.
Details: [knowledge-base/terms.md](knowledge-base/terms.md). This is not legal advice.

**No game files are included.** The tools read and patch the copy of the game you own. Test inputs are extracted from
your own install by `tools/setup_lab.py`. Do not redistribute game files or anything extracted from them.

**What this project does not do:** it never modifies the game's executable, never touches its copy protection,
licensing, DLC entitlements or online services.

## Made with AI
The tools, format research and docs were written with Claude Code (Anthropic's Claude models), directed and tested
in game by JustAShooterGame.

## Third-party code
- `tools/smb4/fixups.py`: the packed-fixup decoding follows eArmada8/ed8pkg2gltf (MIT licence), itself derived from
  uyjulian/ed8pkg2glb. https://github.com/eArmada8/ed8pkg2gltf
- `SMB4ModManager.exe` (release download) bundles **vgmstream** (https://github.com/vgmstream/vgmstream, ISC-style
  licence, `vgmstream/COPYING` inside the exe) and the libraries shipped with its Windows build: FFmpeg
  (LGPL 2.1+, https://ffmpeg.org), mpg123 (LGPL 2.1, https://mpg123.de), libvorbis, CELT and Speex (BSD-style,
  https://xiph.org). They are unmodified copies from the official vgmstream release. To use your own build instead,
  set `SMB4_VGMSTREAM` to its `vgmstream-cli.exe`. The exe is built with PyInstaller (GPL with a bundling exception)
  and contains Python, NumPy and Pillow (each under its own permissive licence).
- `SMB4ModManager.exe` 2.0+ draws its window with **pywebview** (BSD-3-Clause, https://github.com/r0x0r/pywebview)
  and **pythonnet** (MIT, https://github.com/pythonnet/pythonnet) inside Microsoft Edge WebView2 (part of Windows,
  not bundled). Its page, icons and wordmark (`tools/ui/`) are our own, except `tools/ui/three.min.js`: **three.js**
  0.159.0 (MIT, https://threejs.org, unmodified; licence in `tools/ui/three.LICENSE.txt`), which draws the Texture
  Tool's 3D view. The 3D shapes are read from your own game install when you use the tool; none ship with it.
- The **uniform stains** mod (`uniform-stains-<version>.zip` on the `mods` release) has **miniz** 3.1.2 (MIT,
  https://github.com/richgel999/miniz) compiled into its `version.dll`; its licence is in the zip as `LICENSE-miniz.txt`.
