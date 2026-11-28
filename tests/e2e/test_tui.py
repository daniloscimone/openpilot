import errno
import fcntl
import os
import pty
import select
import shutil
import struct
import subprocess
import sys
import termios
import time

import pytest

from openpilot import __version__

pytestmark = pytest.mark.skipif(not shutil.which("bun"), reason="Bun is unavailable")


@pytest.mark.parametrize("entrypoint", ["tui", "local"])
def test_opentui_palette_and_ipc(tmp_path, entrypoint):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 36, 120, 0, 0))
    env = {**os.environ, "TERM": "xterm-256color", "OPENPILOT_HOME": str(tmp_path)}
    process = subprocess.Popen(
        [sys.executable, "-m", "openpilot.cli", entrypoint], env=env,
        stdin=slave, stdout=slave, stderr=slave,
    )
    os.close(slave)
    raw = bytearray()

    def read_until(value: bytes) -> None:
        limit = time.monotonic() + 6
        while value not in raw and time.monotonic() < limit:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    raw.extend(os.read(master, 65536))
                except OSError as error:
                    if error.errno == errno.EIO:
                        break
                    raise
        assert value in raw, bytes(raw[-1200:])

    try:
        read_until(__version__.encode())
        if entrypoint == "local":
            read_until(b"AI locale")
            os.write(master, b"\x1b")
            time.sleep(0.15)
        os.write(master, b"\x10")
        read_until(b"Find a command" if b"Instructions" in raw else b"Cerca un comando")
        os.write(master, b"\x1b")
        time.sleep(0.1)
        os.write(master, b"/version\r")
        read_until(f"openpilot. {__version__}".encode())
        os.write(master, b"/permissions FULL\r")
        read_until(b"FULL ACCESS")
        assert b"Type FULL ACCESS" not in raw
        os.write(master, b"\x03")
        read_until(b"Nessuna attivit")
        assert process.poll() is None
        os.write(master, b"/exit\r")
        limit = time.monotonic() + 8
        while process.poll() is None and time.monotonic() < limit:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    raw.extend(os.read(master, 65536))
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
        assert process.wait(timeout=2) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        os.close(master)
