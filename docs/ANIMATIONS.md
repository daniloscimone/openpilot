# Animations

Pilot Core follows model requests, tool dispatch, verification, user handoff and maintenance events. Waiting for approval and waiting for manual authentication use static glyphs. A successful task or an activated update plays a short completion transition. The client prints verified reports after validation and displays model timing while requests are in progress.

Use `/animations off`, `minimal`, `balanced` or `cinematic`. Timelines stop on completion or exit. Pilot Core uses a seven-cell, single-line monochrome indicator. Active loops do not represent percentages. The compact layout removes the indicator, and Off draws a static frame. `OPENPILOT_ASCII=1` selects the plain glyph fallback.

![Earlier OpenTUI preview before the compact indicator](images/tui-activity.gif)
