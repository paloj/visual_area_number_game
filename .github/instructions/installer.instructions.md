---
applyTo: "installer/**,tools/build_installer.py,tools/verify_installer.py,test_installer.py,requirements.txt,Start Game.*,.github/workflows/installer.yml"
---

# Installer changes

The cross-platform installer must never break. Before editing these files, read
[installer/SPEC.md](../../installer/SPEC.md) and follow its invariants.

- Run `.venv\Scripts\python.exe -m unittest test_installer` after every change.
- Run `.venv\Scripts\python.exe tools\verify_installer.py` (full build + end-to-end run of the real setup) before finishing; it must print `INSTALLER VERIFICATION PASSED`.
- Dependency changes go through `tools\build_installer.py --relock`; never hand-edit `installer/requirements.lock` or `installer/runtimes.json`.
- Never weaken or skip a verification check to get it to pass.
