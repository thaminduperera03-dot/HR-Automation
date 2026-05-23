import sys
import subprocess

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11+ is required. Please install Python 3.11, 3.12, or 3.13.")

subprocess.run(
    [sys.executable, "-m", "uvicorn", "main:app", "--reload", "--port", "8000"],
    check=False,
)
