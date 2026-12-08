# Make the WSL2 engine usable (Docker Desktop requires it).
# Fixes: "Windows Subsystem for Linux must be updated to the latest version to proceed".
# Self-elevates via UAC; logs to logs\wsl-install.log and logs\wsl-msi.log.
# ASCII only (Windows PowerShell 5.1 mis-reads BOM-less UTF-8).
#
# Why MSI and not "wsl --update":
#   on this machine both the Store route ("wsl --update") and winget (Microsoft.WSL 3.0.5)
#   hang forever with no network traffic and no CPU use, and neither can be interrupted
#   without elevation. Downloading the official MSI from GitHub + msiexec is deterministic
#   and its output is visible.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\update_wsl.ps1
#   powershell -ExecutionPolicy Bypass -File tools\update_wsl.ps1 -Msi C:\path\to\wsl.x64.msi
param(
    [switch]$Elevated,
    [string]$Msi = ''
)

$ErrorActionPreference = 'Continue'
$Repo = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Repo 'logs'
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
$Log = Join-Path $LogDir 'wsl-install.log'

function Say($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) }

if (-not $Msi) {
    $ProgressPreference = 'SilentlyContinue'
    Say 'resolving latest WSL release (GitHub API)'
    $url = ''
    $sizeMb = 0
    try {
        $r = Invoke-RestMethod -Uri 'https://api.github.com/repos/microsoft/WSL/releases/latest' `
            -UseBasicParsing -TimeoutSec 25 -Headers @{ 'User-Agent' = 'ps' }
        $asset = $r.assets | Where-Object { $_.name -like '*.x64.msi' } | Select-Object -First 1
        if (-not $asset) { throw 'no *.x64.msi asset in the latest release' }
        $url = $asset.browser_download_url
        $Msi = Join-Path $env:TEMP $asset.name
        $sizeMb = [math]::Round($asset.size / 1MB, 1)
        Say ('latest: ' + $r.tag_name)
    } catch {
        Say ('API failed (' + $_.Exception.Message + '), falling back to 3.0.5')
        $url = 'https://github.com/microsoft/WSL/releases/download/3.0.5/wsl.3.0.5.0.x64.msi'
        $Msi = Join-Path $env:TEMP 'wsl.3.0.5.0.x64.msi'
        $sizeMb = 350.8
    }

    if (Test-Path $Msi) {
        Say ('already downloaded: ' + [math]::Round((Get-Item $Msi).Length / 1MB, 1) + ' MB -> ' + $Msi)
    } else {
        Say ("downloading ({0} MB) -> {1}" -f $sizeMb, $Msi)
        & curl.exe -L --fail --retry 3 --no-progress-meter -o $Msi $url
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Msi)) { Say 'download failed'; exit 1 }
        Say ('downloaded: ' + [math]::Round((Get-Item $Msi).Length / 1MB, 1) + ' MB')
    }
}

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Say 'needs admin: re-launching elevated (accept the UAC prompt) ...'
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-Elevated', '-Msi', $Msi)
    $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argList -Wait -PassThru
    Say ('elevated run finished, exit code ' + $p.ExitCode)
    if (Test-Path $Log) { Say '--- log tail ---'; Get-Content $Log -Tail 30 }
    exit $p.ExitCode
}

Start-Transcript -Path $Log -Force | Out-Null
try {
    Say 'step 1: stop leftovers (stuck winget / inbox wsl.exe stub)'
    Get-Process -Name 'winget' -ErrorAction SilentlyContinue | ForEach-Object {
        Say ('  killing winget ' + $_.Id); Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Get-Process -Name 'wsl' -ErrorAction SilentlyContinue | ForEach-Object {
        Say ('  killing wsl ' + $_.Id); Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }

    Say ('step 2: msiexec /i ' + $Msi + ' /qn')
    $msiLog = Join-Path $LogDir 'wsl-msi.log'
    $p = Start-Process -FilePath 'msiexec.exe' -Wait -PassThru -ArgumentList @(
        '/i', ('"' + $Msi + '"'), '/qn', '/norestart', '/l*v', ('"' + $msiLog + '"')
    )
    Say ('msiexec exit code: ' + $p.ExitCode + '  (0 = ok, 3010 = ok + reboot wanted)')
    if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { Say ('see ' + $msiLog) }

    $pkg = Get-AppxPackage -Name '*WindowsSubsystemForLinux*' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pkg) { Say ('WSL package: ' + $pkg.Name + ' ' + $pkg.Version) } else { Say 'WSL package: not registered under this user' }
    Say ('C:\Program Files\WSL\wsl.exe exists: ' + (Test-Path 'C:\Program Files\WSL\wsl.exe'))

    Say 'step 3: wsl --version'
    & cmd.exe /c 'wsl --version <nul' 2>&1 | Out-String | Write-Host

    Say 'step 4: wsl --set-default-version 2'
    & cmd.exe /c 'wsl --set-default-version 2 <nul' 2>&1 | Out-String | Write-Host

    Say 'step 5: wsl -l -v'
    & cmd.exe /c 'wsl -l -v <nul' 2>&1 | Out-String | Write-Host

    Say 'Next: powershell -ExecutionPolicy Bypass -File tools\boot_ha.ps1'
}
finally {
    Stop-Transcript | Out-Null
}
