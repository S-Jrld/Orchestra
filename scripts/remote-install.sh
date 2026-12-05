#!/usr/bin/env bash
# Remote one-liner installer for Orchestra
set -euo pipefail

REPO_URL="${ORCHESTRA_REPO_URL:-https://github.com/S-Jrld/Orchestra.git}"
INSTALL_DIR="${ORCHESTRA_HOME:-$HOME/.orchestra-src}"
TARGET="${1:-antigravity}"
shift || true

if [ -d "$INSTALL_DIR/.git" ]; then
    git -C "$INSTALL_DIR" pull --ff-only
else
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

exec bash "$INSTALL_DIR/scripts/install.sh" "$TARGET" "$@"
