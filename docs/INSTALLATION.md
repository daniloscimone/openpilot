# Installation

From the source checkout, run the installer with Python 3.12.

```sh
python3.12 scripts/install.py --profile full
python3.12 scripts/install.py --profile full --apply
```

The first command prints dependency pins, the target environment and source locations. The second asks for one confirmation. You need Python 3.12 and Bun 1.4.5 on PATH. The desktop web build also uses a Node version supported by Vite.

| Profile | Included |
| --- | --- |
| Lightweight | Python agent, CLI, OpenTUI, scoped filesystem and terminal |
| Full | Lightweight plus browser, desktop, Qt WebEngine home and media decoders |
| Developer | Full plus tests, lint and macOS packaging tools |
| Cloud-only | Browser, desktop, media and OpenTUI, with no local model prerequisite |

`openpilot repair --profile full --apply` reuses the chosen source profile. `openpilot uninstall --profile full` asks before removing its managed virtual environment. Preferences, model files and browser data stay separate. `openpilot update` checks official GitHub Releases and reports the latest published tag.

Offline setup accepts a prepared wheelhouse and uses Bun's existing cache. Supply Chromium separately through `PLAYWRIGHT_BROWSERS_PATH` for browser profiles. The source installer requires Python and Bun before setup. GUI installers, signed packages and clean-system Windows or Linux installer verification are pending. [Manual installation](INSTALL.md)
