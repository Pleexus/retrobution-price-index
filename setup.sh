#!/usr/bin/env bash
# setup.sh - one-time environment setup on Linux or macOS.
# Creates .venv and installs requirements; nothing is installed globally.
set -euo pipefail

ProjectRoot="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ProjectRoot"

echo "=== FusionFall Retrobution Inventory Explorer - setup ==="

# 1. Locate a Python 3.11+ interpreter.
PyCmd=""
for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PyCmd="$candidate"
        break
    fi
done
if [[ -z "$PyCmd" ]]; then
    echo "Python 3.11+ not found." >&2
    echo "On Debian/Ubuntu: sudo apt install python3 python3-venv python3-pip" >&2
    echo "On Fedora:        sudo dnf install python3 python3-pip" >&2
    echo "On macOS (brew):  brew install python@3.13" >&2
    exit 1
fi
echo "Using interpreter: $PyCmd ($("$PyCmd" --version 2>&1))"

# 2. Create the virtual environment.
if [[ ! -x "$ProjectRoot/.venv/bin/python" ]]; then
    echo "Creating virtual environment in .venv ..."
    "$PyCmd" -m venv "$ProjectRoot/.venv"
fi
VenvPython="$ProjectRoot/.venv/bin/python"

# 3. Install dependencies inside the venv.
echo "Installing dependencies into .venv ..."
"$VenvPython" -m pip install --upgrade pip
"$VenvPython" -m pip install -r "$ProjectRoot/requirements.txt"

echo "Setup complete. Launch the app with ./run.sh"
