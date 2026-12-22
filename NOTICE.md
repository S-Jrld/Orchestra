# NOTICE

Orchestra is MIT-licensed (see `LICENSE`). This file records third-party material adopted under ADR-0001 (`docs/adr-0001-rebuild-integration.md`). Each ported skill also carries provenance in its `manifest.json` `source` field (repo + pinned revision).

## pstack — cursor/plugins (MIT)

- Upstream: https://github.com/cursor/plugins/tree/main/pstack (Lauren Tan)
- Pinned revision ported: `0e62c9820c8b4a4b755e5fd3d7942635298fdd4d` (plugin version `0.15.51`)
- Ported skills: 24 `principle-*` skills, `benchmark-checklist` (link closure for `principle-explain-the-number`), `create-verification-skill`, `maintain-verification-skill`, `create-formal-verification-skill`, `maintain-formal-verification-skill`, `statechart` (SKILL.md + references only), `poteto-mode` (SKILL.md + playbooks + references + worker.md; `scripts/` watch-pr tooling not ported — shortcut: adopt when ship-tooling phase lands in Phase 5)

## gstack — garrytan/gstack (MIT)

- Upstream: https://github.com/garrytan/gstack (Garry Tan)
- Pinned revision: `fab7520ebf22c2d5fac7dbe51363b72f4098b49c` (version `1.113.1`)
- Mechanism ports (original Orchestra implementations, not verbatim copies): `skills/destructive-guard/` + `SecurityPolicyEngine.guard_decision`, `skills/review-panel/` + `orchestra/pr/panel.py` + `workflows/review-panel.json`

## Karpathy LLM Wiki (pattern credit)

- Source pattern: https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f (Andrej Karpathy)
- Ported as ask-vault v2 mechanism in `.agents/scripts/wiki_ops.py` + `qa_cache.py` (raw/wiki/schema layers, ingest/index/log/lint); original implementation, no upstream code copied.

## mattpocock/skills (MIT)

- Upstream: https://github.com/mattpocock/skills (Matt Pocock)
- Pinned revision ported: `6634aff3416b6cd9cc6ac825ab68349096ff35eb` (release `v1.3.2`)
- Ported skills: 20 engineering + 7 productivity skills (all files per skill dir incl. `agents/openai.yaml`, templates, references). Two upstream illustrative links converted to code spans (`domain-modeling/GLOSSARY-FORMAT.md`, `wayfinder/SKILL.md`). Setup adopted as the `setup-matt-pocock-skills` agent skill; a CLI `orch setup` wizard is deferred (shortcut: agent-run setup covers tracker/labels/docs config).
