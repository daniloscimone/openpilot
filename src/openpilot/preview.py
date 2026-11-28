"""Open one temporary, read-only preview window."""

import asyncio
import base64
import importlib.util
import json
import sys

MAX_PAYLOAD = 24 * 1024 * 1024


class PreviewWindow:
    def __init__(self):
        self.process: asyncio.subprocess.Process | None = None

    async def show(self, *, name: str, png: str | None = None, text: str = "") -> None:
        if importlib.util.find_spec("PySide6") is None:
            raise RuntimeError("Install the preview extra with pip install -e '.[preview]'.")
        payload = json.dumps({"name": name[:180], "png": png, "text": text[:16000]}).encode()
        if len(payload) > MAX_PAYLOAD:
            raise ValueError("The image is too large for the preview window.")
        await self.close()
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "openpilot.preview", stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        self.process = process
        assert process.stdin is not None and process.stdout is not None
        try:
            async with asyncio.timeout(8):
                process.stdin.write(payload)
                await process.stdin.drain()
                process.stdin.close()
                if await process.stdout.readline() != b"ready\n":
                    raise RuntimeError("The preview window could not open. Check your graphical session.")
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            await self.close()
            raise RuntimeError("The preview window could not open. Check your graphical session.") from None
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
                await asyncio.wait_for(process.wait(), 2)
            except TimeoutError:
                process.kill()
                await process.wait()


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
    from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit

    raw = sys.stdin.buffer.read(MAX_PAYLOAD + 1)
    if len(raw) > MAX_PAYLOAD:
        return 1
    payload = json.loads(raw)
    app = QApplication([sys.argv[0]])
    if payload["png"]:
        pixmap = QPixmap()
        if not pixmap.loadFromData(base64.b64decode(payload["png"], validate=True), "PNG"):
            return 1

        class Picture(QLabel):
            def resizeEvent(self, event):
                self.setPixmap(pixmap.scaled(
                    event.size(), Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))
                super().resizeEvent(event)

        widget = Picture()
        widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    else:
        widget = QPlainTextEdit()
        widget.setReadOnly(True)
        widget.setPlainText(payload["text"])
    widget.setWindowTitle(f"openpilot. · {payload['name']}")
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    QShortcut(QKeySequence("Escape"), widget).activated.connect(widget.close)
    widget.resize(850, 640)
    widget.show()
    print("ready", flush=True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
