import pytest

from openpilot.models import Scope, State
from openpilot.sessions import Sessions


def test_dashboard_uses_outcomes_and_session_scope(tmp_path):
    db = Sessions(tmp_path / "sessions.sqlite3")
    assert db.dashboard("all", None)["sessions"] == 0
    first = db.create("Demo", Scope(), "ollama", "model")
    second = db.create("Next", Scope(), "ollama", "model")
    db.set_state(first, State.COMPLETED, "Verified", 42, 3)
    db.set_state(second, State.FAILED, "", 11, 0)
    db.event(first, "action.result", {"action": "click", "route": "browser", "verified": True})
    db.event(first, "action.result", {"action": "click", "route": "browser", "verified": False})
    db.event(first, "action.result", {"action": "filesystem.read", "route": "workspace", "verified": True})
    data = db.dashboard("today", None)
    assert (data["sessions"], data["completed"], data["failed"], data["verified"]) == (2, 1, 1, 2)
    assert data["tokens"] == 53 and data["cost"] is None
    assert data["tools"][0] == {"tool": "click", "route": "browser", "total": 2, "verified": 1}
    assert db.dashboard("session", second)["verified"] == 0
    with pytest.raises(ValueError):
        db.dashboard("unknown", first)
    db.close()
