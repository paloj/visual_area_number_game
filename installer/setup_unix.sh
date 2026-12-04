#!/bin/sh
# Shared macOS/Linux setup. Started by Setup-Mac.command or Setup-Linux.sh.
cd "$(dirname "$0")/.." || exit 1
ROOT=$(pwd)

finish() {
    if [ -t 0 ]; then
        printf '\nPress Enter to close this window. '
        read -r _
    fi
    exit "$1"
}

if [ ! -f installer/setup.py ]; then
    echo "Setup files are missing. Extract the whole zip first, then run setup again."
    finish 1
fi

# Files from a downloaded zip are quarantined by macOS; clear it so Python can run.
if [ "$(uname -s)" = "Darwin" ]; then
    xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null || true
fi

case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) KEY=macos-arm64 ;;
    Darwin-x86_64) KEY=macos-x64 ;;
    Linux-x86_64) KEY=linux-x64 ;;
    Linux-aarch64 | Linux-arm64) KEY=linux-arm64 ;;
    *) KEY= ;;
esac

PY=
ARCHIVE="installer/runtime/$KEY.tar.gz"
if [ -n "$KEY" ] && [ -f "$ARCHIVE" ]; then
    BUNDLED="$ROOT/.runtime/python/bin/python3"
    if ! "$BUNDLED" -c "pass" >/dev/null 2>&1; then
        echo "Unpacking bundled Python ..."
        rm -rf .runtime
        mkdir -p .runtime
        tar -xzf "$ARCHIVE" -C .runtime || true
    fi
    if "$BUNDLED" -c "pass" >/dev/null 2>&1; then
        PY=$BUNDLED
    else
        echo "The bundled Python does not run on this system; looking for another one."
    fi
fi

if [ -z "$PY" ]; then
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
            PY=$(command -v "$candidate")
            break
        fi
    done
fi

if [ -z "$PY" ]; then
    echo "No usable Python was found."
    echo "Install Python 3.10 or newer from https://www.python.org/downloads/ and run setup again."
    finish 1
fi

"$PY" installer/setup.py
finish $?
