<#
  Voice command "play music" for the SmartHome project (2026-12-13).

  Why not the media key: HASS.Agent's media_play_pause button sends VK 179, and
  media keys go to the *active* SMTC session - which is often Chrome/Bilibili,
  not the music player. NetEase CloudMusic 3.1.42 does not register an SMTC
  session at all (see media.ps1 header), so the reliable route is its own global
  hotkey Ctrl+Alt+P: start CloudMusic if needed, then send it.

  Wire-up in HASS.Agent: add a custom command of type PowerShell, command = this
  file's full path, name = music_play -> button.pc_music_play -> intent_script
  VoicePlayMusic.

  Note: Ctrl+Alt+P is a toggle, so "play music" while already playing will pause.
  Use the voice commands pause/resume (button.pc_media_play_pause) to be explicit.

  Usage:
    powershell -ExecutionPolicy Bypass -File services\pc-media\music_play.ps1
#>

$ErrorActionPreference = 'Stop'
$Media = Join-Path $PSScriptRoot 'media.ps1'

if (-not (Test-Path $Media)) { Write-Output ('ERROR: missing ' + $Media); exit 1 }

Write-Output '--- launch (start CloudMusic if it is not running) ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File $Media launch
if ($LASTEXITCODE -ne 0) { Write-Output ('launch failed: ' + $LASTEXITCODE); exit $LASTEXITCODE }

Write-Output '--- toggle play/pause with the CloudMusic hotkey ---'
& powershell -NoProfile -ExecutionPolicy Bypass -File $Media play -Method hotkey
exit $LASTEXITCODE
