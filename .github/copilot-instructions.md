# Copilot instructions

## Testing

- Run tests with the project's local virtual environment, not the system Python. The system interpreter lacks `pygame` and `resvg_py`, so the suite fails there with import errors unrelated to the code.
- Full suite (Windows):

  ```powershell
  .venv\Scripts\python.exe -m unittest discover -p "test_*.py"
  ```

- Single module, for example: `.venv\Scripts\python.exe -m unittest test_live_dashboard`

## Installer

- The shareable cross-platform installer is defined in [installer/SPEC.md](../installer/SPEC.md); read it before touching `installer/`, `tools/`, `requirements.txt`, `Start Game.*`, or adding a third-party import.
- It must never break: after such changes run `.venv\Scripts\python.exe -m unittest test_installer` and `.venv\Scripts\python.exe tools\verify_installer.py` (must print `INSTALLER VERIFICATION PASSED`). CI (`.github/workflows/installer.yml`) verifies Windows, Linux and macOS.
