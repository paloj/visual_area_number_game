@echo off
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Please install the game dependencies using the instructions in README.md.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0visual_game.py" %*
set "game_status=%errorlevel%"
if not "%game_status%"=="0" pause
exit /b %game_status%
