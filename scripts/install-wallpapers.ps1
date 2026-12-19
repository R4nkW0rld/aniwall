#requires -Version 5.1
<#
.SYNOPSIS
Install all wallpapers from a folder system-wide on Windows.

.DESCRIPTION
Uses the repository's installer CLI, requests administrator elevation through
the Windows UAC prompt when needed, and bootstraps Pillow in a helper
environment only if Python does not already have it.

.PARAMETER Source
Wallpaper folder to install. Defaults to this repository folder.

.PARAMETER DryRun
Show what would happen without writing files.

.PARAMETER NoRegister
Copy wallpapers without creating the app-owned slideshow .theme.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\scripts\install-wallpapers.ps1
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Source = "",
    [switch]$DryRun,
    [switch]$NoRegister
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if ([string]::IsNullOrWhiteSpace($Source)) {
    $Source = $Root
}
if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
    Write-Error "Wallpaper source folder not found: $Source"
    exit 2
}
$Source = (Resolve-Path -LiteralPath $Source).Path
if ($Source.Length -gt 3 -and $Source.EndsWith("\")) {
    $Source = $Source.TrimEnd("\")
}

function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-IsAdministrator)) {
    # Re-launch through UAC so system-wide files and the manifest can be saved.
    $argumentLine = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -Source "{1}"' -f $PSCommandPath, $Source
    if ($DryRun) { $argumentLine += ' -DryRun' }
    if ($NoRegister) { $argumentLine += ' -NoRegister' }
    try {
        $elevated = Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $argumentLine -Wait -PassThru
        exit $elevated.ExitCode
    } catch {
        Write-Error "Administrator elevation was cancelled or failed. No changes were made."
        exit 1
    }
}

$PythonExe = $null
$PythonArgs = @()
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $candidate = (Get-Command py.exe).Source
    & $candidate -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $PythonExe = $candidate
        $PythonArgs = @("-3")
    }
}
if (-not $PythonExe -and (Get-Command python.exe -ErrorAction SilentlyContinue)) {
    $candidate = (Get-Command python.exe).Source
    & $candidate -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $PythonExe = $candidate
        $PythonArgs = @()
    }
}
if (-not $PythonExe) {
    Write-Error "Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/ and enable 'Add python.exe to PATH'."
    exit 2
}

& $PythonExe @PythonArgs -c "import PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    $Venv = Join-Path $env:LOCALAPPDATA "UniversalWallpaperInstaller\cli-venv"
    $VenvPython = Join-Path $Venv "Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $VenvPython)) {
        Write-Host "Pillow not found; creating a helper environment in $Venv ..."
        & $PythonExe @PythonArgs -m venv $Venv
        if ($LASTEXITCODE -ne 0) {
            Write-Error "Could not create the Python helper environment."
            exit 2
        }
        & $VenvPython -m pip install --disable-pip-version-check --quiet "Pillow>=10"
        if ($LASTEXITCODE -ne 0) {
            Write-Error "Could not install Pillow into the helper environment."
            exit 2
        }
    }
    $PythonExe = $VenvPython
    $PythonArgs = @()
}

$env:PYTHONPATH = Join-Path $Root "src"
$installArgs = @("-m", "universal_wallpaper_installer", "install", $Source, "--all")
if ($DryRun) { $installArgs += "--dry-run" }
if ($NoRegister) { $installArgs += "--no-register" }
& $PythonExe @PythonArgs @installArgs
exit $LASTEXITCODE
