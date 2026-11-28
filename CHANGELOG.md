# Changelog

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
