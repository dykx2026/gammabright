@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if errorlevel 1 (
  echo Python 3.8+ not found in PATH. Please install Python first.
  pause
  exit /b 1
)
start "" pythonw "%~dp0gammabright.pyw"
exit /b 0
