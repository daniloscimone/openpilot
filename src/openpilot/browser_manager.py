"""Select a real browser without attaching to its private profile."""

import asyncio
from dataclasses import dataclass

from .applications import Application, ApplicationManager, normalize

# Stable platform identities first. Executable and desktop entry names cover installs
# whose identifiers vary across Windows and Linux distributions.
BROWSERS = {
    "safari": ("com.apple.Safari", "Safari"),
    "chrome": ("com.google.Chrome", "Google Chrome", "google-chrome-stable", "google-chrome", "chrome"),
    "firefox": ("org.mozilla.firefox", "Mozilla Firefox", "firefox"),
    "brave": ("com.brave.Browser", "Brave Browser", "brave-browser", "brave"),
    "opera": ("com.operasoftware.Opera", "Opera", "opera"),
    "opera-gx": ("com.operasoftware.OperaGX", "Opera GX", "opera-gx"),
    "edge": ("com.microsoft.edgemac", "Microsoft Edge", "microsoft-edge", "msedge"),
    "chromium": ("org.chromium.Chromium", "Chromium", "chromium-browser"),
}


def browser_name(label: str) -> str | None:
    term = normalize(label.removesuffix(".desktop").removesuffix(".exe"))
    return next((name for name, aliases in BROWSERS.items()
                 if term in {normalize(alias) for alias in (name, *aliases)}), None)


def unique_native_window(windows: list[dict]) -> tuple[int, int, str] | None:
    """Select a window only when its observed identity is unambiguous."""
    identities = {
        (item["id"], item["pid"], item["app"])
        for item in windows
        if type(item.get("id")) is int and item["id"] > 0
        and type(item.get("pid")) is int and item["pid"] > 0
        and isinstance(item.get("app"), str) and item["app"]
    }
    return next(iter(identities)) if len(identities) == 1 else None


@dataclass(frozen=True)
class InstalledBrowser:
    name: str
    application: Application
    default: bool


class BrowserManager:
    def __init__(self, apps: ApplicationManager):
        self.apps = apps
        self.session_app: str | None = None
        self.authorized: tuple[str, int, int] | None = None

    async def discover(self, apps: list[Application] | None = None) -> list[InstalledBrowser]:
        default = await asyncio.to_thread(self.apps.adapter.default_browser)
        installed = await self.apps.discover() if apps is None else apps
        choices = []
        for app in installed:
            name = browser_name(app.id) or browser_name(app.name) or browser_name(app.path.stem)
            if name or default == app.id or (app.url_handler and app.path.suffix == ".desktop"):
                choices.append(InstalledBrowser(name or app.id, app, app.id == default))
        return choices

    def select(self, choices: list[InstalledBrowser], *, explicit: str | None = None,
               preferred: str = "auto") -> InstalledBrowser | None:
        def lookup(name: str) -> InstalledBrowser | None:
            return next((choice for choice in choices if name in {choice.name, choice.application.id}), None)

        if explicit:
            selected = lookup(browser_name(explicit) or explicit)
            if selected is None:
                available = ", ".join(choice.application.name for choice in choices)
                raise LookupError(f"{explicit} is unavailable. Installed browser choices: {available or 'none discovered'}.")
            return selected
        default = next((choice for choice in choices if choice.default), None)
        if preferred == "testing":
            return None
        if preferred == "default":
            return default
        return ((lookup(self.session_app) if self.session_app else None)
                or (lookup(self.authorized[0]) if self.authorized else None)
                or lookup(preferred) or default or next(iter(choices), None))

    async def open(self, browser: InstalledBrowser, url: str | None = None) -> dict:
        state = await self.apps.open(browser.application, url)
        if self.session_app != browser.application.id:
            self.authorized = None
        self.session_app = browser.application.id
        return state

    async def inventory(self) -> list[dict]:
        result = []
        for browser in await self.discover():
            app = browser.application
            state = await self.apps.state(app)
            result.append({"name": browser.name, "application": app.name, "id": app.id, "path": str(app.path),
                           "version": app.version or None, "default": browser.default, "backends": ["native"],
                           "capabilities": ["launch", "open_url"] + (["window_list"] if state["running"] is not None else []),
                           "running": state["running"], "windows": [item["id"] for item in state["windows"]],
                           "authorized": bool(self.authorized and self.authorized[0] == app.id and any(
                               (item["id"], item["pid"]) == self.authorized[1:] for item in state["windows"])),
                           })
        return result
