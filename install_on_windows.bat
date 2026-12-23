@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if exist ".venv" (
  echo This folder already contains .venv. Use a fresh extract or start run_extension.bat.
  goto failed
)
python -I -c "import sys; sys.exit(sys.version_info[:2] != (3,12) or sys.maxsize <= 2**32)" 2>nul
if not errorlevel 1 (
  python -I -m venv .venv || goto failed
) else (
  py -3.12 -I -c "import sys; sys.exit(sys.maxsize <= 2**32)" 2>nul || goto missing
  py -3.12 -I -m venv .venv || goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -I -m pip install --only-binary=:all: --upgrade pip==26.3.1 || goto failed
"%PY%" -I -m pip install --only-binary=:all: -r requirements.txt -r requirements-fast.txt || goto failed
"%PY%" -I -m pip check || goto failed
"%PY%" -m privacyshield.selfcheck || goto failed
echo Ready. Double-click run_extension.bat to start.
if not defined CI pause
exit /b 0

:missing
echo Install 64-bit Python 3.12 with the Python launcher or add Python 3.12 to PATH.
:failed
echo Setup stopped. Check the error above and use a fresh folder for a new install.
if not defined CI pause
exit /b 1
