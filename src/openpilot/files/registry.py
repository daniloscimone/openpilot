import gzip
import importlib.util
import io
import json
import re
import warnings
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from defusedxml import ElementTree
from PIL import Image, ImageCms, ImageOps

from ..privacy import safe_text

INPUT_LIMIT = 16 * 1024 * 1024
OUTPUT_LIMIT = 15 * 1024 * 1024
MAX_PIXELS = 28_000_000
THUMBNAIL = (1440, 1440)
MAX_TEXT = 12000


@dataclass(frozen=True)
class Preview:
    mime: str
    detail: dict
    text: str = ""
    image: bytes | None = None


@dataclass(frozen=True)
class Handler:
    name: str
    extensions: tuple[str, ...]
    mime_types: tuple[str, ...]
    read: Callable[[str, bytes], Preview]
    previews: bool
    dependencies: tuple[str, ...] = ()
    conversion: tuple[str, ...] = ()

    def describe(self) -> dict:
        return {
            "name": self.name, "extensions": self.extensions, "mime_types": self.mime_types,
            "read": True, "metadata": True, "preview": self.previews,
            "dependencies": self.dependencies, "conversion": self.conversion,
            "write": "new raster output only" if self.conversion else False,
            "input_limit_bytes": INPUT_LIMIT, "platform": "Python wheels required",
        }


RASTER = {
    "PNG": "image/png", "JPEG": "image/jpeg", "BMP": "image/bmp", "TIFF": "image/tiff",
    "WEBP": "image/webp", "AVIF": "image/avif", "GIF": "image/gif", "ICO": "image/x-icon",
    "ICNS": "image/icns", "PSD": "image/vnd.adobe.photoshop", "HEIF": "image/heif",
}
RASTER_EXTENSIONS = (
    ".png", ".apng", ".jpg", ".jpeg", ".jfif", ".bmp", ".tif", ".tiff", ".webp", ".avif",
    ".gif", ".ico", ".icns", ".psd", ".heic", ".heif",
)
SVG_NS = "{http://www.w3.org/2000/svg}"
TEXT_EXTENSIONS = (".txt", ".md", ".rst", ".csv", ".tsv", ".html", ".htm", ".json", ".ipynb")


def normalize(image: Image.Image) -> bytes:
    image = ImageOps.exif_transpose(image)
    image.thumbnail(THUMBNAIL)
    mode = "RGBA" if image.has_transparency_data else "RGB"
    converted = image.convert(mode)
    profile = image.info.get("icc_profile")
    if isinstance(profile, bytes) and 0 < len(profile) <= 256_000:
        try:
            converted = ImageCms.profileToProfile(
                converted, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.createProfile("sRGB"), outputMode=mode,
            )
        except (ImageCms.PyCMSError, ValueError, OSError):
            pass
    output = io.BytesIO()
    converted.save(output, format="PNG")
    if output.tell() > 8 * 1024 * 1024:
        raise ValueError("The normalized preview exceeds the size limit.")
    return output.getvalue()


def raster(name: str, raw: bytes) -> Preview:
    from PIL import Image as PillowImage

    heif = len(raw) > 12 and raw[4:8] == b"ftyp" and (
        raw[8:12] in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}
        or Path(name).suffix.lower() in {".heic", ".heif"}
    )
    if heif:
        try:
            from pillow_heif import register_heif_opener
        except ImportError:
            raise ValueError("Install the media extra to decode HEIC and HEIF.") from None
        register_heif_opener()
    PillowImage.MAX_IMAGE_PIXELS = MAX_PIXELS
    with warnings.catch_warnings():
        warnings.simplefilter("error", PillowImage.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw), formats=[fmt for fmt in RASTER if fmt != "HEIF" or heif]) as image:
            if image.format not in RASTER or image.width * image.height > MAX_PIXELS:
                raise ValueError("Image format or dimensions exceed the allowed scope.")
            detail = {
                "format": image.format, "width": image.width, "height": image.height,
                "frames": int(getattr(image, "n_frames", 1)), "mode": image.mode,
                "color_profile": bool(image.info.get("icc_profile")), "preview_frame": 0,
            }
            image.seek(0)
            return Preview(RASTER[image.format], detail, image=normalize(image))


def bounded_gzip(raw: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as handle:
        plain = handle.read(INPUT_LIMIT + 1)
    if len(plain) > INPUT_LIMIT:
        raise ValueError("Compressed SVG exceeds the decoded size limit.")
    return plain


def svg(name: str, raw: bytes) -> Preview:
    if raw.startswith(b"\x1f\x8b"):
        raw = bounded_gzip(raw)
    root = ElementTree.fromstring(raw, forbid_dtd=True)
    if root.tag not in {"svg", SVG_NS + "svg"}:
        raise ValueError("The document is not a valid SVG.")
    for count, node in enumerate(root.iter()):
        if count >= 15000:
            raise ValueError("SVG contains too many elements.")
        if node.tag.split("}")[-1] in {"script", "style", "foreignObject"}:
            raise PermissionError("SVG scripts, stylesheets and foreign content are disabled.")
        for key, value in node.attrib.items():
            local = key.split("}")[-1].casefold()
            if local.startswith("on") or local == "href" and not value.startswith("#"):
                raise PermissionError("SVG event handlers and external resources are disabled.")
            if "@import" in value.lower() or any(
                not entry.strip(" \"'").startswith("#")
                for entry in re.findall(r"url\(([^)]*)\)", value, re.I)
            ):
                raise PermissionError("SVG external resources are disabled.")
    try:
        from resvg_py import svg_to_bytes
    except ImportError:
        raise ValueError("Install the media extra to render SVG.") from None
    rendered = svg_to_bytes(svg_string=raw.decode("utf-8-sig"), width=THUMBNAIL[0], height=THUMBNAIL[1], skip_system_fonts=True)
    with Image.open(io.BytesIO(rendered), formats=["PNG"]) as image:
        return Preview("image/svg+xml", {"format": "SVG", "width": image.width, "height": image.height},
                       image=normalize(image))


class VisibleHtml(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignored = 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript", "head"}:
            self.ignored += 1
        elif not self.ignored and tag in {"p", "li", "br", "section", "tr", "h1", "h2", "h3"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "template", "noscript", "head"} and self.ignored:
            self.ignored -= 1

    def handle_data(self, data):
        if not self.ignored:
            self.text.append(data)


def text_or_notebook(name: str, raw: bytes) -> Preview:
    if len(raw) > 1_500_000 or b"\x00" in raw[:4096]:
        raise ValueError("The file is not supported text or exceeds the text size limit.")
    body = raw.decode("utf-8-sig")
    suffix = Path(name).suffix.lower()
    if body.lstrip().lower().startswith(("<!doctype html", "<html")):
        parser = VisibleHtml()
        parser.feed(body)
        return Preview("text/html", {"format": "HTML"}, safe_text("".join(parser.text), MAX_TEXT))
    if suffix == ".ipynb":
        model = json.loads(body)
        if not isinstance(model, dict) or not isinstance(model.get("nbformat"), int) or not isinstance(model.get("cells"), list):
            raise ValueError("The document is not a Jupyter notebook.")
        cells = model["cells"]
        material = "\n".join(
            f"{cell.get('cell_type', 'cell')}: " + "".join(cell.get("source", []))
            for cell in cells[:40] if isinstance(cell, dict)
        )
        return Preview("application/x-ipynb+json", {"format": "Jupyter", "cells": len(cells)},
                       safe_text(material, MAX_TEXT))
    mime = {".md": "text/markdown", ".csv": "text/csv", ".tsv": "text/tab-separated-values"}.get(suffix, "text/plain")
    if suffix == ".csv" and "," not in body or suffix == ".tsv" and "\t" not in body:
        mime = "text/plain"
    return Preview(mime, {"format": mime, "lines": body.count("\n") + bool(body)}, safe_text(body, MAX_TEXT))


def pdf(name: str, raw: bytes) -> Preview:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("Install the media extra to read PDF files.") from None
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted:
        raise PermissionError("Encrypted PDFs require an unlocked copy.")
    count = len(reader.pages)
    value = "\n".join(f"[Page {index + 1}]\n{reader.pages[index].extract_text()[:4000]}"
                      for index in range(min(count, 12)))
    return Preview("application/pdf", {"format": "PDF", "pages": count, "pages_extracted": min(count, 12)},
                   safe_text(value, MAX_TEXT))


def archive(name: str, raw: bytes) -> Preview:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive_file:
        files = archive_file.infolist()
        if len(files) > 500 or sum(item.file_size for item in files) > 24 * 1024 * 1024:
            raise ValueError("The document archive exceeds processing limits.")
        seen = set()
        for item in files:
            candidate = Path(item.filename)
            if candidate.is_absolute() or ".." in candidate.parts or item.filename in seen:
                raise PermissionError("Unsafe archive entry.")
            seen.add(item.filename)
        names = set(archive_file.namelist())
        if any(item.endswith("vbaProject.bin") for item in names):
            raise PermissionError("Macro-enabled documents must be converted to a read-only format.")
        if "word/document.xml" in names and "[Content_Types].xml" in names:
            entries, mime = ["word/document.xml"], "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif any(re.fullmatch(r"ppt/slides/slide\d+\.xml", item) for item in names):
            entries = sorted((item for item in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", item)),
                             key=lambda item: int(re.search(r"(\d+)\.xml", item).group(1)))[:20]
            mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        elif "content.xml" in names and "mimetype" in names:
            mime = archive_file.read("mimetype").decode("ascii")
            if mime not in {"application/vnd.oasis.opendocument.text", "application/vnd.oasis.opendocument.spreadsheet",
                            "application/vnd.oasis.opendocument.presentation"}:
                raise ValueError("Unsupported OpenDocument type.")
            entries = ["content.xml"]
        else:
            raise ValueError("Unsupported archive or office document.")
        values = []
        for entry in entries:
            with archive_file.open(entry) as file:
                content = file.read(2_000_001)
            if len(content) > 2_000_000:
                raise ValueError("A document section exceeds the XML limit.")
            root = ElementTree.fromstring(content, forbid_dtd=True)
            values.append(" ".join(token.strip() for token in root.itertext() if token.strip())[:MAX_TEXT])
        return Preview(mime, {"format": mime, "sections": len(entries)}, safe_text("\n".join(values), MAX_TEXT))


class Registry:
    def __init__(self):
        self.handlers = {
            "raster": Handler("Raster images", RASTER_EXTENSIONS, tuple(RASTER.values()), raster, True,
                              ("Pillow", "pillow-heif for HEIC"), ("PNG", "JPEG", "WEBP")),
            "svg": Handler("SVG vector", (".svg", ".svgz"), ("image/svg+xml",), svg, True,
                           ("resvg-py", "defusedxml"), ("PNG", "JPEG", "WEBP")),
            "pdf": Handler("PDF text", (".pdf",), ("application/pdf",), pdf, False, ("pypdf",)),
            "archive": Handler("Office XML", (".docx", ".pptx", ".odt", ".odp", ".ods"), (), archive, False,
                               ("defusedxml",)),
            "text": Handler("Text and notebooks", TEXT_EXTENSIONS, ("text/plain", "text/html", "text/csv"),
                            text_or_notebook, False),
        }

    def identify(self, name: str, raw: bytes) -> Handler:
        suffix = Path(name).suffix.casefold()
        start = raw[:4096].lstrip(b"\xef\xbb\xbf \n\r\t").lower()
        if raw.startswith(b"%PDF-"):
            return self.handlers["pdf"]
        if raw.startswith(b"PK\x03\x04"):
            return self.handlers["archive"]
        if b"<svg" in start or suffix == ".svgz" and raw.startswith(b"\x1f\x8b"):
            return self.handlers["svg"]
        known_magic = (
            b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a",
            b"II*\0", b"MM\0*", b"BM", b"\0\0\x01\0", b"icns", b"8BPS",
        )
        if (raw.startswith(known_magic) or raw[4:8] == b"ftyp" or raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
                or suffix in RASTER_EXTENSIONS):
            return self.handlers["raster"]
        if start.startswith((b"<html", b"<!doctype html")) or suffix in TEXT_EXTENSIONS:
            return self.handlers["text"]
        raise ValueError("Unsupported file signature and extension.")

    def read(self, name: str, raw: bytes) -> Preview:
        if not raw or len(raw) > INPUT_LIMIT:
            raise ValueError("The file is empty or exceeds the 16 MiB limit.")
        return self.identify(name, raw).read(name, raw)

    def formats(self) -> dict:
        return {
            "handlers": [handler.describe() for handler in self.handlers.values()],
            "optional": {name: importlib.util.find_spec(name) is not None
                         for name in ("pillow_heif", "resvg_py", "pypdf")},
        }
