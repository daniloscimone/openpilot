# Computer use

Authorize an existing macOS window with `/windows <id>` or in the workspace view. The launcher needs Screen Recording and Accessibility permissions. Keep the selected window in front when the app requests focus. The agent stops physical input when the target loses focus.

Use `/browser <url>` for a dedicated Chromium profile. Its structured locators, screenshots, authorization and actions share the same agent loop. Use `/preview screen` to open a read-only snapshot of the authorized source. The window closes when the TUI exits.

In the browser window, navigate and sign in manually. Back in the TUI, run `/browser tabs` and select the tab by number. Opening or selecting a site activates Browser mode. An agent task can interact with the authorized site and asks before final submissions. To hand over a tab at another site, stop the current task and select the new tab. WebSockets and automated downloads are disabled in the dedicated profile.

Type `Apri il browser` to bring up Chromium or `Apri il browser e vai su example.org` to open a specific site. Both work before you configure an AI provider. A request such as `Visita example.org e poi riassumi la pagina` opens the site before handing the remaining instruction to the configured model. Cloud context still needs approval for the site. In Hybrid mode, web actions use Playwright and actions for an authorized desktop window use the macOS controller.

The browser stores cookies and local site data under the openpilot. data directory in `browser-profile`. The profile is separate from your usual browser. A failed page load leaves Chromium available for manual navigation. Use `/browser close` to close Chromium or `/exit` to quit openpilot. `Ctrl+C` stops the current task or cancels browser startup.

The real desktop checks are listed in [Progress](PROGRESS.md). [Permissions](PERMISSIONS.md)
