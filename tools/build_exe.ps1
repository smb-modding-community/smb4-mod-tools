# Build the one-file exe (no console, no Python needed) with PyInstaller.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File tools\build_exe.ps1 [-Zip]
#   dist\SMB4ModManager.exe from tools\smb4mm_gui.py: the Mod Manager window, and (2.2) the Texture Tool and Logo
#   Tool as more windows of the same program (its tool buttons, or SMB4ModManager.exe --texture / --logo).
#   -Zip: also dist\SMB4ModTools-<ver>.zip (the exe + README.txt). Releases ship the exe (or this zip) + checksums.
#   -App all / -App mm: the same single exe (older command lines still work).
# Icon and version info are generated into build\ (tools\smb4\icon.py, VERSION in smb4mm_api.py).
# vgmstream (ext\vgmstream\bin, for sound edit steps) is bundled when present; its COPYING goes in with it.
param([ValidateSet('mm', 'all')][string]$App = 'mm', [switch]$Zip)
$ErrorActionPreference = 'Stop'
$script = 'tools\smb4mm_gui.py'; $exe = 'SMB4ModManager'; $prod = 'SMB4 Mod Manager'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force build | Out-Null

python -I tools\smb4\icon.py build\smb4mm.ico
if ($LASTEXITCODE -ne 0) { throw "icon failed" }

$ver = (Select-String -Path 'tools\smb4mm_api.py' -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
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

foreach ($sv in 'tools\smb4logo_app.py', 'tools\smb4texture_app.py', 'tools\smb4sound_api.py') {
    $v = (Select-String -Path $sv -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
    if ($v -ne $ver) { throw "$sv is version $v, the mod manager is $ver" }
}

$extra = @()
if (Test-Path ext\vgmstream\bin\vgmstream-cli.exe) {
    $extra += @('--add-data', "$root\ext\vgmstream\bin;vgmstream")
} else {
    Write-Warning "ext\vgmstream\bin not found: the exe will need vgmstream next to it for sound edit steps"
}
# the pages (tools\ui) + pywebview (and pythonnet, which it drives WebView2 through); the Texture Tool's panel maps;
# the tool windows are imported by name (MmApi.open_tool), so PyInstaller is told about them
$extra += @('--add-data', "$root\tools\ui;ui", '--hidden-import', 'smb4mm_api', '--hidden-import', 'smb4mm_gui',
            '--collect-all', 'webview', '--collect-all', 'clr_loader', '--hidden-import', 'clr',
            '--add-data', "$root\tools\smb4\texmaps;smb4/texmaps",
            '--hidden-import', 'smb4texture_app', '--hidden-import', 'smb4texture_api', '--hidden-import', 'smb4assets',
            '--hidden-import', 'smb4logo_app', '--hidden-import', 'smb4logo_api',
            '--hidden-import', 'smb4sound_app', '--hidden-import', 'smb4sound_api',
            '--add-data', "$root\tools\smb4\soundnames.json;smb4")

python -m PyInstaller --noconfirm --clean --onefile --windowed --name $exe `
    --icon "$root\build\smb4mm.ico" --version-file "$root\build\version_info.txt" `
    --paths tools `
    --collect-submodules smb4 `
    --hidden-import smb4paths --hidden-import mtarchive --hidden-import mtpatch --hidden-import phyretex `
    --hidden-import phyrephys --hidden-import wwpatch --hidden-import wwbank --hidden-import PIL.ImageTk `
    --exclude-module matplotlib --exclude-module scipy --exclude-module pandas `
    --exclude-module smb4.stainfind --exclude-module capstone `
    --distpath dist --workpath build\pyinstaller --specpath build `
    @extra $script
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Get-Item "dist\$exe.exe" | Select-Object Name, Length, @{n = 'Version'; e = { $_.VersionInfo.FileVersion } }
if (-not $Zip) { return }
$stage = Join-Path $root 'build\bundle'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $stage | Out-Null
Copy-Item "dist\$exe.exe" $stage
@"
SMB4 Mod Tools $ver
=================
One program: SMB4ModManager.exe

  Mod Manager      turn mods on and off (Apply changes, Restore originals)
  Make a Texture Pack...  opens the Texture Tool: stadium art or player equipment looks
  Make a Logo...          opens the Logo Tool: your PNG logos as logo-editor pieces

Close the game before you click Apply changes. Texture packs and logos only change looks, so they are fine for
online play; the mod manager's top bar says when everything installed is.

Windows may say "Windows protected your PC" because the program is not signed: More info, then Run anyway.
Not affiliated with EA or Metalhead Software. MIT licence. Guides: the project's repository.
"@ | Set-Content -Encoding utf8 (Join-Path $stage 'README.txt')
$zipFile = Join-Path $root "dist\SMB4ModTools-$ver.zip"
if (Test-Path $zipFile) { Remove-Item $zipFile }
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zipFile
Get-Item $zipFile | Select-Object Name, Length
