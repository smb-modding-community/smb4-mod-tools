# Build a one-file exe (no console, no Python needed) with PyInstaller.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File tools\build_exe.ps1 [-App mm|logo]
#   -App mm (default): dist\SMB4ModManager.exe from tools\smb4mm_gui.py
#   -App logo:         dist\SMB4LogoTool.exe  from tools\smb4logo_app.py
# Icon and version info are generated into build\ (tools\smb4\icon.py, VERSION in the app's script).
# vgmstream (ext\vgmstream\bin, for sound edit steps) is bundled into the mod manager when present; its COPYING goes in with it.
param([ValidateSet('mm', 'logo')][string]$App = 'mm')
$ErrorActionPreference = 'Stop'
if ($App -eq 'logo') {
    $script = 'tools\smb4logo_app.py'; $exe = 'SMB4LogoTool'; $prod = 'SMB4 Logo Tool'
} else {
    $script = 'tools\smb4mm_gui.py'; $exe = 'SMB4ModManager'; $prod = 'SMB4 Mod Manager'
}
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force build | Out-Null

python -I tools\smb4\icon.py build\smb4mm.ico
if ($LASTEXITCODE -ne 0) { throw "icon failed" }

$ver = (Select-String -Path $script -Pattern '^VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
$v4 = (($ver.Split('.') + @('0', '0', '0', '0'))[0..3]) -join ', '
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($v4), prodvers=($v4), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '$prod (offline play only)'),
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
    }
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
