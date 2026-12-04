# Copilot instructions

## Testing

- Run tests with the project's local virtual environment, not the system Python. The system interpreter lacks `pygame` and `resvg_py`, so the suite fails there with import errors unrelated to the code.
- Full suite (Windows):

  ```powershell
  .venv\Scripts\python.exe -m unittest discover -p "test_*.py"
  ```

- Single module, for example: `.venv\Scripts\python.exe -m unittest test_live_dashboard`
