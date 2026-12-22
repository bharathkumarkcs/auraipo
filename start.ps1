# AURA-IPO one-command start for Windows. Run: .\start.bat   (or: powershell -ExecutionPolicy Bypass -File start.ps1)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Find-Python {
    foreach ($cmd in @(@("py", "-3.12"), @("python3.12"), @("python"))) {
        try {
            $exe = $cmd[0]; $pyArgs = @(); if ($cmd.Count -gt 1) { $pyArgs = $cmd[1..($cmd.Count - 1)] }
            $ver = & $exe @pyArgs -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($ver -eq "3.12") { return ,$cmd }
        } catch { }
    }
    return $null
}

$Venv = Join-Path $Root ".venv"
$Py = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $Py)) {
    $found = Find-Python
    if ($null -eq $found) { Write-Host "Python 3.12 is required. Install it from https://www.python.org/downloads/ and run start.bat again." -ForegroundColor Red; exit 1 }
    Write-Host "Creating a virtual environment in .venv ..."
    $exe = $found[0]; $pyArgs = @(); if ($found.Count -gt 1) { $pyArgs = $found[1..($found.Count - 1)] }
    & $exe @pyArgs -m venv $Venv
}
$Marker = Join-Path $Venv ".aura-installed"
if (-not (Test-Path $Marker)) {
    Write-Host "Installing dependencies (first run only, a few minutes) ..."
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -r backend\requirements.lock
    & $Py -m pip install -e backend --no-deps
    New-Item -ItemType File -Path $Marker | Out-Null
}

if (-not (Test-Path (Join-Path $Root "web\out\index.html"))) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "Building the web app ..."
        Push-Location web; npm ci; npm run build; Pop-Location
    } else { Write-Host "web\out is missing and Node.js is not installed; the API will run without the screens." -ForegroundColor Yellow }
}

$DataRoot = Join-Path $Root ".local_data"
New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "db") | Out-Null
if (-not $env:AURA_DATA_ROOT) { $env:AURA_DATA_ROOT = $DataRoot }
if (-not $env:AURA_OPEN_DESK) { $env:AURA_OPEN_DESK = "true" }
if (-not $env:AURA_DEMO_PASSWORD) { $env:AURA_DEMO_PASSWORD = "aura-demo-2026" }
$env:PYTHONIOENCODING = "utf-8"

Write-Host "Preparing the database ..."
Push-Location backend; & $Py -m alembic upgrade head; Pop-Location

$Port = if ($env:PORT) { $env:PORT } else { "8000" }
Write-Host ""
Write-Host "AURA-IPO is starting. Open http://127.0.0.1:$Port in your browser. Press Ctrl+C to stop." -ForegroundColor Green
& $Py run.py
