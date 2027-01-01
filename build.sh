#!/usr/bin/env bash
# build.sh - produce a frozen Linux/macOS build with PyInstaller.
# Uses the project venv, so run ./setup.sh first.
set -euo pipefail

ProjectRoot="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ProjectRoot"

VenvPython="$ProjectRoot/.venv/bin/python"
if [[ ! -x "$VenvPython" ]]; then
    echo "Virtual environment not found. Run ./setup.sh first." >&2
    exit 1
fi

Version="$("$VenvPython" -c 'from app import __version__; print(__version__)')"
AppName="Retrobution Price Index"

echo "Building $AppName $Version ..."

# PyInstaller is a build-time dependency and is not needed at runtime.
"$VenvPython" -m pip install "pyinstaller>=6.0"

rm -rf build dist "$AppName.spec"

# Mirror the CI workflow: prefer a native .icns on macOS; fall back to .ico,
# then to no icon so the build never fails over a missing icon.
ICON_ARGS=()
if [[ "$(uname -s)" == "Darwin" && -f "assets/retrobution_price_index_taros.icns" ]]; then
    ICON_ARGS=(--icon "assets/retrobution_price_index_taros.icns")
elif [[ -f "assets/retrobution_price_index_taros.ico" ]]; then
    ICON_ARGS=(--icon "assets/retrobution_price_index_taros.ico")
fi

"$VenvPython" -m PyInstaller \
    --noconfirm --clean --windowed \
    --name "$AppName" \
    "${ICON_ARGS[@]+"${ICON_ARGS[@]}"}" \
    --add-data "assets:assets" \
    --collect-all app \
    app/main.py

# Bundle data next to the executable so the app can cache and write locally.
mkdir -p "dist/$AppName/data"

# macOS downloads get a quarantine attribute; ship a one-click helper and a
# short instruction file so non-technical users can get past Gatekeeper.
if [[ "$(uname -s)" == "Darwin" ]]; then
    cp "macos/Open Me First.command" "dist/$AppName/"
    cp "macos/README-mac.txt" "dist/$AppName/"
    chmod +x "dist/$AppName/Open Me First.command"
fi

Zip="Retrobution-Price-Index-v${Version}-$(uname -s | tr '[:upper:]' '[:lower:]').zip"
rm -f "$Zip"
( cd dist && zip -qr "../$Zip" "$AppName" )

echo "Built: $Zip"
