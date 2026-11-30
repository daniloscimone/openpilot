import asyncio
from pathlib import Path

import pytest

from openpilot.ollama_runtime import SYSTEM_ENDPOINT, OllamaRuntime


async def test_ollama_recovery_requires_authorization_and_deduplicates_startup(tmp_path, monkeypatch):
    runtime = OllamaRuntime(tmp_path, lambda *_: None)
    started = []

    async def probe(endpoint):
        await asyncio.sleep(0)
        return "0.40.19" if started else None

    async def start(endpoint, binary):
        await asyncio.sleep(0)
        started.append((endpoint, binary))

    binary = Path("/opt/homebrew/bin/ollama")
    monkeypatch.setattr(runtime, "probe", probe)
    monkeypatch.setattr(runtime, "start", start)
    monkeypatch.setattr(runtime, "executable", lambda: binary)
    with pytest.raises(RuntimeError, match="Ollama is installed"):
        await runtime.recover(SYSTEM_ENDPOINT, autostart=False)
    assert started == []
    with pytest.raises(RuntimeError, match="configured server"):
        await runtime.recover("http://127.0.0.1:12345", autostart=True)
    await asyncio.gather(*(runtime.recover(SYSTEM_ENDPOINT, autostart=True) for _ in range(3)))
    assert started == [(SYSTEM_ENDPOINT, binary)]
