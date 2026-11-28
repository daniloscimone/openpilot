import asyncio
import hashlib
import os
import platform
import shutil
import tarfile
import tempfile
from collections.abc import Callable
from pathlib import Path

import httpx

VERSION = "0.40.19"
ARCHIVE_URL = f"https://github.com/ollama/ollama/releases/download/v{VERSION}/ollama-darwin.tgz"
ARCHIVE_SHA256 = "c335802128e9ac33fc0599fa9da661c3d44fbe0dc0176bb6a2f4134386205942"
ARCHIVE_BYTES = 189_225_505
SYSTEM_ENDPOINT = "http://127.0.0.1:11434"
MANAGED_ENDPOINT = "http://127.0.0.1:11435"


def install_supported() -> bool:
    major = platform.mac_ver()[0].split(".", 1)[0]
    return platform.machine() in {"arm64", "x86_64"} and major.isdigit() and int(major) >= 14


def unpack(archive: Path, destination: Path) -> None:
    with archive.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise RuntimeError("Ollama archive checksum verification failed.")
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(destination, filter="data")
    binary = destination / "ollama"
    if not binary.is_file() or binary.is_symlink() or not os.access(binary, os.X_OK):
        raise RuntimeError("The Ollama archive did not contain an executable.")


class OllamaRuntime:
    def __init__(self, root: Path, emit: Callable[[str, dict], None]):
        self.root = root
        self.installation = root / "runtimes" / "ollama" / VERSION
        self.emit = emit
        self.process: asyncio.subprocess.Process | None = None

    def executable(self) -> Path | None:
        candidates = [self.installation / "ollama"]
        system = shutil.which("ollama")
        if system:
            candidates.append(Path(system))
        for directory in (Path("/Applications"), Path.home() / "Applications"):
            candidates.append(directory / "Ollama.app/Contents/Resources/ollama")
        return next((path.resolve() for path in candidates
                     if path.is_file() and os.access(path, os.X_OK)), None)

    @staticmethod
    async def probe(endpoint: str) -> str | None:
        async with httpx.AsyncClient(timeout=0.75, trust_env=False) as client:
            try:
                response = await client.get(endpoint + "/api/version")
                if response.is_success:
                    data = response.json()
                    if isinstance(data, dict) and isinstance(data.get("version"), str):
                        return data["version"]
            except (httpx.RequestError, ValueError):
                pass
        return None

    def plan(self) -> dict:
        if not install_supported():
            raise RuntimeError("Automatic Ollama installation requires macOS 14 or later. You can use an existing local server.")
        return {"version": VERSION, "bytes": ARCHIVE_BYTES, "url": ARCHIVE_URL,
                "destination": str(self.installation)}

    async def status(self) -> dict:
        external, managed = await asyncio.gather(self.probe(SYSTEM_ENDPOINT), self.probe(MANAGED_ENDPOINT))
        return {"external": external, "managed": managed, "binary": self.executable() is not None,
                "can_install": install_supported()}

    async def install(self, version: str) -> None:
        self.plan()
        if version != VERSION:
            raise PermissionError("Confirm the Ollama release shown in the installer.")
        if (self.installation / "ollama").is_file():
            await self.ensure()
            return
        directory = self.installation.parent
        directory.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(directory).free < 4 * ARCHIVE_BYTES:
            raise RuntimeError("Free at least 760 MB before installing Ollama.")

        with tempfile.TemporaryDirectory(prefix="install-", dir=directory) as temporary:
            staging = Path(temporary)
            archive = staging / "ollama.tgz"
            total = 0
            async with httpx.AsyncClient(timeout=30, trust_env=False, follow_redirects=True) as client:
                async with client.stream("GET", ARCHIVE_URL) as response:
                    response.raise_for_status()
                    with archive.open("wb") as file:
                        async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):
                            total += len(chunk)
                            if total > ARCHIVE_BYTES:
                                raise RuntimeError("The Ollama archive exceeded the expected size.")
                            file.write(chunk)
                            self.emit("local.progress", {"received": total, "total": ARCHIVE_BYTES})
            if total != ARCHIVE_BYTES:
                raise RuntimeError("The Ollama archive download was incomplete.")
            payload = staging / "runtime"
            payload.mkdir()
            await asyncio.to_thread(unpack, archive, payload)
            try:
                payload.rename(self.installation)
            except OSError:
                if not (self.installation / "ollama").is_file():
                    raise
        await self.ensure()

    async def ensure(self) -> None:
        if await self.probe(MANAGED_ENDPOINT):
            return
        binary = self.executable()
        if binary is None:
            raise RuntimeError("Install Ollama through the local setup first.")
        models = self.root / "ollama-models"
        models.mkdir(parents=True, exist_ok=True)
        env = {key: value for key, value in os.environ.items() if not key.startswith("OLLAMA_")}
        env.update(OLLAMA_HOST="127.0.0.1:11435", OLLAMA_MODELS=str(models), OLLAMA_NO_CLOUD="1")
        self.process = await asyncio.create_subprocess_exec(
            str(binary), "serve", env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(20):
                while self.process.returncode is None:
                    if await self.probe(MANAGED_ENDPOINT):
                        return
                    await asyncio.sleep(0.2)
            raise RuntimeError("Ollama exited before the local server was ready.")
        except TimeoutError:
            await self.close()
            raise RuntimeError("Ollama did not start on the local setup port.") from None
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        process, self.process = self.process, None
        if process and process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), 4)
            except TimeoutError:
                process.kill()
                await process.wait()
