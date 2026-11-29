# Install from source

For guided source setup, see [Installation](INSTALLATION.md). For manual setup, use Python 3.12, Bun 1.4.5 and a terminal with UTF-8 and true color. macOS arm64 is the development target. Keep the checkout available to the Python launcher. If the process starts outside it, set `OPENPILOT_TUI` to the absolute path of `apps/tui/src/index.ts`.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
openpilot doctor
pilot
```

For headless browser tests on Linux, install Chromium dependencies with `python -m playwright install --with-deps chromium`. The `computer` extra adds macOS capture and input.

On macOS, grant the launcher access under System Settings → Privacy & Security → Screen & System Audio Recording and Accessibility. Restart the launcher and check `openpilot doctor`. In the TUI, press Ctrl+O to choose a model. Visual interactions require a model that accepts images when OCR and accessibility information are insufficient. Bring the target app onto the main display, write the task and press Ctrl+D.

Use `openpilot local` to connect to Ollama running locally or install it on macOS 14 and later. The menu shows the download size and asks before installing a model. [Local models](LOCAL_MODELS.md)

If Chromium cannot launch, check the browser path and permissions with `openpilot doctor`. If the TUI cannot launch, verify Bun is in PATH and run the frozen install from the checkout. If a cloud request fails, verify the model ID, endpoint, API key and the provider's response code.

GitHub Releases provides source archives, a Python CLI wheel and its SHA-256 checksum. Use a source archive or checkout for OpenTUI and interactive browser control. GitHub Container Registry also distributes a versioned CLI image for Linux x86-64. [GitHub Releases](https://github.com/daniloscimone/openpilot/releases) · [Container package](https://github.com/daniloscimone/openpilot/pkgs/container/openpilot)
