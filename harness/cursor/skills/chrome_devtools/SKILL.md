---
name: chrome-devtools
description: >-
  Use for browser automation, DOM inspection, computed CSS styling, console debugging,
  and empirical frontend verification via Chrome DevTools MCP.
---

# /chrome-devtools (Browser Automation & Runtime Verification)

> Browser automation, live DOM/CSS inspection, runtime debugging, and empirical web verification via Chrome DevTools MCP.

## Overview
- **Trigger**: Browser automation, inspecting live web pages, debugging JavaScript console errors, inspecting computed styles, capturing rendered UI state, or E2E UI verification.
- **Pipeline Stage**: `Runtime Browser Verification & Debugging`
- **Guiding Rule**: **Empirical proof over assumption**. Verify live web application behavior using DOM snapshots, console inspection, or visual screenshots.

## Core Interaction Lifecycle
1. **Navigate**: `navigate_page` or `new_page` with target URL.
2. **Wait**: `wait_for` element or network idle before inspection.
3. **Inspect / Snapshot**:
   - `take_snapshot`: Structural text DOM tree with element `uid`s (token-efficient default).
   - `get_css_styles`: Authoritative matched CSS rules, cascade, and CSS variables.
   - `take_screenshot`: Visual inspection and verification artifact when visual proof is needed.
4. **Interact**: Use element `uid`s from snapshot for `click`, `fill`, `press_key`.
5. **Debug / Audit**:
   - Check console errors / exceptions.
   - `evaluate_script`: Direct JS expression evaluation in page context.

## Token Economy Rules
- **Prefer text snapshot**: Use `take_snapshot` rather than `take_screenshot` for element discovery and automation.
- **Offload artifacts**: Pass `filePath` for large screenshots or traces to persist directly to disk without bloating context.
- **Paginate & filter**: Use `pageIdx`, `pageSize`, and `types` filters on large DOM trees.

## Verification Gate
- Deliver live evidence: Target URL, actions executed, rendered DOM snippet or screenshot path, and zero unexpected console errors (`Exit Code: 0`).
