import asyncio
import json
import os
import sys

from openpilot.models import Scope
from openpilot.sessions import Sessions


async def test_real_ipc_pipe(tmp_path):
    worker = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "openpilot.ipc",
        env={**os.environ, "OPENPILOT_HOME": str(tmp_path)},
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    for ident, method, params in [
        (1, "system.hello", {}), (2, "scope.set", {"workspace": str(tmp_path)}),
        (3, "context.get", {}),
        (4, "scope.set", {"level": "full"}), (5, "scope.set", {"mode": "desktop"}),
        (6, "tools.list", {}), (7, "scope.revoke", {}),
    ]:
        worker.stdin.write((json.dumps({
            "version": 1, "jsonrpc": "2.0", "id": ident, "method": method, "params": params,
        }) + "\n").encode())
        await worker.stdin.drain()
        raw = await asyncio.wait_for(worker.stdout.readline(), 5)
        result = json.loads(raw)
        assert result["id"] == ident and "result" in result, result
        if ident == 3:
            assert "workspace" in result["result"]["sources"]
        if ident in (4, 5):
            assert result["result"]["scope"]["level"] == "full"
        if ident == 6:
            assert "terminal.execute" in result["result"]
            assert "request_confirmation" not in result["result"]
        if ident == 7:
            assert result["result"]["scope"]["level"] == "readonly"
    worker.stdin.close()
    assert await asyncio.wait_for(worker.wait(), 5) == 0


def test_fork_keeps_parent_and_checkpoint(tmp_path):
    db = Sessions(tmp_path / "history.sqlite")
    scope = Scope(workspace=tmp_path)
    base = db.create("Write notes", scope, "ollama", "test")
    db.event(base, "action.result", {"verified": True})
    db.checkpoint(base, "notes.txt", None, b"hello")
    child = db.fork(base, scope, "ollama", "alternate")
    assert db.get(child)["parent"] == base
    assert db.get(child)["objective"] == db.get(base)["objective"]
    assert db.events(child)[0]["parent"] == base
    revision = db.revision(base, False)
    assert revision["after"] == b"hello"
    db.mark_revision(revision["seq"], True)
    assert db.revision(base, True)["path"] == "notes.txt"
    db.close()
