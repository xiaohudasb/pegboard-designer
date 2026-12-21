# pegboard-designer installer for Agent Skills clients (Windows)
# Default target: Claude Code user skills directory.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Dest "C:\path\to\skills\pegboard-designer"
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDeps

param(
    [string]$Dest = (Join-Path $env:USERPROFILE ".claude\skills\pegboard-designer"),
    [switch]$InstallDeps
)

$ErrorActionPreference = "Stop"

$Dest = $Dest.TrimEnd('\', '/')
$skillSrc = $PSScriptRoot

if (-not (Test-Path (Join-Path $skillSrc "SKILL.md"))) {
    throw "Cannot find SKILL.md next to install.ps1."
}
if ((Split-Path -Leaf $Dest) -ne "pegboard-designer") {
    throw "Destination folder must be named 'pegboard-designer' (it must match the skill name). Got: $Dest"
}

New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item -Force (Join-Path $skillSrc "SKILL.md") $Dest
Copy-Item -Force (Join-Path $skillSrc "README.md") $Dest
Copy-Item -Force (Join-Path $skillSrc "requirements.txt") $Dest
Copy-Item -Force (Join-Path $skillSrc "LICENSE") $Dest

$scriptsTarget = Join-Path $Dest "scripts"
if (Test-Path $scriptsTarget) { Remove-Item -Recurse -Force $scriptsTarget }
New-Item -ItemType Directory -Force -Path $scriptsTarget | Out-Null
Copy-Item -Force (Join-Path $skillSrc "scripts\*.py") $scriptsTarget

foreach ($dir in @("references", "examples", "assets")) {
    $target = Join-Path $Dest $dir
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    Copy-Item -Recurse -Force (Join-Path $skillSrc $dir) $target
}

Write-Host "Installed to: $Dest" -ForegroundColor Green

# --- Python dependency check ---
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Warning "Python not found in PATH. Install Python 3.9+ first."
    exit 0
}

Write-Host "Found: $(& python --version 2>&1)"
$missing = @()
foreach ($mod in @("manifold3d", "trimesh", "numpy", "cv2")) {
    & python -c "import $mod" 2>$null
    if ($LASTEXITCODE -ne 0) { $missing += $mod }
}

if ($missing.Count -gt 0) {
    Write-Host "Missing Python modules: $($missing -join ', ')" -ForegroundColor Yellow
    if ($InstallDeps) {
        Write-Host "Installing dependencies from requirements.txt ..."
        & python -m pip install -r (Join-Path $skillSrc "requirements.txt")
        if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
    } else {
        Write-Host "Run: python -m pip install -r `"$Dest\requirements.txt`""
        Write-Host "Or re-run this installer with -InstallDeps"
    }
} else {
    Write-Host "Python dependencies: OK"
}

Write-Host ""
Write-Host "Done. Restart your agent client (for Claude Code, reopen the session), then ask for a pegboard part." -ForegroundColor Green
Write-Host "Quick check: python `"$Dest\scripts\pegboard.py`" list"