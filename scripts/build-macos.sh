#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ "$(uname -s)" != "Darwin" ]; then
    printf '%s\n' "This script builds a macOS application." >&2
    exit 1
fi
if [ -f apps/desktop/dist/index.html ]; then
    set -- --add-data "$PWD/apps/desktop/dist/index.html:openpilot" "$@"
fi
python -m PyInstaller --name "openpilot" --windowed --onedir --noconfirm \
    --paths "$PWD/src" --add-data "$PWD/src/openpilot/design.tokens.json:openpilot" \
    --collect-all playwright --hidden-import keyring.backends.macOS \
    --icon "$PWD/assets/branding/openpilot.icns" \
    --osx-bundle-identifier ai.openpilot.desktop "$PWD/scripts/desktop_entry.py" "$@"
