# Register the PC voice satellite supervisor to start at logon (2026-12-13).
# No admin needed: everything is per-user.
#   * Primary : HKCU\Software\Microsoft\Windows\CurrentVersion\Run value
#   * Fallback: shortcut in the user's Startup folder (used when the Run key
#               cannot be written, e.g. inside a file/registry sandbox)
# ASCII only (Windows PowerShell 5.1 mis-reads BOM-less UTF-8).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1
#   powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1 -StartNow
#   powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1 -StartupFolder
#   powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1 -Remove
param(
    [switch]$Remove,
    [switch]$StartupFolder,
    [switch]$StartNow,
    [string]$RunName = 'SmartHome-PCVoice'
)

$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot
$Sup = Join-Path $Repo 'tools\pc_voice_supervisor.py'
$RunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$StartupDir = [Environment]::GetFolderPath('Startup')
$Lnk = Join-Path $StartupDir ($RunName + '.lnk')

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }

if (-not (Test-Path $Sup)) { Say ('missing supervisor: ' + $Sup); exit 1 }

function Get-Pythonw {
    # After the voice-stack upgrade the satellite runs in services\pc-voice\.venv
    # (Python 3.13, because sherpa-onnx only ships cp37-cp313 wheels).
    # Prefer that interpreter; fall back to the system one.
    $venv = Join-Path $Repo 'services\pc-voice\.venv\Scripts\pythonw.exe'
    if (Test-Path $venv) { return $venv }
    $pyExe = (& py -c "import sys; print(sys.executable)" 2>$null | Out-String).Trim()
    if (-not $pyExe -or -not (Test-Path $pyExe)) { throw 'cannot resolve python via "py"' }
    $candidate = Join-Path (Split-Path -Parent $pyExe) 'pythonw.exe'
    if (Test-Path $candidate) { return $candidate }
    return $pyExe
}

function Remove-Registration {
    $removed = $false
    try {
        $current = Get-ItemProperty -Path $RunKey -Name $RunName -ErrorAction SilentlyContinue
        if ($null -ne $current) {
            Remove-ItemProperty -Path $RunKey -Name $RunName -ErrorAction Stop
            Say ('removed Run value: ' + $RunName)
            $removed = $true
        }
    } catch {
        Say ('could not remove Run value: ' + $_.Exception.Message)
    }
    if (Test-Path $Lnk) {
        Remove-Item -LiteralPath $Lnk -Force
        Say ('removed shortcut: ' + $Lnk)
        $removed = $true
    }
    if (-not $removed) { Say 'nothing registered, nothing to remove' }
}

if ($Remove) {
    Remove-Registration
    Say 'done. The satellite itself keeps running until you stop it:'
    Say '  py tools\pc_voice_supervisor.py --stop'
    exit 0
}

$pythonw = Get-Pythonw
$cmdLine = '"{0}" "{1}"' -f $pythonw, $Sup
Say ('repo     : ' + $Repo)
Say ('pythonw  : ' + $pythonw)
Say ('command  : ' + $cmdLine)

$registered = $false
if (-not $StartupFolder) {
    try {
        if (-not (Test-Path $RunKey)) { New-Item -Path $RunKey -Force | Out-Null }
        Set-ItemProperty -Path $RunKey -Name $RunName -Value $cmdLine -ErrorAction Stop
        $back = (Get-ItemPropertyValue -Path $RunKey -Name $RunName -ErrorAction Stop)
        if ($back -ne $cmdLine) { throw ('read-back mismatch: ' + $back) }
        Say ('registered in HKCU Run: ' + $RunName)
        $registered = $true
    } catch {
        Say ('HKCU Run write failed: ' + $_.Exception.Message)
        Say 'falling back to the Startup folder shortcut'
    }
}

if (-not $registered) {
    if (-not (Test-Path $StartupDir)) { New-Item -ItemType Directory -Path $StartupDir | Out-Null }
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($Lnk)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"{0}"' -f $Sup
    $shortcut.WorkingDirectory = $Repo
    $shortcut.WindowStyle = 7
    $shortcut.Description = 'PC voice satellite supervisor (wake word: xiao dou dou)'
    $shortcut.Save()
    if (-not (Test-Path $Lnk)) { Say ('shortcut not created: ' + $Lnk); exit 1 }
    Say ('registered shortcut: ' + $Lnk)
}

# One mechanism only: drop the other one so a future login cannot start two copies.
if ($registered -and (Test-Path $Lnk)) {
    Remove-Item -LiteralPath $Lnk -Force
    Say ('removed stale shortcut: ' + $Lnk)
}
if ((-not $registered) -and (Get-ItemProperty -Path $RunKey -Name $RunName -ErrorAction SilentlyContinue)) {
    Say 'note: a stale Run value with the same name still exists, remove it with -Remove'
}

Say 'OK. Takes effect at next logon.'
Say 'check now : py tools\pc_voice_supervisor.py --status'
Say 'stop now  : py tools\pc_voice_supervisor.py --stop'
Say 'uninstall : powershell -ExecutionPolicy Bypass -File tools\install_pc_voice_autostart.ps1 -Remove'

if ($StartNow) {
    Say 'starting the supervisor now (no window)...'
    Start-Process -FilePath $pythonw -ArgumentList ('"{0}"' -f $Sup) -WorkingDirectory $Repo | Out-Null
    Start-Sleep -Seconds 4
    & py (Join-Path $Repo 'tools\pc_voice_supervisor.py') --status
}
