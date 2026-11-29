# Changelog

## 0.3.0 development preview

- Select the browser or screen automatically and initialize it before planning. Open bare domains and reuse the current page. Verify public sign-in destinations and hand authentication back to the user.
- Track browser documents and controls through DOM changes. Re-observe after a recoverable failure and record uncertain effects before retry or resume.
- Review material actions before execution and verify visible results afterward. Show live model activity, action outcomes, recoveries and a local trace in OpenTUI.
- Discover installed Ollama models, estimate hardware fit and test compatibility. Stream Ollama replies with separate waiting and idle deadlines and recover from incompatible output formats.
- Verify Python, OpenTUI, both launchers and the tag during release. Support atomic activation of verified release assets in an existing managed POSIX installation.

## 0.2.1 development preview

- Reduce browser prompts to the visible content and relevant controls. Vision models request a screenshot when they need one, and openpilot. resizes that image before sending it.
- Give local Ollama tasks up to 120 seconds per request when using the default timeout. Remember when Ollama rejects structured output and use a short JSON prompt for the rest of the task.
- Recognize Chrome in browser requests and reuse the open NetAcad page when a task names the site.

## 0.2.0 development preview

- Focused openpilot. on browser and macOS screen control. Sending a task starts it on the chosen surface without an in-app approval step.
- Rebuilt the terminal interface around the task field and the Local or API model picker. Press Enter for Chromium, Ctrl+D for the screen and Ctrl+C to stop.
- Added a virtual pointer for Playwright and macOS, and connected site opening and follow-up actions in a single request. “Open NetAcad” opens Cisco Networking Academy.
- Removed the workspace, shell, database and scope commands from the user-facing CLI and JSON-RPC worker.
- Expanded the English and Italian quick-start guides with model setup, keyboard shortcuts, the practice quiz and a way to identify an older local launcher.
- GitHub release notes use the version’s changelog entry. The Linux CLI package checks startup with `pilot doctor`.

## 0.1.4 development preview

- `/permissions full` activates Full Access for the session. The agent runs supported desktop and browser actions and terminal commands without per-action confirmation.
- Terminal commands in Full Access run with the current OS user's permissions. Desktop mode can control a monitor when macOS grants Screen Recording and Accessibility.

## 0.1.3 development preview

- Allowed the secret-scanning workflow to read pull request commits in private repositories.

## 0.1.2 development preview

- Added Groq and xAI (Grok), with API configuration aliases for ChatGPT, Claude and Gemini.
- Opened Chromium through Playwright from plain-text requests such as `Apri il browser` and `Visita example.org`. These requests work without a model.
- Kept status and Stop available during browser startup. Bounded browser shutdown and provider requests, and made stalled or disconnected terminal requests return errors.
- Included published prereleases in the update check.

## 0.1.1 development preview

- Added a reusable browser profile. Open a site, sign in manually, then select the tab with `/browser tabs`.
- Kept the browser open after a failed navigation. `Ctrl+C` stops an active task and `/exit` closes the terminal interface.
- Fixed Chromium shutdown during pending requests and added a JSON compatibility path for local Ollama models that lack enforced structured output.
- Added `pilot` as a CLI alias. Tags publish a release wheel and a separately tested headless container.

## 0.1.0 development preview

- Added the Python agent, validated actions and local IPC for OpenTUI.
- Added a scoped Playwright browser, macOS controller, workspace files, process streaming and a manual POSIX terminal.
- Added provider adapters, session history, file checkpoints and the 20-question practice fixture.
- Added `openpilot local` and `/local` for guided Ollama installation and model selection.
- Replaced the standalone GUI with read-only windows for authorized screen and attachment previews.
- Vendored No AI Slop and added the project writing and security guides.
