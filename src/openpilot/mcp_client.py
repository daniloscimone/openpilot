import asyncio
import json
import os
import signal
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .config import home
from .models import Model
from .privacy import safe_text
from .terminal import Terminal

PROTOCOL = "2025-11-25"
SUPPORTED = {PROTOCOL, "2025-06-18", "2025-03-26", "2024-11-05"}
MAX_FRAME = 128 * 1024


class ServerConfig(Model):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    executable: Path
    argv: tuple[str, ...] = Field(default=(), max_length=20)
    cwd: Path
    transport: Literal["stdio"] = "stdio"
    enabled: bool = False
    allow_tools: tuple[str, ...] = Field(default=(), max_length=30)

    @model_validator(mode="after")
    def paths(self):
        if (not self.executable.is_absolute() or not self.executable.is_file()
                or not os.access(self.executable, os.X_OK)):
            raise ValueError("Select an absolute executable path.")
        if not self.cwd.is_absolute() or not self.cwd.is_dir():
            raise ValueError("Select an absolute, existing working directory.")
        if any(len(arg) > 2048 or "\0" in arg for arg in self.argv):
            raise ValueError("Invalid MCP argument.")
        return self

    def normalized(self):
        return self.model_copy(update={
            "executable": self.executable.resolve(strict=True), "cwd": self.cwd.resolve(strict=True),
        })


class McpStore:
    @property
    def path(self):
        return home() / "mcp.json"

    def load(self) -> dict[str, ServerConfig]:
        if not self.path.exists():
            return {}
        return {item["name"]: ServerConfig.model_validate(item) for item in json.loads(self.path.read_bytes())}

    def save(self, items: dict[str, ServerConfig]):
        with tempfile.NamedTemporaryFile(dir=self.path.parent, mode="w", delete=False) as handle:
            path = Path(handle.name)
            json.dump([item.model_dump(mode="json") for item in items.values()], handle, indent=2)
        try:
            path.replace(self.path)
        finally:
            path.unlink(missing_ok=True)


class McpClient:
    def __init__(self, config: ServerConfig):
        self.config = config
        self.process: asyncio.subprocess.Process | None = None
        self.number = 0

    async def read(self) -> dict:
        if self.process is None or self.process.stdout is None:
            raise RuntimeError("MCP process is unavailable.")
        line = await self.process.stdout.readline()
        if not line or len(line) >= MAX_FRAME:
            raise RuntimeError("MCP server closed or exceeded the frame limit.")
        value = json.loads(line)
        if not isinstance(value, dict) or value.get("jsonrpc") != "2.0":
            raise ValueError("Invalid MCP response.")
        return value

    async def send(self, payload: dict) -> None:
        if self.process is None or self.process.stdin is None:
            raise RuntimeError("MCP process is unavailable.")
        frame = (json.dumps({"jsonrpc": "2.0", **payload}) + "\n").encode()
        if len(frame) >= MAX_FRAME:
            raise ValueError("MCP input exceeds the frame limit.")
        self.process.stdin.write(frame)
        await self.process.stdin.drain()

    async def request(self, method: str, params: dict) -> dict:
        self.number += 1
        ident = self.number
        async with asyncio.timeout(10):
            await self.send({"id": ident, "method": method, "params": params})
            for _ in range(40):
                value = await self.read()
                if value.get("id") == ident and "method" not in value:
                    if "error" in value:
                        raise RuntimeError(f"MCP server rejected {method}.")
                    result = value.get("result")
                    if not isinstance(result, dict):
                        raise ValueError("MCP result must be an object.")
                    return result
                if "method" in value and type(value.get("id")) in (int, str):
                    await self.send({"id": value["id"], "error": {
                        "code": -32601, "message": "Client callbacks are disabled.",
                    }})
        raise RuntimeError("MCP server sent too many unsolicited messages.")

    async def __aenter__(self):
        if not self.config.enabled:
            raise PermissionError("Enable the MCP server before connecting.")
        self.process = await asyncio.create_subprocess_exec(
            str(self.config.executable), *self.config.argv, cwd=self.config.cwd,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env={"PATH": os.defpath, "LANG": "en_US.UTF-8"}, limit=MAX_FRAME,
            start_new_session=(os.name == "posix"),
        )
        try:
            result = await self.request("initialize", {
                "protocolVersion": PROTOCOL, "capabilities": {},
                "clientInfo": {"name": "openpilot.", "version": "0.1.0"},
            })
            if result.get("protocolVersion") not in SUPPORTED:
                raise RuntimeError("Unsupported MCP version.")
            if "tools" not in result.get("capabilities", {}):
                raise RuntimeError("The server does not provide MCP tools.")
            await self.send({"method": "notifications/initialized"})
            return self
        except BaseException:
            await self.__aexit__(None, None, None)
            raise

    async def __aexit__(self, *_):
        process = self.process
        if process is None:
            return
        if process.stdin:
            process.stdin.close()
        Terminal._signal(process, signal.SIGTERM)
        try:
            await asyncio.wait_for(process.communicate(), 0.4)
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            pass
        finally:
            if process.returncode is None:
                Terminal._signal(process, signal.SIGKILL)
                await process.wait()
            self.process = None

    async def tools(self) -> list[dict]:
        result = await self.request("tools/list", {})
        return result.get("tools", [])[:40]

    async def call(self, name: str, arguments: dict) -> str:
        if name not in self.config.allow_tools:
            raise PermissionError("The tool is outside the configured MCP allowlist.")
        result = await self.request("tools/call", {"name": name, "arguments": arguments})
        return safe_text(json.dumps(result, ensure_ascii=False))
