# Animations

Pilot Core follows model requests, tool dispatch, verification, user handoff and maintenance events. Waiting for approval and waiting for manual authentication use static glyphs. A successful task or an activated update plays a short completion transition. The client prints verified reports after validation and displays model timing while requests are in progress.

Use `/animations off`, `minimal`, `balanced` or `cinematic`. Timelines stop on completion or exit. The compact layout removes the glyph panel, and Off draws a static frame. `OPENPILOT_ASCII=1` selects the plain glyph fallback.

![OpenTUI drawing live Pilot Core frames](images/tui-activity.gif)
