# Multimodal attachments

Use `/attach <path>` in OpenTUI. The desktop Allegati tab accepts file selection, file drops and images from the clipboard. Add up to six files per session. Use `/images` to see IDs, `/preview <id>` to open a thumbnail or extracted text, and `/detach <id>` to remove a file.

Before asking about pixels, configure a vision model and pass a synthetic color probe with `/model test vision` or `/vision <profile>`. The planner analyzes normalized visuals through that model, then feeds the observations into the reasoning task. It uses authorized loopback models without cloud transfer. For cloud vision, explicitly grant cloud context after attaching the files.

`/ocr <id>` uses Apple Vision on macOS. `/compare <first-id> <second-id>` compares normalized pixels, and `/convert <id> <new path>` saves a separate PNG, JPEG or WebP in the authorized workspace after confirmation. The conversion keeps the source bytes intact. [Format matrix](FILE_FORMATS.md)
