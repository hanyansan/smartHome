@echo off
rem Voice module UART -> Home Assistant bridge launcher
rem Usage: run-bridge.bat [--dry-run] [--port COM5] [--backend rest|mqtt] [--probe] [--selftest 11]
chcp 65001 >nul
cd /d "%~dp0"

if "%HA_TOKEN%"=="" (
  echo [WARN] HA_TOKEN is not set. Get one from HA: profile -^> Long-lived access tokens
  echo        set HA_TOKEN=xxxx   ^(current session^)  or use setx for persistence
)

py -c "import serial" 2>nul
if errorlevel 1 (
  echo [INFO] installing dependencies...
  py -m pip install -r requirements.txt
)

py bridge.py %*
