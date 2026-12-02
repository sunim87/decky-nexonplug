import json
import shutil
import subprocess
from pathlib import Path


def write(path, contents):
    if path.is_file() and path.read_text() == contents:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents)
    return True


def setup():
    home = Path.home()
    data = Path(__file__).resolve().parent
    firefox = home / ".var/app/org.mozilla.firefox"
    bridge = firefox / "data/nexonplug"
    bridge.mkdir(parents=True, exist_ok=True)
    helper = bridge / "send-return.py"
    write(helper, (data / helper.name).read_text())
    helper.chmod(0o700)

    profile = firefox / "config/mozilla/firefox/nexonplug-decky"
    write(profile / "user.js", """user_pref("widget.use-xdg-desktop-portal.open-uri", 0);
user_pref("network.protocol-handler.external.ngm", true);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
""")
    handlers = profile / "handlers.json"
    if not handlers.is_file():
        write(handlers, json.dumps({
            "defaultHandlersVersion": {},
            "mimeTypes": {},
            "schemes": {"ngm": {"action": 2, "ask": False, "handlers": [
                {"name": "NexonPlug", "path": str(helper)},
            ]}},
            "isDownloadsImprovementsAlreadyMigrated": True,
        }))

    applications = firefox / "data/applications"
    if write(applications / "nexonplug-return.desktop", f"""[Desktop Entry]
Type=Application
Name=NexonPlug
Exec=/usr/bin/python3 "{helper}" %u
MimeType=x-scheme-handler/ngm;
NoDisplay=true
"""):
        if shutil.which("update-desktop-database"):
            subprocess.run(["update-desktop-database", str(applications)], check=True)
        subprocess.run(["flatpak", "run", "--command=gio", "org.mozilla.firefox",
                        "mime", "x-scheme-handler/ngm", "nexonplug-return.desktop"], check=True)

    units = home / ".config/systemd/user"
    services = (
        ("browser", data / "login-browser.sock", "receive-login-url.py", 12),
        ("return", bridge / "return.sock", "receive-login-return.py", 55),
    )
    changed = False
    sockets = []
    for name, socket, script, timeout in services:
        unit = f"nexonplug-login-{name}"
        sockets.append(f"{unit}.socket")
        changed |= write(units / f"{unit}.socket", f"""[Socket]
ListenStream={socket}
SocketMode=0600
Accept=yes
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
""")
        changed |= write(units / f"{unit}@.service", f"""[Service]
ExecStart=/usr/bin/python3 "{data / script}"
StandardInput=socket
StandardOutput=socket
RuntimeMaxSec={timeout}
ExitType=cgroup
""")
    if changed:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "start", *sockets], check=True)


if __name__ == "__main__":
    setup()
