@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup.bat first.
  pause
  exit /b 1
)
echo Reading the stories that SANKALAN has collected...
.venv\Scripts\python -m pramaan import-sankalan
pause
