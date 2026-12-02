# Changelog

## 0.4.5 development preview

- Source installation now prepares missing Python 3.12 using a pinned, checksummed uv release on supported platforms, and downloads a verified private Bun 1.4.5 if a compatible Bun is unavailable. Reuse existing runtimes where possible.
- Register the real user-level `pilot` executable and configure user PATH by default. Launch from any directory; refuse to overwrite unrelated installations. A new terminal may be required to load PATH changes. `--no-command` keeps installation inside the checkout.
- Source `install` applies automatically; `--plan` stays read-only. Source uninstall removes its own command and environment while retaining user data and shared dependencies.
- Extend CI to exercise the private Bun download and the global command outside the checkout on macOS, Linux and Windows. Native desktop support still depends on platform capabilities and OS permissions.

## 0.4.4 development preview

- Add executable `install`, `start` and `uninstall` scripts for macOS and Linux, plus `.cmd` launchers for Windows. All use the same source installer and default to the full profile.
- Preview changes with `--plan`, approve with `--yes`, and select an installation profile with `--profile`. Start checks the ownership manifest, installation status and source version before launching. Uninstall preserves user data and other installations.
- Cover launcher dispatch and source installation in CI. Native Windows desktop control remains incomplete.

## 0.4.3 development preview

- Start distribution automatically on a version-changing push to main, after source verification. Verify the GHCR package before creating the release tag and publishing release assets.
- Recognize the GHCR missing-image response seen during 0.4.1 publication without ignoring unrelated pull errors.
- Add a managed installation bootstrap and prepare npm and Homebrew launcher source. Clean-system validation and external registry publication remain pending.

## 0.4.2 development preview

- Reuse an unambiguous visible native browser window for follow-up tasks under Full Access on macOS, with Screen Recording and Accessibility granted.
- Retain the selected native window after opening an app when it can be identified.
- Replace the large Pilot Core panel with a single-line monochrome activity indicator and a short completion transition. Keep the animation clock across layout redraws.
- Add window-selection and animation regression fixtures. Native input and authentication still require live Mac testing.

## 0.4.1 development preview

- This preview includes the native browser and application launcher, sign-in handoff, OpenTUI history and shortcuts, and managed installer updates from 0.4.0.
- Read the changelog and version files as UTF-8 so the version check runs under the Windows default encoding.
- Make model setup fixtures report a healthy Ollama endpoint without relying on a server on the CI runner.

## 0.4.0 development preview

### Added

- Launch installed browsers and applications by name. Save a browser preference, inspect native application metadata and select an existing macOS window. Keep Playwright Chromium available as a separate testing browser.
- Pause testing-browser tasks at recognized sign-in prompts and resume the original objective after manual authentication. Display real model and task states in Pilot Core.
- Recall sent requests with the arrow keys, restore the current draft and opt in to persistent input history. Add configurable shortcuts, session export, a manual POSIX shell and scoped workspace and SQLite tasks.
- Check official releases by channel and activate a checksummed release in an existing managed POSIX installation. Preview owned files before uninstalling and select the categories to clean.

### Fixed

- Accept documented aliases for `target` and drag destinations. Keep strict validation for ambiguous or unknown fields. Tell the planner which fields are required and change the Ollama output strategy after repeated failures.
- Diagnose an unavailable Ollama endpoint and start an authorized local runtime without duplicating an existing server on the same port.

### Distribution

- Synchronize versions from `VERSION`. Run the source checks before building tagged assets, verify the headless package after pulling it, and compare release downloads before publishing. Release artifacts share a recorded commit and checksums.
- Safari, Chrome and TextEdit launch were verified on macOS. Native interaction still needs a permissioned macOS session and Windows and Linux hardware checks. Standalone installers are pending. See `docs/PROGRESS.md` for checks and limitations.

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
