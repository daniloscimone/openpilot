import json

import pytest

from openpilot.destinations import DestinationResolver, explicit_url, verified_login_origin
from openpilot.hardware import resource_policy
from openpilot.intent_resolution import IntentResolutionEngine
from openpilot.model_center import select_local_models
from openpilot.providers import Reply


@pytest.mark.parametrize(("address", "expected"), [
    ("netacad.com", "https://netacad.com"),
    ("example.org/docs", "https://example.org/docs"),
    ("localhost:3000/demo", "http://localhost:3000/demo"),
    ("[::1]:3333", "http://[::1]:3333"),
    ("127.0.0.1:8000", "http://127.0.0.1:8000"),
    ("file:///tmp/findme", None),
    ("https://name:secret@example.org", None),
    ("apri example.org", None),
])
def test_explicit_web_destinations(address, expected):
    assert explicit_url(address) == expected


async def test_classifier_validation_and_fast_path():
    requests = []

    class Classifier:
        async def chat(self, system, user, **kwargs):
            requests.append(user)
            answer = {"surface": "browser", "operation": "login",
                      "destination": "invented.org" if len(requests) == 1 else "NetAcad"}
            return Reply(json.dumps(answer), 5)

    engine = IntentResolutionEngine(Classifier())
    direct = await engine.resolve("netacad.com", "auto")
    assert not requests and direct.intent.destination == "https://netacad.com"
    task = await engine.resolve("Apri NetAcad nella pagina di login", "auto")
    assert len(requests) == 2 and task.intent.operation == "login"
    assert task.intent.destination == "NetAcad"


async def test_authorized_search_does_not_identify_login_destinations():
    looked_for = []

    async def search(query):
        looked_for.append(query)
        return [("https://wrong.example/", "Acme official"), ("https://acme.example/doc", "Acme Official")]

    resolver = DestinationResolver({}, search)
    assert await resolver.resolve("Acme") == "https://acme.example/"
    with pytest.raises(LookupError):
        await resolver.resolve("Acme", login=True)
    assert looked_for == ["Acme"]
    assert verified_login_origin("https://auth.netacad.com/sso", "https://www.netacad.com/")
    assert not verified_login_origin("https://auth.netacad.com.other.example/", "https://www.netacad.com/")


def test_recommendation_reserves_memory_and_filters_cloud_and_wrong_workload():
    gib = 1024 ** 3
    resources = resource_policy("auto", {"ram_bytes": 16 * gib, "available_ram_bytes": 8 * gib})
    records = [
        {"model": "small", "reported_capabilities": ["completion"], "size_bytes": gib},
        {"model": "vision", "reported_capabilities": ["completion", "vision"], "size_bytes": 2 * gib},
        {"model": "oversize", "reported_capabilities": ["vision"], "size_bytes": 20 * gib},
        {"model": "remote", "reported_capabilities": ["vision"], "size_bytes": gib, "remote": True},
    ]
    choices = select_local_models(records, resources, "vision")
    assert choices["recommended"]["model"] == "vision"
    assert [item["model"] for item in choices["installed"]] == ["vision", "oversize"]
    assert choices["installed"][1]["fit"] == "above_estimate"
