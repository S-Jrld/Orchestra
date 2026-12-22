# Changelog

## 1.1.0 - 2026-12-22

Rebuild integration (ADR-0001, port-and-adapt with provenance).

- Workflow choice gates: `ChoiceGate` pause/resume, terminal/OpenCode choice providers, `orch workflow run --choice-mode` and `orch run answer`.
- Any-agent harnesses: Codex adapter + generated self-contained harness trees (`opencode`, `claude`, `cursor`, `antigravity`, `codex`) with drift check.
- pstack port (`cursor/plugins@0e62c98`, MIT): 24 `principle-*` skills, `benchmark-checklist`, verification-skill authoring/maintenance, `statechart`, `poteto-mode` playbooks.
- gstack mechanisms (`garrytan/gstack@fab7520e`, MIT, mechanism ports): destructive-command guard verdicts (`allow|ask|block`) + engine hard-block, review panel merge/consensus/verdict/eval, `review-panel` workflow with mid-task publish choice gate.
- mattpocock/skills port (`@6634aff3` v1.3.2, MIT): 27 engineering/productivity skills with provenance manifests.
- ask-vault v2 (Karpathy LLM Wiki pattern): `raw/` immutable sources, `wiki/` agent-owned pages, schema, ingest/index/log/lint, wiki-first FTS query, validate lint hook.

Validation baseline (Windows, portable Python): `174 tests`, same 6 pre-existing failures/errors only; `node bin/orchestra.js validate` passes.

## 1.0.0

- Initial Orchestra release.
