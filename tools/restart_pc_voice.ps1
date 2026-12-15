# One-command restart for the PC voice stack (run in a normal terminal, no admin).
# Steps:
#   1) if Clash (7897) or HA (8123) is down -> run tools\boot_ha.ps1 first
#   2) stop the PC voice supervisor
#   3) recreate the whisper container if the compose config/prompt changed
#   4) start the supervisor and run tools\voice_check.py (includes lights/Clash check)
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\restart_pc_voice.ps1
#   powershell -ExecutionPolicy Bypass -File tools\restart_pc_voice.ps1 -SkipWhisper
# ASCII only (Windows PowerShell 5.1).
param(
    [switch]$SkipWhisper
)

$ErrorActionPreference = 'Continue'
$Repo = Split-Path -Parent $PSScriptRoot

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }

function Test-TcpPort([int]$port) {
    $client = New-Object Net.Sockets.TcpClient
    try {
        return $client.ConnectAsync('127.0.0.1', $port).Wait(500)
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

Set-Location -LiteralPath $Repo

if (-not (Test-TcpPort 7897) -or -not (Test-TcpPort 8123)) {
    Say 'Clash or HA is not up; running boot_ha.ps1 first ...'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'boot_ha.ps1')
    if (-not (Test-TcpPort 8123)) {
        Say 'Home Assistant is still unreachable; see logs\boot.log and run boot_ha.ps1 manually.'
        exit 1
    }
}

Say 'stopping PC voice supervisor ...'
& py (Join-Path $PSScriptRoot 'pc_voice_supervisor.py') --stop
if ($LASTEXITCODE -ne 0) { Say ('warning: supervisor stop returned ' + $LASTEXITCODE) }

if (-not $SkipWhisper) {
    $docker = Get-Command docker -ErrorAction SilentlyContinue
    if ($docker) {
        Say 'updating whisper container (recreated only if compose config changed) ...'
        & docker compose up -d whisper
        if ($LASTEXITCODE -ne 0) { Say 'warning: docker compose up -d whisper failed; check Docker and Clash' }
    } else {
        Say 'warning: docker CLI not found; whisper container was not updated'
    }
}

Say 'starting PC voice supervisor ...'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install_pc_voice_autostart.ps1') -StartNow
if ($LASTEXITCODE -ne 0) { Say ('warning: start script returned ' + $LASTEXITCODE) }

Say 'running voice self-check ...'
& py (Join-Path $PSScriptRoot 'voice_check.py')
exit $LASTEXITCODE
