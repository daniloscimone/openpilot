from pathlib import Path

import pytest

from openpilot.applications import (
    Application,
    ApplicationAdapter,
    ApplicationManager,
    application_request,
)
from openpilot.browser_manager import BrowserManager
from openpilot.computer import ComputerService
from openpilot.config import Settings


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
