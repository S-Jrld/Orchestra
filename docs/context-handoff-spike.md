# Spike: Context Handoff Trigger Inputs (T1)

> Phase 0 verification for `docs/context-handoff-plan.md`. Date: 2026-12-22.
> Scope: confirm, from installed OpenCode SDK/plugin types on disk, that a
> plugin can (a) measure context occupancy deterministically, (b) know the
> model's window size, (c) detect a standalone user message, and (d) hook
> session compaction. Live-session behavior is listed separately as
> not-yet-verified.

## Verified on disk

Installed artifacts inspected:
`~/.config/opencode/node_modules/@opencode-ai/sdk/dist/gen/types.gen.d.ts`
and `.../@opencode-ai/plugin/dist/index.d.ts`.

| Need | Source | Evidence |
|---|---|---|
| Per-step token counts | SDK types, `EventMessageUpdated` (`message.updated`, `type: "step-finish"`) | Carries `cost` and `tokens {input, output, reasoning, cache {read, write}}` plus optional `snapshot` |
| Assistant message totals | SDK types, `AssistantMessage` | Same `cost` + `tokens {input, output, reasoning, cache}` fields |
| Event delivery to plugins | Plugin types, `Hooks.event` | `event?: (input: { event: Event }) => Promise<void>` — receives the full event union, including `message.updated` |
| Model context window | SDK types, `Model` | `limit: { context: number }` (required on `Model`; optional variant exists) |
| Standalone-word detection | Plugin types, `Hooks."chat.message"` | Input: `sessionID`, `agent?`, `model? {providerID, modelID}`, `messageID?`; output: user `message` + `parts`. Whole-message text match is feasible |
| Compaction control | Plugin types, `Hooks."experimental.session.compacting"` | Input `sessionID`; output `context: string[]` (appended to compaction prompt) and optional `prompt` (replaces it). Doc comment: "Called before session compaction starts" |
| Auto-continue control | Plugin types, `Hooks."experimental.compaction.autocontinue"` | Input includes full `model: Model`, `message`, `overflow`; output `enabled` (default `true`) |
| Plugin layout precedent | `~/.config/opencode/plugins/caveman/` | `package.json` + `plugin.js` (+ `server.js`); repo Phase 1 mirrors this under `harness/opencode/plugins/handoff/` |

## Decisions from spike

1. **Occupancy formula.** Occupancy = latest step-finish event's
   `tokens.input + tokens.cache.read + tokens.output + tokens.reasoning`.
   This approximates the next request's context size. Cumulative sums are
   cost accounting only and must not drive triggers (they double-count
   resent context).
2. **Window resolution.** `chat.message` exposes only model IDs, not the
   limit. The plugin must cache the model catalog from the `config` hook
   (`Hooks.config` receives the full `Config`) at init and resolve
   `limit.context` by `providerID/modelID`. Fallback when unresolved:
   absolute 120k occupancy (per plan).
3. **Manual word execution point.** Detection in `chat.message`; execution
   deferred to turn end when no tool/subagent is active (track via
   `tool.execute.after` / step-finish events). Never mid-turn.

## Not verified live (Phase 1 pilot must confirm)

- Occupancy formula vs the OpenCode UI context meter in a long session
  (tolerance: within ~2% or recalibrate).
- `config` hook actually carries resolved `limit.context` values for the
  configured providers (vs catalog defaults).
- Firing order and reliability of `experimental.session.compacting` and
  `experimental.compaction.autocontinue` around a real compaction, and
  whether `message.updated` step-finish events arrive for every step in
  subagent sessions (plugin must ignore or separately tag subagents).
- Cache-read accounting on providers that report `cache.read = 0` despite
  caching (occupancy may then under-read; mitigated by the 82% hard tier
  margin and plateau/manual triggers).

## Conclusion

All four required inputs exist in the installed plugin/SDK surface. No
upstream changes needed. Proceed to T2/T3 (protocol + template + schema);
plugin implementation is Phase 1 Task T4.
