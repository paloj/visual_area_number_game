@echo off
setlocal
cd /d "%~dp0"
echo === Visual Area Number Game installer ===

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo Python was not found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/
    echo During setup, tick "Add python.exe to PATH", then run this installer again.
    pause
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo Python 3.10 or newer is required.
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo The existing .venv does not work on this computer. Recreating it...
        rmdir /s /q ".venv"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo Could not create the virtual environment.
        pause
        exit /b 1
    )
)

echo Replacing any existing pygame packages with pygame-ce ...
".venv\Scripts\python.exe" -m pip uninstall -y pygame pygame-ce
if errorlevel 1 (
    echo Could not remove the previous pygame installation. Close the game and retry.
    pause
    exit /b 1
)
echo Installing game dependencies ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency installation failed. See the messages above.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import pygame, resvg_py; assert pygame.IS_CE; print('Using pygame-ce', pygame.version.ver)"
if errorlevel 1 (
    echo Dependency verification failed. See the messages above.
    pause
    exit /b 1
)

echo.
echo Installation complete. Start the game with "Start Game.cmd".
pause
