# Wiki Schema

Conventions for the Karpathy-style LLM Wiki maintained by ask-vault v2.
This file is the schema layer: copy to `wiki/SCHEMA.md` in a project and co-evolve it with the agent.

## Layers

- **Raw sources** (`raw/`): immutable curated documents. The agent reads them, never modifies them. Source of truth; prefer `raw/` for new material (docs already in the repo may also be ingest sources — anything outside `wiki/` is read-only to ingest).
- **Wiki** (`wiki/`): agent-owned markdown pages — summaries, entity/concept pages, comparisons, synthesis. The agent writes; humans read.
- **Schema** (this file): structure, conventions, workflows below.

## Operations

- **Ingest**: `ask-vault ingest <source-path>` reads the source, creates/updates its wiki page (frontmatter `title`, `source`, `updated`, `tags`), regenerates `wiki/index.md`, appends `wiki/log.md`. One source may touch many pages; flesh out synthesis prose by hand/agent editing after ingest.
- **Query**: `ask-vault "<question>"` searches wiki pages first (FTS5), then the wider corpus. File valuable answers back as wiki pages via a normal edit + `ask-vault --sync`.
- **Lint**: `ask-vault lint` reports broken links, pages missing from the index, orphan pages (unindexed + no inbound links), missing sources, and stale pages (source newer than page). Structural only — semantic contradiction hunting stays a human/agent review pass.

## Page format

```markdown
---
title: Page Title
source: raw/example.md
updated: 2026-12-22
tags: []
---

# Page Title

Source: `raw/example.md`

## Summary

<synthesis prose>
```

## Index and log

- `wiki/index.md`: generated catalog (title, link, one-line summary). Never hand-edit; regenerated on every ingest.
- `wiki/log.md`: append-only `## [YYYY-MM-DD] <op> | Title` entries; parse with `grep "^## \[" wiki/log.md`.
