@echo off
title Riddle-PicTools
cd /d "%~dp0"

REM ---- Find Python 3.10+ (py launcher or python on PATH) ----
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python 3.10 or newer was not found. Installing Python 3.12 with winget...
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto nopython
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
    set "PY=python"
)

REM ---- Private environment in .venv, so nothing else on the PC is changed ----
if not exist ".venv\Scripts\python.exe" (
    echo Setting up Riddle-PicTools for the first time. This takes a minute...
    %PY% -m venv .venv
    if errorlevel 1 goto fail
)

REM ---- Install or update the libraries when requirements.txt changed ----
fc /b requirements.txt .venv-stamp.txt >nul 2>nul
if errorlevel 1 (
    echo Installing libraries...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto fail
    copy /y requirements.txt .venv-stamp.txt >nul
)

REM ---- Shortcut with the Riddle-PicTools icon (a .bat file cannot have its own icon) ----
if not exist "Riddle-PicTools.lnk" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%~dp0Riddle-PicTools.lnk'); $s.TargetPath='%~dp0.venv\Scripts\pythonw.exe'; $s.Arguments='run_app.py'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0riddle_pictools\assets\icon.ico,0'; $s.Description='Riddle-PicTools by Riddle Coding'; $s.Save()" >nul 2>nul
    if exist "Riddle-PicTools.lnk" echo Created Riddle-PicTools shortcut with the app icon. Use it, pin it or copy it to your desktop.
)

start "" ".venv\Scripts\pythonw.exe" run_app.py %*
exit /b 0

:nopython
echo.
echo Automatic install failed. Install Python from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" during setup, then run Start.bat again.
pause
exit /b 1

:fail
echo.
echo Setup failed. Check your internet connection and run Start.bat again.
pause
exit /b 1
