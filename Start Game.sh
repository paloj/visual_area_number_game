#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    echo "The game is not installed yet. Run Setup-Linux.sh first."
    if [ -t 0 ]; then printf 'Press Enter to close. '; read -r _; fi
    exit 1
fi
.venv/bin/python visual_game.py "$@" || {
    if [ -t 0 ]; then printf 'Press Enter to close. '; read -r _; fi
}
