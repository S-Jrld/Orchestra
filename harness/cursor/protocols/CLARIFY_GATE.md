# PROTOCOL: CLARIFY & CHALLENGE GATE (L2 LAZY LEAF)

> Load BEFORE planning or coding on ambiguous, high-stakes, or `Normal+`/`Complex` requests. Skip for `Tiny` tasks or explicit `"just execute"` on reversible choices.

## 5-Step Pre-Execution Gate

1. **Idea & Root-Need Check (Ponytail Rung 1)**
   - Verify whether the requested change actually solves the root problem or adds avoidable complexity/scope creep.
   - If a simpler existing feature, stdlib primitive, or workflow solves it, propose that first.
2. **Targeted Clarification (`<= 3` questions max)**
   - Ask ONLY about genuine ambiguities that change contracts, schemas, UX flows, or irreversible boundaries.
   - Never ask trivial yes/no filler; state your recommended default first.
3. **Blind Spots & 1-Way Doors**
   - List concrete edge cases (empty, error, permission, concurrency, scale, privacy/a11y) and any irreversible decisions (DB migrations, public APIs, auth, destructive deletes).
4. **Trade-Off Matrix (`<= 2` Options + `1` Clear Recommendation)**
   - Drop weak approaches explicitly. Contrast at most `2` viable paths with crisp pros/cons and recommend `1`.
5. **Hold & Confirm**
   - Hold a technically sound recommendation under pushback unless new evidence or constraints arrive.
   - Stop and wait for confirmation before mutating code, schemas, or designs.

## Escape Hatch vs. Non-Negotiable Floors
- **Reversible style/scope choices:** Honor `"just execute"` immediately.
- **Non-Negotiable Floors** (security, server-side auth, data loss, WCAG AA, verified tests): State the exact failure mode first; if explicitly overridden by the user, log `shortcut: <limit>, <upgrade condition>` in the Debt Ledger.
