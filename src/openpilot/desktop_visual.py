import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal, Slot

PERIODS = frozenset({"session", "today", "week", "month", "all"})


def visual_entry() -> Path | None:
    package = Path(__file__).resolve().parent
    options = (package / "index.html", package.parents[1] / "apps/desktop/dist/index.html")
    if configured := os.environ.get("OPENPILOT_DESKTOP_VISUAL"):
        options = (Path(configured).expanduser(),)
    return next((item.resolve() for item in options if item.is_file()), None)


class FrontendBridge(QObject):
    period_selected = Signal(str)
    workspace_requested = Signal()
    objective_submitted = Signal(str)
    stop_requested = Signal()
    palette_requested = Signal()

    @Slot(str)
    def period(self, value):
        if value in PERIODS:
            self.period_selected.emit(value)

    @Slot()
    def workspace(self):
        self.workspace_requested.emit()

    @Slot(str)
    def submit(self, text):
        if text.strip() and len(text) <= 12000:
            self.objective_submitted.emit(text.strip())

    @Slot()
    def stop(self):
        self.stop_requested.emit()

    @Slot()
    def palette(self):
        self.palette_requested.emit()


def create_visual(parent):
    entry = visual_entry()
    if entry is None or os.environ.get("OPENPILOT_DISABLE_WEB_VIEW") == "1":
        return None
    try:
        from PySide6.QtWebChannel import QWebChannel
        from PySide6.QtWebEngineCore import (
            QWebEnginePage,
            QWebEngineProfile,
            QWebEngineSettings,
            QWebEngineUrlRequestInterceptor,
        )
        from PySide6.QtWebEngineWidgets import QWebEngineView
    except ImportError:
        return None

    class Offline(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            url = info.requestUrl()
            if not (url.scheme() == "data" or url == QUrl("qrc:///qtwebchannel/qwebchannel.js")
                    or url.isLocalFile() and Path(url.toLocalFile()).resolve() == entry):
                info.block(True)

    class VisualPage(QWebEnginePage):
        def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
            if not is_main_frame:
                return False
            return url.isLocalFile() and Path(url.toLocalFile()).resolve() == entry

        def createWindow(self, _):
            return None

    class Visual(QWebEngineView):
        def __init__(self, owner):
            super().__init__(owner)
            self.ready = False
            self.data = {}
            self.profile = QWebEngineProfile(self)
            self.interceptor = Offline(self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.visual_page = VisualPage(self.profile, self)
            self.profile.setParent(self.visual_page)
            self.setPage(self.visual_page)
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
            self.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
            self.bridge = FrontendBridge(self)
            self.channel = QWebChannel(self.visual_page)
            self.channel.registerObject("frontend", self.bridge)
            self.visual_page.setWebChannel(self.channel)
            self.flush_timer = QTimer(self)
            self.flush_timer.setInterval(50)
            self.flush_timer.setSingleShot(True)
            self.flush_timer.timeout.connect(self.flush)
            self.loadFinished.connect(self.loaded)
            self.load(QUrl.fromLocalFile(str(entry)))

        def loaded(self, ok):
            self.ready = ok
            if ok:
                self.update_data({})

        def update_data(self, payload):
            self.data.update(payload)
            if self.ready and not self.flush_timer.isActive():
                self.flush_timer.start()

        def flush(self):
            encoded = json.dumps(self.data, ensure_ascii=True)
            self.page().runJavaScript(f"window.openpilotReceive?.({encoded});")

    return Visual(parent)
