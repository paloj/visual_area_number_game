@echo off
setlocal
cd /d "%~dp0"
title Visual Area Number Game - Setup

if not exist "installer\setup.py" (
    echo Setup files are missing.
    echo Right-click the downloaded zip, choose "Extract All...", and run this file from the extracted folder.
    pause
    exit /b 1
)

set "PY="
set "BUNDLED=%~dp0.runtime\python\python.exe"
if exist "installer\runtime\windows-x64.tar.gz" (
    "%BUNDLED%" -c "pass" >nul 2>nul
    if errorlevel 1 (
        echo Unpacking bundled Python ...
        if exist ".runtime" rmdir /s /q ".runtime"
        mkdir ".runtime"
        tar -xzf "installer\runtime\windows-x64.tar.gz" -C ".runtime"
    )
    "%BUNDLED%" -c "pass" >nul 2>nul
    if not errorlevel 1 set "PY="%BUNDLED%""
)

if not defined PY (
    echo Bundled Python is not usable; looking for an installed Python 3.10 or newer ...
    where py >nul 2>nul && set "PY=py -3"
    if not defined PY where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo No usable Python was found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/ and run setup again.
    pause
    exit /b 1
)

%PY% installer\setup.py
set "RESULT=%errorlevel%"
echo.
pause
exit /b %RESULT%
