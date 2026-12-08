@echo off
rem Simple launcher. The full bootstrap is tools\boot_ha.ps1, which also starts
rem Clash Verge. The container routes ALL outbound traffic through that proxy,
rem so without it HA cannot reach the Xiaomi cloud (docs\REFERENCE.md 1.3).
cd /d "%~dp0"

if not exist "tools\boot_ha.ps1" goto fallback
echo Running full bootstrap: tools\boot_ha.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\boot_ha.ps1"
goto done

:fallback
echo boot_ha.ps1 not found, running: docker compose up -d
docker compose up -d
echo Home Assistant: http://localhost:8123

:done
pause
