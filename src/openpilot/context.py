import asyncio
import hashlib
import json
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

from .browser import Browser
from .database import SQLiteReader
from .desktop import Desktop
from .files.attachments import Attachment
from .models import ContextSnapshot, Mode, Scope
from .workspace import Workspace


class ContextEngine:
    def __init__(self, scope: Scope, browser: Browser | None, desktop: Desktop | None,
                 workspace: Workspace | None, *, screen_context: bool = True,
                 attachments: tuple[Attachment, ...] = (), database: SQLiteReader | None = None,
                 focused_browser: bool = False):
        self.scope = scope
        self.browser = browser
        self.desktop = desktop
        self.workspace = workspace
        self.screen_context = screen_context
        self.attachments = attachments
        self.database = database
        self.focused_browser = focused_browser
        self.omit_desktop_pixels = False
        self.last_snapshot: ContextSnapshot | None = None

    async def capture(self, terminal: str = "", *, image: bool = False) -> ContextSnapshot:
        fields = {}
        sources = []
        if self.browser and self.scope.mode in {Mode.HYBRID, Mode.BROWSER}:
            fields.update(await self.browser.snapshot(focused=True) if self.focused_browser else await self.browser.snapshot())
            browser_location = fields["url"]
            parts = urlsplit(browser_location)
            fields["url"] = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            sources.append("browser")
            if image and self.screen_context:
                fields["image"] = await self.browser.screenshot()
                fields["point_source"] = "browser"
                sources.append("screen")
        if self.desktop and self.scope.mode in {Mode.HYBRID, Mode.DESKTOP} and self.screen_context:
            data = await self.desktop.snapshot()
            for key in ("window", "application", "cursor"):
                fields[key] = data[key]
            if "browser" not in sources:
                fields.update(data)
                if self.omit_desktop_pixels:
                    fields.pop("image", None)
                fields["point_source"] = "desktop"
            else:
                fields["text"] = fields["text"] + "\n" + data["text"]
            sources.append("desktop")
        if self.workspace and self.scope.mode in {Mode.HYBRID, Mode.CODING}:
            fields["workspace"] = self.workspace.root.name
            fields["files"] = self.workspace.list()
            sources.append("workspace")
        if self.attachments:
            fields["attachments"] = tuple(item.observation() for item in self.attachments)
            sources.append("attachments")
        if self.database:
            fields["database"] = await asyncio.to_thread(self.database.schema)
            sources.append("database")
        if terminal:
            fields["terminal"] = terminal[-4000:]
            sources.append("terminal")
        stable = {key: value for key, value in fields.items() if key not in {"cursor", "image"}}
        if self.focused_browser:
            stable.pop("point_source", None)
            if "browser" in sources:
                stable["navigation"] = browser_location
        if fields.get("image"):
            fields["screen_hash"] = hashlib.sha256(fields["image"]).hexdigest()
            if fields["point_source"] == "desktop" or not self.focused_browser:
                stable["screen_hash"] = fields["screen_hash"]
        fingerprint = hashlib.sha256(json.dumps(
            stable, sort_keys=True, default=lambda value: value.model_dump(mode="json"),
        ).encode()).hexdigest()
        snapshot = ContextSnapshot(timestamp=datetime.now(UTC).isoformat(), fingerprint=fingerprint,
                                   sources=tuple(sources), **fields)
        self.last_snapshot = snapshot
        return snapshot
