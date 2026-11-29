#!/usr/bin/env python3
"""Activate a checksummed wheel and matching source in an existing POSIX installation."""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from email import message_from_bytes
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile


def capture(*command, cwd=None, env=None) -> str:
    return subprocess.check_output(command, text=True, cwd=cwd, env=env).strip()


def point(link: Path, target: str) -> None:
    pending = link.with_name("." + link.name + "-" + uuid4().hex)
    pending.symlink_to(target)
    try:
        pending.replace(link)
    finally:
        pending.unlink(missing_ok=True)


def clone(source: Path, target: Path) -> None:
    if not source.is_dir():
        raise FileNotFoundError(f"Missing installed dependency directory {source}")
    if os.uname().sysname == "Darwin":
        subprocess.run(["/bin/cp", "-cR", source, target], check=True)
    else:
        shutil.copytree(source, target, symlinks=True)


def checks(wheel: Path, sums: Path, version: str) -> str:
    expected_name = f"openpilot-{version}-py3-none-any.whl"
    if wheel.name != expected_name:
        raise ValueError(f"Expected wheel {expected_name}.")
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    entries = [line.split() for line in sums.read_text().splitlines()]
    if [digest, expected_name] not in entries:
        raise ValueError("Wheel checksum does not match the release.")
    with ZipFile(wheel) as archive:
        metadata = message_from_bytes(archive.read(f"openpilot-{version}.dist-info/METADATA"))
        if metadata["Name"] != "openpilot" or metadata["Version"] != version:
            raise ValueError("Wheel metadata does not match the source version.")
    return digest


def activate(repo: Path, ref: str, wheel: Path, sums: Path, root: Path, bindir: Path) -> dict:
    if os.name != "posix":
        raise RuntimeError("Use the source installer to update a Windows installation.")
    commit = capture("git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}", cwd=repo)
    project = tomllib.loads(capture("git", "show", f"{commit}:pyproject.toml", cwd=repo))
    version = project["project"]["version"]
    tui_version = json.loads(capture("git", "show", f"{commit}:apps/tui/package.json", cwd=repo))["version"]
    if tui_version != version:
        raise ValueError("Python and OpenTUI version declarations differ.")
    checksum = checks(wheel, sums, version)
    link = root / "current"
    old_target = os.readlink(link)
    releases = root / "releases"
    old = link.resolve()
    if old.parent != releases.resolve():
        raise ValueError("The current installation is outside its release directory.")
    previous = tomllib.loads((old / "pyproject.toml").read_text())
    dependency_fields = ("dependencies", "optional-dependencies")
    if any(previous["project"].get(key) != project["project"].get(key) for key in dependency_fields):
        raise RuntimeError("Use setup to prepare the new Python dependencies before activating.")
    old_bun = (old / "apps/tui/bun.lock").read_bytes()
    new_bun = subprocess.check_output(["git", "show", f"{commit}:apps/tui/bun.lock"], cwd=repo)
    if old_bun != new_bun:
        raise RuntimeError("Use setup to prepare the new OpenTUI dependencies before activating.")
    latest = Path(tempfile.mkdtemp(prefix=commit[:12] + "-", dir=releases))
    raw = subprocess.check_output(["git", "archive", commit], cwd=repo)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        archive.extractall(latest, filter="data")
    env_name = ".venv-openpilot-full"
    runtime = latest / env_name
    clone(old / env_name, runtime)
    clone(old / "apps/tui/node_modules", latest / "apps/tui/node_modules")
    python = runtime / "bin/python"
    subprocess.run([python, "-m", "pip", "install", "--no-index", "--no-deps", "--disable-pip-version-check",
                    wheel.resolve()], cwd=latest, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([python, "-m", "pip", "check"], check=True, stdout=subprocess.DEVNULL)
    launcher = runtime / "bin/openpilot"
    launcher.write_text("""#!/bin/sh
app_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P) || exit 1
export OPENPILOT_TUI="$app_root/apps/tui/src/index.ts"
exec "$app_root/.venv-openpilot-full/bin/python" -m openpilot.cli "$@"
""")
    launcher.chmod(0o755)
    for name in ("pilot", "openpilot"):
        command = bindir / name
        if name == "openpilot" and os.path.lexists(command) and command.resolve() != (bindir / "pilot").resolve():
            raise RuntimeError("An unrelated openpilot command exists. Choose another launcher directory.")
    if not (bindir / "pilot").is_file():
        raise FileNotFoundError("The installed pilot launcher is missing.")
    expected = "openpilot. " + version
    with tempfile.TemporaryDirectory(prefix="openpilot-release-check-") as home:
        env = {**os.environ, "OPENPILOT_HOME": home}
        if capture(launcher, "--version", cwd=latest, env=env) != expected:
            raise RuntimeError("The staged release reported the wrong version.")
        if os.readlink(link) != old_target:
            raise RuntimeError("The active release changed during staging.")
        manifest = {"version": version, "commit": commit, "sha256": checksum, "status": "ready",
                    "profile": "full", "root": str(latest)}
        (runtime / "openpilot-install.json").write_text(json.dumps(manifest, indent=2) + "\n")
        point(link, str(Path("releases") / latest.name))
        alias = bindir / "openpilot"
        created = False
        try:
            if not os.path.lexists(alias):
                alias.symlink_to("pilot")
                created = True
            for name in ("pilot", "openpilot"):
                if capture(bindir / name, "--version", cwd=root, env=env) != expected:
                    raise RuntimeError(f"{name} reported the wrong version.")
        except BaseException:
            point(link, old_target)
            if created:
                alias.unlink()
            raise
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--checksums", type=Path, required=True)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--root", type=Path, default=Path.home() / ".local/share/openpilot")
    parser.add_argument("--bin", type=Path, default=Path.home() / ".local/bin")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", args.ref):
        parser.error("Choose a trusted Git reference.")
    print(json.dumps(activate(args.repo, args.ref, args.wheel, args.checksums, args.root, args.bin), indent=2))


if __name__ == "__main__":
    main()
