# Build a one-file exe (no console, no Python needed) with PyInstaller.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File tools\build_exe.ps1 [-App mm|logo|texture|all]
#   -App mm (default): dist\SMB4ModManager.exe from tools\smb4mm_gui.py (2.0 window: page in tools\ui, pywebview)
#   -App logo:         dist\SMB4LogoTool.exe  from tools\smb4logo_app.py
#   -App texture:      dist\SMB4TextureTool.exe from tools\smb4texture_app.py (bundles the panel maps, tools\smb4\texmaps)
#   -App all:          builds all three, then dist\SMB4ModTools-<ver>.zip (the three exes + README.txt; keep them in one
#                      folder: the mod manager's "Make a texture pack..." opens the Texture Tool next to it)
# Icon and version info are generated into build\ (tools\smb4\icon.py, VERSION in the app's script).
# vgmstream (ext\vgmstream\bin, for sound edit steps) is bundled into the mod manager when present; its COPYING goes in with it.
param([ValidateSet('mm', 'logo', 'texture', 'all')][string]$App = 'mm')
$ErrorActionPreference = 'Stop'
if ($App -eq 'all') {
    foreach ($a in 'mm', 'logo', 'texture') {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -App $a
        if ($LASTEXITCODE -ne 0) { throw "build of $a failed" }
    }
    $root = Split-Path -Parent $PSScriptRoot
    Set-Location $root
    $ver = (Select-String -Path 'tools\smb4mm_api.py' -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
    foreach ($s in 'tools\smb4logo_app.py', 'tools\smb4texture_app.py') {
        $v = (Select-String -Path $s -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
        if ($v -ne $ver) { throw "$s is version $v, the mod manager is $ver" }
    }
    $stage = Join-Path $root 'build\bundle'
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    New-Item -ItemType Directory -Force $stage | Out-Null
    foreach ($e in 'SMB4ModManager', 'SMB4LogoTool', 'SMB4TextureTool') { Copy-Item "dist\$e.exe" $stage }
    @"
SMB4 Mod Tools $ver
=================
Unzip this whole folder and keep the three programs together:

  SMB4ModManager.exe   turn mods on and off (Apply changes, Restore originals)
  SMB4TextureTool.exe  make a texture pack: stadium art or player equipment looks
  SMB4LogoTool.exe     turn your PNG logos into logo-editor pieces

Start with SMB4ModManager.exe. Its "Make a texture pack..." button opens the Texture Tool from this folder.
Close the game before you click Apply changes. Texture packs and logos only change looks, so they are fine for
online play; the mod manager's top bar says when everything installed is.

Windows may say "Windows protected your PC" because the programs are not signed: More info, then Run anyway.
Not affiliated with EA or Metalhead Software. MIT licence. Guides: the project's repository.
"@ | Set-Content -Encoding utf8 (Join-Path $stage 'README.txt')
    $zip = Join-Path $root "dist\SMB4ModTools-$ver.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip
    Get-Item $zip | Select-Object Name, Length
    return
}
if ($App -eq 'logo') {
    $script = 'tools\smb4logo_app.py'; $exe = 'SMB4LogoTool'; $prod = 'SMB4 Logo Tool'
} elseif ($App -eq 'texture') {
    $script = 'tools\smb4texture_app.py'; $exe = 'SMB4TextureTool'; $prod = 'SMB4 Texture Tool'
} else {
    $script = 'tools\smb4mm_gui.py'; $exe = 'SMB4ModManager'; $prod = 'SMB4 Mod Manager'
}
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force build | Out-Null

python -I tools\smb4\icon.py build\smb4mm.ico
if ($LASTEXITCODE -ne 0) { throw "icon failed" }

$verFile = if ($App -eq 'mm') { 'tools\smb4mm_api.py' } else { $script }   # 2.0: the window's VERSION lives in smb4mm_api
$ver = (Select-String -Path $verFile -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
$v4 = (($ver.Split('.') + @('0', '0', '0', '0'))[0..3]) -join ', '
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($v4), prodvers=($v4), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '$prod'),
      StringStruct('ProductName', '$prod'),
      StringStruct('FileVersion', '$ver'),
      StringStruct('ProductVersion', '$ver'),
      StringStruct('OriginalFilename', '$exe.exe'),
      StringStruct('LegalCopyright', 'MIT License. Not affiliated with EA or Metalhead Software.')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Encoding utf8 build\version_info.txt

$extra = @()
if ($App -eq 'mm') {
    if (Test-Path ext\vgmstream\bin\vgmstream-cli.exe) {
        $extra += @('--add-data', "$root\ext\vgmstream\bin;vgmstream")
    } else {
        Write-Warning "ext\vgmstream\bin not found: the exe will need vgmstream next to it for sound edit steps"
    }    # 2.0 window: the page (tools\ui) + pywebview (and pythonnet, which it drives WebView2 through)
}
# 2.0/2.1 windows (all three apps): the page (tools\ui) + pywebview (and pythonnet, which it drives WebView2 through)
$extra += @('--add-data', "$root\tools\ui;ui", '--hidden-import', 'smb4mm_api', '--hidden-import', 'smb4mm_gui',
            '--collect-all', 'webview', '--collect-all', 'clr_loader', '--hidden-import', 'clr')
if ($App -eq 'texture') {
    $extra += @('--add-data', "$root\tools\smb4\texmaps;smb4/texmaps", '--hidden-import', 'smb4texture_api',
                '--hidden-import', 'smb4assets')
}
if ($App -eq 'logo') {
    $extra += @('--hidden-import', 'smb4logo_api', '--hidden-import', 'smb4texture_api')
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name $exe `
    --icon "$root\build\smb4mm.ico" --version-file "$root\build\version_info.txt" `
    --paths tools `
    --collect-submodules smb4 `
    --hidden-import smb4paths --hidden-import mtarchive --hidden-import mtpatch --hidden-import phyretex `
    --hidden-import phyrephys --hidden-import wwpatch --hidden-import wwbank --hidden-import PIL.ImageTk `
    --exclude-module matplotlib --exclude-module scipy --exclude-module pandas `
    --distpath dist --workpath build\pyinstaller --specpath build `
    @extra $script
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Get-Item "dist\$exe.exe" | Select-Object Name, Length, @{n = 'Version'; e = { $_.VersionInfo.FileVersion } }
