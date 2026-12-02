import os
import re
import subprocess


def xcmd(display, *args):
    return subprocess.run(
        args, env=dict(os.environ, DISPLAY=display),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ).stdout.strip()


def launcher_window(display):
    windows = xcmd(display, "/usr/bin/xdotool", "search", "--onlyvisible",
                   "--name", "^(넥슨플러그|NEXON PLUG)$").split()
    mapping = xcmd(":0", "/usr/bin/xprop", "-root", "GAMESCOPE_FOCUSABLE_WINDOWS")
    fields = re.findall(r"\d+", mapping.partition("=")[2])
    for window, app_id, _ in zip(fields[::3], fields[1::3], fields[2::3]):
        if window in windows:
            return window, app_id
    return None


def restore(display):
    candidate = launcher_window(display)
    if not candidate:
        return False
    launcher, app_id = candidate
    focused = xcmd(":0", "/usr/bin/xprop", "-root", "GAMESCOPE_FOCUSED_WINDOW")
    match = re.search(r"= (\d+)$", focused)
    if match:
        window = match[1]
        props = xcmd(":0", "/usr/bin/xprop", "-id", window, "WM_CLASS", "STEAM_GAME")
        if '"firefox"' in props and f"STEAM_GAME(CARDINAL) = {app_id}" in props.splitlines():
            xcmd(":0", "/usr/bin/xprop", "-id", window, "-remove", "STEAM_GAME")
    xcmd(display, "/usr/bin/xdotool", "windowraise", launcher, "windowfocus", launcher)
    return xcmd(":0", "/usr/bin/xprop", "-root", "GAMESCOPE_FOCUSED_WINDOW").endswith(f"= {launcher}")


if __name__ == "__main__":
    import sys
    sys.exit(0 if restore(sys.argv[1]) else 1)
