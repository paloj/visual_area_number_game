"""Create the local .venv and install the pinned game dependencies.

Runs with the bundled Python (or any Python 3.10+) on Windows, macOS and Linux.
Packages come from installer/wheels with hash checking and no network access.
If the bundled wheels do not fit this computer, it falls back to requirements.txt.
"""
import os
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VENV = ROOT / ".venv"
WHEELS = HERE / "wheels"
LOCK = HERE / "requirements.lock"
MIN_PYTHON = (3, 10)

VERIFY = (
    "import os;"
    "os.environ.setdefault('SDL_VIDEODRIVER', 'dummy');"
    "os.environ.setdefault('SDL_AUDIODRIVER', 'dummy');"
    "import pygame, resvg_py;"
    "assert pygame.IS_CE, 'pygame-ce is required';"
    "pygame.display.init();"
    "print('Using pygame-ce', pygame.version.ver)"
)


def fail(message):
    print()
    print("ERROR:", message)
    sys.exit(1)


def venv_python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(cmd):
    return subprocess.run([str(part) for part in cmd]).returncode == 0


def create_venv():
    print("Creating virtual environment in .venv ...")
    try:
        venv.EnvBuilder(clear=True, with_pip=True).create(VENV)
    except PermissionError:
        fail("Could not replace the existing .venv. Close the game and try again.")
    except Exception as exc:
        fail(f"Could not create the virtual environment: {exc}\n"
             "On Debian/Ubuntu install it with: sudo apt install python3-venv")
    if not venv_python().exists():
        fail("The virtual environment was created without a Python interpreter.")


def install_dependencies():
    pip = [venv_python(), "-m", "pip", "install", "--disable-pip-version-check"]
    if WHEELS.is_dir() and LOCK.is_file():
        print("Installing bundled packages (offline) ...")
        if run(pip + ["--no-index", "--find-links", WHEELS,
                      "--require-hashes", "-r", LOCK]):
            return
        print("The bundled packages do not fit this computer; trying the internet ...")
    if not run(pip + ["-r", ROOT / "requirements.txt"]):
        fail("Dependency installation failed. See the messages above.")


def start_file():
    if os.name == "nt":
        return "Start Game.cmd"
    return "Start Game.command" if sys.platform == "darwin" else "Start Game.sh"


def main():
    print("=== Visual Area Number Game setup ===")
    if sys.version_info < MIN_PYTHON:
        fail("Python 3.10 or newer is required "
             f"(this is {sys.version.split()[0]}).")
    print("Python", sys.version.split()[0], "from", sys.executable)
    create_venv()
    install_dependencies()
    if not run([venv_python(), "-c", VERIFY]):
        fail("Dependency verification failed. See the messages above.")
    print()
    print("Setup complete. Start the game by opening:", start_file())


if __name__ == "__main__":
    main()
