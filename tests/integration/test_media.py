import io
import zipfile

import pytest
from PIL import Image

from openpilot.files.attachments import Attachments, decode
from openpilot.files.registry import Registry


def image_bytes(kind="PNG", color="red"):
    data = io.BytesIO()
    with Image.new("RGB", (32, 32), color) as image:
        image.save(data, format=kind)
    return data.getvalue()


async def test_attachment_file_magic_compare_and_convert():
    attachments = Attachments()
    a = await attachments.add("wrong-extension.jpg", image_bytes())
    b = await attachments.add("named.png", image_bytes())
    c = await attachments.add("different.png", image_bytes(color="blue"))
    assert a["mime"] == "image/png"
    assert attachments.compare(a["id"], b["id"])["identical"]
    assert not attachments.compare(a["id"], c["id"])["identical"]
    assert attachments.convert(a["id"], "JPEG").startswith(b"\xff\xd8")
    assert attachments.inspect(a["id"])["png"]


async def test_real_heic_decoding():
    heif = pytest.importorskip("pillow_heif")
    data = io.BytesIO()
    with Image.new("RGB", (40, 24), "green") as image:
        heif.from_pillow(image).save(data)
    preview = await decode("photo.heic", data.getvalue())
    assert preview.mime == "image/heif"
    assert preview.detail["width"] == 40
    assert preview.image.startswith(b"\x89PNG")


async def test_real_svg_and_ico():
    pytest.importorskip("resvg_py")
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="24"><path d="M0 0H30V20Z" fill="#aabbcc"/></svg>'
    preview = await decode("graphic.svg", svg)
    assert preview.mime == "image/svg+xml" and preview.image
    ico = await decode("app.ico", image_bytes("ICO"))
    assert ico.mime == "image/x-icon" and ico.image


async def test_rejects_corrupt_image_traversal_and_remote_svg():
    with pytest.raises(RuntimeError):
        await decode("broke.png", b"not an image")
    with pytest.raises(RuntimeError, match="external"):
        await decode("resource.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.org/a.png"/></svg>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as file:
        file.writestr("../outside", "no")
    with pytest.raises(RuntimeError, match="Unsafe archive"):
        await decode("doc.docx", data.getvalue())


def test_office_xml_reads_visible_text():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as file:
        file.writestr("[Content_Types].xml", "<Types/>")
        file.writestr("word/document.xml", "<document><p>Authorized sample</p></document>")
    result = Registry().read("sample.docx", data.getvalue())
    assert result.text == "Authorized sample"
