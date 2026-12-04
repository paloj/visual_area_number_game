#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    echo "The game is not installed yet. Run Setup-Mac.command first."
    printf 'Press Enter to close. '; read -r _
    exit 1
fi
.venv/bin/python visual_game.py "$@" || { printf 'Press Enter to close. '; read -r _; }
