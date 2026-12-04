# Installer specification (read before touching installer-related files)

Audience: AI agents and maintainers. This is the contract for the shareable
installer. **The installer must never break**: every change to it, to
`requirements.txt`, or to game imports must pass the verification in
[Required verification](#required-verification) before it is considered done.

## Goal

One zip, `dist/VisualAreaGame-Setup-<version>.zip`, that a non-technical person
extracts and installs by double-clicking one file on **Windows 10/11 x64, macOS
11+ (Intel and Apple Silicon), Linux glibc (x86_64 and ARM64)**. No system Python
and no internet are needed. Setup creates a local `.venv` and installs pinned
packages from bundled wheels. The game then starts from a `Start Game.*` file.

## Layout

| Path | Role |
| --- | --- |
| `tools/build_installer.py` | Builds the zip. `--relock` refreshes pins. `--platforms` limits OSes. |
| `tools/verify_installer.py` | End-to-end verifier (static checks for all platforms, runtime checks for the host OS). |
| `test_installer.py` | Fast offline guards (pins, platform keys, dependency coverage). Part of the normal test suite. |
| `installer/requirements.lock` | Pinned packages with SHA-256 of every platform wheel. Generated; never hand-edit. LF endings. |
| `installer/runtimes.json` | Pinned python-build-standalone release, per-platform archive name and SHA-256. Generated. LF endings. |
| `installer/setup.py` | Shared setup logic, **stdlib only**, runs under bundled or system Python 3.10+. Creates `.venv`, installs offline, verifies. |
| `installer/setup_unix.sh` | POSIX `sh` logic: platform detection, unpack runtime to `.runtime/`, fallback to system Python, call `setup.py`. |
| `installer/Setup-Windows.bat`, `Setup-Mac.command`, `Setup-Linux.sh` | Thin user entry points copied to the zip root. |
| `installer/README-FIRST.txt` | End-user instructions copied to the zip root. |
| `Start Game.cmd`, `Start Game.command`, `Start Game.sh` | Launchers in the project root (shipped). |
| `.github/workflows/installer.yml` | CI: builds the zip and verifies it on Windows, Linux x64/ARM64 and macOS. |

Zip layout: everything is under `VisualAreaGame/`; runtimes in
`installer/runtime/<platform>.tar.gz`; wheels flat in `installer/wheels/`.
Platform keys: `windows-x64`, `linux-x64`, `linux-arm64`, `macos-x64`, `macos-arm64`.
They are defined in `PLATFORMS` in `build_installer.py` and mirrored in
`setup_unix.sh` and `Setup-Windows.bat`; keep all three in sync
(`test_installer.py` enforces this).

## Invariants (do not violate)

1. Setup works **offline**: `pip install --no-index --find-links installer/wheels --require-hashes -r installer/requirements.lock`. The online `requirements.txt` fallback is only for unsupported systems.
2. Every downloaded artifact is verified against a committed SHA-256 pin. Never add unpinned downloads.
3. The wheel ABI must match the bundled Python minor (`cpXY` or `abi3`). Changing the Python minor requires `--relock` and a full verify.
4. `installer/setup.py` uses only the standard library. Shell logic stays POSIX `sh` (no bash-isms); batch logic must work on stock Windows 10 (`tar.exe` is used to unpack).
5. Setup never touches anything outside the extracted folder. It may recreate `.venv` and `.runtime/`. It must **never** modify or delete `saves/`.
6. Setup is idempotent and safe to re-run (also after the folder is moved).
7. Line endings in the zip: `.sh`/`.command` = LF, `.bat` = CRLF (builder normalizes; `.gitattributes` enforces in git). Scripts and `.command` files are stored with mode 0755.
8. Only `pygame-ce` (never plain `pygame`) and `resvg-py` are runtime dependencies. `numberadding.py` is a legacy prototype with its own dependencies and is not covered.
9. The zip excludes tests, `saves/`, hidden files, `.venv`, `.runtime`, `dist/`, `make_zip.bat` and `Install Game.bat`.
10. `tools/verify_installer.py` must keep `PIP_NO_INDEX=1` in its environment so an offline-install regression cannot be hidden by an internet fallback.

## Required verification

Run from the repo root with the project venv (Windows paths shown; use `.venv/bin/python` elsewhere).

1. Fast guards (always, ~1 s):
   `.venv\Scripts\python.exe -m unittest test_installer`
2. Full end-to-end (required whenever anything under `installer/`, `tools/`, `requirements.txt`, `Start Game.*`, `app_version.py` or the set of game modules/imports changes; also before sharing a build):
   `.venv\Scripts\python.exe tools\verify_installer.py`
   This builds the zip, checks it statically for all five platforms, then extracts it, runs the real setup for the **host OS** with the internet disabled, imports every game module, launches the game under a dummy display for 6 s, re-runs setup, and confirms `saves/` survives. It must print `INSTALLER VERIFICATION PASSED`.
3. Other OSes: CI (`installer.yml`) runs step 2 on Windows, Ubuntu x64, Ubuntu ARM64 and macOS. A change is not done until CI is green. On Windows, Linux can also be checked locally through WSL:
   `wsl -d Ubuntu-24.04 -- python3 /mnt/d/<repo>/tools/verify_installer.py --zip /mnt/d/<repo>/dist/<zip>`
4. Full project test suite: `.venv\Scripts\python.exe -m unittest discover -p "test_*.py"`.

Never weaken a check to make it pass. If a check fails, fix the installer or, if
the check is genuinely wrong, fix the check and add a test showing why.

## Common changes

- **Adding a runtime dependency**: add it to `requirements.txt`; add the import-to-package mapping in `IMPORT_TO_PACKAGE` in `test_installer.py`; run `tools\build_installer.py --relock`; commit the updated `installer/requirements.lock`; run the full verification. If the package has no wheel for some platform/ABI, relock fails: choose another version or package, never ship an sdist build.
- **Updating Python or packages**: `tools\build_installer.py --relock` (optionally `--python-minor 3.13`), review the diff of `runtimes.json` and `requirements.lock`, then full verification. Check that `README.md` and `README-FIRST.txt` still state correct versions and platform support.
- **Adding or renaming a platform**: update `PLATFORMS`, `setup_unix.sh` / `Setup-Windows.bat`, `wheel_fits` in `verify_installer.py`, the CI matrix, the docs, then relock.
- **Adding game files**: root-level non-hidden files ship automatically. Subfolders do not ship; extend `project_files()` in `build_installer.py` deliberately and add a test.
- **Releasing**: bump `app_version.py`, run the full verification, share only a zip that passed it.

## Known limits

- The zip is not code-signed or notarized: Windows SmartScreen and macOS Gatekeeper may warn on first run (documented in `README-FIRST.txt`).
- The bundled Linux Python needs glibc; musl systems fall back to a system Python plus internet.
- Build requires internet (PyPI and GitHub); end users do not.
