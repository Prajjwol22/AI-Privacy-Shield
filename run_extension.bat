@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Run install_on_windows.bat first.
  goto failed
)
if /i "%~1"=="--check" (
  "%PY%" -m privacyshield.selfcheck || goto failed
) else (
  "%PY%" -m privacyshield.bridge || goto failed
)
exit /b 0

:failed
if not defined CI pause
exit /b 1
