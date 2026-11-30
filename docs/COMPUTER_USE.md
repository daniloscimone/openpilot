# Computer use

Send `Apri Safari e visita GitHub`, `Apri TextEdit` or a web address from the TUI. A direct app or URL launch works before model setup. Use `/apps` for installed application names and `/app inspect NAME` for the process and window information the platform exposes.

On macOS, a Full Access session can select a uniquely identified native browser window for a follow-up task when both OS permissions are granted. A newly opened application can also retain an unambiguous window. Use `/windows` to list visible windows, `/windows use ID` to authorize one, and `/windows inspect ID` to see accessible controls. `/windows focus ID` raises the selected window. `/windows move ID X Y WIDTH HEIGHT` requests size and position changes. `/app quit NAME` asks you to confirm the reported PID before requesting a normal quit. Native input checks window ownership and focus before dispatch.

The `computer` extra supplies the macOS bindings. Screen Recording and Accessibility are granted in macOS System Settings. **Ctrl+D** selects the main display. The capture buffers stay in memory. **Ctrl+C** or **Cmd+Option+Shift+Esc** stops an active macOS task. The screen adapter uses Quartz and Accessibility. ScreenCaptureKit and native Windows and Linux input are pending.

## Authentication

Testing Chromium checks for visible password fields, one-time codes, passkey controls and common sign-in or challenge pages before sending observations to a model. When the task pauses, complete authentication in the browser and use `/resume` on the original site. During the pause, the worker waits without taking screenshots or sending page observations. Use `/handoff` to pause manually when you see an authentication prompt the worker has missed.

Native macOS capture pauses when its Accessibility inspection finds a secure field. Browser sign-in detection depends on the surfaces and controls an app exposes. Keep account login and credential entry under your control. [Browser backends](BROWSERS.md)

## Permissions and models

`/permissions readonly`, `ask` and `auto` apply to the current session. `/permissions full` requires typing `FULL ACCESS`. The launcher keeps its OS user privileges. Sensitive browser controls and native window mutations can require confirmation. Approvals expire if the target or relevant context changes.

Use `/terminal` for a manual POSIX shell in a directory you explicitly select. Its output stays outside model context. Select a local model with **Ctrl+O** and `/router local-only` to keep inference on the computer. Selecting a remote model authorizes observations for that provider, endpoint and model. API keys stay in the OS keyring. [Commands](COMMANDS.md) · [Test results](PROGRESS.md)

## Action format

The computer planner emits per-tool JSON with flat fields such as `element`, `point`, `url` or `drop_element`. At that boundary, a single non-conflicting `target.element`, `target.point` or `target.url` maps to the corresponding flat field. `destination.element` and `destination.point` map to `drop_element` and `drop_point` for drag. Unknown fields, conflicting target forms and unobserved element references fail validation. Review receives the validated runtime `Action` and returns a decision and issue. The executor checks scope, authorization and fresh context before dispatch.
