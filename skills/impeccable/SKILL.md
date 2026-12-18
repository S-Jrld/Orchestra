---
name: impeccable
description: >-
  Use for frontend craft, UI component styling, layout architecture, accessibility (WCAG AA),
  design critique, and responsive state design (loading, error, empty, success).
---

# /impeccable (Frontend Craft & UI Polish)

> Design polish, frontend component craftsmanship, accessibility (a11y), and visual hierarchy (`skill-v4.13.19`).

## Overview
- **Trigger**: Frontend UI components, styling fixes, design critique/audit, layout polish, responsive design, animations, or accessibility audits.
- **Pipeline Stage**: `UI Implementation & Polish` (runs after logic TDD / design intelligence)
- **Core Rules**:
  - **The brief wins**: Honor pinned aesthetics, fonts, and palettes.
  - **Refinement preserves; redesign replaces**: Keep incumbent identity/copy during refinement unless redesign is requested.

## The 4 Modes of User Attention
- **Operate (Transact)**: Forms, checkouts, dashboards. Priority: scanability, native affordances, keyboard accessibility, clear error recovery states.
- **Persuade**: Landing pages, marketing. Priority: distinct brand POV, high visual impact, clear calls to action.
- **Read**: Documentation, changelogs, articles. Priority: typography hierarchy, readable line lengths, clear comprehension structure.
- **Experience**: Showcases, portfolios. Priority: immersive visual presentation where chrome recedes.

## Craft & Visual Focus Checklist
1. **Accessibility (a11y)**: Semantic HTML, full keyboard navigation, WCAG AA color contrast, screen reader labels.
2. **State Completeness**: Always implement all 4 UI states: `Loading`, `Success`, `Error` (with retry action), and `Empty`.
3. **Typography & Layout**: Strict typographic scale, consistent spatial grid (`4px`/`8px`), zero horizontal overflow on mobile viewports.
4. **Focus & Hierarchy Tests (Squint & Notan)**: Verify the primary CTA and hierarchy stand out first under blur/desaturation (Squint test) and light/dark value contrast (Notan test).
5. **Rendered Verification & Motion**: Verify shipped viewport sizes in browser/DevTools when available; keep micro-interactions crisp (`150–250ms`) and respect `prefers-reduced-motion`.
