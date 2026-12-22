---
name: understand-anything
description: >-
  Use for developer and agent codebase onboarding, answering "where do I start?",
  BM25+ ranked architecture graph search, and plain-English guided tours of unfamiliar repositories.
---

# /understand-anything (Codebase Onboarding & Exploration)

> Multi-agent codebase mapping, BM25+ ranked graph search, onboarding, and interactive tours (`v2.10.6`).

## Overview
- **Trigger**: Developer or agent unfamiliar with a large codebase; initial intake of an existing project; answering "where do I start?".
- **Pipeline Stage**: `Discovery & Onboarding`
- **Output**: `.ua/knowledge-graph.json` (or legacy `.understand-anything/`), structural graph, plain-English subsystem explanations, and guided exploration tours.

## Core Capabilities
1. **Multi-Agent Deep Parse**: Deconstructs unfamiliar codebases into hierarchical functional layers with progress reporting (`--full`, `--auto-update`, `--no-auto-update`, `--review`, `--language <lang>`, `--exclude <patterns>`).
2. **BM25+ Ranked Graph Retrieval**: Splits `camelCase`, `snake_case`, file paths, node IDs, and CJK tokens so `/understand-chat`, `/understand-explain`, `/understand-diff`, and `/understand-onboard` share unified ranked context retrieval.
3. **Visual Dashboard & Plain-English Synthesis**: Interactive dashboard for panning, zooming, and querying classes, functions, and files without code overload.

## Execution
```bash
# Analyze current repository and generate/open .ua/knowledge-graph.json
understand-anything .

# Query an existing published graph using ranked retrieval
node "$PLUGIN_ROOT/scripts/query-graph.mjs" --project "$PROJECT_ROOT" -- "<question>"
```
