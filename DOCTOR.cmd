@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 setup\doctor.py %*
) else (
  python setup\doctor.py %*
)
pause
