# openpilot.

**Your computer. Your agent.**

Use a natural-language request to open an installed app, navigate in a browser or work in an authorized project. openpilot. is open source and runs in OpenTUI or through the CLI. Use existing Ollama models for local inference, or connect an API with your own key.

[Italiano](README.it.md) · [Releases](https://github.com/daniloscimone/openpilot/releases) · [Test results](docs/PROGRESS.md)

Current source: **0.4.5 development preview**. Published builds are listed under [Releases](https://github.com/daniloscimone/openpilot/releases).

![openpilot. terminal interface (earlier preview)](docs/images/tui.png)

## Install

With Python 3.12 installed, download and inspect the managed installer for macOS or Linux. Releases 0.4.5 and newer prepare Bun automatically:

```sh
curl -fsSL https://raw.githubusercontent.com/daniloscimone/openpilot/main/scripts/bootstrap.py -o openpilot-install.py
python3.12 openpilot-install.py --plan
python3.12 openpilot-install.py
```

This selects a complete published numeric preview release. npm and Homebrew launcher source is available but not yet published. Clean-system installation testing remains pending. See [installation](docs/INSTALLATION.md).

### Install from source

Run the installer from a checkout. It reuses Python 3.12 and Bun 1.4.5 when available; otherwise it prepares them automatically using verified downloads. It installs dependencies into a private environment and registers a user-level `pilot` command. The default `full` profile includes Playwright Chromium. Use `--profile native` for macOS native control without the testing browser, or `--profile lightweight` for the core.

**macOS / Linux**

```sh
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
./install
./start
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/daniloscimone/openpilot.git
cd openpilot
.\install.cmd
.\start.cmd
```

After installation, run `pilot` or `pilot --version` from any directory. Open a new terminal if PATH was updated. Run `./uninstall` or `.\uninstall.cmd` to remove the selected environment and its owned command. Use `--plan` to preview, `--yes` to approve removal non-interactively, `--no-command` for checkout-only installation, and `--profile NAME` consistently across commands. `./start --version` (Windows: `.\start.cmd --version`) checks the installed version. After pulling a newer source version, run the installer again before starting. The launchers do not replace a global installation or delete configuration, credentials or models. Windows and Linux native desktop control remain incomplete. [Installation guide](docs/INSTALLATION.md)

## Choose a model

Press **Ctrl+O** and choose **Local** to reuse installed Ollama models. `/model recommend` ranks models for the available memory. Use `/router local-only` to keep inference on the computer. Selecting an API model authorizes sending observations of your chosen surface to that endpoint. The API key stays in the OS keyring. [Local models](docs/LOCAL_MODELS.md) · [Routing](docs/MODEL_ROUTER.md)

## Run a task

- Try “Open Safari and visit GitHub” or “Open TextEdit”. A web address opens in the browser selected by Auto. `/browser safari` saves a preference. [Browser selection](docs/BROWSERS.md)
- On macOS, `/permissions full` can reuse a uniquely identified visible native browser window for follow-up tasks. Use `/windows use ID` if several windows are open, or **Ctrl+D** to select the screen. The launcher needs Screen Recording and Accessibility in macOS System Settings. [Computer use](docs/COMPUTER_USE.md)
- Use `/browser testing` for structured Playwright tasks. Chromium keeps its own profile. Complete sign-in yourself when asked, then use `/resume` on the original site.
- Use `/workspace PATH` and `/engineer TASK` to work in a project. **Ctrl+C** stops work, **Ctrl+P** opens the command palette and Up recalls sent requests. [Commands](docs/COMMANDS.md)

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory examples/practice_quiz
```

Use the loopback quiz to test controls. It includes image questions that need a vision model.

The activity indicator uses one line and follows actual task states. Use `/animations off` for static feedback.

## Updates and support

Run `pilot update --check` to consult official releases, `pilot repair` to see the setup plan and `pilot uninstall` to review owned files before removal. Managed POSIX installations can verify and activate a compatible release. [Updates](docs/UPDATES.md) · [Uninstall](docs/UNINSTALLATION.md)

The software is a development preview. See the latest test results for verified apps and platforms. [Progress](docs/PROGRESS.md) · [Releasing](docs/RELEASING.md) · [Security](SECURITY.md)
