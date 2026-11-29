# openpilot.

Control Chromium or your main macOS screen with a task written in plain language. openpilot. reads the visible interface, moves a virtual pointer, clicks, types and checks what happened. Choose an installed Ollama model or a model with your own API key.

[Italiano](README.it.md) · [Computer use](docs/COMPUTER_USE.md) · [Test results](docs/PROGRESS.md)

![openpilot. 0.2.0 terminal interface](docs/images/tui.png)

## Install

Use Python 3.12 and Bun 1.4.5. Install the browser extra for Chromium. Add the `computer` extra on macOS if you want screen control.

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
pilot
```

## Quick start

1. Press **Ctrl+O** to choose **Local** or **API**. Local uses Ollama. Choose a model that accepts images for screen control.
2. Type “Open NetAcad” and press **Enter** to open Cisco Networking Academy. Sign in by hand if required. Describe the next task with that page open. The dedicated Chromium profile keeps your sign-in across sessions.
3. To work on your main macOS screen, write the task and send it with **Ctrl+D**. Enable Screen Recording and Accessibility for your launcher in macOS Settings.
4. Press **Ctrl+C** to stop or **Ctrl+Q** to quit.

Each task runs on the selected surface as soon as you send it. Browser control stays on the task’s site. API selection sends the task and observations from that surface to the selected endpoint. API keys stay in the OS keyring, and screenshots are held in memory.

## Try the practice quiz

Start the local fixture in another terminal.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

In openpilot., send “Open the browser at http://127.0.0.1:8000 and complete the practice quiz.” You can also pass that sentence to `openpilot run`. The fixture includes image questions, which require vision.

## Development

The Python worker validates actions and calls the Playwright and macOS adapters. OpenTUI stays a separate client of the [local JSON-RPC protocol](packages/protocol/README.md). The older development documentation describes features from 0.1.x.

```sh
ruff check src tests scripts
pytest
bun run --cwd apps/tui lint
bun run --cwd apps/tui check
bun test --cwd apps/tui
```

[Contribute](CONTRIBUTING.md) · [Apache 2.0](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
