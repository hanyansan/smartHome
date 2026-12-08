# Register a per-user logon task that brings Home Assistant up (and optionally the route-S voice bridge).
# No admin needed: the task runs as the current user at logon.
# ASCII only (Windows PowerShell 5.1 mis-reads BOM-less UTF-8).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1
#   powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1 -Bridge COM5
#   powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1 -Remove
param(
    [string]$Bridge = '',
    [switch]$Remove,
    [string]$TaskName = 'SmartHome-BootHA'
)

$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot
$BootScript = Join-Path $Repo 'tools\boot_ha.ps1'
$LogDir = Join-Path $Repo 'logs'
$LogFile = Join-Path $LogDir 'boot.log'

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }

if ($Remove) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Say ('removed task: ' + $TaskName)
    } else {
        Say ('task not found, nothing to remove: ' + $TaskName)
    }
    exit 0
}

if (-not (Test-Path $BootScript)) { Say ('missing script: ' + $BootScript); exit 1 }
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }

$bridgeArg = ''
if ($Bridge) { $bridgeArg = '-Bridge ' + $Bridge }
$inner = "& '{0}' {1} *> '{2}'" -f $BootScript, $bridgeArg, $LogFile
$argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "' + $inner + '"'

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argLine -WorkingDirectory $Repo
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ("{0}\{1}" -f $env:USERDOMAIN, $env:USERNAME)
$trigger.Delay = 'PT20S'
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId ("{0}\{1}" -f $env:USERDOMAIN, $env:USERNAME) `
    -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Principal $principal -Force `
    -Description 'Start Docker Desktop + Home Assistant at logon (smart-home repo)' | Out-Null

Say ('registered task: ' + $TaskName)
Say ('  action : ' + $argLine)
Say ('  log    : ' + $LogFile)
Say ('  remove : powershell -ExecutionPolicy Bypass -File tools\install_autostart.ps1 -Remove')
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State | Format-Table -AutoSize