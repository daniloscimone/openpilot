import argparse
import asyncio
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .computer import ComputerService
from .config import DEFAULT_ENDPOINTS, PROVIDER_ALIASES
from .models import State
from .providers import provider_error


def tui_entry() -> Path | None:
    configured = os.environ.get("OPENPILOT_TUI")
    paths = [Path(configured).expanduser()] if configured else [
        Path(__file__).resolve().parents[2] / "apps/tui/src/index.ts",
        Path.cwd() / "apps/tui/src/index.ts",
    ]
    return next((path for path in paths if path.is_file()), None)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="openpilot", description="Control the browser or screen with AI.")
    root.add_argument("--version", action="version", version=f"openpilot. {__version__}")
    root.add_argument("--json", action="store_true", help="Emit compact JSON for non-interactive results.")
    sub = root.add_subparsers(dest="command")
    for command in ("doctor", "tui", "local", "update"):
        sub.add_parser(command)
    for command in ("setup", "install", "repair", "uninstall"):
        setup = sub.add_parser(command)
        setup.add_argument("--profile", choices=("lightweight", "full", "developer", "cloud-only"),
                           default="lightweight")
        setup.add_argument("--wheelhouse", type=Path)
        setup.add_argument("--apply", action="store_true")
    config = sub.add_parser("config", help="Select or test the model.")
    config.add_argument("--provider", type=str.casefold, choices=tuple(DEFAULT_ENDPOINTS) + tuple(PROVIDER_ALIASES))
    config.add_argument("--model")
    config.add_argument("--endpoint", default="")
    config.add_argument("--key", action="store_true", help="Read the API key from the terminal.")
    config.add_argument("--share-context", action="store_true",
                        help="Send task observations to the API model selected here.")
    config.add_argument("--test", action="store_true")
    config.add_argument("--image", action="store_true", help="Test vision with a synthetic image.")
    run = sub.add_parser("run", help="Send a task to the browser or screen.")
    run.add_argument("objective")
    run.add_argument("--screen", action="store_true", help="Control the main macOS screen.")
    return root


async def execute(args) -> int:
    def output(value) -> None:
        print(json.dumps(value, ensure_ascii=False, indent=None if args.json else 2), flush=True)

    def event(name: str, data: dict) -> None:
        if name in {"agent.state", "agent.action"}:
            if getattr(args, "screen", False) and data.get("state") not in {
                State.COMPLETED, State.FAILED, State.STOPPED,
            }:
                return
            output({"event": name, **data})

    service = ComputerService(event)
    try:
        if args.command in {"doctor", "update"}:
            output(await service.call(f"system.{args.command}", {}))
        elif args.command == "config":
            if args.provider:
                output(await service.call("computer.model.set", {
                    "config": {"provider": args.provider, "model": args.model or "", "endpoint": args.endpoint},
                    "secret": getpass.getpass("API key: ") if args.key else "",
                    "share_context": args.share_context,
                }))
            if args.test:
                probe = await service.call("provider.test", {"image": args.image})
                output(probe)
                return 0 if probe["connected"] else 1
            if not args.provider:
                status = await service.call("agent.status", {})
                output({key: status[key] for key in ("provider", "model", "vision")})
        elif args.command == "run":
            result = await service.call("objective.submit", {
                "objective": args.objective, "surface": "screen" if args.screen else "browser",
            })
            if result.get("handled") == "browser":
                output({"browser": result["scope"]["browser_url"], "error": result["browser_warning"]})
                return int(bool(result["browser_warning"]))
            await service.task
            return 0 if service.agent.state == State.COMPLETED else 1
        return 0
    finally:
        await service.close()


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command in {"setup", "install", "repair", "uninstall"}:
            script = Path(__file__).resolve().parents[2] / "scripts/install.py"
            if not script.is_file():
                raise RuntimeError("Run setup from the source checkout.")
            command = [sys.executable, str(script), "--profile", args.profile]
            if args.wheelhouse:
                command.extend(["--wheelhouse", str(args.wheelhouse)])
            if args.command == "uninstall":
                command.append("--remove")
            elif args.apply:
                command.append("--apply")
            return subprocess.call(command)
        if args.command in (None, "tui", "local"):
            entry = tui_entry()
            bun = shutil.which("bun")
            if not entry or not bun:
                raise RuntimeError("Install Bun and the TUI dependencies from the project checkout.")
            env = {**os.environ, "OPENPILOT_PYTHON": sys.executable}
            if args.command == "local":
                env["OPENPILOT_START_LOCAL"] = "1"
            os.execve(bun, [bun, str(entry)], env)
        return asyncio.run(execute(args))
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        print(provider_error(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
