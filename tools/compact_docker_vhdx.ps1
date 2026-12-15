# Compact Docker Desktop's WSL data disk (docker_data.vhdx) after stopping Docker.
# Must run ELEVATED (Optimize-VHD needs admin). ASCII only (PS 5.1).
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\compact_docker_vhdx.ps1
# Stops the compose stack, Docker Desktop and WSL, compacts the vhdx, prints
# before/after, and leaves Docker stopped. Restart with tools\boot_ha.ps1.
# Measured 2026-12-14: 9.01 -> 9.00 GB on this machine; the rest is real data (SKILLS S30).
param()

$ErrorActionPreference = 'Continue'
$Repo = Split-Path -Parent $PSScriptRoot
$Vhdx = Join-Path $env:LOCALAPPDATA 'Docker\wsl\disk\docker_data.vhdx'
$Wsl = 'C:\Program Files\WSL\wsl.exe'
if (-not (Test-Path -LiteralPath $Wsl)) { $Wsl = 'wsl.exe' }

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Say 'ERROR: run this from an elevated PowerShell (Run as administrator).'
    exit 1
}
if (-not (Test-Path -LiteralPath $Vhdx)) {
    Say ('ERROR: missing ' + $Vhdx)
    exit 1
}
if (-not (Get-Command Optimize-VHD -ErrorAction SilentlyContinue)) {
    Say 'ERROR: Hyper-V PowerShell module (Optimize-VHD) not available.'
    exit 1
}

$before = (Get-Item -LiteralPath $Vhdx).Length
Say ('before: {0:N2} GB  {1}' -f ($before / 1GB), $Vhdx)

# Stop the stack cleanly first (Home Assistant gets SIGTERM, recorder closes).
if (Get-Command docker -ErrorAction SilentlyContinue) {
    if (Test-Path (Join-Path $Repo 'docker-compose.yml')) {
        Say 'docker compose stop ...'
        Push-Location $Repo
        & docker compose stop
        Pop-Location
    }
    Say 'docker desktop stop ...'
    & docker desktop stop
    if ($LASTEXITCODE -ne 0) {
        Say 'WARNING: "docker desktop stop" failed; quit Docker Desktop from the tray before compacting.'
    }
} else {
    Say 'WARNING: docker CLI not found; quit Docker Desktop from the tray before compacting.'
}

Say 'wsl --shutdown ...'
& $Wsl --shutdown
Start-Sleep -Seconds 5

Say 'Optimize-VHD -Mode Full ...'
try {
    Optimize-VHD -Path $Vhdx -Mode Full -ErrorAction Stop
} catch {
    Say ('first attempt failed: ' + $_.Exception.Message)
    Say 'retrying once after 5s ...'
    Start-Sleep -Seconds 5
    try {
        Optimize-VHD -Path $Vhdx -Mode Full -ErrorAction Stop
    } catch {
        Say ('ERROR: Optimize-VHD failed: ' + $_.Exception.Message)
        Say 'Docker is stopped now. Close Docker Desktop from the tray, run "wsl --shutdown", then retry.'
        exit 1
    }
}

$after = (Get-Item -LiteralPath $Vhdx).Length
Say ('after:  {0:N2} GB  (reclaimed {1:N2} GB)' -f ($after / 1GB), (($before - $after) / 1GB))
Say 'Docker is stopped. Restart it from a NORMAL terminal:'
Say '  powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1'
