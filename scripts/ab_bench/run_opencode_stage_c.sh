#!/usr/bin/env bash
# ==============================================================================
# Opt-in OpenCode Stage C A/B Wrapper (NEVER invoked by validate.sh or CI)
# Defaults to --dry-run. Live calls require explicit --live + caps.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
CMD="${1:-suite}"
shift || true

assert_outside_repo() {
    local target="$1"
    local r_target r_repo
    r_target="$(cd "$target" && pwd -P)"
    r_repo="$(cd "$REPO_ROOT" && pwd -P)"
    if [[ "$r_target" == "$r_repo" || "$r_target" == "$r_repo/"* ]]; then
        echo "SAFETY ABORT: refusing to run inside Orchestra repo ($r_target)" >&2
        exit 2
    fi
}

case "$CMD" in
    floor-probe)
        # Equal-length fixture dirs for 0 -> 1 extra skill floor measurement.
        TMP_ROOT="$(mktemp -d -t opencode-floor-probe-XXXXXX)"
        trap 'rm -rf "$TMP_ROOT"' EXIT
        mkdir -p "$TMP_ROOT/a" "$TMP_ROOT/b"
        assert_outside_repo "$TMP_ROOT/a"
        assert_outside_repo "$TMP_ROOT/b"
        if [[ "${1:-}" != "--live" ]]; then
            echo "[DRY-RUN] OpenCode floor probe ready at $TMP_ROOT ({a,b})"
            echo "[DRY-RUN] Measures 0 vs 1 extra skill via opencode --standalone (n=3 median)."
            echo "[DRY-RUN] Zero live API calls issued. Pass --live once token cap is confirmed."
            exit 0
        fi
        if ! command -v opencode >/dev/null 2>&1; then
            echo "ERROR: opencode CLI not found on PATH" >&2
            exit 2
        fi
        # Isolated-HOME driver: real ~/.config/opencode is never moved.
        exec python3 "$SCRIPT_DIR/run_complex_ab.py" --live --host opencode --floor-probe "$@"
        ;;
    suite)
        exec python3 "$SCRIPT_DIR/run_complex_ab.py" --host opencode "$@"
        ;;
    *)
        echo "Usage: $(basename "$0") [suite|floor-probe] [args...]" >&2
        exit 1
        ;;
esac
