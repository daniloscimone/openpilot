import asyncio
import os
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .models import Action, Kind, Result
from .privacy import safe_text

OUTPUT_LIMIT = 64 * 1024
GIT = "/usr/bin/git"
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else "/usr/local/bin/python3"


@dataclass(frozen=True)
class Command:
    argv: tuple[str, ...]
    cwd: Path
    side_effects: str
    inherit_environment: bool = False

    def describe(self) -> dict:
        return {"argv": self.argv, "cwd": str(self.cwd), "effects": self.side_effects}


def command_for(action: Action, root: Path, *, full_access: bool = False) -> Command:
    if action.kind == Kind.TERMINAL and full_access:
        return Command(action.argv, root.resolve(strict=True),
                       "Runs with the current OS user's access.", inherit_environment=True)
    git = (GIT, "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
           "-c", "core.untrackedCache=false")
    commands = {
        Kind.GIT_STATUS: git + ("status", "--short", "--ignore-submodules=all"),
        Kind.GIT_DIFF: git + ("diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all", "HEAD"),
        Kind.TEST: (PYTHON, "-I", "-B", "-m", "unittest", "discover", "-s", "."),
    }
    argv = commands.get(action.kind)
    if argv is None:
        presets = {
            ("git", "status"): commands[Kind.GIT_STATUS],
            ("git", "diff"): commands[Kind.GIT_DIFF],
            ("python3", "-m", "unittest"): commands[Kind.TEST],
        }
        argv = presets.get(action.argv)
    if argv is None:
        raise PermissionError("The agent can run only registered command presets.")
    if not Path(argv[0]).is_file():
        raise FileNotFoundError("The configured executable is unavailable.")
    return Command(
        argv, root.resolve(strict=True),
        "Executes workspace test code with the current OS user's access."
        if argv[0] == PYTHON else "Reads Git status or diff.",
    )


class Terminal:
    def __init__(self, emit: Callable[[str, dict], None]):
        self.emit = emit
        self.active: dict[str, asyncio.subprocess.Process] = {}
        self.last_output = ""
        self.latest: dict = {}
        self.stopped = False

    @staticmethod
    def _signal(process: asyncio.subprocess.Process, sig: signal.Signals) -> None:
        try:
            if os.name == "posix":
                os.killpg(process.pid, sig)
            elif process.returncode is None:
                process.kill() if sig == signal.SIGTERM else process.terminate()
        except ProcessLookupError:
            pass

    def cancel(self) -> None:
        self.stopped = True
        for process in self.active.values():
            self._signal(process, signal.SIGTERM)

    async def run(self, command: Command, timeout: float, *, authorization: str) -> Result:
        if self.stopped:
            raise asyncio.CancelledError
        ident = str(uuid4())
        started = time.monotonic()
        env = {
            "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8",
            "HOME": "/var/empty", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_CEILING_DIRECTORIES": str(command.cwd.parent),
        }
        process = await asyncio.create_subprocess_exec(
            *command.argv, cwd=command.cwd, env=None if command.inherit_environment else env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            start_new_session=(os.name == "posix"), limit=16384,
        )
        self.active[ident] = process
        self.last_output = ""
        self.emit("terminal.started", {"id": ident, **command.describe(), "permission": authorization})
        output: list[str] = []
        bytes_seen = 0

        async def publish(stream: asyncio.StreamReader, channel: str) -> None:
            nonlocal bytes_seen
            pending = b""
            while chunk := await stream.read(2048):
                pending += chunk
                while b"\n" in pending or len(pending) > 8192:
                    line, separator, rest = pending.partition(b"\n")
                    if not separator:
                        # Drop an oversized line before sending untrusted data to a UI.
                        pending = b""
                        line = b"[output line exceeded the limit]"
                    else:
                        pending = rest
                    send(line + b"\n", channel)
            if pending:
                send(pending, channel)

        def send(raw: bytes, channel: str) -> None:
            nonlocal bytes_seen
            available = OUTPUT_LIMIT - bytes_seen
            if available <= 0:
                return
            chunk = safe_text(raw.decode(errors="replace"), 8192)[:available]
            bytes_seen += len(raw)
            output.append(chunk)
            self.emit("terminal.output", {"id": ident, "stream": channel, "text": chunk})

        stdout, stderr = process.stdout, process.stderr
        assert stdout is not None and stderr is not None
        readers = asyncio.gather(publish(stdout, "stdout"), publish(stderr, "stderr"))
        timed_out = False
        try:
            if self.stopped:
                self._signal(process, signal.SIGTERM)
            async with asyncio.timeout(timeout):
                await readers
                await process.wait()
        except TimeoutError:
            timed_out = True
        finally:
            if process.returncode is None or timed_out or self.stopped:
                self._signal(process, signal.SIGTERM)
                try:
                    await asyncio.wait_for(process.wait(), 0.3)
                except TimeoutError:
                    pass
                self._signal(process, signal.SIGKILL)
                await process.wait()
            self.active.pop(ident, None)
            self.last_output = "".join(output)
            self.latest = {
                "id": ident, "exit_code": process.returncode, "timed_out": timed_out,
                "duration": round(time.monotonic() - started, 3),
                "truncated": bytes_seen >= OUTPUT_LIMIT,
            }
            self.emit("terminal.finished", self.latest)
        return Result(ok=process.returncode == 0 and not timed_out and not self.stopped,
                      detail=self.last_output, data=self.latest)
