# After the reboot: launch Docker Desktop, wait for the engine, then bring Home Assistant up.
# ASCII only (Windows PowerShell 5.1 mis-reads BOM-less UTF-8 and truncates string literals).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1
#   powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1 -Bridge COM5   # also start the route-S UART bridge
#   powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1 -NoBridge      # HA only (default)
param(
    [string]$Bridge = '',
    [switch]$NoBridge
)

$ErrorActionPreference = 'Continue'
$Repo = 'D:\projects\smarthome'
$Docker = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'
$Desktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }

function Start-VoiceBridge($port) {
    # Route S only: SNR991X UART -> HA REST. Needs HA_TOKEN in the environment.
    if ($NoBridge -or [string]::IsNullOrWhiteSpace($port)) { return }
    if (-not $env:HA_TOKEN) {
        Say 'HA_TOKEN is not set, bridge skipped. Run: setx HA_TOKEN "<long-lived token>" then log on again.'
        return
    }
    $bridgeDir = Join-Path $Repo 'services\voice-bridge'
    $logDir = Join-Path $Repo 'logs'
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
    Say ('starting voice bridge on ' + $port)
    $bridgeArgs = @('bridge.py', '--port', $port)
    Start-Process -FilePath 'py' -ArgumentList $bridgeArgs -WorkingDirectory $bridgeDir `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'voice-bridge.out.log') `
        -RedirectStandardError (Join-Path $logDir 'voice-bridge.err.log')
    Say ('bridge log: ' + (Join-Path $logDir 'voice-bridge.out.log'))
}

# 1) WSL2 engine (Docker Desktop needs it; enabling the optional feature alone is not enough)
# Never call "wsl.exe --version" before the engine exists: the inbox stub blocks on an
# interactive "Press any key to install" prompt for 60s and pollutes the log with UTF-16 noise.
Say 'checking WSL2 engine'
$wslExe = 'C:\Program Files\WSL\wsl.exe'
$wslPkg = Get-AppxPackage -Name '*WindowsSubsystemForLinux*' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $wslPkg -and -not (Test-Path $wslExe)) {
    Say 'WSL2 engine is NOT installed, Docker Desktop cannot start.'
    Say 'Fix once, elevated:  powershell -ExecutionPolicy Bypass -File tools\update_wsl.ps1'
    exit 1
}
if ($wslPkg) { Say ('WSL package: ' + $wslPkg.Name + ' ' + $wslPkg.Version) }
if (Test-Path $wslExe) { Say ('wsl.exe: ' + $wslExe) }

# 2) Network: Clash Verge on 127.0.0.1:7897 is a hard dependency of the container, not only of
#    the image pull. Docker Desktop relays ALL container egress through the proxy in
#    %APPDATA%\Docker\settings-store.json (manual, http://127.0.0.1:7897) at the network layer:
#    measured 2026-12-08 23:20 - with Clash stopped even a raw TLS socket from inside the
#    container dies with "SSLEOFError", and xiaomi_home logs
#    "Cannot connect to host ha.api.io.mi.com:443 ssl:default [None]", leaving all 32 lights
#    unavailable. NO_PROXY inside the container does NOT bypass that relay. So bring Clash up.
function Test-Proxy {
    $tcp = New-Object Net.Sockets.TcpClient
    $up = $tcp.ConnectAsync('127.0.0.1', 7897).Wait(500)
    $tcp.Close()
    return $up
}
$clashExe = 'C:\Program Files\Clash Verge\clash-verge.exe'
Say 'checking proxy (Clash Verge) on 127.0.0.1:7897'
if (-not (Test-Proxy)) {
    if (Test-Path $clashExe) {
        Say 'proxy is down, starting Clash Verge ...'
        Start-Process -FilePath $clashExe
        for ($i = 1; $i -le 30; $i++) { Start-Sleep -Seconds 1; if (Test-Proxy) { break } }
    } else {
        Say ('Clash Verge not found at ' + $clashExe)
    }
}
if (Test-Proxy) {
    Say 'proxy is up'
} else {
    Say 'WARNING: proxy 127.0.0.1:7897 is still down.'
    Say '         Docker Hub cannot be pulled AND Home Assistant cannot reach the Xiaomi cloud'
    Say '         (every container connection is relayed through this proxy). Start Clash Verge manually.'
}

# 3) Start Docker Desktop if the engine is not answering
Say 'checking docker engine'
& $Docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Say 'starting Docker Desktop ...'
    Start-Process -FilePath $Desktop
    $ok = $false
    for ($i = 1; $i -le 60; $i++) {
        Start-Sleep -Seconds 5
        & $Docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
        if ($i % 6 -eq 0) { Say ("waiting for engine ... {0}s" -f ($i * 5)) }
    }
    if (-not $ok) { Say 'engine did not come up in 5 min: open Docker Desktop and check for the "WSL update / accept license" dialog.'; exit 1 }
}
Say ('engine ok: ' + ((& $Docker info --format '{{.ServerVersion}}') | Out-String).Trim())

# 3) docker compose up
Say 'docker compose up -d'
Push-Location $Repo
# via cmd.exe so docker's stderr progress ("Container xxx Running") does not become a
# PowerShell RemoteException in logs\boot.log
& cmd.exe /c "`"$Docker`" compose up -d 2>&1"
Pop-Location

# 4) wait for the web UI on 8123
Say 'waiting for http://localhost:8123 (first start can take 2-5 min)'
for ($i = 1; $i -le 60; $i++) {
    Start-Sleep -Seconds 5
    try {
        $resp = Invoke-WebRequest -Uri 'http://localhost:8123/' -UseBasicParsing -TimeoutSec 3
        Say ("Home Assistant is up: HTTP {0}" -f $resp.StatusCode)
        Say 'Open http://localhost:8123 in a browser.'
        Start-VoiceBridge $Bridge
        exit 0
    } catch {
        if ($i % 6 -eq 0) { Say ("still starting ... {0}s" -f ($i * 5)) }
    }
}
Say 'HA did not answer in 5 min. Check with:  docker logs --tail 100 homeassistant'
exit 1
