@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "VENV_PY=.venv\Scripts\python.exe"
if exist "%VENV_PY%" goto dependencies

py -3.13 -V >nul 2>&1
if not errorlevel 1 (
    py -3.13 -m venv .venv
    goto checkvenv
)
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    goto checkvenv
)
python -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))" >nul 2>&1
if errorlevel 1 (
    echo Install Python 3.13 or 3.12 for Windows, then reopen the terminal. 1>&2
    goto failed
)
python -m venv .venv

:checkvenv
if errorlevel 1 goto failed
if not exist "%VENV_PY%" goto failed

:dependencies
"%VENV_PY%" -m pip --disable-pip-version-check install -r requirements.txt
if errorlevel 1 goto failed
"%VENV_PY%" start.py %*
set "EXIT_CODE=%errorlevel%"
popd
exit /b %EXIT_CODE%

:failed
popd
exit /b 1
