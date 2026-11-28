# Install from source

For guided source setup, see [Installation](INSTALLATION.md). For manual setup, use Python 3.12, Bun 1.4.5 and a terminal with UTF-8 and true color. macOS arm64 is the development target. Keep the checkout available to the Python launcher. If the process starts outside it, set `OPENPILOT_TUI` to the absolute path of `apps/tui/src/index.ts`.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer,preview,media,dev]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
openpilot doctor
pilot
```

For headless browser tests on Linux, install Chromium dependencies with `python -m playwright install --with-deps chromium`. Install `computer` for macOS capture and input, and `preview` for optional read-only preview windows. Desktop capture and physical input use macOS APIs.

On macOS, grant the launcher permissions under System Settings → Privacy & Security → Screen & System Audio Recording and Accessibility. Restart the launcher and check `openpilot doctor`. Use a window created for testing before enabling desktop input. Select it with `/windows <id>` and keep it accessible in the foreground when the agent requests focus.

Use `openpilot local` to connect to Ollama running locally or install it on macOS 14 and later. The menu shows the download size and asks before installing a model. [Local models](LOCAL_MODELS.md)

If Chromium cannot launch, check the browser path and permissions with `openpilot doctor`. If the TUI cannot launch, verify Bun is in PATH and run the frozen install from the checkout. If a cloud request fails, verify the model ID, endpoint, API key and the provider's response code.

GitHub Releases provides source archives, a Python CLI wheel and its SHA-256 checksum. The headless package in GitHub Container Registry runs the CLI on Linux x86-64. Install from source for OpenTUI and interactive browser control.
