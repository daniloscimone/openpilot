import asyncio
import base64
import os

import pytest

from openpilot.pty_terminal import ManualPty
from openpilot.skills import SkillCatalog


@pytest.mark.skipif(os.name != "posix", reason="PTY requires POSIX")
async def test_manual_terminal_uses_a_real_pty(tmp_path):
    captured = bytearray()
    found = asyncio.Event()

    def emit(event, data):
        if event == "pty.output":
            captured.extend(base64.b64decode(data["bytes"]))
            if b"-done-END" in captured and b"ACTUAL-done-END" in captured:
                found.set()

    terminal = ManualPty(emit)
    await terminal.open(tmp_path, "bash")
    try:
        terminal.resize(80, 24)
        terminal.write(base64.b64encode(b"printf 'ACTUAL-%s-END\\n' done\n").decode())
        await asyncio.wait_for(found.wait(), 5)
        assert b"\x1b]" not in captured
    finally:
        await terminal.close()
    assert not terminal.active


def test_skill_provenance_and_local_install(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path / "state"))
    source = tmp_path / "source"
    source.mkdir()
    (source / "SKILL.md").write_text("---\nname: editorial-check\ndescription: Review written text.\n---\n"
                                      "State facts. Do not invent actions.\n")
    (source / "script.py").write_text("raise AssertionError('must never run')\n")
    catalog = SkillCatalog(None)
    assert catalog.list()["no-ai-slop"].origin == "bundled"
    preview = catalog.install(source, None)
    assert preview["contains_scripts"]
    assert "editorial-check" not in catalog.list()
    with pytest.raises(PermissionError):
        catalog.install(source, "wrong")
    catalog.install(source, "editorial-check")
    assert catalog.list()["editorial-check"].instructions.startswith("State facts.")
