@echo off
rem Starts the Epidemic Model Studio. Double-click this file.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 start.py %*
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python start.py %*
  ) else (
    echo Python was not found. Install Python 3.11 or newer from https://www.python.org/downloads/
    echo During the installation, tick "Add python.exe to PATH". Then double-click this file again.
  )
)
echo.
pause
