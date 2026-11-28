# openpilot.

<img src="assets/branding/github-banner.svg" alt="openpilot. Your computer. Your agent." width="880">

**Your computer. Your agent.**

![Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-29434e) ![Python 3.12](https://img.shields.io/badge/Python-3.12-29434e) ![OpenTUI](https://img.shields.io/badge/TUI-OpenTUI-146657)

openpilot. is an open-source, context-aware computer-use agent. Give it a goal and an authorized browser, macOS window or coding workspace. It observes the target, selects a tool, validates each action and checks the result. The OpenTUI terminal interface and PySide6 desktop frontend use the same Python worker.

[Italiano](README.it.md) · [Install](#install) · [Quick start](#quick-start) · [Architecture](#architecture) · [Permissions](#permissions-and-privacy) · [Development](#development)

![OpenTUI home at 114 columns](docs/images/tui.png)

[PySide6 workspace screenshot](docs/images/desktop.png)

The app is open source and keeps its data local by default. It runs without an account or subscription. Optional cloud providers use your own API key and bill you directly.

## Status

This is a development preview. The end-to-end test fills and submits a 20-question local quiz in Chromium using answers from the test suite. See [Progress](docs/PROGRESS.md) for live-provider, physical desktop and release checks.

| Mode | Current scope |
| --- | --- |
| Hybrid | Route between authorized browser, macOS window and workspace tools. |
| Browser | Inspect visible controls, fill inputs, navigate and drag between named targets in dedicated Chromium. |
| Desktop | Capture a selected macOS window or display, recognize text and send mouse and keyboard input to the authorized window. |
| Coding | Inspect and edit scoped files, run registered Git and test commands, and review diffs. |

The TUI includes a command palette, context panel, activity feed, session controls and a process panel. It can also open a separate user-controlled POSIX shell. The desktop frontend covers goal entry, model configuration, preview, approvals and history.

## Local engines

- **Files and vision** · Attach an image or document, inspect a preview, compare pixels and send normalized images to a verified vision model. [Formats](docs/FILE_FORMATS.md)
- **Databases** · Open a local SQLite file or temporary playground, inspect the schema, run bounded read-only queries and explain their plans. [Database guide](docs/DATABASES.md)
- **Models** · Keep named local and BYOK profiles. Choose a routing policy and assign reasoning, vision and verification roles. [Model router](docs/MODEL_ROUTER.md)
- **Interfaces** · Pilot Core follows the worker's real states. The dashboard shows recorded sessions and usage. Both interfaces offer reduced motion. [Frontend architecture](docs/UI_ARCHITECTURE.md)

## Install

Use Python 3.12, Bun 1.4.5 and Node 22.12+ for the desktop web build. The source installer can prepare the private environment. [Installer profiles](docs/INSTALLATION.md) Physical desktop control targets macOS. The headless browser and coding paths can also run on Linux. See [installation notes](docs/INSTALL.md).

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,desktop,desktop-web,media]'
bun install --cwd apps/tui --frozen-lockfile
bun install --cwd apps/desktop --frozen-lockfile
bun run --cwd apps/desktop build
python -m playwright install chromium
openpilot doctor
openpilot
```

## Quick start

Start your Ollama installation and choose an installed model.

```sh
openpilot models
openpilot config --provider ollama --model YOUR_MODEL --test
```

For a cloud provider, use `/provider <provider> <model>` in the TUI or add `--key` to `openpilot config`. The key goes to the OS keyring. Use `/permissions cloud` to authorize context sharing for the current scope. The CLI equivalent is `--allow-cloud-context`.

Start the quiz in a second terminal.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
openpilot run --mode browser --browser-url http://127.0.0.1:8000 \
  "Compila il quiz di esercitazione e prepara il riepilogo prima dell’invio."
```

In OpenTUI, use `/browser http://127.0.0.1:8000`, then press `Ctrl+Enter` to send the goal. Use `Ctrl+P` for the palette. To let a verified multimodal model read the image and chart, run `/model test vision` first.

```sh
openpilot run --mode coding --workspace "$PWD/examples/coding_workspace" \
  "Controlla il calcolo dell’IVA ed esegui i test."
```

Run `openpilot desktop` for the graphical frontend. Use `/resume`, `/fork`, `/compact` and file checkpoints to continue work in the TUI. [Commands](docs/COMMANDS.md) · [Sessions](docs/SESSIONS.md) · [Terminal](docs/TERMINAL.md)

## Models

Adapters use HTTP APIs for Ollama, OpenAI, Anthropic, Gemini, OpenRouter and OpenAI-compatible endpoints. The desktop frontend and CLI can configure separate reasoning and vision models. The vision probe sends a synthetic image and checks the returned color. [Model configuration](docs/CONFIGURATION.md)

## Architecture

```mermaid
flowchart LR
  TUI[OpenTUI] -->|Local JSON-RPC| Core[Python service]
  GUI[PySide6] -->|Local JSON-RPC| Core
  CLI[CLI] --> Core
  Core --> Context[Context capture]
  Context --> Planner[Planner and AI providers]
  Planner --> Gate[Validation and permissions]
  Gate --> Router[Tool router]
  Router --> Browser[Playwright]
  Router --> Desktop[macOS desktop]
  Router --> Files[Workspace and terminal]
  Router --> Verify[Verification]
  Verify --> Context
  Verify --> Sessions[(Local sessions)]
```

The context engine collects visible browser controls, macOS captures and OCR, and bounded workspace and terminal data. The worker checks the expected result after each action. Task completion also requires fresh evidence and a model assessment of the whole objective. [Architecture](docs/ARCHITECTURE.md)

## Permissions and privacy

OpenPilot starts without an authorized target. Full Access needs typed confirmation and lasts for the session. Final submissions and opaque desktop actions go through the approval dialog. Press `Ctrl+C` in the TUI, use Stop in the desktop app, or use `Cmd+Option+Shift+Esc` on macOS to interrupt the agent. [Permission behavior and limits](docs/PERMISSIONS.md)

The worker stores preferences and history locally and keeps screenshots transient. The app has no telemetry. After approval, terminal tests execute workspace code as the current OS user. The file-tool boundary does not sandbox subprocesses. [Security](docs/SECURITY.md)

## Development

`src/openpilot` contains the worker and desktop frontend. `apps/tui` contains the OpenTUI client. `packages/protocol` describes local IPC. `examples` holds the demo fixtures.

```sh
python -m pip install -e '.[browser,desktop,dev]'
ruff check src tests
pytest
bun run --cwd apps/tui lint
bun run --cwd apps/tui check
bun test --cwd apps/tui
```

The TUI supports user-confirmed [MCP tools over stdio](docs/MCP.md). Plugin loading and custom agent delegation are on the [roadmap](docs/ROADMAP.md). Check the [test record](docs/PROGRESS.md) and [contribution guide](CONTRIBUTING.md).

## Credits

OpenPilot uses [OpenTUI](https://github.com/anomalyco/opentui), [Playwright](https://github.com/microsoft/playwright) and [PyAutoGUI](https://github.com/asweigart/pyautogui). [OpenCode](https://github.com/anomalyco/opencode) informed command discovery. [Ollama](https://github.com/ollama/ollama) provides local inference when installed. [Third-party notices](THIRD_PARTY_NOTICES.md) · [Apache 2.0](LICENSE)
