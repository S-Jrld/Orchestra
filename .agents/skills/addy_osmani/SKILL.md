---
name: addy-osmani
description: >-
  Use for web performance profiling, bundle size reduction, runtime optimization,
  and Core Web Vitals remediation with empirical before-and-after verification—including
  when asked why pasted code is slow or how to make it fast.
---

# /addy-osmani (Web Performance & Optimization Patterns)

> Web performance optimization, bundle reduction, runtime efficiency, and Core Web Vitals (`0.6.19`).

## Overview
- **Trigger**: Performance bottlenecks, bundle size alerts, slow page loads, memory leaks, rendering jank, latency optimization, or pasted slow functions needing speedup.
- **Pipeline Stage**: `Performance Profiling & Optimization`
- **Guiding Rule**: **Measure before AND after**. Never introduce speculative caches or premature optimizations without concrete baseline metrics.
- **Core Web Vitals Targets**: `LCP <= 2.5s` | `INP <= 200ms` | `CLS <= 0.1`.

## Workflow & Checklist
1. **Measure -> Identify -> Fix -> Verify -> Guard** (both synthetic Lighthouse/DevTools and RUM `web-vitals`/CrUX when applicable).
2. **Bundle & Import Hygiene**:
   - Verify tree-shaking; import specific symbols (`import { debounce } from 'lodash-es'`), avoid barrel imports that pull full libraries.
   - Code-split routes and heavy dialogs using dynamic imports (`React.lazy()`, `import()`).
3. **Rendering & DOM Optimization**:
   - Virtualize long lists (e.g. TanStack Virtual, react-window).
   - Minimize reflows; debounce resize and scroll listeners; use CSS `transform` and `opacity` for animations.
4. **Network & Asset Loading**:
   - Optimize images (WebP/AVIF, explicit `width`/`height` to avoid CLS).
   - Defer non-critical third-party scripts.
5. **Backend / Data Optimization**:
   - Eliminate N+1 query patterns using joins or dataloaders.
   - Add targeted indexes on queried foreign keys; avoid `SELECT *`.

## Verification Gate
- Measure baseline metric (e.g. bundle size `npm run build`, benchmark runtime, API response time, or Lighthouse score).
- Apply minimal targeted optimization.
- Re-measure and report delta: `Before: X ms / kB -> After: Y ms / kB (-Z%)`.
