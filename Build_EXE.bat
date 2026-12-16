@echo off
title Build Riddle-PicTools.exe
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Run Start.bat once first. It sets up Python and the libraries.
    pause
    exit /b 1
)

echo Installing PyInstaller...
".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail

echo Building Riddle-PicTools.exe (this takes a few minutes)...
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm Riddle-PicTools.spec
if errorlevel 1 goto fail

copy /y "dist\Riddle-PicTools.exe" "%~dp0Riddle-PicTools.exe" >nul
rmdir /s /q build >nul 2>nul
rmdir /s /q dist >nul 2>nul

echo.
echo Done! Riddle-PicTools.exe is in this folder.
echo It runs on any Windows 10/11 PC without Python installed.
pause
exit /b 0

:fail
echo Build failed.
pause
exit /b 1
