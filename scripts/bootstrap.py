#!/usr/bin/env python3
"""Install a checksummed published release into the managed POSIX layout."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

API = "https://api.github.com/repos/daniloscimone/openpilot"
WEB = "https://github.com/daniloscimone/openpilot"
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def trusted(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in HOSTS and p.port in (None, 443) and not p.username and not p.password


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("Unexpected release download host.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit):
    if not trusted(url):
        raise ValueError("Invalid download URL.")
    opener = urllib.request.build_opener(Redirect())
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "openpilot-bootstrap"}), timeout=30) as reply:
        data = reply.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Release asset exceeds its size limit.")
    return data


def assets(version):
    return (f"openpilot-{version}-py3-none-any.whl", f"openpilot-source-{version}.tar.gz", "release.json", "SHA256SUMS")


def choose(releases, tag):
    choices = []
    for item in releases:
        name = item.get("tag_name", "")
        match = TAG.fullmatch(name)
        if not match or item.get("draft") or (tag and tag != name):
            continue
        if set(assets(name[1:])) <= {asset.get("name") for asset in item.get("assets", [])}:
            choices.append((tuple(map(int, match.groups())), name[1:]))
    if not choices:
        raise ValueError("No matching complete published release.")
    return max(choices)[1]


def verify(directory, version, commit):
    hashes = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if match := re.fullmatch(r"([0-9a-f]{64}) [ *]([A-Za-z0-9_.-]+)", line):
            digest, name = match.groups()
            if name in hashes:
                raise ValueError("Duplicate checksum.")
            hashes[name] = digest
    for name in assets(version)[:-1]:
        with (directory / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != hashes.get(name):
                raise ValueError(f"Checksum mismatch: {name}")
    metadata = json.loads((directory / "release.json").read_bytes())
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or (
        metadata.get("version"), metadata.get("commit"), metadata.get("distribution")
    ) != (version, commit, "managed-posix"):
        raise ValueError("Release metadata differs from tag.")
    return metadata


def install(directory, version, commit):
    import fcntl

    root = Path.home() / ".local/share/openpilot"
    releases = root / "releases"
    bindir = Path.home() / ".local/bin"
    current, pilot, alias = root / "current", bindir / "pilot", bindir / "openpilot"
    if any(p.is_symlink() for p in (root, releases, bindir)):
        raise ValueError("Managed paths must be ordinary directories.")
    releases.mkdir(parents=True, exist_ok=True, mode=0o700)
    bindir.mkdir(parents=True, exist_ok=True)
    metadata = verify(directory, version, commit)
    fd = os.open(root / "operation.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(os.path.lexists(p) for p in (current, pilot, alias)):
            raise ValueError("An installation or launcher exists. Use pilot update or inspect it first.")
        stage = Path(tempfile.mkdtemp(prefix=commit[:12] + "-", dir=releases))
        created = []
        try:
            wheel, archive, _, _ = (directory / name for name in assets(version))
            with tarfile.open(archive, "r:gz") as bundle:
                members = bundle.getmembers()
                if len(members) > 10000 or sum(item.size for item in members) > 256 * 1024 * 1024:
                    raise ValueError("Release archive exceeds expansion limits.")
                if any(not (item.isfile() or item.isdir()) for item in members):
                    raise ValueError("Release archive contains links or special files.")
                bundle.extractall(stage, members, filter="data")
            if (stage / "VERSION").read_text().strip() != version:
                raise ValueError("Release source version differs.")
            subprocess.run([sys.executable, stage / "scripts/install.py", "--profile", "full",
                            "--apply", "--confirm", "INSTALL"], cwd=stage, check=True)
            runtime = stage / ".venv-openpilot-full"
            python = runtime / "bin/python"
            subprocess.run([python, "-m", "pip", "install", "--no-index", "--no-deps",
                            "--force-reinstall", wheel], check=True)
            subprocess.run([python, "-m", "pip", "check"], check=True)
            launcher = runtime / "bin/openpilot"
            launcher.write_text("""#!/bin/sh
app_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P) || exit 1
export OPENPILOT_TUI="$app_root/apps/tui/src/index.ts"
exec "$app_root/.venv-openpilot-full/bin/python" -m openpilot.cli "$@"
""", encoding="utf-8")
            launcher.chmod(0o755)
            (runtime / "openpilot-install.json").write_text(json.dumps({
                **metadata, "status": "ready", "profile": "full", "root": str(stage),
            }, indent=2) + "\n", encoding="utf-8")
            current.symlink_to(Path("releases") / stage.name)
            created.append(current)
            with pilot.open("x", encoding="utf-8") as file:
                created.append(pilot)
                file.write('#!/bin/sh\npilot_root="$HOME/.local/share/openpilot"\n'
                           'exec "$pilot_root/current/.venv-openpilot-full/bin/openpilot" "$@"\n')
            pilot.chmod(0o755)
            alias.symlink_to("pilot")
            created.append(alias)
            for command in (pilot, alias):
                if subprocess.check_output([command, "--version"], text=True).strip() != "openpilot. " + version:
                    raise ValueError("Installed CLI version differs.")
            bun = shutil.which("bun", path=str(runtime / "bin") + os.pathsep + os.environ.get("PATH", ""))
            if not bun:
                raise ValueError("The installed release has no Bun executable.")
            subprocess.run([bun, "--eval", 'await import("@opentui/core")'], cwd=stage / "apps/tui", check=True)
        except BaseException:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            shutil.rmtree(stage)
            raise
    print(f"Installed openpilot. {version}. Start: {pilot}")
    print("Add ~/.local/bin to PATH if needed. Use pilot update --beta for previews.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if args.tag and not TAG.fullmatch(args.tag):
        parser.error("Use a published numeric release tag.")
    if sys.version_info[:2] != (3, 12) or os.name != "posix" or os.geteuid() == 0:
        parser.error("Use Python 3.12 on macOS or Linux as a normal user.")
    version = choose(json.loads(fetch(API + "/releases?per_page=50", 8 * 1024 * 1024)), args.tag)
    print(f"Release v{version}; install under ~/.local/share/openpilot and ~/.local/bin.")
    print("Installs full-profile dependencies and Chromium; retains existing models and Ollama.")
    print("Releases 0.4.5 and newer download verified Bun when missing; earlier releases require Bun 1.4.5.")
    if args.plan:
        return
    if not args.yes and (not sys.stdin.isatty() or input("Type INSTALL to proceed: ") != "INSTALL"):
        parser.error("Installation not approved.")
    commit = json.loads(fetch(API + "/commits/v" + version, 8 * 1024 * 1024))["sha"]
    with tempfile.TemporaryDirectory(prefix="openpilot-bootstrap-") as temp:
        directory = Path(temp)
        for name in assets(version):
            print(f"Downloading {name}", flush=True)
            limit = 80 * 1024 * 1024 if name.endswith((".whl", ".tar.gz")) else 64 * 1024
            (directory / name).write_bytes(fetch(f"{WEB}/releases/download/v{version}/{name}", limit))
        install(directory, version, commit)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Installation stopped: {error}", file=sys.stderr)
        raise SystemExit(1) from None
