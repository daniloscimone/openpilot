import importlib.util
import json
import sys
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "source_launcher", Path(__file__).resolve().parents[2] / "scripts/source_launcher.py",
)
launcher = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
try:
    SPEC.loader.exec_module(launcher)
finally:
    sys.path.pop(0)


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / "source with spaces"
    root.mkdir()
    (root / "VERSION").write_text("0.4.5\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "ROOT", root)
    return root


def test_install_and_uninstall_dispatch(checkout, monkeypatch):
    calls = []

    def call(command, **kwargs):
        calls.append((command, kwargs))
        return 0

    monkeypatch.setattr(launcher.subprocess, "call", call)
    monkeypatch.setattr(launcher.pilot_command, "check", lambda *_: None)
    monkeypatch.setattr(launcher.pilot_command, "register", lambda *_: None)
    monkeypatch.setattr(launcher.pilot_command, "remove", lambda *_: None)
    assert launcher.main(["install", "--plan"]) == 0
    assert calls[-1][0][2:] == ["--profile", "full", "--plan-only"]
    assert calls[-1][1]["cwd"] == checkout
    assert launcher.main(["install", "--profile", "native", "--yes"]) == 0
    assert calls[-1][0][2:] == ["--profile", "native", "--apply", "--confirm", "INSTALL"]
    assert launcher.main(["install", "--no-command"]) == 0
    assert calls[-1][0][2:] == ["--profile", "full", "--apply", "--confirm", "INSTALL"]
    assert launcher.main(["uninstall", "--yes"]) == 0
    assert calls[-1][0][2:] == ["--profile", "full", "--remove", "--confirm", "REMOVE full"]
    assert launcher.main(["uninstall", "--plan"]) == 0
    assert calls[-1][0][2:] == ["--profile", "full", "--plan-only"]


def test_start_rejects_missing_or_stale_environment(checkout):
    assert launcher.main(["start"]) == 1
    target = checkout / ".venv-openpilot-full"
    python = target / ("Scripts/python.exe" if launcher.os.name == "nt" else "bin/python")
    python.parent.mkdir(parents=True)
    python.touch()
    record = target / "openpilot-install.json"
    record.write_text(json.dumps({
        "root": str(checkout), "profile": "full", "status": "ready", "version": "0.4.4",
    }), encoding="utf-8")
    assert launcher.main(["start", "--version"]) == 1


def test_start_uses_checkout_runtime(checkout, monkeypatch):
    target = checkout / ".venv-openpilot-full"
    python = target / ("Scripts/python.exe" if launcher.os.name == "nt" else "bin/python")
    python.parent.mkdir(parents=True)
    python.touch()
    (target / "openpilot-install.json").write_text(json.dumps({
        "root": str(checkout), "profile": "full", "status": "ready", "version": "0.4.5",
    }), encoding="utf-8")
    calls = []

    def execute(path, command, env):
        calls.append((path, command, env))
        return 0

    def call(command, **kwargs):
        return execute(python, command, kwargs["env"])

    monkeypatch.setattr(launcher.os, "execve", execute)
    monkeypatch.setattr(launcher.subprocess, "call", call)
    launcher.main(["start", "--version"])
    assert calls[0][0] == python
    assert calls[0][1] == [str(python), "-m", "openpilot.cli", "--version"]
    assert calls[0][2]["OPENPILOT_TUI"] == str(checkout / "apps/tui/src/index.ts")



def test_private_bun_path_is_forwarded(checkout, monkeypatch):
    target = checkout / ".venv-openpilot-full"
    python = target / ("Scripts/python.exe" if launcher.os.name == "nt" else "bin/python")
    python.parent.mkdir(parents=True)
    python.touch()
    (target / "openpilot-install.json").write_text(json.dumps({
        "root": str(checkout), "profile": "full", "status": "ready", "version": "0.4.5",
    }), encoding="utf-8")
    calls = []
    monkeypatch.setattr(launcher.os, "execve", lambda p, a, e: calls.append(e))
    monkeypatch.setattr(launcher.subprocess, "call", lambda a, **kw: calls.append(kw["env"]) or 0)
    launcher.main(["start"])
    assert calls[0]["PATH"].split(launcher.os.pathsep)[0] == str(python.parent)
