from unittest.mock import AsyncMock

import pytest

from openpilot import ollama_runtime
from openpilot.local_models import pull
from openpilot.ollama_runtime import SYSTEM_ENDPOINT
from openpilot.providers import Provider
from openpilot.service import Service


@pytest.fixture
def healthy_ollama(monkeypatch):
    monkeypatch.setattr(ollama_runtime.OllamaRuntime, "probe", AsyncMock(return_value="0.40.19"))


def test_ollama_rejects_archive_with_wrong_digest(tmp_path):
    archive = tmp_path / "ollama.tgz"
    archive.write_bytes(b"unverified archive contents")
    with pytest.raises(RuntimeError, match="checksum verification failed"):
        ollama_runtime.unpack(archive, tmp_path)
    assert list(tmp_path.iterdir()) == [archive]


async def test_local_setup_rejects_unapproved_download_and_nonlocal_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = Service(lambda *_: None)
    try:
        with pytest.raises(PermissionError, match="exact model tag"):
            await service.call("local.pull", {"endpoint": SYSTEM_ENDPOINT, "model": "qwen2.5:0.5b"})
        with pytest.raises(PermissionError, match="local setup menu"):
            await service.call("local.select", {"endpoint": "https://example.com", "model": "qwen2.5:0.5b"})
    finally:
        await service.close()


async def test_confirmed_model_download_activates_model(tmp_path, monkeypatch, healthy_ollama):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.setattr(Provider, "models", AsyncMock(return_value=[]))
    inspect = AsyncMock(return_value={"remote": False, "reported_capabilities": ["completion"]})
    monkeypatch.setattr(Provider, "installed_model", inspect)
    download = AsyncMock(spec=pull)
    monkeypatch.setattr("openpilot.service.pull", download)
    service = Service(lambda *_: None)
    tag = "qwen2.5:0.5b"
    params = {"endpoint": SYSTEM_ENDPOINT, "model": tag, "confirm": tag}
    try:
        download.side_effect = RuntimeError("Download interrupted")
        with pytest.raises(RuntimeError, match="interrupted"):
            await service.call("local.pull", params)
        assert service.settings.reasoning.model != tag
        inspect.assert_not_awaited()
        download.side_effect = None
        await service.call("local.pull", params)
        assert download.await_args.args[1] == tag
        assert service.settings.reasoning.model == tag
    finally:
        await service.close()


async def test_local_setup_requires_installed_local_completion_model(tmp_path, monkeypatch, healthy_ollama):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.setattr(Provider, "models", AsyncMock(return_value=["qwen2.5:0.5b", "embedding:latest"]))
    inspect = AsyncMock(return_value={"remote": True, "reported_capabilities": ["completion"]})
    monkeypatch.setattr(Provider, "installed_model", inspect)
    service = Service(lambda *_: None)
    try:
        with pytest.raises(RuntimeError, match="installed list"):
            await service.call("local.select", {"endpoint": SYSTEM_ENDPOINT, "model": "missing:latest"})
        inspect.assert_not_awaited()
        with pytest.raises(PermissionError, match="model weights"):
            await service.call("local.select", {"endpoint": SYSTEM_ENDPOINT, "model": "qwen2.5:0.5b"})
        inspect.return_value = {"remote": False, "reported_capabilities": ["embedding"]}
        with pytest.raises(RuntimeError, match="chat completion"):
            await service.call("local.select", {"endpoint": SYSTEM_ENDPOINT, "model": "embedding:latest"})
        inspect.return_value = {"remote": False, "reported_capabilities": ["completion"]}
        await service.call("local.select", {"endpoint": SYSTEM_ENDPOINT, "model": "qwen2.5:0.5b"})
        assert service.settings.reasoning.model == "qwen2.5:0.5b"
        assert service.settings.routing_policy == "local-only"
    finally:
        await service.close()
