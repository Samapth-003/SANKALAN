@echo off
rem Creates .venv and installs DRISHTI with its test tools. Run it from anywhere.
cd /d "%~dp0.."
py -3 -m venv .venv || (echo Python 3.11 or later is needed: https://www.python.org/downloads/ & exit /b 1)
.venv\Scripts\python -m pip install -e ".[dev]" || exit /b 1
.venv\Scripts\python -m pytest || exit /b 1
echo.
echo Ready. Try: .venv\Scripts\drishti extract https://www.altnews.in/feed/ -i "latest 5 headlines with dates" --format text
