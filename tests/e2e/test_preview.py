import io

import pytest
from PIL import Image

from openpilot.preview import PreviewWindow
from openpilot.service import Service

pytestmark = pytest.mark.preview


async def test_preview_opens_on_request_and_closes_with_worker(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = Service(lambda *_: None)
    try:
        assert service.preview.process is None
        image = io.BytesIO()
        Image.new("RGB", (16, 16), (10, 20, 30)).save(image, "PNG")
        attachment = await service.attachments.add("sample.png", image.getvalue())
        assert await service.call("preview.open", {"id": attachment["id"]}) == {"opened": True}
        first = service.preview.process
        assert first is not None and first.returncode is None
        await service.preview.show(name="Notes", text="Read-only notes.")
        second = service.preview.process
        assert first.returncode is not None
        assert second is not None and second.returncode is None
    finally:
        await service.close()
    assert second.returncode is not None


async def test_preview_rejects_invalid_image(monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    preview = PreviewWindow()
    try:
        with pytest.raises(RuntimeError, match="could not open"):
            await preview.show(name="Invalid image", png="Zm9v")
        assert preview.process is None
    finally:
        await preview.close()
