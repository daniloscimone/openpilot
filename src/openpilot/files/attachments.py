import asyncio
import base64
import io
import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageChops, ImageStat

from ..privacy import safe_text
from ..workspace import Workspace, visible_path
from .registry import INPUT_LIMIT, OUTPUT_LIMIT, Preview


def read_attachment(path: Path, workspace: Path | None) -> bytes:
    if not path.name or not visible_path(path.name):
        raise PermissionError("That file is outside the attachment policy.")
    if not path.is_absolute():
        if workspace is None:
            raise PermissionError("Select a workspace or an absolute file path.")
        return Workspace(workspace).read(str(path), limit=INPUT_LIMIT)
    if not all(visible_path(part) for part in path.parts[1:]):
        raise PermissionError("That file is outside the attachment policy.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as handle:
        metadata = os.fstat(handle.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise PermissionError("Select a regular file with a single link.")
        raw = handle.read(INPUT_LIMIT + 1)
    return raw


async def decode(name: str, raw: bytes) -> Preview:
    if not raw or len(raw) > INPUT_LIMIT:
        raise ValueError("The file is empty or exceeds the 16 MiB limit.")
    args = ["--file-worker"] if getattr(sys, "frozen", False) else ["-m", "openpilot.files.worker"]
    worker = await asyncio.create_subprocess_exec(
        sys.executable, *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(11):
            output, _ = await worker.communicate(json.dumps(name).encode() + b"\n" + raw)
        if worker.returncode or len(output) > OUTPUT_LIMIT:
            raise RuntimeError("The file worker could not decode this file within its limits.")
    finally:
        if worker.returncode is None:
            worker.kill()
            await worker.wait()
    result = json.loads(output)
    if "error" in result:
        raise RuntimeError(result["error"])
    return Preview(result["mime"], result["detail"], result["text"],
                   base64.b64decode(result["image"]) if result["image"] else None)


@dataclass(frozen=True)
class Attachment:
    id: str
    name: str
    preview: Preview

    def metadata(self) -> dict:
        return {"id": self.id, "name": self.name, "mime": self.preview.mime, **self.preview.detail}

    def observation(self) -> dict:
        return {**self.metadata(), "text": self.preview.text[:5000]}


class Attachments:
    def __init__(self):
        self.items: dict[str, Attachment] = {}

    async def add(self, name: str, raw: bytes) -> dict:
        if len(self.items) >= 6:
            raise ValueError("Remove an attachment before adding another.")
        name = safe_text(Path(name).name, 160).replace("\n", " ")
        if not name:
            raise ValueError("Select a named attachment.")
        preview = await decode(name, raw)
        total = sum(len(item.preview.image or b"") for item in self.items.values())
        if total + len(preview.image or b"") > 18 * 1024 * 1024:
            raise ValueError("The session image budget has been reached.")
        item = Attachment(uuid4().hex[:10], name, preview)
        self.items[item.id] = item
        return item.metadata()

    def get(self, ident: str) -> Attachment:
        if found := self.items.get(ident):
            return found
        matches = [item for item in self.items.values() if item.name == ident.lstrip("@")]
        if len(matches) != 1:
            raise LookupError("Select an attachment by its ID.")
        return matches[0]

    def inspect(self, ident: str) -> dict:
        item = self.get(ident)
        image = item.preview.image
        return {**item.observation(), "png": base64.b64encode(image).decode() if image else None}

    def compare(self, left: str, right: str) -> dict:
        one, two = self.get(left), self.get(right)
        if not one.preview.image or not two.preview.image:
            raise ValueError("Select two image attachments.")
        with Image.open(io.BytesIO(one.preview.image)) as first, Image.open(io.BytesIO(two.preview.image)) as second:
            if first.size != second.size:
                return {"first_size": first.size, "second_size": second.size,
                        "identical": False, "mean_channel_difference": None}
            result = ImageChops.difference(first.convert("RGBA"), second.convert("RGBA"))
            averages = ImageStat.Stat(result).mean
            return {"size": first.size, "identical": not any(averages),
                    "mean_channel_difference": round(sum(averages) / (255 * 4), 6)}

    def convert(self, ident: str, format_name: str) -> bytes:
        item = self.get(ident)
        if not item.preview.image or format_name not in {"PNG", "WEBP", "JPEG"}:
            raise ValueError("Select an image and PNG, WEBP or JPEG.")
        with Image.open(io.BytesIO(item.preview.image)) as source:
            image = source
            if format_name == "JPEG":
                image = Image.new("RGB", source.size, "white")
                rgba = source.convert("RGBA")
                image.paste(rgba, mask=rgba.getchannel("A"))
            output = io.BytesIO()
            image.save(output, format=format_name)
            return output.getvalue()
