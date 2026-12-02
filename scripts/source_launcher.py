#!/usr/bin/env python3
"""Entry points for a source checkout on macOS, Linux and Windows."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import pilot_command

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("full", "native", "lightweight", "developer", "cloud-only")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "uninstall", "start"):
        command = commands.add_parser(name)
        command.add_argument("--profile", choices=PROFILES, default="full")
        if name != "start":
            command.add_argument("--plan", action="store_true", help="Show the plan without changing files.")
            command.add_argument("--yes", action="store_true", help="Approve the selected operation.")
        if name == "install":
            command.add_argument("--wheelhouse", type=Path)
            command.add_argument("--no-command", action="store_true", help="Install only inside the checkout.")
        if name == "start":
            command.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if sys.version_info[:2] != (3, 12):
        parser.error("Use Python 3.12 to run the source launchers.")
    if args.command == "start":
        target = ROOT / f".venv-openpilot-{args.profile}"
        record = target / "openpilot-install.json"
        python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        try:
            if target.is_symlink() or record.is_symlink():
                raise ValueError("Unexpected environment link.")
            data = json.loads(record.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or (
                data.get("root"), data.get("profile"), data.get("status"), data.get("version")
            ) != (str(ROOT), args.profile, "ready", version) or not python.is_file():
                raise ValueError("Environment is missing, incomplete or outdated.")
        except (OSError, ValueError):
            print(f"Run the install launcher with --profile {args.profile} first.", file=sys.stderr)
            return 1
        env = {**os.environ, "OPENPILOT_TUI": str(ROOT / "apps/tui/src/index.ts"),
               "PATH": str(python.parent) + os.pathsep + os.environ.get("PATH", "")}
        command = [str(python), "-m", "openpilot.cli"]
        if args.version:
            command.append("--version")
        if os.name == "posix":
            os.execve(python, command, env)
        return subprocess.call(command, cwd=ROOT, env=env)
    command = [sys.executable, str(ROOT / "scripts/install.py"), "--profile", args.profile]
    if args.plan:
        command.append("--plan-only")
    elif args.command == "install":
        command.extend(["--apply", "--confirm", "INSTALL"])
    else:
        command.append("--remove")
        if args.yes:
            command.extend(["--confirm", f"REMOVE {args.profile}"])
    if args.command == "install" and args.wheelhouse:
        command.extend(["--wheelhouse", str(args.wheelhouse.resolve())])
    register = args.command == "install" and not args.plan and not args.no_command
    if register:
        try:
            pilot_command.check(ROOT, args.profile)
        except (OSError, ValueError) as error:
            print(error, file=sys.stderr)
            return 1
        print(f"Will register {pilot_command.command_path()} and configure user PATH if needed.", flush=True)
    status = subprocess.call(command, cwd=ROOT)
    if status == 0 and not args.plan:
        try:
            if register:
                pilot_command.register(ROOT, args.profile)
            elif args.command == "uninstall":
                pilot_command.remove(ROOT, args.profile)
        except (OSError, ValueError) as error:
            print(error, file=sys.stderr)
            return 1
    return status


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
