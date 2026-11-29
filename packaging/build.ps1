# Builds the Windows app and (when Inno Setup is installed) the installer.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#
# Output:
#   dist\Transcripto\Transcripto.exe          portable app folder
#   dist\Transcripto-<version>-portable.zip   zipped portable build
#   dist\Transcripto-<version>-Setup.exe      installer (needs Inno Setup 6)
param(
    [string]$Python = ""
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $Python) {
    $venv = Join-Path $root '.venv\Scripts\python.exe'
    $Python = if (Test-Path $venv) { $venv } else { 'python' }
}

$version = & $Python -c "import transcripto; print(transcripto.__version__)"
if ($LASTEXITCODE -ne 0 -or -not $version) { throw 'Could not read transcripto.__version__' }
Write-Host "Building Transcripto $version"

# Windows file-version resource (shown in the exe's Properties > Details).
$parts = ($version -split '[^0-9]+' | Where-Object { $_ -ne '' } | Select-Object -First 3)
while ($parts.Count -lt 3) { $parts += '0' }
$tuple = ($parts + '0') -join ', '
New-Item -ItemType Directory -Force build | Out-Null
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Transcripto contributors'),
      StringStruct('FileDescription', 'Transcripto meeting recorder'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', 'Transcripto'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'Transcripto.exe'),
      StringStruct('ProductName', 'Transcripto'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Encoding utf8 build\version_info.txt

& $Python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\transcripto.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

$zip = "dist\Transcripto-$version-portable.zip"
if (Test-Path $zip) { Remove-Item $zip }
# Compress-Archive trips over files held open by antivirus scans; the .NET API reads them shared.
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory((Resolve-Path dist\Transcripto), (Join-Path $root $zip),
    [IO.Compression.CompressionLevel]::Optimal, $true)
Write-Host "Portable build: $zip"

$iscc = @(
    (Get-Command iscc.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if ($iscc) {
    & $iscc "/DAppVersion=$version" packaging\installer.iss
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed' }
    Write-Host "Installer: dist\Transcripto-$version-Setup.exe"
} else {
    Write-Warning 'Inno Setup 6 not found - skipped the installer. Get it from https://jrsoftware.org/isinfo.php'
}
