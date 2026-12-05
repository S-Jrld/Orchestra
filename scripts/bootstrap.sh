#!/usr/bin/env bash
# Orchestra Environment Bootstrapper
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY_RUN=false
if [ "${1:-}" = "--dry-run" ]; then
    DRY_RUN=true
fi

echo "1. Checking Python 3 & SQLite FTS5..."
python3 -c "import sqlite3; conn = sqlite3.connect(':memory:'); conn.execute('CREATE VIRTUAL TABLE t USING fts5(c);'); print('✓ Python 3 + SQLite FTS5 ready')"

echo "2. Checking virtualenv / pytest..."
if [ "$DRY_RUN" = true ]; then
    echo "[DRY-RUN] would ensure .venv with pytest if pip/uv available"
elif command -v uv >/dev/null 2>&1; then
    uv venv "$ROOT_DIR/.venv" --quiet || true
    uv pip install --python "$ROOT_DIR/.venv/bin/python" pytest pyyaml --quiet || true
    echo "✓ .venv ready via uv"
elif python3 -m pip --version >/dev/null 2>&1; then
    python3 -m venv "$ROOT_DIR/.venv" || true
    "$ROOT_DIR/.venv/bin/pip" install pytest pyyaml -q || true
    echo "✓ .venv ready via pip"
else
    echo "⚠ pip/uv not found; skipping .venv creation"
fi

echo "3. Syncing ask-vault local index..."
if [ "$DRY_RUN" = true ]; then
    echo "[DRY-RUN] would run $ROOT_DIR/ask-vault --sync"
else
    "$ROOT_DIR/ask-vault" --sync
fi

echo "✅ Bootstrap complete."
