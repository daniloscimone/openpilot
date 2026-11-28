import asyncio

import pytest

from openpilot.service import Service


async def test_stop_browser_opening_while_service_lock_is_held(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = Service(lambda *_: None)
    started = asyncio.Event()

    async def slow_open(url):
        started.set()
        await asyncio.Future()

    monkeypatch.setattr(service, "_open_browser", slow_open)
    task = asyncio.create_task(service.call("objective.submit", {"objective": "Apri il browser"}))
    try:
        await asyncio.wait_for(started.wait(), 1)
        status = await asyncio.wait_for(service.call("agent.status", {}), 1)
        assert status["browser_opening"]
        await asyncio.wait_for(service.call("agent.stop", {}), 1)
        with pytest.raises(RuntimeError, match="opening stopped"):
            await asyncio.wait_for(task, 1)
        assert not (await service.call("agent.status", {}))["browser_opening"]
        assert not service._lock.locked()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await service.close()
