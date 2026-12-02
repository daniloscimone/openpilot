#!/bin/sh
# Locate Python 3.12; install a verified user-level copy only for ./install.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
action=$1
shift
cache="$root/.openpilot-python-path"
valid() { "$1" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' >/dev/null 2>&1; }
python=""
if [ -f "$cache" ] && [ ! -L "$cache" ]; then
    IFS= read -r candidate < "$cache" || :
    if [ -n "$candidate" ] && valid "$candidate"; then python=$candidate; fi
fi
if [ -z "$python" ]; then
    for candidate in python3.12 python3 python; do
        if command -v "$candidate" >/dev/null 2>&1 && valid "$candidate"; then
            python=$(command -v "$candidate")
            break
        fi
    done
fi
if [ -n "$python" ]; then exec "$python" "$root/scripts/source_launcher.py" "$action" "$@"; fi
if [ "$action" != install ]; then
    printf '%s\n' 'Python 3.12 is missing. Run ./install first.' >&2
    exit 1
fi
for arg in "$@"; do
    case "$arg" in
        --plan) printf '%s\n' 'Plan: download verified uv, install user-level Python 3.12, then install openpilot and Bun.'; exit 0 ;;
        --help|-h) printf '%s\n' 'Usage: ./install [--profile PROFILE] [--plan] [--yes] [--no-command] [--wheelhouse PATH]'; exit 0 ;;
        --wheelhouse|--wheelhouse=*) printf '%s\n' 'Offline installation requires Python 3.12.' >&2; exit 1 ;;
    esac
done
case "$(uname -s):$(uname -m)" in
    Darwin:arm64) asset=uv-aarch64-apple-darwin; hash=d905e1a64548255c3ed1235fc933e5f7d0d5b7351d2b458c715d47577fe1412c ;;
    Darwin:x86_64) asset=uv-x86_64-apple-darwin; hash=ed4e96c5b2c69dc1d3f0866ad5e3b659eeb6bd3e0f2dcf60b7c7d8fa39e77e72 ;;
    Linux:aarch64|Linux:arm64) asset=uv-aarch64-unknown-linux-gnu; hash=33566e9a9736a658745e843cae59e9d749c46b370ec1a96394a1bbae4cfc64bc ;;
    Linux:x86_64) asset=uv-x86_64-unknown-linux-gnu; hash=0bc2e0afabc7791518b20545e54bc5dec8c401b4063ce4b5060133a73210f8ee ;;
    *) printf '%s\n' 'No verified automatic Python bootstrap for this platform.' >&2; exit 1 ;;
esac
if [ "$(uname -s)" = Linux ] && (ldd --version 2>&1 || :) | grep -qi musl; then
    case "$(uname -m)" in
        aarch64|arm64) asset=uv-aarch64-unknown-linux-musl; hash=a7045ebd5c321a7682c7e4c0eb7e091ac5ce3596967323c5e408962197f34bfd ;;
        x86_64) asset=uv-x86_64-unknown-linux-musl; hash=0161ae6528adaf5e9d4520bdbe8d55f88de35a3ee6e1ec2db6da9b0358e859f1 ;;
    esac
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf '%s\n' 'Installing Python 3.12 with a verified uv release...'
curl -fLSs --proto '=https' --proto-redir '=https' --retry 2 --max-time 180 \
    "https://github.com/astral-sh/uv/releases/download/0.13.12/$asset.tar.gz" -o "$tmp/uv.tar.gz"
if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$tmp/uv.tar.gz" | cut -d ' ' -f 1)
else
    actual=$(shasum -a 256 "$tmp/uv.tar.gz" | cut -d ' ' -f 1)
fi
if [ "$actual" != "$hash" ]; then printf '%s\n' 'uv checksum mismatch.' >&2; exit 1; fi
tar -xOzf "$tmp/uv.tar.gz" "$asset/uv" > "$tmp/uv"
chmod 755 "$tmp/uv"
export UV_PYTHON_INSTALL_BIN=false
"$tmp/uv" --no-config python install 3.12
python=$("$tmp/uv" --no-config python find --managed-python --system 3.12)
if ! valid "$python"; then printf '%s\n' 'Python installation could not be verified.' >&2; exit 1; fi
if [ -L "$cache" ] || { [ -e "$cache" ] && [ ! -f "$cache" ]; }; then
    printf '%s\n' 'Unexpected Python path cache.' >&2; exit 1
fi
printf '%s\n' "$python" > "$cache"
rm -rf "$tmp"
trap - EXIT INT TERM
exec "$python" "$root/scripts/source_launcher.py" "$action" "$@"
