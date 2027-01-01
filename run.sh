#!/usr/bin/env bash
# run.sh - launch the FusionFall Retrobution Inventory Explorer (Linux/macOS).
set -euo pipefail

ProjectRoot="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ProjectRoot"

VenvPython="$ProjectRoot/.venv/bin/python"

if [[ ! -x "$VenvPython" ]]; then
    echo "Virtual environment not found." >&2
    echo "Run ./setup.sh first." >&2
    exit 1
fi

OS="$(uname -s)"

if [[ "$OS" == "Linux" ]]; then
    # Qt needs a working display server on Linux; report clearly when there is none.
    if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
        echo "No display detected. DISPLAY and WAYLAND_DISPLAY are both unset." >&2
        echo "Run this from a desktop session, or set DISPLAY for X11 forwarding." >&2
        exit 1
    fi

    # Linux Qt can misbehave under fractional scaling; keep rendering predictable.
    export QT_AUTO_SCREEN_SCALE_FACTOR="${QT_AUTO_SCREEN_SCALE_FACTOR:-1}"
elif [[ "$OS" == "Darwin" ]]; then
    # macOS Qt uses the native Cocoa backend; no DISPLAY variable is involved.
    : # nothing to do
fi

"$VenvPython" "$ProjectRoot/app/main.py" "$@"
