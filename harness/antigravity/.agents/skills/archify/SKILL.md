---
name: archify
description: >-
  Use for system diagrams, Mermaid specifications, C4 model layers, sequence diagrams,
  ERD/class/timeline visualizations, and codebase architecture/cycle analysis.
---

# /archify (System Architecture & Diagramming Engine)

> Architectural modeling, repository coupling/cycle analysis, and syntax-safe diagrams (`v3.3.5`).

## Overview
- **Trigger**: System design documentation, workflow/sequence/data-flow/state diagrams, ERDs, C4 topologies, PR diff visualization, or repository architecture health (coupling, cycles, layer violations).
- **Pipeline Stage**: `Architecture & Technical Documentation`
- **Output**: Evidence-backed Mermaid code, SVG system diagrams, C4 layers, or one-page structured explainers (only when requested or offered after complex multi-section analyses).

## Core Guidelines
1. **Supported Diagram Types**:
   - Architecture / Flow / Data-flow / Timeline: `flowchart TD` / `flowchart LR`
   - Interaction & Protocols: `sequenceDiagram`
   - State / Lifecycle Machines: `stateDiagram-v2`
   - Data Models: `erDiagram` (keep physical column names, types, PK/FK keys, and functional domains clear)
   - Class / Tree Structures: `classDiagram`
2. **Evidence & Syntax Safety**:
   - Trace real codebase components and behavior-changing conditions before drawing repository diagrams; never invent nodes or relationships.
   - Always quote node labels containing brackets, parentheses, or punctuation: `node["Label (Details)"]`.
   - Never use raw HTML tags inside Mermaid node labels.
   - Keep diagrams focused (`7–15` nodes per diagram when readable) or split by functional domain.

## Example Flowchart Pattern
```mermaid
flowchart TD
    Client["Client / Frontend"] -->|REST / Auth| Gateway["API Gateway / Reverse Proxy"]
    Gateway -->|Forward| AppService["Application Service"]
    AppService -->|Query / Mutate| DB[("Primary Database")]
    AppService -->|Emit Event| Broker[("Message Broker / Queue")]
```
