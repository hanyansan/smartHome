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

  This script ensures four records exist in the hosts file:
      <default-route IPv4>   homeassistant.local
      <default-route IPv4>   host.docker.internal
      <default-route IPv4>   gateway.docker.internal
      127.0.0.1              kubernetes.docker.internal
  The last three are the ones Docker Desktop normally injects; a careless manual
  rewrite of hosts wipes them (happened on 2026-12-08), so this script puts them
  back. Idempotent: existing correct records are left untouched, stale ones are
  replaced, missing ones are appended. Requires administrator rights (self-elevates).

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

# --- records to ensure ------------------------------------------------------
if (-not (Test-Path -LiteralPath $HostsPath)) { Say ("hosts file not found: {0}" -f $HostsPath); exit 1 }
# Docker Desktop normally injects records 2-4 below; a careless edit that
# rewrites the whole file wipes them and breaks "host.docker.internal" lookups
# on the host. This loop is idempotent: it only touches records that are wrong.
$records = [ordered]@{
    'homeassistant.local'        = $ip
    'host.docker.internal'       = $ip
    'gateway.docker.internal'    = $ip
    'kubernetes.docker.internal' = '127.0.0.1'
}

$lines   = @(Get-Content -LiteralPath $HostsPath -Encoding ASCII)
$changed = $false

foreach ($hostName in $records.Keys) {
    $want    = "{0}`t{1}" -f $records[$hostName], $hostName
    $pattern = "^\s*[0-9a-fA-F\.\:]+\s+$([regex]::Escape($hostName))\s*$"
    $current = $lines | Where-Object { $_ -match $pattern } | Select-Object -First 1

    if ($current -and $current.Trim() -eq $want) {
        Say ("ok      {0}" -f $want)
        continue
    }

    if ($current) {
        Say ("replace [{0}] -> [{1}]" -f $current.Trim(), $want)
        $lines = @($lines | Where-Object { $_ -notmatch $pattern })
    } else {
        Say ("add     {0}" -f $want)
    }

    if ($lines.Count -gt 0 -and $lines[-1].Trim() -ne '') { $lines += '' }
    $lines  += $want
    $changed = $true
}

if ($changed) {
    $backup = "$HostsPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Copy-Item -LiteralPath $HostsPath -Destination $backup -Force
    Say ("hosts backed up to {0}" -f (Split-Path -Leaf $backup))

    # Write to a temp file and replace atomically. A plain Set-Content opens the
    # live file for write first, so a blocked write (AV/DLP lock on hosts) leaves
    # it truncated - that actually happened on 2026-12-08, hosts became 0 bytes.
    $tmp = "$HostsPath.tmp-write"
    $body = ($lines -join "`r`n") + "`r`n"
    $ok = $false
    for ($i = 1; $i -le 3 -and -not $ok; $i++) {
        try {
            [System.IO.File]::WriteAllText($tmp, $body, [System.Text.Encoding]::ASCII)
            Move-Item -LiteralPath $tmp -Destination $HostsPath -Force -ErrorAction Stop
            $ok = $true
        } catch {
            Say ("write attempt {0} failed: {1}" -f $i, $_.Exception.Message)
            Start-Sleep -Milliseconds 600
        }
    }
    if (-not $ok) { Say 'FATAL: cannot write hosts (antivirus lock?) - backup kept, nothing lost'; exit 1 }

    ipconfig /flushdns | Out-Null
    Say 'hosts written, DNS cache flushed'

    $readback = @(Get-Content -LiteralPath $HostsPath -Encoding ASCII)
    foreach ($hostName in $records.Keys) {
        $want = "{0}`t{1}" -f $records[$hostName], $hostName
        if ($readback -contains $want) {
            Say ("verify ok  {0}" -f $want)
        } else {
            Say ("verify FAIL missing {0}" -f $want)
        }
    }
} else {
    Say 'hosts already correct, nothing to do'
}

# --- proxy bypass -----------------------------------------------------------
# WinINET only treats "<local>" as bare host names, so "homeassistant.local"
# (it has a dot) is still sent to the system proxy - Clash answers 502 and the
# Xiaomi OAuth callback breaks. Add explicit bypass entries for *.local.
$proxyKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$pset     = Get-ItemProperty -Path $proxyKey -ErrorAction SilentlyContinue
if ($pset -and $pset.ProxyEnable -eq 1 -and $pset.ProxyServer) {
    $ov      = [string]$pset.ProxyOverride
    $items   = @($ov -split ';' | Where-Object { $_ -ne '' })
    $missing = @(@('*.local', 'homeassistant.local') | Where-Object { $items -notcontains $_ })
    if ($missing.Count -gt 0) {
        $new = (@($items) + $missing) -join ';'
        Set-ItemProperty -Path $proxyKey -Name ProxyOverride -Value $new -ErrorAction Stop
        Say ("proxy bypass extended: {0}" -f ($missing -join ', '))
        Add-Type -Namespace Win -Name INet -MemberDefinition @'
[DllImport("wininet.dll", SetLastError = true)]
public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);
'@ -ErrorAction SilentlyContinue
        [void][Win.INet]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0)  # SETTINGS_CHANGED
        [void][Win.INet]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0)  # REFRESH
        Say 'WinINET settings refreshed'
    } else {
        Say 'proxy bypass already covers *.local'
    }
} else {
    Say 'system proxy disabled - nothing to bypass'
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
