import json
from functools import partial

import httpx
import pytest
from pydantic import ValidationError

from openpilot.config import ProviderConfig
from openpilot.models import ContextSnapshot
from openpilot.planner import Planner
from openpilot.providers import Provider


@pytest.fixture
def ollama(monkeypatch):
    requests = []

    def set_reply(text, *, error="structured output is unavailable", remote=False):
        def respond(request):
            if request.url.path == "/api/show":
                return httpx.Response(200, json={"remote_host": "https://example.com"} if remote else {})
            assert request.url == "http://127.0.0.1:11434/api/chat"
            payload = json.loads(request.content)
            requests.append(payload)
            if "format" in payload:
                return httpx.Response(501, json={"error": error})
            return httpx.Response(200, json={"message": {"content": text}})

        monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
        return Provider(ProviderConfig(provider="ollama", endpoint="http://127.0.0.1:11434", model="local-model"))

    return set_reply, requests


async def test_ollama_retries_with_schema_in_prompt(ollama):
    set_reply, requests = ollama
    planner = Planner(set_reply('{"steps":["Check the authorized context"]}'))
    snapshot = ContextSnapshot(timestamp="now", fingerprint="test", sources=())
    plan = await planner.plan("Check the authorized context", snapshot, [])
    original, retry = requests
    assert plan.steps == ("Check the authorized context",)
    assert "format" not in retry
    assert retry["think"] is False
    assert '"steps"' in retry["messages"][0]["content"]
    assert "Return one JSON Action" not in retry["messages"][0]["content"]
    assert original["messages"][1] == retry["messages"][1]


@pytest.mark.parametrize("text, expected_error", [
    ("plain text", RuntimeError),
    ('{"steps":[]}', ValidationError),
])
async def test_ollama_retry_rejects_invalid_output(ollama, text, expected_error):
    set_reply, requests = ollama
    planner = Planner(set_reply(text))
    with pytest.raises(expected_error):
        await planner.plan("Check context", ContextSnapshot(timestamp="now", fingerprint="test", sources=()), [])
    assert len(requests) == 2


async def test_ollama_does_not_retry_unrelated_server_error(ollama):
    set_reply, requests = ollama
    with pytest.raises(RuntimeError, match="HTTP 501"):
        await set_reply("", error="operation unavailable").probe()
    assert len(requests) == 1


async def test_ollama_does_not_retry_a_remote_model(ollama):
    set_reply, requests = ollama
    with pytest.raises(RuntimeError, match="Choose a local Ollama model"):
        await set_reply("", remote=True).probe()
    assert len(requests) == 1


async def test_ollama_remembers_unsupported_format_and_keeps_fallback_prompt_small(ollama):
    set_reply, requests = ollama
    provider = set_reply('{"kind":"click"}')
    schema = {"enum": list(range(1000))}
    for _ in range(2):
        await provider.chat("Select the visible control.", "button e1", schema=schema,
                            fallback_instructions="Use fields kind and element.", fallback_token_limit=512)
    assert len(requests) == 3
    assert requests[0]["format"] == schema
    for fallback in requests[1:]:
        assert "format" not in fallback
        assert fallback["messages"][-1]["content"].endswith("Use fields kind and element.")
        assert "enum" not in fallback["messages"][0]["content"]
        assert fallback["options"]["num_predict"] == 512
