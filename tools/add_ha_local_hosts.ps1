#Requires -Version 5.1
param([string]$LogPath)
<#
.SYNOPSIS
  Make homeassistant.local resolvable on this PC.

.DESCRIPTION
  The ha_xiaomi_home OAuth2 callback URL is hard-locked in config_flow.py via
  vol.In([OAUTH_REDIRECT_URL]) to http://homeassistant.local:8123/api/webhook/<id>
  and cannot be edited by the user. HA runs in a Docker bridge network here, so its
  mDNS broadcast never reaches the LAN -> this PC cannot resolve the name -> the
  Xiaomi login flow always ends with "login error".

  This script writes "<default-route IPv4>  homeassistant.local" into the hosts file.
  Idempotent: skips when the correct record already exists, replaces a stale one.
  Requires administrator rights (self-elevates).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\add_ha_local_hosts.ps1
#>

$ErrorActionPreference = 'Stop'
$HostsPath = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$Name      = 'homeassistant.local'

if (-not $LogPath) {
    $logDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs'
    if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
    $LogPath = Join-Path $logDir 'hosts_fix.log'
}

function Say([string]$msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg
    Write-Host $line
    try { Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8 } catch { }
}

# --- admin check (self-elevate) --------------------------------------------
$isAdmin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Say 'administrator rights required, requesting elevation (accept the UAC prompt)'
    try {
        Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-LogPath', $LogPath
        )
    } catch {
        Say ("elevation cancelled: {0}" -f $_.Exception.Message)
        exit 1
    }
    Say ("elevated run finished, details: {0}" -f $LogPath)
    exit 0
}

# --- LAN IPv4 of the default-route interface --------------------------------
Say 'looking up this PC LAN IP'
$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
    Sort-Object -Property RouteMetric | Select-Object -First 1
if (-not $route) { Say 'no default route found, cannot determine LAN IP'; exit 1 }

$ip = (Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex `
        -AddressFamily IPv4 -ErrorAction Stop |
    Where-Object { $_.IPAddress -notlike '169.254.*' } |
    Select-Object -First 1).IPAddress
if (-not $ip) { Say ("interface {0} has no IPv4 address" -f $route.InterfaceIndex); exit 1 }
Say ("LAN IP: {0}" -f $ip)

# --- port 8123 self check ---------------------------------------------------
$urlOnIp = "http://${ip}:8123/"
try {
    $r = Invoke-WebRequest $urlOnIp -UseBasicParsing -TimeoutSec 5
    Say ("HA reachable on that IP: HTTP {0}" -f $r.StatusCode)
} catch {
    Say ("WARNING: {0} failed ({1}) - is the HA container running?" -f $urlOnIp, $_.Exception.Message)
}

# --- edit hosts -------------------------------------------------------------
if (-not (Test-Path -LiteralPath $HostsPath)) { Say ("hosts file not found: {0}" -f $HostsPath); exit 1 }

$backup = "$HostsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
Copy-Item -LiteralPath $HostsPath -Destination $backup -Force
Say ("hosts backed up to {0}" -f (Split-Path -Leaf $backup))

$lines   = @(Get-Content -LiteralPath $HostsPath -Encoding ASCII)
$desired = "$ip`t$Name"
$pattern = "^\s*[0-9a-fA-F\.\:]+\s+$([regex]::Escape($Name))\s*$"

$current = $lines | Where-Object { $_ -match $pattern } | Select-Object -First 1
if ($current -and $current.Trim() -eq $desired) {
    Say ("hosts already correct ({0}), nothing to do" -f $desired)
} else {
    if ($current) {
        Say ("replacing stale record [{0}] with [{1}]" -f $current.Trim(), $desired)
        $lines = @($lines | Where-Object { $_ -notmatch $pattern })
    } else {
        Say ("adding record [{0}]" -f $desired)
    }
    if ($lines.Count -gt 0 -and $lines[-1].Trim() -ne '') { $lines += '' }
    $lines += $desired
    Set-Content -LiteralPath $HostsPath -Value $lines -Encoding ASCII
    ipconfig /flushdns | Out-Null
    Say 'hosts written, DNS cache flushed'
}

# --- verify -----------------------------------------------------------------
$resolved = $null
try {
    $resolved = (Resolve-DnsName $Name -ErrorAction Stop |
        Where-Object { $_.IPAddress } | Select-Object -First 1).IPAddress
} catch {
    $resolved = $null
}
if ($resolved) {
    Say ("verify: {0} -> {1}" -f $Name, $resolved)
} else {
    Say ("verify: {0} still does not resolve (browsers may still work)" -f $Name)
}

$urlOnName = "http://${Name}:8123/"
try {
    $h = Invoke-WebRequest $urlOnName -UseBasicParsing -TimeoutSec 6
    Say ("verify: {0} -> HTTP {1} (Xiaomi login can proceed now)" -f $urlOnName, $h.StatusCode)
} catch {
    Say ("verify: {0} failed - {1}" -f $urlOnName, $_.Exception.Message)
}

Say 'done. Go to the Xiaomi Home card -> CONFIGURE -> Next -> click the login link.'
