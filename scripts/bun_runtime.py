"""Download a pinned Bun executable without changing the system installation."""
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "1.4.5"
ASSETS = {
    ("Darwin", "arm64"): ("bun-darwin-aarch64", "b5d6bc2e13caf14e57c89661e89efd073ff16165b41bfe43882616410609cd10"),
    ("Darwin", "x86_64"): ("bun-darwin-x64-baseline", "fb0121739a7e80e7511b6bfe4d2116422b48ba18a013acadef0c425348e95891"),
    ("Linux", "arm64"): ("bun-linux-aarch64", "18656a3bf0ea5641f5796ae4213b75255579a70a0fded2f337933785568cdf84"),
    ("Linux", "x86_64"): ("bun-linux-x64-baseline", "dcb23a18a1c2fff12d57bcef696dbbb42eb67fde29f43816ecb595459a24c463"),
    ("Windows", "arm64"): ("bun-windows-aarch64", "41f57d49c3c6811888d9633c569e40b4eb1f7e92b5e5336e3abd3af03187d77a"),
    ("Windows", "x86_64"): ("bun-windows-x64-baseline", "3c081c73865e7a3453a9d514cc2ba3d699880621bcf67bb17241ff5194cb1d4b"),
}
MUSL = {
    "arm64": ("bun-linux-aarch64-musl", "d655765d3a0c0fdf707e27c7aa1a4f2c84f1bbc1f759db7e6e3d3c5be414396c"),
    "x86_64": ("bun-linux-x64-musl-baseline", "96fb94108eed872ff623ed39007d6b5699a83a5d0086fcfba84921c18145e3e6"),
}
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def asset():
    system = platform.system()
    machine = platform.machine().lower()
    machine = {"aarch64": "arm64", "amd64": "x86_64"}.get(machine, machine)
    selected = (MUSL.get(machine) if system == "Linux" and platform.libc_ver()[0] == "musl"
                else ASSETS.get((system, machine)))
    if not selected:
        raise ValueError(f"No verified Bun build for {system}/{machine}.")
    return selected


def compatible(path):
    if not path or not Path(path).is_file():
        return False
    try:
        return subprocess.check_output([str(path), "--version"], text=True, timeout=15).strip() == VERSION
    except (OSError, subprocess.SubprocessError):
        return False


def trusted(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in HOSTS and p.port in (None, 443) and not p.username and not p.password


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("Unexpected Bun download host.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(name, expected, target):
    url = f"https://github.com/oven-sh/bun/releases/download/bun-v{VERSION}/{name}.zip"
    opener = urllib.request.build_opener(Redirect())
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        archive = Path(temp) / "bun.zip"
        digest = hashlib.sha256()
        total = 0
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "openpilot-installer"}), timeout=60) as reply:
            with archive.open("wb") as file:
                while chunk := reply.read(1024 * 1024):
                    total += len(chunk)
                    if total > 80 * 1024 * 1024:
                        raise ValueError("Bun archive exceeds its size limit.")
                    digest.update(chunk)
                    file.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("Bun archive checksum mismatch.")
        with zipfile.ZipFile(archive) as bundle:
            member = bundle.getinfo(f"{name}/{target.name}")
            if member.file_size > 200 * 1024 * 1024 or member.is_dir():
                raise ValueError("Unexpected Bun executable size.")
            pending = Path(temp) / target.name
            with bundle.open(member) as source, pending.open("wb") as dest:
                shutil.copyfileobj(source, dest)
        pending.chmod(0o755)
        if not compatible(pending):
            raise ValueError("Downloaded Bun did not report the expected version.")
        pending.replace(target)


def ensure(bindir, *, offline=False):
    target = bindir / ("bun.exe" if os.name == "nt" else "bun")
    if target.is_symlink():
        raise ValueError("Refusing to overwrite a linked Bun executable.")
    if compatible(target):
        return str(target)
    found = shutil.which("bun")
    if os.environ.get("OPENPILOT_MANAGED_BUN") != "1" and compatible(found):
        return found
    if offline:
        raise ValueError(f"Offline installation requires Bun {VERSION} in PATH.")
    name, expected = asset()
    print(f"Downloading Bun {VERSION} ({name}); verifying SHA-256...", flush=True)
    download(name, expected, target)
    return str(target)
