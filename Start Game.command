#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    echo "The game is not installed yet. Run Setup-Mac.command first."
    if [ -t 0 ]; then printf 'Press Enter to close. '; read -r reply; fi
    exit 1
fi
.venv/bin/python visual_game.py "$@"
game_status=$?
if [ "$game_status" -ne 0 ] && [ -t 0 ]; then
    printf 'Press Enter to close. '; read -r reply
fi
exit "$game_status"
