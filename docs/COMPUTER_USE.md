# Computer use

Authorize an existing macOS window with `/windows <id>` or in the workspace view. The launcher needs Screen Recording and Accessibility permissions. Keep the selected window in front when the app requests focus. The agent stops physical input when the target loses focus.

Use `/browser <url>` for a dedicated Chromium profile. Its structured locators, screenshots, authorization and actions share the same agent loop. Use `/preview screen` to open a read-only snapshot of the authorized source. The window closes when the TUI exits.

The real desktop checks are listed in [Progress](PROGRESS.md). [Permissions](PERMISSIONS.md)
