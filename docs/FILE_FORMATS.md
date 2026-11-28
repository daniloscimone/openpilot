# File formats

| Formats | Current handler |
| --- | --- |
| PNG, JPEG, GIF, BMP, TIFF, WebP, AVIF, ICO, ICNS, PSD | Pillow decoder. Preview is a normalized PNG. Animated images show the first frame. PSD requires a readable composite. |
| HEIC, HEIF | Pillow with the optional HEIF decoder. The HEIC fixture is verified. |
| SVG, SVGZ | Bounded XML checks and resvg. Scripts, external references, style elements and foreign content are rejected. |
| PDF | Optional pypdf text extraction for the first 12 pages. Scans need a separate OCR workflow. |
| DOCX, PPTX, ODT, ODP, ODS | Bounded XML text extraction. Layout, embedded media and edits remain outside this handler. |
| TXT, Markdown, CSV, TSV, HTML, Jupyter | UTF-8 text or notebook source. HTML scripts and notebook outputs are excluded. |
| RAW camera files, scientific images, CAD, XLS and XLSX | Planned; use `/formats` to inspect the installed handlers. |

Detection uses signatures and parser checks. Images are limited to 16 MiB at input and 28 megapixels before normalization. The worker clamps output thumbnails to 1,440 pixels per side, removes original metadata from the preview, and keeps source files unchanged.
