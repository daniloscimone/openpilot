# Installation

Use Python 3.12 and Bun 1.4.5 from your normal package manager. In the source checkout, run the plan for the profile you want, then apply it. The installer asks for confirmation before installing dependencies into a private virtual environment.

```sh
python3.12 scripts/install.py --profile native
python3.12 scripts/install.py --profile native --apply
.venv-openpilot-native/bin/pilot --version
.venv-openpilot-native/bin/pilot
```

On Windows, use `py -3.12` and start `.venv-openpilot-native\Scripts\pilot.exe`. The plan reports system, architecture, free storage, version, available tools and installation paths. It includes both `pilot` and `openpilot` launchers in the environment. `Ctrl+O` opens model setup. Native application launch can work without a configured model or cloud API.

| Profile | Included |
| --- | --- |
| `native` | Python core, OpenTUI and macOS native computer bindings. |
| `lightweight` | Python core and OpenTUI. |
| `full` | Native profile plus testing Chromium, optional Qt previews and media decoders. |
| `developer` | Full plus tests, lint and dependency audit tools. |
| `cloud-only` | Full interactive dependencies with model setup left to the user. |

For a managed source environment, `pilot setup` shows the plan. `pilot repair --profile full --apply` reruns setup for the selected profile. `--wheelhouse PATH` uses prepared Python wheels and the local Bun cache. Browser profiles also need compatible Chromium in `PLAYWRIGHT_BROWSERS_PATH` for offline setup. [Update workflow](UPDATES.md) · [Uninstall](UNINSTALLATION.md)

The release workflow builds a Python wheel, an sdist and a complete source archive. The wheel installs the Python CLI. The source archive includes OpenTUI and the installer. Standalone macOS, Windows and Linux installers still need clean-system builds and verification. Homebrew, Winget and Linux packages can follow once those installation paths have been tested. [Verification by platform](PROGRESS.md)
