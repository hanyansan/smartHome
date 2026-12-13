<#
  Voice "previous track" for the SmartHome project (2026-12-13).

  CloudMusic does not register an SMTC session (see media.ps1), so media keys do
  nothing for it. Its own global hotkey is Ctrl+Alt+Left.

  Wire-up in HASS.Agent: PowerShell command, command = this file's full path,
  name = music_prev -> button.pc_music_prev -> intent_script VoicePCPrev.

  Usage: powershell -ExecutionPolicy Bypass -File services\pc-media\music_prev.ps1
#>

$ErrorActionPreference = 'Stop'
$Media = Join-Path $PSScriptRoot 'media.ps1'

if (-not (Test-Path $Media)) { Write-Output ('ERROR: missing ' + $Media); exit 1 }

& powershell -NoProfile -ExecutionPolicy Bypass -File $Media launch
if ($LASTEXITCODE -ne 0) { Write-Output ('launch failed: ' + $LASTEXITCODE); exit $LASTEXITCODE }
& powershell -NoProfile -ExecutionPolicy Bypass -File $Media prev -Method hotkey
exit $LASTEXITCODE
