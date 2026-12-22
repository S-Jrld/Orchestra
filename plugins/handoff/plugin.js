// orchestra-handoff — OpenCode plugin: token-budgeted context handoff.
//
// Tracks context occupancy from step-finish token fields (message.part.updated
// events), fires tier directives at 55%/70%/82% of the model window, honors
// the standalone word `handoff` / `/handoff` at any occupancy, writes
// checkpoint stubs under <project>/.orchestra/handoffs/, injects a handoff
// checklist into vendor compaction, and blocks auto-continue once after an
// emergency/manual handoff so the new session resumes deliberately.
//
// Protocol: protocols/CONTEXT_HANDOFF.md. Plan: docs/context-handoff-plan.md.
// Model limits are cached from the `config` hook; unknown window falls back
// to an absolute 120k occupancy (Phase 0 spike decision).
// shortcut: subagent suppression matches known specialist agent names only;
// upgrade when OpenCode exposes parent-session linkage to plugins.

import { appendFile, mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

// Tiers fire at min(pct of window, absolute cap). Caps bind only on large
// windows (>=~545k) where % gates fire after context rot has degraded
// quality (Phase 3 calibration; community practice: 300k/450k/600k).
export const TIERS = [
  { level: 1, name: 'advisory', pct: 55, cap: 300000 },
  { level: 2, name: 'soft', pct: 70, cap: 450000 },
  { level: 3, name: 'hard', pct: 82, cap: 600000 },
];
export const FALLBACK_WINDOW = 120000;

const DIRECTIVES = {
  soft:
    '[context-handoff soft 70%] Draft a handoff now per protocols/CONTEXT_HANDOFF.md + templates/HANDOFF.md, update the ACTIVE_TASK.md pointer, then continue only atomic steps. Do not start new phases.',
  hard:
    '[context-handoff HARD 82%] Context budget nearly exhausted. Finish or roll back the current atomic step, write the full handoff + sidecar per schema, update ACTIVE_TASK.md, then STOP and report the handoff path. Do not start new work.',
  manual:
    '[context-handoff MANUAL] User requested handoff. Finish the current atomic step if one is running, then write the full handoff + sidecar per protocols/CONTEXT_HANDOFF.md + templates/HANDOFF.md, update ACTIVE_TASK.md, and STOP. Report the handoff path.',
};

const COMPACTING_CHECKLIST =
  'Before summarizing, write a handoff per Orchestra protocols/CONTEXT_HANDOFF.md + templates/HANDOFF.md: goal/exit predicate, done with command+exit-code evidence, in-flight atomic step, single next step, decisions and rejected alternatives, files touched, blockers, do-not-redo list, branch/HEAD. Save to .orchestra/handoffs/ and point ACTIVE_TASK.md at it. No secrets or PII.';

const SPECIALIST_AGENTS = new Set(['researcher', 'advisor', 'tester', 'reviewer', 'worker']);

export const HandoffPlugin = async (input) => {
  const root = input?.directory || process.cwd();
  const limits = new Map(); // "providerID/modelID" -> context window tokens
  const sessions = new Map();
  let lastSessionID = null;

  const getSession = (sessionID) => {
    if (!sessionID) return null;
    lastSessionID = sessionID;
    if (!sessions.has(sessionID)) {
      sessions.set(sessionID, {
        id: sessionID,
        modelKey: null,
        occupancy: 0,
        fired: 0,
        pendingDirective: null,
        activeTools: 0,
        autocontinueBlocked: false,
      });
    }
    return sessions.get(sessionID);
  };

  const windowFor = (sess) => limits.get(sess.modelKey) ?? null;

  const writeStub = async (sess, tierName, kind) => {
    const dir = join(root, '.orchestra', 'handoffs');
    await mkdir(dir, { recursive: true });
    const win = windowFor(sess);
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    const safeID = sess.id.replace(/[^A-Za-z0-9_-]/g, '').slice(-12) || 'session';
    const file = join(dir, `${stamp}-${tierName}-${safeID}.json`);
    await writeFile(
      file,
      JSON.stringify(
        {
          kind,
          tier: tierName,
          sessionID: sess.id,
          occupancy_tokens: sess.occupancy,
          window_tokens: win,
          window_known: win !== null,
          ts: new Date().toISOString(),
        },
        null,
        2,
      ),
    );
    // Token ledger (Phase 3 T10): one JSONL row per stub for calibration.
    const denom = win ?? FALLBACK_WINDOW;
    const pct = Math.round((sess.occupancy / denom) * 10000) / 100;
    await appendFile(
      join(dir, 'ledger.jsonl'),
      JSON.stringify({
        ts: new Date().toISOString(),
        kind: kind === 'checkpoint' ? 'tier_crossing' : 'manual_handoff',
        tier: tierName,
        model: sess.modelKey || 'unknown',
        occupancy_tokens: sess.occupancy,
        occupancy_pct: pct,
        window_tokens: win,
        window_known: win !== null,
      }) + '\n',
    );
  };

  const checkTiers = async (sess) => {
    const win = windowFor(sess) ?? FALLBACK_WINDOW;
    for (const tier of TIERS) {
      const threshold = Math.min((tier.pct / 100) * win, tier.cap);
      if (sess.occupancy >= threshold && sess.fired < tier.level) {
        sess.fired = tier.level;
        await writeStub(sess, tier.name, 'checkpoint');
        if (tier.name === 'soft') sess.pendingDirective = DIRECTIVES.soft;
        if (tier.name === 'hard') {
          sess.pendingDirective = DIRECTIVES.hard;
          sess.autocontinueBlocked = true;
        }
      }
    }
  };

  const directivePart = (text, sess, messageID) => ({
    type: 'text',
    text,
    id: 'handoff-directive',
    sessionID: sess.id,
    messageID,
  });

  return {
    config: async ({ config }) => {
      const providers = config?.provider || {};
      for (const [pid, prov] of Object.entries(providers)) {
        for (const [mid, model] of Object.entries(prov?.models || {})) {
          const ctx = model?.limit?.context;
          if (typeof ctx === 'number' && ctx > 0) limits.set(`${pid}/${mid}`, ctx);
        }
      }
    },

    event: async ({ event }) => {
      if (event?.type === 'message.part.updated') {
        const part = event.properties?.part;
        if (part?.type === 'step-finish' && part.tokens) {
          const sess = getSession(part.sessionID);
          if (!sess) return;
          const t = part.tokens;
          sess.occupancy =
            (t.input || 0) + (t.cache?.read || 0) + (t.output || 0) + (t.reasoning || 0);
          await checkTiers(sess);
        }
      } else if (event?.type === 'session.compacted') {
        const sess = getSession(event.properties?.sessionID);
        if (sess && sess.fired >= 2) sess.autocontinueBlocked = true;
      }
    },

    'chat.message': async (hookInput, output) => {
      const sess = getSession(hookInput.sessionID);
      if (!sess) return;
      if (hookInput.model) {
        sess.modelKey = `${hookInput.model.providerID}/${hookInput.model.modelID}`;
      }
      const text = (output.parts || [])
        .filter((p) => p.type === 'text')
        .map((p) => p.text || '')
        .join('')
        .trim()
        .toLowerCase();
      const isManualWord = text === 'handoff' || text.startsWith('/handoff');
      const agent = hookInput.agent;
      const suppressed = agent && SPECIALIST_AGENTS.has(agent);

      if (isManualWord && !suppressed) {
        await writeStub(sess, 'manual', 'manual-trigger');
        sess.autocontinueBlocked = true;
        if (sess.activeTools > 0) {
          sess.pendingDirective = DIRECTIVES.manual; // flushed by transform once tools drain
        } else {
          output.parts.push(directivePart(DIRECTIVES.manual, sess, output.message?.id));
        }
        return;
      }
      if (sess.pendingDirective && sess.activeTools === 0) {
        output.parts.push(directivePart(sess.pendingDirective, sess, output.message?.id));
        sess.pendingDirective = null;
      }
    },

    'tool.execute.before': async ({ sessionID }) => {
      const sess = getSession(sessionID);
      if (sess) sess.activeTools += 1;
    },

    'tool.execute.after': async ({ sessionID }) => {
      const sess = getSession(sessionID);
      if (sess) sess.activeTools = Math.max(0, sess.activeTools - 1);
    },

    'experimental.chat.messages.transform': async (_hookInput, output) => {
      const sess = lastSessionID ? sessions.get(lastSessionID) : null;
      if (!sess?.pendingDirective || sess.activeTools > 0) return;
      const messages = output.messages || [];
      for (let i = messages.length - 1; i >= 0; i--) {
        if (messages[i].info?.role === 'user') {
          messages[i].parts.push(
            directivePart(sess.pendingDirective, sess, messages[i].info?.id),
          );
          sess.pendingDirective = null;
          break;
        }
      }
    },

    'experimental.session.compacting': async (_hookInput, output) => {
      output.context = [...(output.context || []), COMPACTING_CHECKLIST];
    },

    'experimental.compaction.autocontinue': async ({ sessionID }, output) => {
      const sess = sessionID ? sessions.get(sessionID) : null;
      if (sess?.autocontinueBlocked) {
        output.enabled = false;
        sess.autocontinueBlocked = false; // consume once
      }
    },
  };
};

export default HandoffPlugin;
