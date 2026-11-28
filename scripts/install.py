#!/usr/bin/env python3
"""Install a source checkout into a private environment."""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tomllib
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "lightweight": (),
    "full": ("browser", "desktop", "desktop-web", "media"),
    "developer": ("browser", "desktop", "desktop-web", "media", "dev", "package"),
    "cloud-only": ("browser", "desktop", "media"),
}


def manifest(env: Path) -> Path:
    return env / "openpilot-install.json"


def plan(profile: str, wheelhouse: Path | None) -> dict:
    extras = PROFILES[profile]
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    packages = data["dependencies"] + sum((data["optional-dependencies"][item] for item in extras), [])
    requirements = {
        "python": "3.12", "bun": "1.4.5",
        "node": "22.12 or supported Vite runtime" if "desktop-web" in extras else None,
    }
    locks = ["apps/tui/bun.lock"] + (["apps/desktop/bun.lock"] if "desktop-web" in extras else [])
    return {
        "profile": profile, "system": platform.system(), "architecture": platform.machine(),
        "environment": str(ROOT / f".venv-openpilot-{profile}"), "requirements": requirements,
        "packages": packages, "bun_locks": locks, "browsers": ["chromium"] if "browser" in extras else [],
        "wheel_source": str(wheelhouse) if wheelhouse else "configured Python package index",
        "bun_source": "entries pinned in Bun lockfiles", "download_bytes": None,
        "free_bytes": shutil.disk_usage(ROOT).free, "local_models": [],
    }


def install(profile: str, wheelhouse: Path | None) -> None:
    extras = PROFILES[profile]
    target = Path(plan(profile, wheelhouse)["environment"])
    destination = manifest(target)
    if target.is_symlink() or (target.exists() and not destination.is_file()):
        raise SystemExit("Choose a profile without an unmanaged environment at its install path.")
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run the installer with Python 3.12.")
    bun = shutil.which("bun")
    if not bun:
        raise SystemExit("Install Bun 1.4.5 or add it to PATH, then run setup again.")
    version = subprocess.check_output([bun, "--version"], text=True).strip()
    if version != "1.4.5":
        raise SystemExit(f"Expected Bun 1.4.5, found {version}.")
    if shutil.disk_usage(ROOT).free < (3 if "desktop-web" in extras else 1) * 1024**3:
        raise SystemExit("Free disk space is below the installer threshold.")
    if not target.exists():
        target.mkdir(mode=0o700)
    destination.write_text(json.dumps({"profile": profile, "root": str(ROOT), "status": "installing"}))
    venv.EnvBuilder(with_pip=True).create(target)
    bindir = target / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / ("python.exe" if os.name == "nt" else "python")
    source = "." if not extras else ".[" + ",".join(extras) + "]"
    pip = [str(python), "-m", "pip", "install", "--require-virtualenv"]
    if wheelhouse:
        pip += ["--no-index", "--find-links", str(wheelhouse)]
    subprocess.run([*pip, "-e", source], cwd=ROOT, check=True)
    subprocess.run([bun, "install", "--cwd", "apps/tui", "--frozen-lockfile",
                    *(["--offline"] if wheelhouse else [])], cwd=ROOT, check=True)
    if "desktop-web" in extras:
        subprocess.run([bun, "install", "--cwd", "apps/desktop", "--frozen-lockfile",
                        *(["--offline"] if wheelhouse else [])], cwd=ROOT, check=True)
        subprocess.run([bun, "run", "--cwd", "apps/desktop", "build"], cwd=ROOT, check=True)
    if "browser" in extras:
        if wheelhouse:
            from os import environ

            user_path = Path(environ.get("PLAYWRIGHT_BROWSERS_PATH", "/nonexistent"))
            if not any(user_path.glob("chromium-*")):
                raise SystemExit("Offline setup needs installed Chromium and PLAYWRIGHT_BROWSERS_PATH.")
        else:
            subprocess.run([str(python), "-m", "playwright", "install", "chromium"], cwd=ROOT, check=True)
    subprocess.run([str(python), "-m", "pip", "check"], cwd=ROOT, check=True)
    subprocess.run([str(python), "-m", "openpilot.cli", "--version"], cwd=ROOT, check=True)
    destination.write_text(json.dumps({"profile": profile, "root": str(ROOT), "status": "ready"}))
    print(f"Launch {bindir / 'openpilot'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="openpilot. source installer")
    parser.add_argument("--profile", choices=PROFILES, default="lightweight")
    parser.add_argument("--wheelhouse", type=Path, help="Use prepared local Python wheels and Bun cache.")
    parser.add_argument("--apply", action="store_true", help="Show the plan, then ask before installing.")
    parser.add_argument("--remove", action="store_true", help="Remove only the selected managed environment.")
    args = parser.parse_args()
    if args.wheelhouse and not args.wheelhouse.is_dir():
        parser.error("select an existing wheelhouse directory")
    profile = args.profile
    data = plan(profile, args.wheelhouse)
    print(json.dumps(data, indent=2))
    if args.remove:
        target = Path(data["environment"])
        if not manifest(target).is_file() or target.is_symlink():
            raise SystemExit("No managed environment found for this profile.")
        stored = json.loads(manifest(target).read_bytes())
        if stored.get("root") != str(ROOT) or stored.get("profile") != profile:
            raise SystemExit("The environment ownership record does not match.")
        if sys.stdin.isatty() and input(f"Type REMOVE {profile} to remove this environment: ") == f"REMOVE {profile}":
            shutil.rmtree(target)
        return 0
    if args.apply:
        if not sys.stdin.isatty() or input("Type INSTALL to apply this plan: ") != "INSTALL":
            return 1
        try:
            install(profile, args.wheelhouse.resolve() if args.wheelhouse else None)
        except subprocess.CalledProcessError as error:
            print(f"Setup stopped on process exit {error.returncode}. Run setup again to retry.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
