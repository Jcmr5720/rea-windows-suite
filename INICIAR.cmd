@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 apps\dashboard\monitor.py %*
) else (
  python apps\dashboard\monitor.py %*
)
if errorlevel 1 pause
