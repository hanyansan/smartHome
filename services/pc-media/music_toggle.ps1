<#
  Voice "pause / resume" for the SmartHome project (2026-12-13).

  Same CloudMusic global hotkey as music_play.ps1 (Ctrl+Alt+P, a toggle), but
  WITHOUT starting CloudMusic: asking to pause should not launch the player.
  Media keys cannot be used here - CloudMusic registers no SMTC session.

  Wire-up in HASS.Agent: PowerShell command, command = this file's full path,
  name = music_toggle -> button.pc_music_toggle -> intent_script VoicePCPlayPause.

  Usage: powershell -ExecutionPolicy Bypass -File services\pc-media\music_toggle.ps1
#>

$ErrorActionPreference = 'Stop'
$Media = Join-Path $PSScriptRoot 'media.ps1'

if (-not (Test-Path $Media)) { Write-Output ('ERROR: missing ' + $Media); exit 1 }

& powershell -NoProfile -ExecutionPolicy Bypass -File $Media play -Method hotkey
exit $LASTEXITCODE
