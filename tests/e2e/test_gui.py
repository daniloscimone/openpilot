import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                reason="Run explicitly with the Qt offscreen backend.")


def test_desktop_frontend_ipc(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from openpilot.desktop_ui import MainWindow

    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    state = {}

    def verify():
        if "version" in window.status:
            state.update(window.status)
            window.close()
        else:
            QTimer.singleShot(25, verify)

    QTimer.singleShot(25, verify)
    QTimer.singleShot(4500, app.quit)
    app.exec()
    assert state.get("version")
    assert state["scope"]["mode"] == "hybrid"


@pytest.mark.skipif(os.environ.get("OPENPILOT_VERIFY_WEB_VIEW") != "1",
                    reason="Requires a built desktop web view and Qt WebEngine.")
def test_desktop_web_view_and_database_workspace(tmp_path, monkeypatch):
    app_widgets = pytest.importorskip("PySide6.QtWidgets")
    pytest.importorskip("PySide6.QtWebEngineWidgets")
    import json

    from PySide6.QtCore import QTimer

    from openpilot.desktop_ui import MainWindow

    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.delenv("OPENPILOT_DISABLE_WEB_VIEW", raising=False)
    app = app_widgets.QApplication.instance() or app_widgets.QApplication([])
    window = MainWindow()
    assert window.visual is not None
    window.show()
    state = {}

    def bridge():
        if not window.visual.ready or window.status.get("version") is None:
            QTimer.singleShot(35, bridge)
            return
        window.visual.page().runJavaScript(
            "JSON.stringify({bridge:!!document.querySelector('.mast-controls button'),"
            "logo:document.querySelector('.wordmark img')?.naturalWidth,status:document.querySelector('.live-status')?.textContent})",
            verify_browser,
        )

    def verify_browser(value):
        observed = json.loads(value) if value else {}
        if not observed.get("bridge"):
            QTimer.singleShot(35, bridge)
            return
        state.update(observed)
        window.rpc("database.playground", callback=playground_ready)

    def playground_ready(value):
        window.database_connected(value)
        window.database_sql.setPlainText("SELECT count(*) FROM samples")
        window.rpc("database.query", {"sql": "SELECT count(*) FROM samples"}, record_query)

    def record_query(value):
        window.set_query_result(value)
        state["query_count"] = window.database_results.item(0, 0).text()
        window.close()

    QTimer.singleShot(50, bridge)
    QTimer.singleShot(9000, app.quit)
    app.exec()
    assert state["bridge"] and state["logo"] == 2000 and state["query_count"] == "3"
