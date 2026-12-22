# NOTICE

Orchestra is MIT-licensed (see `LICENSE`). This file records third-party material adopted under ADR-0001 (`docs/adr-0001-rebuild-integration.md`). Each ported skill also carries provenance in its `manifest.json` `source` field (repo + pinned revision).

## pstack — cursor/plugins (MIT)

- Upstream: https://github.com/cursor/plugins/tree/main/pstack (Lauren Tan)
- Pinned revision ported: `0e62c9820c8b4a4b755e5fd3d7942635298fdd4d` (plugin version `0.15.51`)
- Ported skills: 24 `principle-*` skills, `benchmark-checklist` (link closure for `principle-explain-the-number`), `create-verification-skill`, `maintain-verification-skill`, `create-formal-verification-skill`, `maintain-formal-verification-skill`, `statechart` (SKILL.md + references only), `poteto-mode` (SKILL.md + playbooks + references + worker.md; `scripts/` watch-pr tooling not ported — shortcut: adopt when ship-tooling phase lands in Phase 5)
