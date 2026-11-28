import json
from functools import partial

import httpx
import pytest

from openpilot.config import ProviderConfig
from openpilot.providers import Provider


@pytest.mark.parametrize(("name", "provider", "url", "token_field"), [
    ("ChatGPT", "openai", "https://api.openai.com/v1", "max_completion_tokens"),
    ("groq", "groq", "https://api.groq.com/openai/v1", "max_completion_tokens"),
    ("Grok", "xai", "https://api.x.ai/v1", "max_tokens"),
])
async def test_compatible_cloud_request(monkeypatch, name, provider, url, token_field):
    config = ProviderConfig(provider=name, model="fixture")
    assert config.provider == provider
    assert config.base_url == url
    monkeypatch.setattr("openpilot.providers.credential", lambda _: "test-key")

    def reply(request):
        assert request.headers["Authorization"] == "Bearer test-key"
        if request.method == "GET":
            assert str(request.url) == url + "/models"
            return httpx.Response(200, json={"data": [{"id": "fixture"}]})
        assert str(request.url) == url + "/chat/completions"
        assert json.loads(request.content)[token_field] == config.max_tokens
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"result":"connected"}'}}]})

    monkeypatch.setattr(httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(reply)))
    api = Provider(config)
    assert await api.models() == ["fixture"]
    assert (await api.probe())["connected"]


@pytest.mark.parametrize(("name", "provider"), [("Claude", "anthropic"), ("Google", "gemini")])
def test_native_provider_aliases(name, provider):
    assert ProviderConfig(provider=name).provider == provider
