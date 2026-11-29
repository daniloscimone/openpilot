# openpilot.

Control Chromium or your main macOS screen with a task written in plain language. openpilot. reads the visible interface, moves a virtual pointer, clicks, types and checks what happened. Use a model you already have in Ollama or connect an API model with your own key.

[Italiano](README.it.md) · [Releases](https://github.com/daniloscimone/openpilot/releases) · [Computer use](docs/COMPUTER_USE.md) · [Test results](docs/PROGRESS.md)

![openpilot. 0.2.0 terminal interface](docs/images/tui.png)

## Install

Use Python 3.12 and Bun 1.4.5. The `browser` extra supports Chromium. On macOS, the `computer` extra adds screen control.

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
./.venv/bin/pilot --version
./.venv/bin/pilot
```

If an existing `pilot --version` shows 0.1.x, check which executable your shell uses with `command -v pilot`. The commands above launch the copy in this checkout. A launcher installed separately uses its own copy.

## Choose a model

Press **Ctrl+O**, then choose **Local** to use Ollama. If Ollama is running, select that server and one of its installed models. Choose **API** to select a provider, enter the model ID and save your key. An OpenAI-compatible service also needs its base URL.

Ollama keeps task observations on your computer. With a remote API model, openpilot. sends the task and observations from the selected surface to that endpoint. It saves API keys in the operating system’s keyring and holds screenshots in memory.

## Send a task

| Key | Action |
| --- | --- |
| **Enter** | Run the task in Chromium |
| **Ctrl+D** | Run the task on the main macOS screen |
| **Ctrl+O** | Choose a model |
| **Ctrl+C** | Stop the current task |
| **Ctrl+Q** | Quit |

### Browser

Try “Open NetAcad” or “Visit example.org”. Opening a site by itself works before you select a model. If the site needs a sign-in, complete it by hand. Chromium uses a dedicated profile and can remember the session.

With the page open, describe what you want to do. You can also give the URL and the task in one message. openpilot. starts on Enter, stays on that site and shows a ring where the virtual pointer acts.

### macOS screen

Make the target app visible on the main display. Choose a model that accepts images and enable **Screen Recording** and **Accessibility** for the terminal launching openpilot. in macOS System Settings. Write a task such as “Scroll down in the visible document” and press **Ctrl+D**.

## Try the practice quiz

Start the local fixture in another terminal.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

In openpilot., send “Open the browser at http://127.0.0.1:8000 and complete the practice quiz.” The quiz includes image questions, which require a model with vision. The model’s ability to answer, use controls and complete the quiz depends on which model you choose.

```sh
./.venv/bin/openpilot run "Open the browser at http://127.0.0.1:8000 and complete the practice quiz"
```

## Development

OpenTUI sends the task to a Python worker over local JSON-RPC. The worker observes the target, asks the model for the next action, validates it, sends it to Playwright or macOS and observes the result. Some development guides describe the earlier 0.1.x series. [Local protocol](packages/protocol/README.md)

```sh
ruff check src tests scripts
pytest
bun run --cwd apps/tui lint
bun run --cwd apps/tui check
bun test --cwd apps/tui
```

[Contribute](CONTRIBUTING.md) · [Apache 2.0](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
