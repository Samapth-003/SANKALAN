@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup.bat first.
  pause
  exit /b 1
)
if exist .env for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do set "%%a=%%b"
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8100/docs"
.venv\Scripts\python -m pramaan serve
pause
