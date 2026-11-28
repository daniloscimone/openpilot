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
from .config import DEFAULT_ENDPOINTS, PROVIDER_ALIASES
from .models import Level, Mode, State
from .providers import provider_error
from .service import Service


def tui_entry() -> Path | None:
    configured = os.environ.get("OPENPILOT_TUI")
    paths = [Path(configured).expanduser()] if configured else [
        Path(__file__).resolve().parents[2] / "apps/tui/src/index.ts",
        Path.cwd() / "apps/tui/src/index.ts",
    ]
    return next((path for path in paths if path.is_file()), None)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="openpilot", description="Control an authorized computer workspace.")
    root.add_argument("--version", action="version", version=f"openpilot. {__version__}")
    root.add_argument("--json", action="store_true", help="Emit JSON for non-interactive results.")
    sub = root.add_subparsers(dest="command")
    for command in ("doctor", "tui", "local", "hardware", "formats", "update"):
        sub.add_parser(command)
    for command in ("setup", "install", "repair", "uninstall"):
        setup = sub.add_parser(command)
        setup.add_argument("--profile", choices=("lightweight", "full", "developer", "cloud-only"),
                           default="lightweight")
        setup.add_argument("--wheelhouse", type=Path)
        setup.add_argument("--apply", action="store_true")
    sql = sub.add_parser("db")
    sql.add_argument("path", type=Path)
    sql.add_argument("--sql")
    sql.add_argument("--explain", action="store_true")
    config = sub.add_parser("config")
    config.add_argument("--provider", type=str.casefold, choices=tuple(DEFAULT_ENDPOINTS) + tuple(PROVIDER_ALIASES))
    config.add_argument("--model")
    config.add_argument("--endpoint", default="")
    config.add_argument("--key", action="store_true", help="Read the API key from the terminal.")
    config.add_argument("--vision", action="store_true", help="Configure or probe the separate vision provider.")
    config.add_argument("--test", action="store_true")
    config.add_argument("--image", action="store_true", help="Probe visual capability with a synthetic image.")
    models = sub.add_parser("models")
    models.add_argument("operation", nargs="?", choices=("list", "info", "benchmark", "install", "remove"), default="list")
    models.add_argument("tag", nargs="?")
    models.add_argument("--apply", action="store_true")
    sessions = sub.add_parser("sessions")
    sessions.add_argument("operation", nargs="?", choices=("list", "fork", "delete", "recap"), default="list")
    sessions.add_argument("id", nargs="?")
    sessions.add_argument("--query", default="")
    sessions.add_argument("--confirm")
    mcp = sub.add_parser("mcp")
    mcp.add_argument("operation", nargs="?", choices=("list", "tools"), default="list")
    mcp.add_argument("name", nargs="?")
    skills = sub.add_parser("skills")
    skills.add_argument("operation", nargs="?", choices=("list", "info", "install"), default="list")
    skills.add_argument("target", nargs="?")
    skills.add_argument("--confirm")
    run = sub.add_parser("run")
    run.add_argument("objective")
    resume = sub.add_parser("resume")
    resume.add_argument("id", nargs="?")
    for command in (run, resume):
        command.add_argument("--mode", choices=list(Mode), default=Mode.HYBRID)
        command.add_argument("--permissions", choices=list(Level), default=Level.AUTO_APPROVE)
        command.add_argument("--workspace", type=Path)
        command.add_argument("--browser-url")
        command.add_argument("--database", type=Path, help="Authorize a read-only local SQLite database.")
        command.add_argument("--attach", type=Path, action="append", default=[], help="Attach a local file.")
        command.add_argument("--window", type=int)
        command.add_argument("--monitor", type=int)
        command.add_argument("--allow-cloud-context", action="store_true")
        command.add_argument("--auto", action=argparse.BooleanOptionalAction, default=True)
        command.add_argument("--confirm-submit", action="store_true", default=True)
    return root


async def execute(args) -> int:
    confirmations: asyncio.Queue = asyncio.Queue()

    def output(value) -> None:
        print(json.dumps(value, ensure_ascii=False, indent=None if args.json else 2), flush=True)

    def event(name: str, data: dict) -> None:
        if name == "agent.confirmation":
            confirmations.put_nowait(data)
        elif name in {"terminal.output", "terminal.finished", "agent.notice", "agent.state", "agent.action",
                      "action.result", "model.routed", "model.download"}:
            output({"event": name, **data})

    service = Service(event)
    try:
        if args.command == "doctor":
            output(await service.call("system.doctor", {}))
        elif args.command == "update":
            output(await service.call("system.update", {}))
        elif args.command == "hardware":
            output(await service.call("hardware.get", {}))
        elif args.command == "formats":
            output(await service.call("formats.list", {}))
        elif args.command == "db":
            await service.call("database.connect", {"path": str(args.path.expanduser().resolve())})
            output(await service.call(
                "database.explain" if args.explain else "database.query" if args.sql else "database.schema",
                {"sql": args.sql},
            ))
        elif args.command == "models":
            method = {"list": "provider.models", "info": "provider.info", "benchmark": "provider.benchmark"}
            if args.operation in {"install", "remove"}:
                if not args.tag:
                    raise ValueError("Enter the exact model tag.")
                if args.operation == "install":
                    output(await service.call("model.install.plan", {"model": args.tag}))
                if args.apply:
                    if not sys.stdin.isatty() or input("Type the model tag to confirm: ") != args.tag:
                        return 1
                    output(await service.call(f"model.{args.operation}", {"model": args.tag, "confirm": args.tag}))
            else:
                output(await service.call(method[args.operation], {}))
        elif args.command == "config":
            if args.provider:
                if not args.model:
                    raise ValueError("Add --model when configuring a provider.")
                output(await service.call("provider.set", {"config": {
                    "provider": args.provider, "model": args.model, "endpoint": args.endpoint,
                }, "secret": getpass.getpass("API key: ") if args.key else "", "vision": args.vision}))
            if args.test:
                probe = await service.call("provider.test", {"image": args.image, "vision": args.vision})
                output(probe)
                return 0 if probe["connected"] else 1
            if not args.provider:
                output(await service.call("settings.get", {}))
        elif args.command == "mcp":
            output(await service.call(f"mcp.{args.operation}", {"name": args.name}))
        elif args.command == "skills":
            if args.operation == "list":
                output(await service.call("skills.list", {"query": args.target or ""}))
            elif args.operation == "info":
                output(await service.call("skills.info", {"name": args.target}))
            else:
                if not args.target:
                    raise ValueError("Select an absolute local skill directory.")
                output(await service.call("skills.install", {"path": args.target, "confirm": args.confirm}))
        elif args.command == "sessions":
            if args.operation == "list":
                output(await service.call("sessions.list", {"query": args.query}))
            else:
                output(await service.call(f"sessions.{args.operation}", {"id": args.id, "confirm": args.confirm}))
        else:
            scope = {"mode": args.mode, "workspace": str(args.workspace.expanduser().resolve()) if args.workspace else None,
                     "window": args.window, "monitor": args.monitor, "browser_url": args.browser_url,
                     "cloud_context": False, "auto_execute": args.auto}
            if args.permissions != Level.FULL_ACCESS:
                scope["level"] = args.permissions
            await service.call("scope.set", scope)
            if args.database:
                await service.call("database.connect", {"path": str(args.database.expanduser().absolute())})
            for attachment in args.attach:
                await service.call("attachments.add", {"path": str(attachment.expanduser().absolute())})
            if args.allow_cloud_context:
                await service.call("scope.set", {"cloud_context": True})
            if args.permissions == Level.FULL_ACCESS:
                if not sys.stdin.isatty():
                    raise PermissionError("Full Access requires an interactive terminal.")
                challenge = await service.call("scope.full", {})
                output(challenge["scope"])
                answer = input("Type FULL ACCESS to grant it for this session: ")
                await service.call("scope.full", {"challenge": challenge["challenge"], "confirmation": answer})
            if args.command == "resume":
                items = service.db.list() if not args.id else []
                ident = args.id or (items[0]["id"] if items else None)
                await service.call("agent.resume", {"id": ident})
            else:
                await service.call("agent.start", {"objective": args.objective})
            assert service.task is not None
            while not service.task.done():
                try:
                    data = await asyncio.wait_for(confirmations.get(), 0.2)
                except TimeoutError:
                    if service.agent and service.agent.state == State.PAUSED:
                        if not sys.stdin.isatty() or input("Resume? [y/N] ").lower() != "y":
                            await service.stop()
                        else:
                            await service.call("agent.resume", {})
                    continue
                output({"confirmation": data})
                allowed = sys.stdin.isatty() and input("Approve this action? [y/N] ").lower() == "y"
                await service.call("agent.approve", {"id": data["id"], "allow": allowed})
                if not allowed and not sys.stdin.isatty():
                    await service.stop()
            return 0 if service.agent and service.agent.state == State.COMPLETED else 1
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
