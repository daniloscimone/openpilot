import asyncio
import json
from functools import partial
from urllib.parse import urlsplit

import pytest
from playwright.async_api import Error as PlaywrightError

from openpilot.browser import Browser
from openpilot.computer import ComputerService
from openpilot.config import ProviderConfig, Settings
from openpilot.models import Mode, Scope, State
from openpilot.providers import Reply


@pytest.mark.browser
@pytest.mark.parametrize(("already_open", "visual"), [(False, False), (True, False), (False, True)])
async def test_single_request_opens_answers_and_submits_with_a_virtual_pointer(tmp_path, monkeypatch, already_open,
                                                                             visual):
    async def serve_question(reader, writer):
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            path = headers.split()[1].decode()
            if urlsplit(path).query == "answer=4":
                main = b"<p>Quiz submitted</p>"
            else:
                main = (b"<span role='timer'>Remaining time</span>"
                        b"<form><p>What is 2 + 2?</p><label><input type=radio name=answer value=4>4</label>"
                        b"<button>Submit</button></form>")
            body = (b"<div style='display:flex'><aside style='height:200px;overflow:auto'>"
                    + b"<button>Previous module</button><br>" * 150 + b"</aside><main>" + main + b"</main></div>")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + body)
            await writer.drain()
        finally:
            writer.close()

    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.setattr("openpilot.service.Browser", partial(Browser, headless=True))
    events = []
    service = ComputerService(lambda *event: events.append(event), settings=Settings(reasoning=ProviderConfig(
        provider="compatible", endpoint="http://127.0.0.1:12345/v1", model="fixture", vision_verified=True,
    ), browser_preference="testing"))

    async def respond(self, system, user, image=None, **kwargs):
        if system.startswith("Classify the trusted computer request."):
            return Reply('{"surface":"browser","operation":"act","destination":null}', 2)
        if system.startswith("Independently review"):
            assert json.loads(user)["proposal"]["kind"] == "click"
            return Reply('{"decision":"approve","issue":"none"}', 2)
        assert "trusted_tools" in system or "Verify the complete" in system
        assert len(system) < 2400 and len(user) < 4000
        data = json.loads(user)
        assert data["trusted_objective"] == objective
        assert not {"terminal.execute", "filesystem.write", "request_confirmation"} & set(data["trusted_tools"])
        obs = data["untrusted_observation"]
        assert "Previous module" not in obs["text"]
        assert "Remaining time" not in obs["text"]
        if "Verify the complete" in system:
            assert any(item.get("control") == "Submit" and item["action"] == "click" and item["executed"]
                       for item in data["untrusted_action_results"])
            return Reply('{"met":true,"report":"Quiz inviato."}', 2)
        if "Quiz submitted" in obs["text"]:
            return Reply('{"kind":"finish","text":"Quiz submitted"}', 2)
        if visual and service.agent.actions == 0:
            if image is None:
                assert "screenshot" in data["trusted_tools"]
                return Reply('{"kind":"screenshot","reason":"Inspect the layout"}', 2)
            assert "screenshot" not in data["trusted_tools"]
            return Reply('{"kind":"move_mouse","point":[0.5,0.5],"reason":"Move the pointer"}', 2)
        assert image is None
        assert "What is 2 + 2?" in obs["text"]
        radio = next(item for item in obs["elements"] if item["role"] == "radio")
        submit = next(item for item in obs["elements"] if item["name"] == "Submit")
        assert radio["name"] == "4"
        if not radio["checked"]:
            action = {"kind": "check_checkbox", "element": radio["ref"], "reason": "Select 4"}
        else:
            marker = service.browser.page.locator("[data-openpilot-pointer]")
            assert await marker.count() == 1
            assert await marker.evaluate("(node) => getComputedStyle(node).pointerEvents") == "none"
            action = {"kind": "click", "element": submit["ref"], "reason": "Submit the quiz"}
        return Reply(json.dumps(action), 2)

    monkeypatch.setattr("openpilot.providers.Provider.chat", respond)
    server = await asyncio.start_server(serve_question, "127.0.0.1", 0)
    url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
    async with server:
        try:
            try:
                objective = f"Apri il browser su {url} e fai il test"
                if already_open:
                    assert (await service.call("objective.submit", {"objective": f"Visita {url}"}))["handled"] == "browser"
                    objective = "Apri il browser e fai il test"
                result = await service.call("objective.submit", {"objective": objective})
            except PlaywrightError as error:
                if "Executable doesn't exist" in str(error):
                    pytest.skip("Playwright Chromium is unavailable")
                raise
            assert result["surface"] == "browser"
            await asyncio.wait_for(service.task, 20)
            assert service.agent.state == State.COMPLETED, service.agent.report
            assert service.agent.actions == (3 if visual else 2)
            assert all(method != "agent.confirmation" for method, _ in events)
            assert len([event for event in events if event[0] == "computer.pointer"]) == (3 if visual else 2)
            assert await service.browser.page.locator("[data-openpilot-pointer]").count() == 0
            assert "Quiz submitted" in await service.browser.page.inner_text("body")
        finally:
            await service.close()


async def test_api_selection_is_bound_to_the_selected_model(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = ComputerService(lambda *_: None)
    try:
        config = {"provider": "compatible", "model": "test", "endpoint": "https://example.org/v1"}
        with pytest.raises(PermissionError):
            await service.call("computer.model.set", {"config": config})
        await service.call("computer.model.set", {"config": config, "share_context": True})
        assert service.settings.computer_api == "compatible|https://example.org/v1|test|"
        persisted = (tmp_path / "settings.json").read_text()
        assert "computer_api" in persisted
        old = service.settings.reasoning.model_copy(update={"model": "another-model"})
        service.settings = service.settings.model_copy(update={"reasoning": old})
        with pytest.raises(PermissionError, match="Choose the API model"):
            service.launch_control("Read the visible page", Scope(mode=Mode.BROWSER, browser_url="https://example.org"))
    finally:
        await service.close()
