@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.12 or newer from https://www.python.org/downloads/ and run setup.bat again.
  pause
  exit /b 1
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))"
if errorlevel 1 (
  echo PRAMAAN needs Python 3.12 or newer. Install it from https://www.python.org/downloads/ and run setup.bat again.
  pause
  exit /b 1
)
if not exist models\nli\model.onnx (
  echo The model files are missing. Unzip the whole package again.
  pause
  exit /b 1
)
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 (
  echo The installation did not finish. Check the internet connection and run setup.bat again.
  pause
  exit /b 1
)
echo.
echo PRAMAAN is installed. Next, run load_news.bat and then start_pramaan.bat.
pause
