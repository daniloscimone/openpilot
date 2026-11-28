import asyncio
import base64
import errno
import os
import re
import shutil
import signal
import sys
from pathlib import Path

from .terminal import Terminal

SHELLS = {
    "zsh": ("/bin/zsh", "-f", "-i"),
    "bash": ("/bin/bash", "--noprofile", "--norc", "-i"),
    "fish": ("fish", "--no-config", "-i"),
}
CONTROL_STRINGS = re.compile(rb"\x1b(?:\]|[PX^_])")
TERMINATOR = re.compile(rb"\x07|\x1b\\")


class ManualPty:
    def __init__(self, emit):
        self.emit = emit
        self.process = None
        self.master = None
        self.watcher = None
        self.part = b""
        self.in_control = False

    @property
    def active(self):
        return self.process is not None and self.process.returncode is None

    async def open(self, root: Path, shell: str):
        if os.name != "posix" or self.active:
            raise RuntimeError("A manual POSIX terminal is already running or unavailable.")
        if shell == "default":
            shell = Path(os.environ.get("SHELL", "/bin/bash")).name
        recipe = SHELLS.get(shell)
        if recipe is None:
            raise ValueError("Select default, bash, zsh or fish.")
        program = shutil.which(recipe[0])
        if not program:
            raise LookupError("That shell is unavailable.")
        master, slave = os.openpty()
        os.set_blocking(master, False)
        env = {"HOME": str(Path.home()), "PATH": os.defpath + ":/opt/homebrew/bin:/usr/local/bin",
               "LANG": "en_US.UTF-8", "TERM": "xterm-256color"}
        try:
            self.process = await asyncio.create_subprocess_exec(
                sys.executable, "-I", "-B", str(Path(__file__).with_name("pty_worker.py")), program,
                *recipe[1:], stdin=slave, stdout=slave, stderr=slave,
                cwd=root, env=env, start_new_session=True,
            )
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        self.master = master
        self.part = b""
        self.in_control = False
        asyncio.get_running_loop().add_reader(master, self.read)
        self.watcher = asyncio.create_task(self.wait())
        self.emit("pty.started", {"shell": program, "cwd": str(root)})

    def read(self):
        if self.master is None:
            return
        try:
            data = os.read(self.master, 4096)
        except BlockingIOError:
            return
        except OSError as error:
            if error.errno != errno.EIO:
                self.emit("pty.notice", {"text": "PTY read failed."})
            data = b""
        if not data:
            asyncio.get_running_loop().remove_reader(self.master)
            return
        filtered = self.filter(data)
        if filtered:
            self.emit("pty.output", {"bytes": base64.b64encode(filtered).decode()})

    def filter(self, data: bytes) -> bytes:
        data = self.part + data
        self.part = b""
        safe = bytearray()
        while data:
            if self.in_control:
                match = TERMINATOR.search(data)
                if not match:
                    self.part = b"\x1b" if data.endswith(b"\x1b") else b""
                    break
                self.in_control = False
                data = data[match.end():]
            else:
                match = CONTROL_STRINGS.search(data)
                if not match:
                    if data.endswith(b"\x1b"):
                        self.part = b"\x1b"
                        data = data[:-1]
                    safe.extend(data)
                    break
                safe.extend(data[:match.start()])
                data = data[match.end():]
                self.in_control = True
        return bytes(safe)

    def write(self, data: str):
        if not self.active or self.master is None:
            raise LookupError("The manual terminal is closed.")
        binary = base64.b64decode(data, validate=True)
        if len(binary) > 4096:
            raise ValueError("PTY input exceeds the size limit.")
        try:
            if os.write(self.master, binary) != len(binary):
                raise BlockingIOError("Partial PTY input.")
        except BlockingIOError:
            raise RuntimeError("The terminal is busy. Retry input.") from None

    def resize(self, columns: int, rows: int):
        import fcntl
        import struct
        import termios

        if self.master is not None:
            winsize = struct.pack("HHHH", max(2, min(rows, 200)), max(2, min(columns, 400)), 0, 0)
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, winsize)

    async def wait(self):
        try:
            async with asyncio.timeout(600):
                await self.process.wait()
        except TimeoutError:
            await self.terminate()
        finally:
            if self.master is not None:
                self.read()
                asyncio.get_running_loop().remove_reader(self.master)
                os.close(self.master)
                self.master = None
            self.emit("pty.finished", {"exit_code": self.process.returncode})

    async def terminate(self):
        if self.active:
            Terminal._signal(self.process, signal.SIGHUP)
            try:
                await asyncio.wait_for(self.process.wait(), 0.3)
            except TimeoutError:
                Terminal._signal(self.process, signal.SIGKILL)
                await self.process.wait()

    async def close(self):
        await self.terminate()
        if self.watcher:
            await self.watcher
