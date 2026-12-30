# Build the single-file Windows GUI executable.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$res = (Resolve-Path "resources").Path
$ico = (Resolve-Path "assets\app.ico").Path
$ver = (Resolve-Path "version_info.txt").Path
$dist = Join-Path (Split-Path $PSScriptRoot -Parent) "release"
New-Item -ItemType Directory -Force -Path $dist | Out-Null

# PyInstaller writes its progress log to stderr; do not let Windows PowerShell
# turn those informational lines into terminating NativeCommandError records.
$previous = $ErrorActionPreference
$ErrorActionPreference = "Continue"
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name VitaPKGDecryptor --icon "$ico" --version-file "$ver" `
  --add-data "$res;resources" --hidden-import app.selftest `
  --distpath "$dist" --workpath build --specpath build main.py 2>&1 | ForEach-Object { "$_" }
$buildExit = $LASTEXITCODE
$ErrorActionPreference = $previous
if ($buildExit -ne 0) { throw "PyInstaller build failed (exit $buildExit)" }

Copy-Item "README.md" (Join-Path $dist "README.md") -Force
Copy-Item "THIRD_PARTY_NOTICES.md" (Join-Path $dist "THIRD_PARTY_NOTICES.md") -Force
Copy-Item "LICENSE" (Join-Path $dist "LICENSE") -Force
Write-Host "Built:" (Join-Path $dist "VitaPKGDecryptor.exe")
