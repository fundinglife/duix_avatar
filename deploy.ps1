# deploy.ps1 — Duix.Avatar deployment
# Usage: .\deploy.ps1 [-Pull]
param([switch]$Pull)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ROOT = $PSScriptRoot
$dataRoot = "D:\duix_avatar_data"

function Log($msg) { Write-Host "$(Get-Date -Format 'HH:mm:ss')  $msg" -ForegroundColor Cyan }
function Ok($msg)  { Write-Host "$(Get-Date -Format 'HH:mm:ss')  OK: $msg" -ForegroundColor Green }
function Err($msg) { Write-Host "$(Get-Date -Format 'HH:mm:ss')  ERROR: $msg" -ForegroundColor Red; exit 1 }

Log "=== DUIX.AVATAR DEPLOY ==="

# Preflight
Log "Checking Docker..."
try { docker info | Out-Null } catch { Err "Docker Desktop not running. Start it first." }
Ok "Docker running"

Log "Checking NVIDIA GPU..."
try { $gpu = nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>&1 } catch { Err "nvidia-smi failed." }
Ok "GPU: $gpu"

# Data directories on D:
Log "Creating data directories on D:..."
foreach ($d in @("$dataRoot\voice\data\origin_audio", "$dataRoot\face2face\temp")) {
    New-Item -ItemType Directory -Path $d -Force | Out-Null
}
Ok "Data directories ready."

# Pull images
Set-Location $ROOT
if ($Pull) {
    Log "Pulling Docker images (~70GB on first run, may take 30-60 min)..."
    docker compose pull
    Ok "Images pulled."
} else {
    Log "Skipping image pull (use -Pull to pull/update images)."
}

# Start stack
Log "Starting stack..."
$ErrorActionPreference = "Continue"
docker compose up -d
$ErrorActionPreference = "Stop"
Ok "Stack started."

Start-Sleep -Seconds 10

# Verify
Log "Verifying containers..."
$allUp = $true
foreach ($c in @("duix-avatar-tts", "duix-avatar-asr", "duix-avatar-gen-video")) {
    $state = docker inspect --format '{{.State.Status}}' $c 2>$null
    if ($state -eq "running") {
        Ok "$c running"
    } else {
        Write-Host "$(Get-Date -Format 'HH:mm:ss')  WARN: $c state=$state" -ForegroundColor Yellow
        $allUp = $false
    }
}

# Download Electron client
Log "Fetching latest Electron client from GitHub releases..."
$clientDir = "$ROOT\client"
New-Item -ItemType Directory -Path $clientDir -Force | Out-Null
try {
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/duixcom/Duix-Avatar/releases/latest" -Headers @{ "User-Agent" = "duix-deploy" }
    $asset   = $release.assets | Where-Object { $_.name -match "(?i)^Duix\.Avatar-.*-setup\.exe$" -and $_.name -notmatch "(?i)lite" } | Select-Object -First 1
    if ($asset) {
        $outPath = "$clientDir\$($asset.name)"
        if (-not (Test-Path $outPath)) {
            Log "Downloading $($asset.name) ($([math]::Round($asset.size/1MB,1)) MB)..."
            Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $outPath -UseBasicParsing
        }
        Ok "Client installer ready: $outPath"
    } else {
        Write-Host "$(Get-Date -Format 'HH:mm:ss')  WARN: No setup.exe found. Download from https://github.com/duixcom/Duix-Avatar/releases/latest" -ForegroundColor Yellow
    }
} catch {
    Write-Host "$(Get-Date -Format 'HH:mm:ss')  WARN: Could not fetch release - $_" -ForegroundColor Yellow
}

# Summary
Write-Host ""
Write-Host "=== DEPLOYMENT COMPLETE ===" -ForegroundColor Green
Write-Host "  TTS  (fish-speech): http://localhost:18180"
Write-Host "  ASR  (fun-asr):     ws://localhost:10095"
Write-Host "  Video gen:          http://localhost:8383"
Write-Host "  Data: D:\duix_avatar_data"
if (-not $allUp) {
    Write-Host "  NOTE: Some containers still starting. Check: docker compose ps" -ForegroundColor Yellow
}
Write-Host "  Next: run installer from .\client"
Write-Host ""
