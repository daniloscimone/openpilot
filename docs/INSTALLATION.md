# Installation

From the source checkout, run the installer with Python 3.12.

```sh
python3.12 scripts/install.py --profile full
python3.12 scripts/install.py --profile full --apply
```

The first command prints dependency pins, the target environment and source locations. The second asks for one confirmation. You need Python 3.12 and Bun 1.4.5 on PATH.

| Profile | Included |
| --- | --- |
| Lightweight | Python core, CLI and OpenTUI |
| Full | Lightweight plus browser, macOS computer control, optional Qt previews and media decoders |
| Developer | Full plus tests, lint and dependency audit |
| Cloud-only | Browser, macOS computer control, optional Qt previews, media and OpenTUI |

`openpilot repair --profile full --apply` reuses the chosen source profile. `openpilot uninstall --profile full` asks before removing its managed virtual environment. Preferences, model files and browser data stay separate. `openpilot update` checks official GitHub Releases and reports the latest published tag.

Offline setup accepts a prepared wheelhouse and uses Bun's existing cache. Supply Chromium separately through `PLAYWRIGHT_BROWSERS_PATH` for browser profiles. The source installer requires Python and Bun before setup. GUI installers, signed packages and clean-system Windows or Linux installer verification are pending. [Manual installation](INSTALL.md)

An existing managed POSIX installation with `current` and `releases` can activate a downloaded release wheel using `python3.12 scripts/activate_release.py --ref TAG --wheel WHEEL --checksums SHA256SUMS`. The helper verifies the source and wheel versions, reuses compatible dependencies and checks both launchers after switching. It restores the previous launcher target if either check fails.
