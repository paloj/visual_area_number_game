VISUAL AREA NUMBER GAME - INSTALL
=================================

1. Extract this zip completely (do not run files from inside the zip).
2. Run the setup file for your computer. Nothing else is needed: Python and
   every package are included and no internet connection is used.

   Windows : double-click  Setup-Windows.bat
             (if SmartScreen warns, choose "More info" -> "Run anyway")
   macOS   : double-click  Setup-Mac.command
             (if macOS blocks it, right-click it -> Open -> Open;
              or in Terminal run:  sh Setup-Mac.command)
   Linux   : right-click Setup-Linux.sh -> "Run as a Program",
             or in a terminal run:  sh Setup-Linux.sh

3. Start the game:

   Windows : Start Game.cmd
   macOS   : Start Game.command  (or: sh "Start Game.command")
   Linux   : Start Game.sh       (or: sh "Start Game.sh")

Notes
- Setup creates a private ".venv" folder here and does not change your system.
- If you move or rename this folder, run the setup file again.
- Your results are stored in the "saves" folder. Keep it when updating.
- Supported: Windows 10/11 (64-bit), macOS 11+ (Intel and Apple Silicon),
  Linux with glibc (x86_64 and ARM64). Other systems need Python 3.10+
  installed and an internet connection; setup then falls back to that.
- To uninstall, delete this folder.
