# AURA-IPO local setup script (Windows PowerShell)
# Ensures all virtual environments, caches, models, DB, and temp files live on D:.
param(
    [switch]$SkipWeb,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$DataRoot = "D:\aura-ipo-data"

Write-Host "Setting up AURA-IPO on D: ($RepoRoot, data at $DataRoot)..."

# 1. Create D:\aura-ipo-data directories
$Dirs = @(
    "$DataRoot\artifacts",
    "$DataRoot\cache",
    "$DataRoot\cache\pip",
    "$DataRoot\cache\npm",
    "$DataRoot\cache\hf",
    "$DataRoot\db",
    "$DataRoot\models",
    "$DataRoot\tmp"
)
foreach ($d in $Dirs) {
    if (-not (Test-Path $d)) {
        New-Item -ItemType Directory -Force -Path $d | Out-Null
    }
}

# 2. Export D: environment variables for this session
$env:ARTIFACT_DIR = "$DataRoot\artifacts"
$env:DATABASE_URL = "sqlite:///D:/aura-ipo-data/db/aura_ipo.db"
$env:OLLAMA_MODELS = "$DataRoot\models"
$env:HF_HOME = "$DataRoot\cache\hf"
$env:MODEL_CACHE_DIR = "$DataRoot\cache"
$env:PIP_CACHE_DIR = "$DataRoot\cache\pip"
$env:npm_config_cache = "$DataRoot\cache\npm"
$env:TEMP = "$DataRoot\tmp"
$env:TMP = "$DataRoot\tmp"

# 3. Copy .env.example -> .env if missing
$EnvFile = Join-Path $RepoRoot ".env"
$EnvExample = Join-Path $RepoRoot ".env.example"
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Created .env from .env.example"
}

# 4. Configure git hooks
Push-Location $RepoRoot
try {
    git config core.hooksPath .githooks
    Write-Host "Configured git core.hooksPath = .githooks"

    # 5. Create Python 3.12 venv at D:\aura-ipo\.venv
    $VenvDir = Join-Path $RepoRoot ".venv"
    $VenvPython = Join-Path $VenvDir "Scripts\python.exe"
    if (-not (Test-Path $VenvPython)) {
        Write-Host "Creating Python 3.12 virtual environment at $VenvDir..."
        python -m venv $VenvDir
    }

    if (-not $SkipInstall) {
        Write-Host "Installing Python dependencies from backend/requirements.lock..."
        & $VenvPython -m pip install --upgrade pip
        & $VenvPython -m pip install -r (Join-Path $RepoRoot "backend\requirements.lock")
    }

    # 6. Install web dependencies
    if (-not $SkipWeb -and -not $SkipInstall) {
        $WebDir = Join-Path $RepoRoot "web"
        if (Test-Path (Join-Path $WebDir "package.json")) {
            Write-Host "Installing web dependencies with npm_config_cache=$env:npm_config_cache..."
            Push-Location $WebDir
            try {
                if (Test-Path "package-lock.json") {
                    npm ci
                } else {
                    npm install
                }
            } finally {
                Pop-Location
            }
        }
    }
} finally {
    Pop-Location
}

Write-Host "Setup complete. Activate venv with: .\.venv\Scripts\Activate.ps1"
