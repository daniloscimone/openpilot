from pathlib import Path

import pytest

from openpilot.applications import (
    Application,
    ApplicationAdapter,
    ApplicationManager,
    application_request,
)
from openpilot.browser_manager import BrowserManager, unique_native_window
from openpilot.computer import ComputerService
from openpilot.config import Settings
from openpilot.models import Level


class DesktopFixture(ApplicationAdapter):
    safari = Application("com.apple.Safari", "Safari", Path("/Applications/Safari.app"), "27.2")
    chrome = Application("com.google.Chrome", "Google Chrome", Path("/Applications/Google Chrome.app"), "158")
    editor = Application("com.example.Editor", "Example Editor", Path("/Applications/Editor.app"))

    def __init__(self):
        self.opened = []

    def discover(self):
        return [self.safari, self.chrome, self.editor]

    def default_browser(self):
        return self.chrome.id

    async def launch(self, app, url=None):
        self.opened.append((app.id, url))

    def state(self, app):
        return {"running": any(ident == app.id for ident, _ in self.opened), "windows": []}


async def test_browser_selection_order_and_explicit_absence():
    manager = BrowserManager(ApplicationManager(DesktopFixture()))
    browsers = await manager.discover()
    assert manager.select(browsers).name == "chrome"
    assert manager.select(browsers, preferred="safari").name == "safari"
    manager.authorized = ("com.google.Chrome", 123, 42)
    assert manager.select(browsers, preferred="safari").name == "chrome"
    manager.session_app = "com.apple.Safari"
    assert manager.select(browsers, preferred="chrome").name == "safari"
    assert manager.select(browsers, explicit="Google Chrome").name == "chrome"
    with pytest.raises(LookupError, match="firefox is unavailable"):
        manager.select(browsers, explicit="firefox")
    assert manager.select(browsers, preferred="testing") is None


async def test_native_requests_open_the_identified_app_without_a_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = ComputerService(lambda *_: None, settings=Settings())
    adapter = DesktopFixture()
    service.applications = ApplicationManager(adapter)
    service.browsers = BrowserManager(service.applications)
    try:
        opened = await service.call("objective.submit", {"objective": "Apri Safari e visita GitHub."})
        assert opened["application_state"]["running"] and service.browser is None
        assert adapter.opened[-1] == ("com.apple.Safari", "https://github.com/")
        await service.call("objective.submit", {"objective": "https://example.org"})
        assert adapter.opened[-1] == ("com.apple.Safari", "https://example.org")
        await service.call("objective.submit", {"objective": "Apri Example Editor"})
        assert adapter.opened[-1] == ("com.example.Editor", None)
        with pytest.raises(LookupError, match="firefox is unavailable"):
            await service.call("objective.submit", {"objective": "Open Firefox"})
        assert len(adapter.opened) == 3
        assert application_request("Open Safari and visit example.org") == ("Safari", "example.org")
    finally:
        await service.close()



def test_window_identity_rejects_ambiguity():
    safari = {"id": 101, "pid": 42, "app": "Safari"}
    other = {"id": 102, "pid": 42, "app": "Safari"}
    assert unique_native_window([safari]) == (101, 42, "Safari")
    assert unique_native_window([safari, other]) is None
    assert unique_native_window([]) is None


async def test_full_access_reuses_unique_browser_window(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.setattr("openpilot.computer.mac_permissions", lambda: {
        "supported": True, "screen": True, "accessibility": True,
    })
    service = ComputerService(lambda *_: None, settings=Settings())
    adapter = DesktopFixture()
    safari = {"id": 101, "pid": 42, "app": "Safari"}
    other = {"id": 102, "pid": 42, "app": "Safari"}
    visible = [safari]

    def state(app):
        return {"running": app == adapter.safari,
                "windows": visible if app == adapter.safari else []}

    monkeypatch.setattr(adapter, "state", state)
    service.applications = ApplicationManager(adapter)
    service.browsers = BrowserManager(service.applications)
    try:
        await service.discover_native_browser_window()
        assert service.native_window is None
        service.scope = service.scope.model_copy(update={"level": Level.FULL_ACCESS})
        await service.discover_native_browser_window()
        assert service.native_window == (101, 42, "Safari")
        assert service.browsers.session_app == adapter.safari.id
        assert adapter.opened == []
        service.native_window = None
        visible.append(other)
        await service.discover_native_browser_window()
        assert service.native_window is None
        visible.pop()
        await service.open_application(adapter.safari, service.browsers.select(
            await service.browsers.discover(), explicit="safari",
        ))
        assert service.native_window == (101, 42, "Safari")
    finally:
        await service.close()
