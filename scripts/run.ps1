<#
    One-command K:-isolated launch script for SYNE (Windows / PowerShell).

    - Uses K:\AI-Engineering\Environments\Signary-Python313 (or another K:-resident Python env)
    - Keeps TEMP, TMP, and caches strictly on K:
    - Rebuilds frontend/ -> backend/frontend_dist if missing or when -Rebuild is passed
    - Starts SYNE local server serving both the built workspace (/app?demo=1) and /api/v1/*

    Usage:  .\scripts\run.ps1            (default port 8000)
            .\scripts\run.ps1 -Port 8100
            .\scripts\run.ps1 -Rebuild   (rebuild frontend dist before launch)
            .\scripts\run.ps1 -Open      (launch browser directly into SYNE Workspace)
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$Rebuild,
    [switch]$SkipInstall,
    [switch]$Open
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:TEMP = 'K:\AI-Engineering\Temp'
$env:TMP = 'K:\AI-Engineering\Temp'
$env:PIP_CACHE_DIR = 'K:\AI-Engineering\Cache\pip'
$env:PYTHONPYCACHEPREFIX = 'K:\AI-Engineering\Cache\pycache'
$env:TF_ENABLE_ONEDNN_OPTS = '0'
$env:GLOG_minloglevel = '2'
if (-not (Test-Path $env:TEMP)) { New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null }

$kPython = 'K:\AI-Engineering\Environments\Signary-Python313\Scripts\python.exe'
$localVenvPython = Join-Path $root '.venv\Scripts\python.exe'

function Write-Step($message) { Write-Host "==> $message" -ForegroundColor Cyan }

if (Test-Path $kPython) {
    $python = $kPython
} elseif ((Test-Path $localVenvPython) -and ((& $localVenvPython -c "import sys; print(sys.base_prefix)" 2>$null) -notmatch '^[Cc]:')) {
    $python = $localVenvPython
} else {
    throw "No K:-resident Python environment found (checked $kPython). See docs/LAUNCH_GUIDE.md."
}

$ErrorActionPreference = 'Continue'
$pyBase = (& $python -c "import sys; print(sys.base_prefix)" 2>$null | Out-String).Trim()
$ErrorActionPreference = 'Stop'
if ($pyBase -match '^[Cc]:') {
    throw "Refusing to run Python with C:-resident base runtime ($pyBase). Use K:\AI-Engineering\Environments\Signary-Python313."
}

if (-not $SkipInstall) {
    Write-Step "Verifying SYNE backend dependencies on K: ($python)"
    $ErrorActionPreference = 'Continue'
    & $python -c "import importlib.util, sys; mods=('fastapi','uvicorn','mediapipe','pydantic'); missing=[m for m in mods if importlib.util.find_spec(m) is None]; sys.exit(1 if missing else 0)" 2>$null
    $depsExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($depsExit -ne 0) {
        Write-Step 'Installing backend dependencies'
        $ErrorActionPreference = 'Continue'
        & $python -m pip install --disable-pip-version-check -q -r (Join-Path $root 'backend\requirements.txt')
        $pipExit = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($pipExit -ne 0) { throw "Failed to install backend dependencies (exit $pipExit)." }
    }
}

$dist = Join-Path $root 'backend\frontend_dist\index.html'
$frontend = Join-Path $root 'frontend'
if ($Rebuild -or -not (Test-Path $dist)) {
    if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
        Write-Step 'Installing frontend dependencies'
        Push-Location $frontend
        $ErrorActionPreference = 'Continue'; npm install --no-audit --no-fund; $npmExit = $LASTEXITCODE; $ErrorActionPreference = 'Stop'
        Pop-Location
        if ($npmExit -ne 0) { throw "npm install failed with exit $npmExit." }
    }
    Write-Step 'Building SYNE production web workspace'
    Push-Location $frontend
    $ErrorActionPreference = 'Continue'; npm run build; $buildExit = $LASTEXITCODE; $ErrorActionPreference = 'Stop'
    Pop-Location
    if ($buildExit -ne 0 -or -not (Test-Path $dist)) { throw 'Frontend build did not produce backend/frontend_dist/index.html' }
} else {
    Write-Step 'Using verified SYNE frontend bundle (pass -Rebuild to refresh)'
}

if (-not (Test-Path (Join-Path $root 'backend\models\mediapipe\hand_landmarker.task'))) {
    Write-Warning 'hand_landmarker.task is missing in backend/models/mediapipe; server-side detection may fail.'
}

$busyPort = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busyPort) {
    throw "Port $Port is already in use by PID $($busyPort.OwningProcess). Stop that process or pass a free port (e.g. .\scripts\run.ps1 -Port 8088)."
}

$workspaceUrl = "http://127.0.0.1:$Port/app?demo=1"
$overviewUrl = "http://127.0.0.1:$Port/"
$healthUrl = "http://127.0.0.1:$Port/api/v1/health"
Write-Step "Starting SYNE Workspace: $workspaceUrl"
Write-Host "    Overview Showcase : $overviewUrl" -ForegroundColor Gray
Write-Host "    Offline Local AI  : Enabled (MediaPipe WASM + On-Device Rules & Shortcuts)" -ForegroundColor Gray

if ($Open) {
    Write-Host "    Browser Launch    : Waiting for local server readiness..." -ForegroundColor Gray
    Start-Job -ScriptBlock {
        param($CheckUrl, $TargetUrl)
        $deadline = (Get-Date).AddSeconds(60)
        while ((Get-Date) -lt $deadline) {
            try {
                $resp = Invoke-WebRequest -Uri $CheckUrl -UseBasicParsing -TimeoutSec 2
                if ($resp.StatusCode -eq 200) {
                    Start-Process $TargetUrl | Out-Null
                    return
                }
            } catch {
                Start-Sleep -Milliseconds 500
            }
        }
        Start-Process $TargetUrl | Out-Null
    } -ArgumentList $healthUrl, $workspaceUrl | Out-Null
}

Push-Location (Join-Path $root 'backend')
try {
    # PowerShell 5.1 treats C++/mediapipe stderr log banners as NativeCommandError under 'Stop'.
    $ErrorActionPreference = 'Continue'
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
    $uvExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($uvExit -ne 0) { throw "SYNE backend exited with code $uvExit." }
} finally {
    Pop-Location
}
