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
from .installation import DATA_PATHS, ManagedInstallation, install_update
from .models import State
from .providers import provider_error
from .updates import CHANNELS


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
    for command in ("doctor", "tui", "local", "version"):
        sub.add_parser(command)
    update = sub.add_parser("update", help="Check GitHub and install an approved compatible release.")
    operation = update.add_mutually_exclusive_group()
    operation.add_argument("--check", action="store_true")
    operation.add_argument("--confirm", metavar="TAG", help="Install this exact published tag.")
    channel = update.add_mutually_exclusive_group()
    for name in CHANNELS:
        channel.add_argument(f"--{name}", dest="channel", action="store_const", const=name)
    sub.add_parser("hardware", help="Show the hardware probe and resource policy.")
    models = sub.add_parser("models", help="Discover and test local AI models.")
    model_commands = models.add_subparsers(dest="model_command", required=True)
    model_commands.add_parser("list")
    recommend = model_commands.add_parser("recommend")
    recommend.add_argument("--workload", default="browser")
    recommend.add_argument("--family")
    for name in ("inspect", "benchmark", "test"):
        check = model_commands.add_parser(name)
        check.add_argument("name", nargs="?")
        if name != "inspect":
            check.add_argument("--vision", action="store_true")
            check.add_argument("--repeats", type=int, default=(3 if name == "benchmark" else 1))
    for name in ("install", "remove"):
        manage = model_commands.add_parser(name)
        manage.add_argument("name")
        manage.add_argument("--confirm", required=True)
    for command in ("setup", "install", "repair", "uninstall"):
        setup = sub.add_parser(command)
        setup.add_argument("--profile", choices=("lightweight", "native", "full", "developer", "cloud-only"),
                           default=(Path(sys.prefix).name.removeprefix(".venv-openpilot-")
                                    if Path(sys.prefix).name in {
                                        ".venv-openpilot-lightweight", ".venv-openpilot-native",
                                        ".venv-openpilot-full", ".venv-openpilot-developer",
                                        ".venv-openpilot-cloud-only",
                                    } else "lightweight"))
        setup.add_argument("--wheelhouse", type=Path)
        setup.add_argument("--apply", action="store_true")
        setup.add_argument("--confirm", help="Apply the exact confirmation shown by the setup plan.")
        if command == "uninstall":
            setup.add_argument("--mode", choices=("application", "data", "complete"), default="application")
            setup.add_argument("--data", action="append", default=[], choices=(*DATA_PATHS, "credentials"))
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
    run.add_argument("--surface", choices=("auto", "browser", "screen"), default=None)
    run.add_argument("--model", choices=("auto", "manual"))
    run.add_argument("--workspace", type=Path, help="Authorize the named project directory for this task.")
    resume = sub.add_parser("resume", help="Resume a browser task with its original site open.")
    resume.add_argument("id")
    return root


async def execute(args) -> int:
    def output(value) -> None:
        print(json.dumps(value, ensure_ascii=False, indent=None if args.json else 2), flush=True)

    def event(name: str, data: dict) -> None:
        if name == "agent.confirmation":
            service.agent.approve(data["id"], False)
        if name in {"agent.state", "agent.action", "task.phase", "model.request", "agent.activity"}:
            if getattr(args, "screen", False) and data.get("state") not in {
                State.COMPLETED, State.FAILED, State.BLOCKED, State.STOPPED,
            }:
                return
            output({"event": name, **data})

    service = ComputerService(event)
    try:
        if args.command == "doctor":
            output(await service.call("system.doctor", {}))
        elif args.command == "update":
            channel = args.channel or service.settings.update_channel
            offer = await service.call("system.update", {"channel": channel})
            output(offer)
            tag = offer["published_release"]
            if args.confirm and (not offer["update_available"] or args.confirm != tag):
                raise RuntimeError("The approved release is unavailable or already installed.")
            if not args.check and offer["update_available"] and offer["compatible_artifacts"]:
                approved = args.confirm == tag or (sys.stdin.isatty() and input(f"Type {tag} to install: ") == tag)
                if approved:
                    await install_update(channel, tag, output)
        elif args.command == "hardware":
            output(await service.call("hardware.get", {}))
        elif args.command == "models":
            name = args.model_command
            method = {"list": "inventory", "test": "benchmark"}.get(name, name)
            parameters = {}
            if name == "recommend":
                parameters = {"workload": args.workload, "family": args.family}
            elif name != "list":
                parameters["model"] = args.name
                if name in {"install", "remove"}:
                    parameters["confirm"] = args.confirm
                if name in {"benchmark", "test"}:
                    parameters.update(vision=args.vision, repeats=args.repeats, matrix=name == "test")
            result = await service.call("model." + method, parameters)
            output(result)
            if name in {"benchmark", "test"}:
                return 0 if any(result["verified"].values()) else 1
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
            if args.model:
                service.settings = service.settings.model_copy(update={
                    "routing_policy": "automatic" if args.model == "auto" else "manual",
                })
            if args.workspace:
                path = str(args.workspace.resolve(strict=True))
                await service.call("workspace.select", {"path": path, "confirm": path})
                await service.call("engineering.submit", {"objective": args.objective})
                await service.task
                return 0 if service.agent.state == State.COMPLETED else 1
            params = {"objective": args.objective}
            if args.screen or args.surface:
                params["surface"] = "screen" if args.screen else args.surface
            result = await service.call("objective.submit", params)
            if result.get("handled") == "browser":
                output({"browser": result["scope"]["browser_url"], "error": result["browser_warning"],
                        "handoff": result.get("browser_message")})
                return int(bool(result["browser_warning"]))
            if result.get("handled") == "application":
                output(result)
                return 0
            if result.get("handled") == "stopped":
                return 130
            await service.task
            return 0 if service.agent.state == State.COMPLETED else 1
        elif args.command == "resume":
            await service.call("computer.resume", {"id": args.id})
            await service.task
            return 0 if service.agent.state == State.COMPLETED else 1
        return 0
    finally:
        await service.close()


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "version":
            print(f"openpilot. {__version__}")
            return 0
        if args.command == "uninstall" and (managed := ManagedInstallation.running()):
            plan = managed.uninstall_plan(args.mode, args.data)
            print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
            if not args.apply and args.confirm is None:
                return 0
            phrase = f"REMOVE {args.mode} {plan['version']}"
            if (args.confirm or (input(f"Type {phrase} to continue: ") if sys.stdin.isatty() else "")) != phrase:
                return 1
            managed.uninstall(plan)
            return 0
        if args.command == "uninstall" and (args.mode != "application" or args.data):
            raise RuntimeError("Selective data removal is available in managed POSIX installations.")
        if args.command in {"setup", "install", "repair", "uninstall"}:
            script = Path(__file__).resolve().parents[2] / "scripts/install.py"
            if not script.is_file() and (entry := tui_entry()):
                script = entry.parents[3] / "scripts/install.py"
            if not script.is_file():
                raise RuntimeError("Run setup from the source checkout.")
            command = [sys.executable, str(script), "--profile", args.profile]
            if args.wheelhouse:
                command.extend(["--wheelhouse", str(args.wheelhouse)])
            if args.command == "uninstall":
                command.append("--remove")
                if not args.apply and not args.confirm:
                    command.append("--plan-only")
            elif args.apply:
                command.append("--apply")
            if args.confirm:
                command.extend(["--confirm", args.confirm])
            return subprocess.call(command)
        if args.command in (None, "tui", "local"):
            entry = tui_entry()
            bindir = Path(sys.executable).parent
            bun = shutil.which("bun", path=str(bindir) + os.pathsep + os.environ.get("PATH", ""))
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
