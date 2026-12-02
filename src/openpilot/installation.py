"""Activate a release in an installation with current and releases directories."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from . import __version__
from .config import home, load_settings
from .ollama_runtime import ARCHIVE_SHA256
from .ollama_runtime import VERSION as OLLAMA_VERSION
from .providers import SERVICE, credential_slot
from .updates import asset_names, check_release, download_release, verify_assets
from .versioning import Version

ENVIRONMENT = ".venv-openpilot-full"
DATA_PATHS = {
    "config": ("settings.json",),
    "sessions": ("sessions.sqlite3", "sessions.sqlite3-wal", "sessions.sqlite3-shm"),
    "logs": ("logs",),
    "browser": ("browser-profile",),
    "models": ("ollama-models",),
    "cache": ("cache",),
}


class ManagedInstallation:
    def __init__(self, root: Path):
        self.root = root
        self.current = root / "current"
        self.releases = root / "releases"
        self.bin = root.parent.parent / "bin"

    @classmethod
    def running(cls) -> "ManagedInstallation | None":
        env = Path(sys.prefix).resolve()
        if os.name != "posix" or env.name != ENVIRONMENT or env.parent.parent.name != "releases":
            return None
        root = cls(env.parent.parent.parent)
        if not root.current.is_symlink() or root.current.resolve() != env.parent:
            return None
        if not (env / "openpilot-install.json").is_file():
            return None
        return root

    @contextmanager
    def lock(self, *, exclusive: bool) -> Iterator[None]:
        import fcntl

        path = self.root / "operation.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, mode=0o600)
        with os.fdopen(fd, "rb") as file:
            try:
                fcntl.flock(file, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("Stop active tasks and wait for any other update to finish.") from None
            yield

    def active_release(self) -> Path:
        current = self.current.resolve(strict=True)
        if not self.current.is_symlink() or current.parent != self.releases.resolve(strict=True):
            raise ValueError("The active runtime is outside the managed releases directory.")
        record = json.loads((current / ENVIRONMENT / "openpilot-install.json").read_bytes())
        if record.get("root") != str(current) or record.get("status") != "ready":
            raise ValueError("The active installation has no matching ownership manifest.")
        return current

    def point(self, target: str) -> None:
        pending = self.current.with_name(".current-" + uuid4().hex)
        pending.symlink_to(target, target_is_directory=True)
        try:
            pending.replace(self.current)
        finally:
            pending.unlink(missing_ok=True)

    def activate(self, artifacts: Path, metadata: dict, emit: Callable[[dict], None]) -> dict:
        version = Version.parse(metadata["version"])
        commit = metadata["commit"]
        verify_assets(artifacts, version, commit)
        wheel, archive, _ = (artifacts / name for name in asset_names(version))
        with self.lock(exclusive=True):
            old = self.active_release()
            target = os.readlink(self.current)
            previous = self.version(old)
            if Version.parse(previous) >= version:
                raise RuntimeError("The running installation already reports this release or a newer one.")
            stage = Path(tempfile.mkdtemp(prefix=f"{commit[:12]}-", dir=self.releases))
            activated = False
            try:
                emit({"phase": "installing", "previous": previous, "version": str(version)})
                self.stage_release(stage, old, wheel, archive, metadata)
                emit({"phase": "health_checks"})
                self.health(stage, str(version))
                if os.readlink(self.current) != target:
                    raise RuntimeError("The active release changed during staging.")
                emit({"phase": "switching"})
                self.point(str(Path("releases") / stage.name))
                activated = True
                for launcher in ("pilot", "openpilot"):
                    self.check_cli(self.bin / launcher, str(version))
            except BaseException:
                if activated:
                    self.point(target)
                shutil.rmtree(stage)
                raise
        return {"phase": "complete", "previous": previous, "version": str(version), "commit": commit}

    @staticmethod
    def version(source: Path) -> str:
        version = source / "VERSION"
        if version.is_file():
            return str(Version.parse(version.read_text().strip()))
        return tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"]

    def stage_release(self, stage: Path, old: Path, wheel: Path, archive: Path, metadata: dict) -> None:
        with tarfile.open(archive, "r:gz") as bundle:
            members = bundle.getmembers()
            if len(members) > 10000 or sum(member.size for member in members) > 256 * 1024 * 1024:
                raise ValueError("The source archive exceeds the expansion limit.")
            if any(not (member.isfile() or member.isdir()) for member in members):
                raise ValueError("The source archive contains a link or special file.")
            bundle.extractall(stage, members, filter="data")
        version = Version.parse(metadata["version"])
        current = tomllib.loads((old / "pyproject.toml").read_text())["project"]
        candidate = tomllib.loads((stage / "pyproject.toml").read_text())["project"]
        tui = json.loads((stage / "apps/tui/package.json").read_text())
        if (self.version(stage), candidate["version"], tui["version"]) != (
            str(version), version.wheel_version(), str(version),
        ):
            raise ValueError("Release source, package and OpenTUI versions differ.")
        if any(current.get(key) != candidate.get(key) for key in ("dependencies", "optional-dependencies")) or (
            (old / "apps/tui/bun.lock").read_bytes() != (stage / "apps/tui/bun.lock").read_bytes()
        ):
            raise RuntimeError("This release changes dependencies. Install the release with setup from its source.")
        runtime = stage / ENVIRONMENT
        shutil.copytree(old / ENVIRONMENT, runtime, symlinks=True)
        shutil.copytree(old / "apps/tui/node_modules", stage / "apps/tui/node_modules", symlinks=True)
        python = runtime / "bin/python"
        self.run(python, "-m", "pip", "install", "--no-index", "--no-deps", "--disable-pip-version-check",
                 "--force-reinstall", wheel)
        launcher = runtime / "bin/openpilot"
        launcher.unlink(missing_ok=True)
        launcher.write_text('''#!/bin/sh
app_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P) || exit 1
export OPENPILOT_TUI="$app_root/apps/tui/src/index.ts"
exec "$app_root/.venv-openpilot-full/bin/python" -m openpilot.cli "$@"
''')
        launcher.chmod(0o755)
        (runtime / "openpilot-install.json").write_text(json.dumps({
            **metadata, "status": "ready", "profile": "full", "root": str(stage),
        }, indent=2) + "\n")

    @staticmethod
    def run(*args: str | Path, cwd: Path | None = None) -> str:
        result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=60, cwd=cwd)
        if result.returncode:
            raise RuntimeError(f"{Path(args[0]).name} exited with status {result.returncode} during installation.")
        return result.stdout.strip()

    def check_cli(self, launcher: Path, version: str) -> None:
        if not launcher.is_file() or self.run(launcher, "--version") != f"openpilot. {version}":
            raise RuntimeError(f"{launcher.name} did not report the installed version {version}.")

    def health(self, stage: Path, version: str) -> None:
        runtime = stage / ENVIRONMENT / "bin"
        self.check_cli(runtime / "openpilot", version)
        self.run(runtime / "python", "-m", "pip", "check")
        metadata = self.run(runtime / "python", "-c",
                            'from importlib.metadata import version; print(version("openpilot"))')
        if metadata != Version.parse(version).wheel_version():
            raise RuntimeError("The staged Python metadata does not match the release version.")
        bun = shutil.which("bun", path=os.pathsep.join((str(runtime), str(self.root / "bin"),
                                                        os.environ.get("PATH", ""))))
        if not bun:
            raise RuntimeError("The managed OpenTUI installation requires Bun.")
        self.run(bun, "--eval", 'await import("@opentui/core")', cwd=stage / "apps/tui")

    def uninstall_plan(self, mode: str, categories: list[str]) -> dict:
        active = self.active_release()
        if mode == "application" and categories:
            raise ValueError("Select data or complete mode to remove specific data categories.")
        targets = []
        for release in sorted(self.releases.iterdir()):
            manifest = release / ENVIRONMENT / "openpilot-install.json"
            if release.is_symlink() or manifest.is_symlink() or not manifest.is_file():
                continue
            data = json.loads(manifest.read_bytes())
            if data.get("root") == str(release) and data.get("profile") == "full":
                targets.append(str(release))
        commands = []
        pilot = self.bin / "pilot"
        if self.owns_launcher(pilot):
            commands.append(str(pilot))
            alias = self.bin / "openpilot"
            if alias.is_symlink() and alias.resolve() == pilot:
                commands.append(str(alias))
        local = home()
        selected = {name: [str(local / item) for item in paths] for name, paths in DATA_PATHS.items()
                    if name in categories}
        runtime = local / "runtimes" / "ollama" / OLLAMA_VERSION
        marker = runtime / "openpilot-runtime.json"
        if mode == "complete" and not runtime.is_symlink() and not marker.is_symlink() and marker.is_file():
            if json.loads(marker.read_bytes()) == {"version": OLLAMA_VERSION, "archive_sha256": ARCHIVE_SHA256,
                                                   "owner": "openpilot"}:
                selected["managed_ollama"] = [str(runtime)]
        return {"version": self.version(active), "mode": mode, "categories": categories, "application_files": targets,
                "activation_link": str(self.current), "launchers": commands, "data": selected,
                "configuration": str(local / "settings.json"), "session_history": str(local / "sessions.sqlite3"),
                "logs": str(local / "logs"), "cached_data": str(local / "cache"),
                "downloaded_models": str(local / "ollama-models"),
                "managed_dependencies": str(local / "runtimes"),
                "stored_credentials": "remove configured provider slots" if "credentials" in categories else "preserve",
                "shared_components": "preserve system Python, Bun, browser cache and Ollama"}

    def owns_launcher(self, launcher: Path) -> bool:
        if launcher.is_symlink() or not launcher.is_file() or launcher.stat().st_size > 8192:
            return False
        try:
            text = launcher.read_text()
        except (OSError, UnicodeError):
            return False
        return (
            text.startswith('#!/bin/sh\npilot_root="$HOME/.local/share/openpilot"\n')
            and self.root == Path.home() / ".local/share/openpilot"
            and text.rstrip().endswith(f'exec "$pilot_root/current/{ENVIRONMENT}/bin/openpilot" "$@"')
        )

    def uninstall(self, plan: dict) -> None:
        with self.lock(exclusive=True):
            active = self.active_release()
            if str(active) not in plan["application_files"] or plan != self.uninstall_plan(plan["mode"], plan["categories"]):
                raise RuntimeError("The active release changed. Review the uninstall plan again.")
            if plan["stored_credentials"] != "preserve":
                import keyring

                settings = load_settings()
                slots = {credential_slot(config) for config in (settings.reasoning, settings.vision,
                         *settings.provider_profiles.values()) if config and config.model}
                for slot in slots:
                    try:
                        keyring.delete_password(SERVICE, slot)
                    except keyring.errors.PasswordDeleteError:
                        continue
            local = home().resolve()
            for entries in plan["data"].values():
                for name in entries:
                    path = Path(name)
                    if not path.parent.resolve().is_relative_to(local):
                        raise RuntimeError("A selected data path left the openpilot. data directory.")
                    self.remove(path)
            for name in reversed(plan["launchers"]):
                path = Path(name)
                if path.name == "openpilot" and path.is_symlink() and path.resolve() == self.bin / "pilot":
                    path.unlink()
                elif path.name == "pilot" and self.owns_launcher(path):
                    path.unlink()
            self.current.unlink()
            for name in plan["application_files"]:
                path = Path(name)
                if path.parent == self.releases and not path.is_symlink():
                    self.remove(path)

    @staticmethod
    def remove(path: Path) -> None:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)


@contextmanager
def task_lease() -> Iterator[None]:
    managed = ManagedInstallation.running()
    if managed:
        with managed.lock(exclusive=False):
            yield
    else:
        yield


async def install_update(channel: str, tag: str, emit: Callable[[dict], None]) -> dict:
    managed = ManagedInstallation.running()
    if not managed:
        raise RuntimeError("Automatic updates require a managed POSIX installation. Use setup from the release source.")
    emit({"phase": "checking", "previous": __version__})
    offer = await check_release(channel)
    if not offer["update_available"] or offer["published_release"] != tag or not offer["compatible_artifacts"]:
        raise RuntimeError("There is no compatible update matching the approved release.")
    with tempfile.TemporaryDirectory(prefix="openpilot-update-") as temporary:
        directory = Path(temporary)
        metadata = await download_release(tag, directory, emit)
        loop = asyncio.get_running_loop()
        activation = asyncio.create_task(asyncio.to_thread(
            managed.activate, directory, metadata, lambda data: loop.call_soon_threadsafe(emit, data),
        ))
        try:
            outcome = await asyncio.shield(activation)
        except asyncio.CancelledError:
            await activation
            raise
        emit(outcome)
        return outcome
