from pathlib import Path

import pytest

from openpilot.desktop import Desktop
from openpilot.models import (
    Action,
    ContextSnapshot,
    Decision,
    Element,
    Expectation,
    Kind,
    Level,
    Scope,
)
from openpilot.permissions import Permissions, Rule
from openpilot.privacy import safe_text
from openpilot.terminal import command_for
from openpilot.workspace import Workspace


def snapshot(*elements):
    return ContextSnapshot(timestamp="now", fingerprint="stable", sources=("browser",), elements=elements)


def action(kind, **params):
    return Action(kind=kind, expected=Expectation(kind="changed"), reason="Test", **params)


def test_model_cannot_invent_arguments():
    with pytest.raises(ValueError):
        action(Kind.CLICK, target={"point": [0.3, 1.1]})
    with pytest.raises(ValueError):
        action(Kind.CLICK, target={"element": "E1"}, javascript="code")


def test_auto_asks_about_submissions_and_can_check_boxes():
    permissions = Permissions(Scope())
    page = snapshot(Element(ref="e0", role="button", name="Invia", risk=True),
                    Element(ref="e1", role="checkbox", name="Option", checked=False))
    assert permissions.decide(action(Kind.CLICK, target={"element": "e0"}), page, "browser") == Decision.ASK
    assert permissions.decide(action(Kind.CHECK, target={"element": "e1"}), page, "browser") == Decision.ALLOW
    permissions.revoke()
    assert permissions.decide(action(Kind.CHECK, target={"element": "e1"}), page, "browser") == Decision.DENY


@pytest.mark.parametrize(("route", "operation"), [
    ("browser", action(Kind.CLICK, target={"element": "e0"}, risk="critical")),
    ("desktop", action(Kind.HOTKEY, keys=("command", "s"))),
    ("terminal", action(Kind.TEST)),
    ("terminal", action(Kind.TERMINAL, argv=("printf", "hello"))),
])
def test_full_access_skips_action_confirmations(route, operation):
    rules = (Rule("*", Decision.ASK),)
    permissions = Permissions(Scope(level=Level.FULL_ACCESS), rules)
    assert permissions.decide(operation, snapshot(), route) == Decision.ALLOW
    permissions.revoke()
    assert permissions.decide(operation, snapshot(), route) == Decision.DENY


def test_full_access_monitor_bounds(monkeypatch):
    target = {"id": 1, "display": 23, "x": -1000, "y": 20, "width": 1000, "height": 800}
    monkeypatch.setattr("openpilot.desktop.monitors", lambda: [target])
    assert not Desktop(None, 1).can_control
    desktop = Desktop(None, 1, full_access=True)
    desktop.display = desktop.display_target()["display"]
    desktop.bounds = desktop.display_bounds(target)
    assert desktop.can_control
    assert desktop.point((0, 1)) == (-1000, 819)
    with pytest.raises(PermissionError, match="outside"):
        desktop.active((0, 21))
    target["display"] = 24
    with pytest.raises(PermissionError, match="unavailable"):
        desktop.active()


def test_deny_precedes_allow_and_readonly_rejects_writes():
    page = snapshot()
    rules = (Rule("*", Decision.ALLOW), Rule(Kind.WRITE, Decision.DENY))
    write = action(Kind.WRITE, target={"path": "file"}, text="data")
    assert Permissions(Scope(level=Level.FULL_ACCESS), rules).decide(write, page, "workspace") == Decision.DENY
    assert Permissions(Scope(level=Level.READ_ONLY)).decide(write, page, "workspace") == Decision.DENY


def test_restrict_command_presets_and_out_of_scope_file_access(tmp_path: Path):
    with pytest.raises(PermissionError):
        command_for(action(Kind.TERMINAL, argv=["sh", "-c", "echo unauthorized"]), tmp_path)
    (tmp_path / ".env").write_text("protected")
    (tmp_path / "link").symlink_to("/tmp")
    workspace = Workspace(tmp_path)
    assert workspace.list() == ()
    for entry in ("../outside", "link/file", ".env"):
        with pytest.raises(PermissionError):
            workspace.read(entry)


def test_checkpoint_detects_concurrent_changes(tmp_path: Path):
    workspace = Workspace(tmp_path)
    workspace.write("notes.txt", b"new", None)
    workspace.write("notes.txt", b"user", b"new")
    with pytest.raises(RuntimeError, match="changed"):
        workspace.write("notes.txt", None, b"new")
    assert workspace.read("notes.txt") == b"user"


def test_terminal_control_and_credentials_redacted():
    assert safe_text("\x1b]52;c;YQ==\x07\x1b[31mAPI_KEY=secret") == "API_KEY=[redacted]"
