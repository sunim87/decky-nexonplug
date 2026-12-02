import asyncio
import base64
import fcntl
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import tomllib
from contextlib import contextmanager
from pathlib import Path
from urllib.request import Request, urlopen

import decky

PLUGIN = Path(__file__).resolve().parent
HOME = Path(decky.DECKY_USER_HOME)
DATA = HOME / ".local/share/nexonplug-decky"
INSTALLER = DATA / "Install_NGM.exe"
ASSET = "NexonPlug.zip"
INSTALLER_URL = "https://platform.nexon.com/NGM/Bin/Install_NGM.exe"
VERSION = json.loads((PLUGIN / "package.json").read_text(encoding="utf-8"))["version"]


def fetch(url):
    system_ca = Path("/etc/ssl/certs/ca-certificates.crt")
    context = ssl.create_default_context(cafile=str(system_ca) if system_ca.is_file() else None)
    request = Request(url, headers={"User-Agent": "NexonPlug-Decky"})
    return urlopen(request, timeout=30, context=context)


def download(url, target, limit, signature, digest=None, on_progress=None):
    temporary = target.with_suffix(".part")
    checksum = hashlib.sha256()
    size = 0
    try:
        with fetch(url) as response, temporary.open("wb") as output:
            first = response.read(len(signature))
            if first != signature:
                raise ValueError("다운로드 파일 형식이 올바르지 않습니다.")
            output.write(first)
            checksum.update(first)
            size = len(first)
            expected = int(response.headers.get("Content-Length") or 0)
            while chunk := response.read(256 * 1024):
                size += len(chunk)
                if size > limit:
                    raise ValueError("다운로드 파일 크기 제한을 초과했습니다.")
                checksum.update(chunk)
                output.write(chunk)
                if on_progress and expected:
                    on_progress(size, expected)
            if expected and size != expected:
                raise ValueError("다운로드 파일이 불완전합니다.")
        if digest and checksum.hexdigest() != digest:
            raise ValueError("릴리스 파일의 SHA-256 검증에 실패했습니다.")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def installation_lock():
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "launch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("NexonPlug를 종료한 뒤 다시 시도하세요.") from error
        yield


def steam_id(value):
    if not re.fullmatch(r"[0-9]{1,20}", value):
        raise ValueError("Steam 계정을 확인할 수 없습니다.")
    return value


def shortcuts():
    path = DATA / "shortcuts.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_shortcuts(entries):
    temp = DATA / "shortcuts.tmp"
    temp.write_text(json.dumps(entries), encoding="utf-8")
    temp.replace(DATA / "shortcuts.json")


def steam_tool_paths():
    roots = [
        HOME / ".steam/steam",
        HOME / ".local/share/Steam",
        HOME / ".steam/root",
    ]
    libraries = list(roots)
    for root in roots:
        config = root / "steamapps/libraryfolders.vdf"
        if config.is_file():
            contents = config.read_text(encoding="utf-8", errors="replace")
            for path in re.findall(r'(?m)^\s*"path"\s*"((?:\\.|[^"\\])*)"', contents):
                libraries.append(Path(re.sub(r'\\(["\\])', r'\1', path)))
    common = [path / "steamapps/common" for path in dict.fromkeys(libraries)]
    runtimes = {
        "1391110": ("SteamLinuxRuntime_soldier", "Steam Linux Runtime 2.0 (soldier)"),
        "1628350": ("SteamLinuxRuntime_sniper", "Steam Linux Runtime 3.0 (sniper)"),
        "4183110": ("SteamLinuxRuntime_4", "Steam Linux Runtime 4.0"),
    }
    candidates = [
        ("Proton 10.0", "proton_10", "1628350"),
        ("Proton 11.0", "proton_11", "4183110"),
        ("Proton - Experimental", "proton_experimental", None),
    ]
    missing = []
    for name, tool, default_runtime in candidates:
        for library in common:
            proton = library / name / "proton"
            if not proton.is_file():
                continue
            required_runtime = default_runtime
            if required_runtime is None:
                manifest = proton.with_name("toolmanifest.vdf")
                contents = manifest.read_text(encoding="utf-8", errors="replace") if manifest.is_file() else ""
                match = re.search(r'"require_tool_appid"\s*"(\d+)"', contents)
                required_runtime = match[1] if match else None
                if required_runtime not in runtimes:
                    missing.append("Proton Experimental의 Steam Linux Runtime 정보를 확인할 수 없습니다. Steam에서 설치 파일을 확인해 주세요.")
                    continue
            runtime_name, runtime_label = runtimes[required_runtime]
            runtime = next((p / runtime_name / "_v2-entry-point" for p in common
                            if (p / runtime_name / "_v2-entry-point").is_file()), None)
            if runtime:
                client = next(root for root in roots if (root / "steamapps").is_dir())
                return proton, runtime, client, tool
            missing.append(f"{name}에 필요한 {runtime_label}을 Steam 라이브러리에서 설치해 주세요.")
    if missing:
        raise RuntimeError(" ".join(dict.fromkeys(missing)))
    raise RuntimeError("Steam 라이브러리의 도구에서 Proton 10.0, Proton 11.0, Proton Experimental 중 하나를 설치한 뒤 다시 시도하세요.")


def prepare(account, report):
    account = steam_id(account)
    with installation_lock():
        report(5, "Proton과 Steam Linux Runtime을 확인하는 중")
        launcher = install_launch_files()
        installed = DATA / "compatdata/pfx/drive_c/Nexon/NexonPlug"
        already_installed = (installed / "NexonPlug.exe").is_file() and (installed / "libcef.dll").is_file()
        try:
            tools = steam_tool_paths()
        except RuntimeError:
            if not already_installed:
                raise
            tools = None
        if not already_installed:
            install_launcher(launcher, report, tools)
            if not (installed / "NexonPlug.exe").is_file() or not (installed / "libcef.dll").is_file():
                raise RuntimeError(f"NexonPlug 설치 파일을 확인할 수 없습니다. 설치 로그: {DATA / 'install.log'}")
        report(82, "설치된 NexonPlug 파일 확인 완료")
        target = installed / "NexonPlug.exe"
        return {
            "target": str(target),
            "directory": str(installed),
            "wrapper": str(launcher),
            "appId": shortcuts().get(account),
            "protonTool": tools[3] if tools else None,
        }


def install_launch_files():
    for source in [PLUGIN / "launch.sh", *(PLUGIN / "login").iterdir()]:
        if source.suffix not in {".sh", ".py"}:
            continue
        target = DATA / source.name
        temporary = target.with_suffix(".new")
        temporary.write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
        temporary.chmod(0o755)
        temporary.replace(target)
    return DATA / "launch.sh"


def install_launcher(launcher, report, tools):
    for program in ("gamescope", "xdotool", "xwininfo", "timeout"):
        if not shutil.which(program):
            raise RuntimeError(f"백그라운드 설치에 필요한 {program}을 찾을 수 없습니다.")
    report(10, "넥슨 게임 매니저 설치 파일을 다운로드하는 중")
    if not INSTALLER.exists():
        download(INSTALLER_URL, INSTALLER, 512 * 1024 * 1024, b"MZ",
                 on_progress=lambda size, total: report(
                     min(35, 10 + 25 * size // total),
                     f"넥슨 게임 매니저 다운로드 · {size * 100 // total}%"))
    report(38, "전용 Proton 환경을 준비하는 중")
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    env["NEXONPLUG_INSTALL_PROTON"] = str(tools[0])
    env["NEXONPLUG_INSTALL_RUNTIME"] = str(tools[1])
    env["NEXONPLUG_STEAM_CLIENT"] = str(tools[2])
    if original := env.pop("LD_LIBRARY_PATH_ORIG", None):
        env["LD_LIBRARY_PATH"] = original
    else:
        env.pop("LD_LIBRARY_PATH", None)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    stages = {
        "NEXON_STAGE ngm": (46, "넥슨 게임 매니저를 설치하는 중"),
        "NEXON_STAGE launcher": (65, "NexonPlug 런처를 설치하고 시작 화면을 확인하는 중"),
        "NEXON_STAGE verified": (78, "NexonPlug 런처 창 확인 완료"),
    }
    log_path = DATA / "install.log"
    with log_path.open("w", encoding="utf-8") as log, subprocess.Popen(
        ["timeout", "--kill-after=10", "250", "gamescope", "--backend", "headless", "--",
         "bash", str(launcher), "--install"],
        cwd=DATA, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    ) as process:
        for line in process.stdout:
            log.write(line)
            stage = stages.get(line.strip())
            if stage:
                report(*stage)
        if process.wait() != 0:
            raise RuntimeError(f"NexonPlug 설치를 완료하지 못했습니다. 설치 로그: {log_path}")


def version_tuple(value):
    match = re.fullmatch(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value)
    if not match:
        raise ValueError("릴리스 버전은 v1.2.3 형식이어야 합니다.")
    return tuple(map(int, match.groups()))


def get_mako_multiplier():
    path = DATA / "mako-azurpromilia.toml"
    if path.is_file():
        for profile in tomllib.loads(path.read_text(encoding="utf-8")).get("profile", []):
            if profile.get("name") == "AzurPromilia":
                return profile.get("multiplier") if profile.get("frame_generation_enabled") else 0
    return None


def set_mako_multiplier(multiplier):
    if type(multiplier) is not int or multiplier not in (0, 2, 3):
        raise ValueError("MAKO는 OFF, 2배, 3배 중에서 선택할 수 있습니다.")
    path = DATA / "mako-azurpromilia.toml"
    if multiplier == 0 and not path.is_file():
        return None
    mako = HOME / ".local/bin/mako-run"
    if multiplier != 0 and not os.access(mako, os.X_OK):
        raise RuntimeError("MAKO Decky에서 MAKO Renderer를 먼저 설치해 주세요.")
    source = path.read_text(encoding="utf-8") if path.is_file() else (
        'version = 2\ncurrent_profile = "mako"\n\n[[profile]]\nname = "mako"\n'
        'scaling_enabled = false\nframe_generation_enabled = false\n'
        'frame_generation_provisioned = false\n'
    )
    pattern = r'(?ms)^\[\[profile\]\]\s*\nname\s*=\s*"AzurPromilia"\s*\n.*?(?=^\[\[profile\]\]|\Z)'
    if not re.search(pattern, source):
        if multiplier == 0:
            return None
        source = source.rstrip() + (
            '\n\n[[profile]]\nname = "AzurPromilia"\n'
            'active_in = ["AzurPromilia.exe", "AzurPromilia.ex"]\n'
            'frame_generation_model = "mako-fg"\nmako_fg_mode = "extra-performance"\n'
            'scaling_enabled = false\n'
        )

    def update_profile(match):
        profile = match.group().rstrip()
        settings = {"frame_generation_enabled": "false"} if multiplier == 0 else {
            "frame_generation_provisioned": "true",
            "frame_generation_enabled": "true",
            "adaptive": "false",
            "multiplier": str(multiplier),
        }
        for key, value in settings.items():
            line = f"{key} = {value}"
            profile, count = re.subn(rf"(?m)^{key}\s*=[^\n]*$", lambda _: line, profile)
            if not count:
                profile += "\n" + line
        return profile + "\n\n"

    updated = re.sub(pattern, update_profile, source, count=1)
    tomllib.loads(updated)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(updated, encoding="utf-8")
    temporary.replace(path)
    if multiplier == 0:
        return None
    return {"config": str(path), "mako": str(mako), "wrapper": str(DATA / "launch.sh")}


def update():
    config = PLUGIN / "release-repository.txt"
    repo = config.read_text(encoding="utf-8").strip() if config.exists() else ""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo):
        raise RuntimeError("이 빌드에 GitHub 릴리스 저장소가 설정되어 있지 않습니다.")
    with fetch(f"https://api.github.com/repos/{repo}/releases/latest") as response:
        release = json.load(response)
    tag = release["tag_name"]
    if version_tuple(tag) <= version_tuple(VERSION):
        return {"version": VERSION, "path": None}
    asset = next((item for item in release["assets"] if item["name"] == ASSET), None)
    if not asset:
        raise RuntimeError(f"{tag} 릴리스에 {ASSET} 파일이 없습니다.")
    digest = re.fullmatch(r"sha256:([0-9a-f]{64})", asset.get("digest") or "")
    if not digest:
        raise RuntimeError("GitHub 릴리스에 파일 검증용 SHA-256이 없습니다.")
    directory = HOME / "Downloads"
    directory.mkdir(exist_ok=True)
    target = directory / f"NexonPlug-{tag}.zip"
    download(f"https://github.com/{repo}/releases/download/{tag}/{ASSET}", target,
             32 * 1024 * 1024, b"PK\x03\x04", digest[1])
    return {"version": tag, "path": str(target)}


class Plugin:
    async def _main(self):
        self.operations = asyncio.Lock()
        self.install_progress = {"percent": 0, "text": ""}

    async def prepare(self, account, consent):
        if consent is not True:
            return {"error": "설치 약관 동의가 필요합니다."}
        async with self.operations:
            def report(percent, text):
                self.install_progress = {"percent": percent, "text": text}

            self.install_progress = {"percent": 0, "text": ""}
            try:
                return await asyncio.to_thread(prepare, account, report)
            except Exception as error:
                decky.logger.exception("NexonPlug installation failed")
                return {"error": str(error) or type(error).__name__}

    async def get_install_progress(self):
        return self.install_progress

    async def save_shortcut(self, account, app_id):
        async with self.operations:
            entries = shortcuts()
            entries[steam_id(account)] = app_id
            save_shortcuts(entries)

    async def save_icon(self, image):
        async with self.operations:
            if len(image) > 256_000:
                raise ValueError("아이콘이 너무 큽니다.")
            payload = base64.b64decode(image, validate=True)
            if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("PNG 아이콘이 필요합니다.")
            icon = DATA / "icon.png"
            icon.write_bytes(payload)
            return str(icon)

    async def get_shortcut(self, account):
        return shortcuts().get(steam_id(account))

    async def get_mako_multiplier(self):
        return get_mako_multiplier()

    async def set_mako_multiplier(self, account, multiplier):
        async with self.operations:
            account = steam_id(account)
            if multiplier != 0 and not shortcuts().get(account):
                raise RuntimeError("NexonPlug를 먼저 설치해 주세요.")
            return set_mako_multiplier(multiplier)

    async def delete_installation(self, account):
        async with self.operations:
            await asyncio.to_thread(self._delete_files, steam_id(account))

    @staticmethod
    def _delete_files(account):
        with installation_lock():
            other_accounts = set(shortcuts()) - {account}
            if other_accounts:
                return
            prefix = DATA / "compatdata"
            if prefix.exists():
                shutil.rmtree(prefix)
            for name in ("Install_NGM.exe", "Install_NexonPlug.exe", "launch.sh", "icon.png"):
                (DATA / name).unlink(missing_ok=True)

    async def forget_shortcut(self, account):
        async with self.operations:
            entries = shortcuts()
            entries.pop(steam_id(account), None)
            save_shortcuts(entries)

    async def check_update(self):
        async with self.operations:
            return await asyncio.to_thread(update)
