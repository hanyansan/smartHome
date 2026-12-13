@echo off
rem Start the PC media agent (SmartHome voice project).
rem Must be started by the user, NOT from the AI sandbox: key injection from a
rem sandboxed process has no effect (verified 2026-12-13).
chcp 65001 >nul
cd /d "%~dp0"
py -u agent.py
pause
