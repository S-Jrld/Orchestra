# Orchestra Context Handoff — Host Coverage

One handoff process for every coding agent. The protocol
([`protocols/CONTEXT_HANDOFF.md`](../../protocols/CONTEXT_HANDOFF.md)), artifact
([`templates/HANDOFF.md`](../../templates/HANDOFF.md)), schema
([`schemas/handoff-record.json`](../../schemas/handoff-record.json)), and CLI
(`orchestra handoff` / `orchestra resume`) are host-agnostic. Only the
*enforcement* mechanism differs per host:

| Host | Enforcement | Automatic tiers | Manual word `handoff` | Compaction guard |
|---|---|---|---|---|
| **OpenCode** | `plugin.js` (token-accurate occupancy) | 55/70/82% + 300k/450k/600k caps | exact (chat.message) | compacting hook + auto-continue block |
| **Claude Code** | `hook.py` via `.claude/settings.json` | last-chance at PreCompact (vendor auto-compact window) | exact (UserPromptSubmit → additionalContext) | PreCompact stdout steers summary to handoff schema |
| **Codex** | `hook.py` via `.codex/hooks.json` | last-chance at PreCompact | exact (UserPromptSubmit) | PreCompact hook output |
| **Cursor / Antigravity / generic** (AGENTS.md readers) | protocol + `orchestra handoff/resume` CLI | agent self-check per protocol §2 | instruction-following (whole-message word per protocol §3) | protocol: handoff before compaction |

All hosts share the same ledger (`.orchestra/handoffs/ledger.jsonl`) and
checkpoint stubs, so calibration data mixes across agents.

## Install per host

Project installs (`scripts/install.sh project <dir>` or `orchestra install`)
copy `plugins/handoff/` (plugin, hook, snippets, this README) plus protocol,
template, and schema into the project. Then per host:

- **OpenCode**: add `"./plugins/handoff"` to `opencode.jsonc` `"plugin"` list
  (global: `~/.config/opencode/`; installer target `opencode` copies files).
- **Claude Code**: merge [`hosts/claude-settings.snippet.json`](hosts/claude-settings.snippet.json)
  `hooks` into `.claude/settings.json` (project) or `~/.claude/settings.json`
  (global). Paths use `$CLAUDE_PROJECT_DIR`.
- **Codex**: copy [`hosts/codex-hooks.json`](hosts/codex-hooks.json) to
  `.codex/hooks.json` (project; loads only in trusted projects) or
  `~/.codex/hooks.json` (global).
- **Cursor / Antigravity / generic**: nothing extra — the generated rule
  files (`AGENTS.md` / `CLAUDE.md` / `.cursor/rules`) already carry the
  stop-rule line pointing at the protocol; use the CLI verbs.

## Files

- `plugin.js` — OpenCode plugin (ESM, no dependencies).
- `hook.py` — shared Claude/Codex hook (Python stdlib; modes `userprompt`,
  `precompact`, or auto-detect from `hook_event_name`; always exits 0).
- `hosts/` — settings snippets for Claude Code and Codex.
- `plugin.test.mjs` — OpenCode plugin tests (`node --test`).
