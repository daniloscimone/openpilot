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
def test_opentui_model_picker_and_ipc(tmp_path, entrypoint):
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
        os.write(master, b"\x0f")
        read_until(b"Locale")
        os.write(master, b"2\r")
        read_until(b"Provider API")
        os.write(master, b"\x1b")
        time.sleep(0.1)
        assert b"FULL ACCESS" not in raw
        assert b"Pilot Core" not in raw
        if entrypoint == "tui":
            os.write(master, b"Verifica la cronologia\r")
            read_until(b"Select a model to interpret")
            raw.clear()
            os.write(master, b"bozza")
            read_until(b"bozza")
            raw.clear()
            os.write(master, b"\x1b[A")
            read_until(b"Verifica la cronologia")
            raw.clear()
            os.write(master, b"\x1b[B")
            read_until(b"bozza")
        os.write(master, b"\x03")
        assert process.poll() is None
        os.write(master, b"\x11")
        limit = time.monotonic() + 8
        while process.poll() is None and time.monotonic() < limit:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    raw.extend(os.read(master, 65536))
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
        assert process.wait(timeout=2) == 0, bytes(raw[-1600:])
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        os.close(master)
