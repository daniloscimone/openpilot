import asyncio
import sys
from pathlib import Path

from openpilot.terminal import Command, Terminal


async def test_real_process_streams_and_reports_exit(tmp_path: Path):
    events = []
    received = asyncio.Event()

    def capture(kind, data):
        events.append((kind, data))
        if kind == "terminal.output":
            received.set()

    terminal = Terminal(capture)
    command = Command((sys.executable, "-u", "-c",
                       "import time,sys; print('ready'); time.sleep(.35); sys.exit(7)"), tmp_path, "")
    task = asyncio.create_task(terminal.run(command, 3, authorization="test"))
    await asyncio.wait_for(received.wait(), 3)
    assert not task.done()
    result = await task
    assert not result.ok
    assert result.data["exit_code"] == 7
    assert "ready" in result.detail
    assert [kind for kind, _ in events] == ["terminal.started", "terminal.output", "terminal.finished"]


async def test_timeout_and_cancellation(tmp_path: Path):
    command = Command((sys.executable, "-c", "import time; time.sleep(90)"), tmp_path, "")
    terminal = Terminal(lambda *_: None)
    result = await terminal.run(command, 0.1, authorization="test")
    assert result.data["timed_out"]
    assert not terminal.active
    terminal = Terminal(lambda *_: None)
    task = asyncio.create_task(terminal.run(command, 5, authorization="test"))
    for _ in range(100):
        if terminal.active:
            break
        await asyncio.sleep(0.01)
    assert terminal.active
    terminal.cancel()
    result = await asyncio.wait_for(task, 2)
    assert not result.ok and not terminal.active
