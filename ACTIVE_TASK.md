# ACTIVE TASK

> Current single-task truth. Overwrite when complete; keep under 30 lines.

## Goal
Update Orchestra: fix stale skill paths, backport safe agent permissions, add missing orchestra manifest, reconcile local folder to git origin HEAD, sync installed OpenCode config.

## Classification
- **Tier**: Normal
- **Active Protocols**: protocols/ENGINEERING_STANDARDS.md, protocols/TOKEN_ECONOMY.md

## Key Artifacts
- Origin: `https://github.com/S-Jrld/Orchestra.git`, HEAD `95bdfb5da626002168f2bbdb17ea4ddbdefba969`
- Session patches kept on HEAD: `agents/advisor.md`, `agents/orchestra.md`, `agents/tester.md`, `scripts/install.sh`, `scripts/validate.sh`, `templates/ACTIVE_TASK.md`
- Added: `skills/orchestra/manifest.json`
- Restored to HEAD (remote already canonical): `AGENTS.md`, `ORCHESTRATOR.md`, `protocols/TOKEN_ECONOMY.md`
- Synced: `C:\Users\GPS Analyst\.config\opencode`

## Checklist
- [x] RED: installed link check `checked=31 broken=27`, exit 1
- [x] Clone: real git clone at HEAD, submodule `vendor/ponytail` at `09c434ab73ca43761c5d8b0c5d341926c2fba710`
- [x] Reconcile: 31 stale files + `prompt-translator` updated to HEAD; session patches reapplied on HEAD
- [x] GREEN: source links `checked=187 broken=0`, installed links `checked=34 broken=0`
- [ ] Python suite / `validate.sh` bash run: not run — no python/bash on PATH (exit 9009)
