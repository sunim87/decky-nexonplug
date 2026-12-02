#!/usr/bin/python3
import os
import sys
from pathlib import Path
from subprocess import DEVNULL, Popen, TimeoutExpired
from urllib.parse import urlsplit

from importlib import import_module
restore = import_module("restore-launcher").restore

data = Path(__file__).resolve().parent / "compatdata"

def status(stage):
    try:
        (data.parent / "login-return-status").write_text(stage + "\n")
    except OSError:
        pass

steam = (Path.home() / ".steam/steam").resolve()
if len(sys.argv) != 2:
    sys.exit(2)
uri = sys.argv[1]
if not 0 < len(uri) <= 16384 or not uri.lower().startswith("ngm://") or any(c.isspace() or ord(c) < 32 for c in uri):
    sys.exit(2)
if urlsplit(uri).scheme != "ngm":
    sys.exit(2)

status("received")

for proc in Path("/proc").glob("[0-9]*"):
    try:
        argv = (proc / "cmdline").read_bytes().split(b"\0")
        if not argv[0].lower().endswith(b"nexonplug.exe") or any(x.startswith(b"--type=") for x in argv[1:]):
            continue
        fields = dict(v.split(b"=", 1) for v in (proc / "environ").read_bytes().split(b"\0") if b"=" in v)
        prefix = Path(os.fsdecode(fields.get(b"WINEPREFIX", b"/")))
        if prefix.resolve() != (data / "pfx").resolve():
            continue
        paths = [Path(v) for v in os.fsdecode(fields.get(b"STEAM_COMPAT_TOOL_PATHS", b"")).split(":") if v]
        proton = next(v / "proton" for v in paths if (v / "proton").is_file())
        runtime = next(v / "_v2-entry-point" for v in paths if (v / "_v2-entry-point").is_file())
    except (OSError, StopIteration, ValueError):
        continue
    env = os.environ.copy()
    keep = ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "SteamAppId", "SteamGameId",
            "STEAM_COMPAT_APP_ID", "STEAM_COMPAT_TOOL_PATHS")
    for var in keep:
        if var.encode() in fields:
            env[var] = os.fsdecode(fields[var.encode()])
    env["STEAM_COMPAT_DATA_PATH"] = str(data)
    env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(steam)
    ngm = data / "pfx/drive_c/ProgramData/Nexon/NGM/NGM64.exe"
    if not ngm.is_file():
        sys.exit(3)
    callback = Popen(
        [str(runtime), "--verb=run", "--", str(proton), "runinprefix", str(ngm), uri],
        cwd=ngm.parent, env=env, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
    )
    status("ngm-running")
    try:
        result = callback.wait(timeout=45)
    except TimeoutExpired:
        status("ngm-still-running")
        sys.exit(6)
    if result:
        status(f"ngm-exited-{result}")
        sys.exit(5)
    status("ngm-exited-ok-launcher-focused" if restore(env.get("DISPLAY", ":1")) else "ngm-exited-ok")
    sys.exit(0)
status("launcher-not-running")
sys.exit(4)
