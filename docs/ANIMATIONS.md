# Animations

Pilot Core follows `agent.visual` notifications. Tool execution can report typing, navigation or terminal activity as a visual substate. Explicit approval suspends geometric animation and keeps the action details readable.

OpenTUI uses renderer-bound timelines and a terminal-native glyph grid. Choose Minimal, Balanced, Cinematic or Off. Use `/motion reduce` to disable continuous motion and `OPENPILOT_ASCII=1` for the terminal's plain glyph fallback.
