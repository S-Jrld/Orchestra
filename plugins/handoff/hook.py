#!/usr/bin/env python3
"""Shared context-handoff hook for Claude Code and Codex.

One stdlib script serves both hosts: they expose the same lifecycle events
(UserPromptSubmit, PreCompact) with JSON on stdin. Dispatches on argv mode
(``userprompt`` / ``precompact``) or, when no mode is given, on the
``hook_event_name`` field.

Behavior (always exits 0; never blocks a prompt or a compaction):
- userprompt: whole-message ``handoff`` or ``/handoff...`` writes a manual
  ledger row + stub and prints a ``hookSpecificOutput.additionalContext``
  directive telling the agent to write the full handoff now. Any other
  prompt (including the word embedded in a sentence) is a no-op.
- precompact: writes a precompact ledger row + stub and prints plain-text
  compaction instructions (handoff schema checklist). Claude Code uses
  PreCompact stdout as summary instructions; Codex surfaces hook output.

State lands in ``<cwd>/.orchestra/handoffs/`` (ledger.jsonl + stub JSON),
the same ledger the OpenCode plugin and ``orchestra handoff`` append to.
Protocol: protocols/CONTEXT_HANDOFF.md section 7 (host coverage).
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

MANUAL_DIRECTIVE = (
    "[context-handoff MANUAL] User requested handoff. Finish the current "
    "atomic step if one is running, then write the full handoff + sidecar per "
    "protocols/CONTEXT_HANDOFF.md + templates/HANDOFF.md, update "
    "ACTIVE_TASK.md, and STOP. Report the handoff path."
)

COMPACTING_CHECKLIST = (
    "Before summarizing, write a handoff per protocols/CONTEXT_HANDOFF.md + "
    "templates/HANDOFF.md: goal/exit predicate, done with command+exit-code "
    "evidence, in-flight atomic step, single next step, decisions and rejected "
    "alternatives, files touched, blockers, do-not-redo list, branch/HEAD. "
    "Save to .orchestra/handoffs/ and point ACTIVE_TASK.md at it. "
    "No secrets or PII."
)


def read_payload() -> dict:
    try:
        data = sys.stdin.read()
        return json.loads(data) if data.strip() else {}
    except (ValueError, OSError):
        return {}


def ledger_row(cwd: Path, payload: dict, kind: str, tier: str) -> None:
    d = cwd / ".orchestra" / "handoffs"
    d.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    session = str(payload.get("session_id") or payload.get("sessionID") or "hook")
    stub = {
        "kind": kind,
        "tier": tier,
        "sessionID": session,
        "model": payload.get("model"),
        "trigger": payload.get("trigger"),
        "ts": ts,
    }
    stamp = ts.replace(":", "-").replace(".", "-")
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session)[-12:] or "session"
    (d / f"{stamp}-{tier}-hook-{safe}.json").write_text(
        json.dumps(stub, indent=2) + "\n", encoding="utf-8"
    )
    row = {
        "ts": ts,
        "kind": kind,
        "tier": tier,
        "model": payload.get("model") or "unknown",
        "occupancy_tokens": 0,
        "occupancy_pct": 0,
        "window_tokens": None,
        "window_known": False,
    }
    with (d / "ledger.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def main(argv: list[str]) -> int:
    payload = read_payload()
    mode = argv[1] if len(argv) > 1 else ""
    if not mode:
        event = str(payload.get("hook_event_name") or "").lower()
        mode = "precompact" if "compact" in event else "userprompt"
    cwd = Path(
        payload.get("cwd")
        or os.environ.get("CLAUDE_PROJECT_DIR")
        or os.environ.get("CODEX_PROJECT_DIR")
        or "."
    )
    try:
        if mode == "userprompt":
            prompt = str(payload.get("prompt") or payload.get("text") or "")
            text = prompt.strip().lower()
            if text == "handoff" or text.startswith("/handoff"):
                ledger_row(cwd, payload, "manual_handoff", "manual")
                print(
                    json.dumps(
                        {
                            "hookSpecificOutput": {
                                "hookEventName": "UserPromptSubmit",
                                "additionalContext": MANUAL_DIRECTIVE,
                            }
                        }
                    )
                )
        elif mode == "precompact":
            ledger_row(cwd, payload, "precompact", "emergency")
            print(COMPACTING_CHECKLIST)
    except OSError:
        pass  # hooks must never crash the host session
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
