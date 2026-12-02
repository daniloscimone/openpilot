# Installation

## Managed bootstrap (preview)

With Python 3.12 installed, download and inspect `scripts/bootstrap.py` from the official repository. Run `python3.12 bootstrap.py --plan` to see the selected complete published release, or run without `--plan` to review and approve a fresh managed installation. `--tag v0.4.5` selects that exact release once published. From 0.4.5 onward, missing Bun is prepared automatically. The bootstrap does not overwrite existing launchers, install system tools or remove models. It verifies checksums and tag metadata and uses the existing full-profile installer. Run as a normal macOS or Linux user. Clean-system validation is pending.

The npm wrapper can be packed locally from `packages/npm` with `npm pack`; run the installed `openpilot-install` command with the same options. The Homebrew formula generator takes a published version and its verified source archive SHA-256. These wrappers install the bootstrap launcher, not the application itself; run `openpilot-install` to approve application setup. The external npm registry and custom tap have not been published.

## Source checkout

From the repository root on macOS or Linux, run `./install`, then `./start`. On Windows PowerShell, run `.\install.cmd`, then `.\start.cmd`. The default is `full`; pass the same `--profile` to each command if you choose another profile. The root installer automatically applies its plan. It reuses compatible Python and Bun versions, otherwise downloads a pinned, checksummed uv executable to install user-level Python 3.12, then a checksummed Bun 1.4.5 binary in the private environment. Supported bootstrap targets are macOS and Linux x64/ARM64 and Windows x64/ARM64; Windows PowerShell policy and system libraries must permit the installation. `--plan` previews installation or removal without changes; `--yes` explicitly approves removal. Offline installation requires preinstalled compatible runtimes. `--wheelhouse PATH` is available for installation. `./start --version` (or `.\start.cmd --version`) verifies the version. Run installation again after updating the source. The root installer registers `pilot` under `~/.local/bin` on macOS/Linux or `%LOCALAPPDATA%\openpilot\bin` on Windows and configures the user PATH if needed. Open a new terminal after PATH changes. `--no-command` skips registration. Existing unrelated `pilot` commands are never overwritten. The source command remains linked to this checkout; use `git pull` and rerun the installer for source updates. This is separate from the managed release installation.

### Direct Python commands

Use Python 3.12 from your normal package manager for direct Python invocation. The installer prepares a private Bun if needed. In the source checkout, run the plan for the profile you want, then apply it. The installer asks for confirmation before installing dependencies into a private virtual environment.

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
