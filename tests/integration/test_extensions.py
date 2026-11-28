import sys

import pytest

from openpilot.custom_commands import catalog, render
from openpilot.mcp_client import McpClient, ServerConfig

MCP_FIXTURE = """
import json
import sys

for line in sys.stdin:
    frame = json.loads(line)
    if 'id' not in frame:
        continue
    method = frame['method']
    results = {
        'initialize': {'protocolVersion': '2025-11-25', 'capabilities': {'tools': {}}},
        'tools/list': {'tools': [{'name': 'echo', 'inputSchema': {'type': 'object'}}]},
        'tools/call': {'content': [{'type': 'text', 'text': 'RESULT'}]},
    }
    print(json.dumps({'jsonrpc': '2.0', 'id': frame['id'], 'result': results[method]}), flush=True)
"""


async def test_mcp_handshake_and_tool_allowlist(tmp_path):
    server = tmp_path / "fixture.py"
    server.write_text(MCP_FIXTURE)
    config = ServerConfig(name="fixture", executable=sys.executable, argv=("-I", str(server)),
                          cwd=tmp_path, enabled=True, allow_tools=("echo",))
    async with McpClient(config) as client:
        assert (await client.tools())[0]["name"] == "echo"
        with pytest.raises(PermissionError):
            await client.call("other", {})
        assert "RESULT" in await client.call("echo", {})
    assert client.process is None


def test_custom_command_reads_reviewed_template(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path / "state"))
    folder = tmp_path / ".openpilot/commands"
    folder.mkdir(parents=True)
    (folder / "run-check.md").write_text(
        "---\ndescription: Check a file.\n---\nReview ${ARGUMENTS} and summarize."
    )
    assert catalog(tmp_path)["run-check"][0] == "Check a file."
    assert render(tmp_path, "run-check", "readme.md") == "Review readme.md and summarize."
