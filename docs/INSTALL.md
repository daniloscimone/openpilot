# Install from source

For guided source setup, see [Installation](INSTALLATION.md). For manual setup, use Python 3.12, Bun 1.4.5 and a terminal with UTF-8 and true color. macOS arm64 is the development target. Keep the checkout available to the Python launcher. If the process starts outside it, set `OPENPILOT_TUI` to the absolute path of `apps/tui/src/index.ts`.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,desktop,dev]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
openpilot doctor
```

For headless browser tests on Linux, install Chromium dependencies with `python -m playwright install --with-deps chromium`. Omit the `desktop` extra if you only need the CLI and TUI. Desktop capture and physical input use macOS APIs.

On macOS, grant the launcher permissions under System Settings → Privacy & Security → Screen & System Audio Recording and Accessibility. Restart the launcher and check `openpilot doctor`. Use a window created for testing before enabling desktop input. Select it with `/windows <id>` and keep it accessible in the foreground when the agent requests focus.

An Ollama installation is optional. Start it separately and load a model that can return structured JSON. OpenPilot queries installed models and does not download weights. Use `openpilot config --provider ollama --model YOUR_MODEL --test` to verify a selected model.

If Chromium cannot launch, check the browser path and permissions with `openpilot doctor`. If the TUI cannot launch, verify Bun is in PATH and run the frozen install from the checkout. If a cloud request fails, verify the model ID, endpoint, API key and the provider's response code.

For the React Home, install the optional web frontend and build it with Node 22.12+.

```sh
python -m pip install -e '.[desktop,desktop-web,media]'
bun install --cwd apps/desktop --frozen-lockfile
bun run --cwd apps/desktop build
```
