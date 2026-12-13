<#
  PC media control for the SmartHome voice project.

  Runs on Windows PowerShell 5.1 (ASCII only, no external modules).
  WinRT is NOT available in PowerShell 7, so this must run on 5.1.

  Two channels:
    1. SMTC (Windows System Media Transport Controls) - works for apps that
       register a media session (Chrome, Edge, Movies, VLC, ...).
       NetEase CloudMusic 3.1.42 does NOT register one (verified 2026-12-13).
    2. NetEase global hotkeys - fallback when no session matches:
         Ctrl+Alt+P        play / pause
         Ctrl+Alt+Right    next track
         Ctrl+Alt+Left     previous track

  Usage:
    powershell -ExecutionPolicy Bypass -File media.ps1 status
    powershell -ExecutionPolicy Bypass -File media.ps1 toggle
    powershell -ExecutionPolicy Bypass -File media.ps1 next
    powershell -ExecutionPolicy Bypass -File media.ps1 pause -Method hotkey
    powershell -ExecutionPolicy Bypass -File media.ps1 launch

  -Method auto (default): use SMTC if any session is active, else hotkeys.
  -Method smtc: force SMTC.  -Method hotkey: force NetEase hotkeys.
#>

param(
    [ValidateSet('status', 'toggle', 'play', 'pause', 'next', 'prev', 'launch')]
    [string]$Action = 'status',

    [ValidateSet('auto', 'smtc', 'hotkey', 'mediakey')]
    [string]$Method = 'auto'
)

$ErrorActionPreference = 'Stop'

$CloudMusicPath = 'C:\Program Files\Netease\CloudMusic\cloudmusic.exe'

# ---------------------------------------------------------------- WinRT setup
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and
        $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]

function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}

[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null

function Get-SessionManager {
    Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
}

function Get-ActiveSession {
    param($Manager)
    $current = $Manager.GetCurrentSession()
    if ($null -ne $current) { return $current }
    foreach ($s in $Manager.GetSessions()) {
        if ($s.GetPlaybackInfo().PlaybackStatus.ToString() -ne 'Closed') { return $s }
    }
    return $null
}

function Format-Session($Session) {
    $info = $Session.GetPlaybackInfo()
    $lines = @()
    $lines += "app    : " + $Session.SourceAppUserModelId
    $lines += "status : " + $info.PlaybackStatus
    try {
        $props = Await ($Session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
        $lines += "title  : " + $props.Title
        $lines += "artist : " + $props.Artist
    } catch {
        $lines += "title  : (n/a)"
    }
    return ($lines -join "`n")
}

# --------------------------------------------------- NetEase global hotkeys
function Send-Hotkey {
    param([string]$Keys)
    $shell = New-Object -ComObject WScript.Shell
    Start-Sleep -Milliseconds 120
    $shell.SendKeys($Keys)
    Start-Sleep -Milliseconds 120
}

# ------------------------------------------------------------ key injection
function Send-MediaKey {
    param([byte]$Vk)
    if (-not ('MediaKeys' -as [type])) {
        Add-Type @"
using System;
using System.Runtime.InteropServices;
public class MediaKeys {
    [DllImport("user32.dll")]
    public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
}
"@
    }
    [MediaKeys]::keybd_event($Vk, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 80
    [MediaKeys]::keybd_event($Vk, 0, 2, [UIntPtr]::Zero)
}

# -------------------------------------------------------------------- launch
if ($Action -eq 'launch') {
    $proc = Get-Process -Name cloudmusic -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Output "cloudmusic already running (pid $($proc[0].Id))"
        exit 0
    }
    if (-not (Test-Path $CloudMusicPath)) {
        Write-Output "ERROR: not found: $CloudMusicPath"
        exit 1
    }
    Start-Process -FilePath $CloudMusicPath | Out-Null
    Write-Output "started cloudmusic, waiting 6s"
    Start-Sleep -Seconds 6
    exit 0
}

# -------------------------------------------------------------------- status
$manager = Get-SessionManager
$sessions = @($manager.GetSessions())

if ($Action -eq 'status') {
    Write-Output ("sessions: " + $sessions.Count)
    foreach ($s in $sessions) {
        Write-Output '----'
        Write-Output (Format-Session $s)
    }
    $active = Get-ActiveSession $manager
    if ($null -eq $active) { Write-Output 'active: none' } else { Write-Output ('active: ' + $active.SourceAppUserModelId) }
    $hasCM = @($sessions | Where-Object { $_.SourceAppUserModelId -match 'CloudMusic|Netease' }).Count
    Write-Output ("cloudmusic-session: " + $hasCM)
    $proc = Get-Process -Name cloudmusic -ErrorAction SilentlyContinue
    if ($proc) { Write-Output ("cloudmusic-process: running (pid " + $proc[0].Id + ")") }
    else { Write-Output 'cloudmusic-process: not found' }
    exit 0
}

# -------------------------------------------------------------------- actions
$session = Get-ActiveSession $manager

if ($Action -eq 'toggle' -or $Action -eq 'play' -or $Action -eq 'pause' -or $Action -eq 'next' -or $Action -eq 'prev') {
    if ($Method -eq 'mediakey') {
        $vk = switch ($Action) {
            'next' { 0xB0 }
            'prev' { 0xB1 }
            default { 0xB3 }
        }
        Send-MediaKey -Vk $vk
        Write-Output 'channel: mediakey'
        Write-Output ("vk     : 0x{0:X2}" -f $vk)
        exit 0
    }

    $useSmtc = $false
    if ($Method -eq 'smtc') { $useSmtc = $true }
    elseif ($Method -eq 'auto' -and $null -ne $session) { $useSmtc = $true }

    if ($useSmtc -and $null -ne $session) {
        $ok = $false
        switch ($Action) {
            'toggle' { $ok = Await ($session.TryTogglePlayPauseAsync()) ([bool]) }
            'play' { $ok = Await ($session.TryPlayAsync()) ([bool]) }
            'pause' { $ok = Await ($session.TryPauseAsync()) ([bool]) }
            'next' { $ok = Await ($session.TrySkipNextAsync()) ([bool]) }
            'prev' { $ok = Await ($session.TrySkipPreviousAsync()) ([bool]) }
        }
        Write-Output ("channel: smtc")
        Write-Output ("target : " + $session.SourceAppUserModelId)
        Write-Output ("result : " + $ok)
        Start-Sleep -Milliseconds 300
        Write-Output (Format-Session $session)
        exit 0
    }

    $keys = switch ($Action) {
        'toggle' { '^%p' }
        'play' { '^%p' }
        'pause' { '^%p' }
        'next' { '^%{RIGHT}' }
        'prev' { '^%{LEFT}' }
    }
    Send-Hotkey -Keys $keys
    Write-Output 'channel: hotkey (NetEase Ctrl+Alt+...)'
    Write-Output ("keys   : " + $keys)
    exit 0
}

Write-Output "unknown action: $Action"
exit 1
