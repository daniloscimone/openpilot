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
    "native": ("computer",),
    "full": ("browser", "computer", "preview", "media"),
    "developer": ("browser", "computer", "preview", "media", "dev"),
    "cloud-only": ("browser", "computer", "preview", "media"),
}


def manifest(env: Path) -> Path:
    return env / "openpilot-install.json"


def plan(profile: str, wheelhouse: Path | None) -> dict:
    extras = PROFILES[profile]
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    packages = data["dependencies"] + sum((data["optional-dependencies"][item] for item in extras), [])
    requirements = {"python": "3.12", "bun": "1.4.5"}
    user_data = Path(os.environ.get("OPENPILOT_HOME", Path.home() / ".config/openpilot"))
    target = ROOT / f".venv-openpilot-{profile}"
    return {
        "profile": profile, "system": platform.system(), "architecture": platform.machine(),
        "version": (ROOT / "VERSION").read_text().strip(),
        "environment": str(target), "requirements": requirements,
        "available": {"python": sys.version.split()[0], "bun": shutil.which("bun"),
                      "ollama": shutil.which("ollama")},
        "packages": packages, "bun_locks": ["apps/tui/bun.lock"], "browsers": ["chromium"] if "browser" in extras else [],
        "wheel_source": str(wheelhouse) if wheelhouse else "configured Python package index",
        "bun_source": "entries pinned in Bun lockfiles", "download_bytes": None,
        "free_bytes": shutil.disk_usage(ROOT).free, "local_models": [],
        "uninstall": {"remove": [str(target)], "preserve": {
            "source": str(ROOT), "tui_dependencies": str(ROOT / "apps/tui/node_modules"),
            "configuration_and_sessions": str(user_data), "logs_models_and_cache": str(user_data),
            "credentials": "OS keyring", "shared_dependencies": "Python, Bun, Playwright browser cache and system Ollama",
        }},
    }


def install(profile: str, wheelhouse: Path | None) -> None:
    extras = PROFILES[profile]
    target = Path(plan(profile, wheelhouse)["environment"])
    destination = manifest(target)
    if target.is_symlink() or (target.exists() and not owned(target, profile)):
        raise SystemExit("Choose a profile without an unmanaged environment at its install path.")
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run the installer with Python 3.12.")
    bun = shutil.which("bun")
    if not bun:
        raise SystemExit("Install Bun 1.4.5 or add it to PATH, then run setup again.")
    version = subprocess.check_output([bun, "--version"], text=True).strip()
    if version != "1.4.5":
        raise SystemExit(f"Expected Bun 1.4.5, found {version}.")
    if shutil.disk_usage(ROOT).free < 1024**3:
        raise SystemExit("Free disk space is below the installer threshold.")
    if not target.exists():
        target.mkdir(mode=0o700)
    record = {"version": (ROOT / "VERSION").read_text().strip(), "profile": profile, "root": str(ROOT),
              "application_owned": [str(target)], "status": "installing"}
    destination.write_text(json.dumps(record))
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
    if "browser" in extras:
        if wheelhouse:
            from os import environ

            user_path = Path(environ.get("PLAYWRIGHT_BROWSERS_PATH", "/nonexistent"))
            if not any(user_path.glob("chromium-*")):
                raise SystemExit("Offline setup needs installed Chromium and PLAYWRIGHT_BROWSERS_PATH.")
        else:
            subprocess.run([str(python), "-m", "playwright", "install", "chromium"], cwd=ROOT, check=True)
    subprocess.run([str(python), "-m", "pip", "check"], cwd=ROOT, check=True)
    for launcher in ("pilot", "openpilot"):
        binary = bindir / (f"{launcher}.exe" if os.name == "nt" else launcher)
        actual = subprocess.check_output([str(binary), "--version"], text=True).strip()
        if actual != f"openpilot. {record['version']}":
            raise SystemExit(f"{launcher} reported an unexpected version.")
    destination.write_text(json.dumps({**record, "status": "ready"}, indent=2) + "\n")
    print(f"Launch {bindir / 'openpilot'}")


def owned(target: Path, profile: str) -> bool:
    record = manifest(target)
    if target.is_symlink() or record.is_symlink() or not record.is_file():
        return False
    try:
        data = json.loads(record.read_bytes())
    except (ValueError, OSError):
        return False
    return isinstance(data, dict) and data.get("root") == str(ROOT) and data.get("profile") == profile


def main() -> int:
    parser = argparse.ArgumentParser(description="openpilot. source installer")
    parser.add_argument("--profile", choices=PROFILES, default="lightweight")
    parser.add_argument("--wheelhouse", type=Path, help="Use prepared local Python wheels and Bun cache.")
    parser.add_argument("--apply", action="store_true", help="Show the plan, then ask before installing.")
    parser.add_argument("--remove", action="store_true", help="Remove only the selected managed environment.")
    parser.add_argument("--plan-only", action="store_true", help="Print the ownership plan and exit.")
    parser.add_argument("--confirm", help="Supply the exact confirmation for an approved plan.")
    args = parser.parse_args()
    if args.wheelhouse and not args.wheelhouse.is_dir():
        parser.error("select an existing wheelhouse directory")
    profile = args.profile
    data = plan(profile, args.wheelhouse)
    print(json.dumps(data, indent=2))
    if args.plan_only:
        return 0
    if args.remove:
        target = Path(data["environment"])
        if not owned(target, profile):
            raise SystemExit("The environment ownership record does not match.")
        expected = f"REMOVE {profile}"
        confirmation = args.confirm or (input(f"Type {expected} to remove this environment: ") if sys.stdin.isatty() else "")
        if confirmation != expected:
            return 1
        shutil.rmtree(target)
        return 0
    if args.apply:
        confirmation = args.confirm or (input("Type INSTALL to apply this plan: ") if sys.stdin.isatty() else "")
        if confirmation != "INSTALL":
            return 1
        try:
            install(profile, args.wheelhouse.resolve() if args.wheelhouse else None)
        except subprocess.CalledProcessError as error:
            print(f"Setup stopped on process exit {error.returncode}. Run setup again to retry.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
