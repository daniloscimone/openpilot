# openpilot.

**Your computer. Your agent.**

Use a natural-language request to open a website, read a page or operate its visible controls. openpilot. runs in OpenTUI or through the CLI. Use your existing Ollama models for local inference, or connect an API with your own key.

[Italiano](README.it.md) · [Releases](https://github.com/daniloscimone/openpilot/releases) · [Test results](docs/PROGRESS.md)

![openpilot. terminal interface](docs/images/tui.png)

## Install

Use Python 3.12 and Bun 1.4.5. The source checkout includes the OpenTUI client. [Installation guide](docs/INSTALL.md)

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[browser,computer]'
bun install --cwd apps/tui --frozen-lockfile
python -m playwright install chromium
pilot --version
openpilot --version
pilot
```

## Choose a model

Press **Ctrl+O**. Choose **Local** to use an installed Ollama model. Run `/model recommend` to see candidates that fit the available memory and `/model test TAG --vision` to measure text and image support on synthetic input. Use `/router local-only` to keep AI requests on the computer. For a remote API, enter the provider’s model ID and key in the picker. This authorizes sending observations from the selected surface to that provider. [Local models](docs/LOCAL_MODELS.md) · [Routing](docs/MODEL_ROUTER.md)

## Run a task

- Type `example.org` or “Open NetAcad”. An explicit address opens directly. For “Open NetAcad on its login page”, openpilot. finds the public sign-in page and hands control to you.
- Try “Open example.org and tell me what it contains.” **Enter** selects the surface automatically. For a native macOS app, bring its window into view or use **Ctrl+D** to select the screen explicitly.
- Chromium keeps its session in a separate profile. The on-page ring shows the location of a pointer action. On macOS, grant your launcher Screen Recording and Accessibility in System Settings. [Computer use](docs/COMPUTER_USE.md)
- **Ctrl+C** stops the current task. Use `/trace` for attempts and recoveries, `/verify` to choose review depth, or `/resume` to continue an incomplete browser task on its original site. [Commands](docs/COMMANDS.md)

```sh
openpilot run "Open example.org and summarize the page."
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Use the loopback quiz to test controls. It includes image questions. Use an installed vision model for those questions.

## Updates and support

Run `openpilot update` to check published versions. For a source install, update the checkout to the intended tag and reinstall the package. Managed POSIX installations can stage and verify a published wheel before changing the active launcher. [Installation and updates](docs/INSTALLATION.md)

Chromium and OpenTUI are exercised on macOS and in Linux CI. Native screen capture and control use macOS APIs and require OS permissions. Hardware discovery also has Linux and Windows probes. The release is a preview. Model behavior, browser layouts and site authentication can limit task completion. [Architecture](docs/ARCHITECTURE.md) · [Security](SECURITY.md)
