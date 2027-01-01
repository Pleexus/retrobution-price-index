#!/bin/bash
# One-time helper for macOS.
# Removes the quarantine attribute macOS adds to browser downloads so that
# "Retrobution Price Index" can be opened by simply double-clicking it.
# Safe to run more than once.

cd "$(dirname "$0")" || exit 1

xattr -dr com.apple.quarantine . 2>/dev/null

echo "Quarantine removed. Launching Retrobution Price Index..."
open "./Retrobution Price Index"
