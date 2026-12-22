---
title: ADR-0001: Rebuild Orchestra by Porting gstack, pstack, mattpocock/skills, and Karpathy LLM Wiki
source: docs/adr-0001-rebuild-integration.md
updated: 2026-12-22
tags: []
---

# ADR-0001: Rebuild Orchestra by Porting gstack, pstack, mattpocock/skills, and Karpathy LLM Wiki

Source: `docs/adr-0001-rebuild-integration.md`

## Summary

## Status Accepted ## Date 2026-12-22 ## Context & Problem Statement Orchestra needs to fully adopt four proven external systems while gaining two missing capabilities: mid-task manual choice gates (structured questions answered during a run, not after it) and compatibility with any coding agent. Wholesale vendoring would import token bloat and duplicate skills (gstack/pstack/superpowers overlap),
