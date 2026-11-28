# Computer use

Authorize an existing macOS window with `/windows <id>` or in the workspace view. The launcher needs Screen Recording and Accessibility permissions. Keep the selected window in front when the app requests focus. The agent stops physical input when the target loses focus.

Use `/browser <url>` for a dedicated Chromium profile. Its structured locators, screenshots, authorization and actions share the same agent loop. Use `/preview screen` to open a read-only snapshot of the authorized source. The window closes when the TUI exits.

In the browser window, navigate and sign in manually. Back in the TUI, run `/browser tabs` and select the tab by number. Opening or selecting a site activates Browser mode. An agent task can interact with the authorized site and asks before final submissions. To hand over a tab at another site, stop the current task and select the new tab. WebSockets and automated downloads are disabled in the dedicated profile.

The browser stores cookies and local site data under the openpilot. data directory in `browser-profile`. The profile is separate from your usual browser. A failed page load leaves Chromium available for manual navigation. Use `/browser close` to close Chromium or `/exit` to quit openpilot. `Ctrl+C` stops the current task.

The real desktop checks are listed in [Progress](PROGRESS.md). [Permissions](PERMISSIONS.md)
