import os
from pathlib import Path
import subprocess
import sys

directory = Path(__file__).resolve().parent
try:
    message = sys.stdin.buffer.read(16385).decode("utf-8")
    if len(message) > 16384 or not message.lower().startswith("ngm://"):
        sys.exit(1)
    result = subprocess.run(
        [str(directory / "open-ngm.py"), message],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=50,
    )
    os.write(1, b"1" if result.returncode == 0 else b"0")
except (UnicodeError, OSError, subprocess.SubprocessError):
    sys.exit(1)
