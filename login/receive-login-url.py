import os
import subprocess
import sys
import time
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit

launcher_window = import_module("restore-launcher").launcher_window

def firefox_windows():
    result = subprocess.run(
        ["/usr/bin/xdotool", "search", "--onlyvisible", "--class", "^firefox$"],
        capture_output=True, text=True, check=False,
    )
    return set(result.stdout.split())


try:
    os.environ["DISPLAY"] = ":0"
    payload = sys.stdin.buffer.read(32769)
    url = payload.decode("utf-8")
    target = urlsplit(url)
    if (
        len(payload) > 32768
        or any(ord(char) <= 32 or ord(char) == 127 for char in url)
        or target.scheme != "https"
        or target.netloc not in {"login.nexon.com", "accounts.google.com"}
    ):
        sys.exit(1)
    launcher = launcher_window(":1") or launcher_window(":0")
    if not launcher:
        sys.exit(1)
    _, app_id = launcher
    existing = firefox_windows()
    subprocess.run(
        ["/usr/bin/systemd-run", "--user", "--quiet", "--collect",
         "--setenv=DISPLAY=:0", "/usr/bin/flatpak", "run", "org.mozilla.firefox", "--profile",
         str(Path.home() / ".var/app/org.mozilla.firefox/config/mozilla/firefox/nexonplug-decky"),
         "--new-window", url],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    os.write(1, b"1")
    for _ in range(40):
        windows = firefox_windows() - existing
        if windows:
            window = max(windows, key=int)
            subprocess.run(
                ["/usr/bin/xprop", "-id", window, "-f", "STEAM_GAME", "32c",
                 "-set", "STEAM_GAME", app_id],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                ["/usr/bin/xdotool", "windowraise", window, "windowfocus", window],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            break
        time.sleep(0.15)
except (UnicodeError, ValueError, OSError, subprocess.SubprocessError):
    sys.exit(1)
