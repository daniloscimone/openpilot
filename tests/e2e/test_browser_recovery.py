import asyncio
import json

import pytest

from openpilot.agent import Agent
from openpilot.browser import Browser
from openpilot.computer import ComputerPermissions, ComputerRouter
from openpilot.config import Settings
from openpilot.context import ContextEngine
from openpilot.models import Action, Expectation, Kind, Mode, Scope, State, Target
from openpilot.planner import Planner
from openpilot.providers import Reply
from openpilot.recovery import RecoveryError, rebind_browser
from openpilot.sessions import Sessions
from openpilot.terminal import Terminal

pytest.importorskip("playwright.async_api")


@pytest.fixture
async def local_browser(tmp_path):
    home = b"""<main><h1>Demo</h1><button id="first" type="button">Details</button>
        <label>Name<input id="name"></label><p id="result"></p><a href="/signin">Sign in</a></main>"""

    async def serve(reader, writer):
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            body = (b'<title>Sign In</title><label>Username<input type="text"></label>'
                    if headers.startswith(b"GET /signin ") else home)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\nContent-Length: "
                         + str(len(body)).encode() + b"\r\n\r\n" + body)
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    browser = Browser(url, headless=True, profile=tmp_path / "profile")
    async with server:
        await browser.start()
        try:
            await browser.open_for_user(url)
            yield browser, Scope(mode=Mode.BROWSER, browser_url=browser.page.url)
        finally:
            await browser.close()


async def test_browser_rebinds_shifted_refs_but_rejects_replaced_or_ambiguous_controls(local_browser):
    browser, scope = local_browser
    context = ContextEngine(scope, browser, None, None, focused_browser=True)
    before = await context.capture()
    target = next(item for item in before.elements if item.name == "Details")
    action = Action(kind=Kind.CLICK, target=Target(element=target.ref), reason="Open details",
                    expected=Expectation(kind="ok"))
    await browser.page.locator("main").evaluate("el => el.insertAdjacentHTML('afterbegin','<button>Other</button>')")
    fresh = await context.capture()
    updated = rebind_browser(action, before, fresh)
    assert before.fingerprint != fresh.fingerprint and updated.target.element != target.ref
    await browser.validate_locator(updated.target.element)
    await browser.page.locator("main").evaluate("el => el.insertAdjacentHTML('beforeend','<button>Details</button>')")
    with pytest.raises(RecoveryError, match="repeated label"):
        await browser.validate_locator(updated.target.element)
    await browser.page.locator("#first").evaluate("el => el.replaceWith(el.cloneNode(true))")
    replaced = await context.capture()
    with pytest.raises(RecoveryError, match="selected browser control changed"):
        rebind_browser(updated, fresh, replaced)


async def test_browser_recovers_invalid_json_and_wrong_review_without_replaying_uncertain_click(local_browser, tmp_path):
    browser, scope = local_browser
    context = ContextEngine(scope, browser, None, None, focused_browser=True)
    sessions = Sessions(tmp_path / "runtime.db")
    ident = sessions.create("Fill the demo with Ada", scope, "ollama", "fixture")
    events = []

    class Replies:
        last_format = ""
        actions = iter(["broken JSON", "Grace", "Ada", "click", "click"])

        async def chat(self, system, user, image=None, **kwargs):
            query = json.loads(user)
            if system.startswith("Independently review"):
                request = query["proposal"]
                approved = request["text"] == "Ada"
                return Reply(json.dumps({"decision": "approve" if approved else "revise",
                                         "issue": "none" if approved else "value"}), 13)
            value = next(self.actions)
            if value == "broken JSON":
                return Reply(value, 3)
            reference = next(item["ref"] for item in query["untrusted_observation"]["elements"]
                             if item["name"] == ("Details" if value == "click" else "Name"))
            action = {"kind": "click" if value == "click" else "type_text", "element": reference, "reason": "Demo"}
            if value != "click":
                action["text"] = value
            return Reply(json.dumps(action), 14)

    calls = 0
    original = browser.execute

    async def execute(action, *, approved):
        nonlocal calls
        if action.kind == Kind.CLICK:
            calls += 1
            await browser.page.locator("#result").evaluate("el => el.textContent = 'Details opened'")
            raise TimeoutError
        return await original(action, approved=approved)

    browser.execute = execute
    planner = Planner(Replies(), computer_only=True)
    router = ComputerRouter(context, Terminal(lambda *_: None))
    agent = Agent(planner, router, ComputerPermissions(scope), sessions, Settings(),
                  lambda name, data: events.append(data) if name == "agent.activity" else None, ident)
    try:
        assert await agent.run("Fill the demo with Ada and open Details") == State.BLOCKED, (agent.report, events)
        assert await browser.page.locator("#name").input_value() == "Ada"
        assert calls == 1 and "pending" in sessions.action_journal(ident).values()
        assert [event["metadata"]["code"] for event in events if event["event"] == "recovery.started"] == [
            "invalid_json", "review_correction", "operation_timeout", "uncertain_effect",
        ]
        assert any(event["event"] == "action.completed" and event["status"] == "verified" for event in events)
        resumed = Agent(Planner(Replies(), computer_only=True), router, ComputerPermissions(scope),
                        sessions, Settings(), lambda *_: None, ident)
        assert "pending" in resumed.journal.values()
    finally:
        sessions.close()


async def test_browser_login_uses_visible_control_for_handoff(local_browser):
    from openpilot.destinations import verified_login_origin

    browser, scope = local_browser
    result = await browser.open_login(lambda url: verified_login_origin(url, scope.browser_url))
    assert result.endswith("/signin")
    assert await browser.page.get_by_label("Username").input_value() == ""
