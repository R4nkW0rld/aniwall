#requires -Version 5.1
<#
.SYNOPSIS
Build the Windows one-folder bundle, zip archive, and optional Inno Setup installer.
Requires Python 3.10+ and PyInstaller. Inno Setup (ISCC.exe) is optional.
#>
param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

$Version = python -c "import sys; sys.path.insert(0,'src'); from universal_wallpaper_installer.config import VERSION; print(VERSION)"
if (-not $Version) { $Version = "1.0.0" }

python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean `
    --distpath dist\windows --workpath build\pyinstaller-windows `
    packaging\universal-wallpaper-installer.spec

$Bundle = Join-Path $Root "dist\windows\universal-wallpaper-installer"
if (-not (Test-Path (Join-Path $Bundle "universal-wallpaper-installer.exe"))) {
    throw "PyInstaller output missing: $Bundle\universal-wallpaper-installer.exe"
}

$Zip = Join-Path $Root "dist\universal-wallpaper-installer-$Version-windows-x64.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path $Bundle -DestinationPath $Zip -CompressionLevel Optimal
Write-Host "Built $Zip"

$Iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $Iscc) {
    $Candidate = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if (Test-Path $Candidate) { $Iscc = Get-Item $Candidate }
}
if ($Iscc -and -not $SkipInstaller) {
    & $Iscc.FullName "/DAppVersion=$Version" (Join-Path $Root "packaging\windows\installer.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed with exit code $LASTEXITCODE" }
    Write-Host "Built Windows installer in dist\installer"
} else {
    Write-Host "Inno Setup not found (or -SkipInstaller); installer .exe was not built."
}
