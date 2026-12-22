// Tests for Orchestra context-handoff OpenCode plugin.
// Run: node --test plugins/handoff/plugin.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readdirSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import plugin from './plugin.js';

const CONFIG = {
  config: {
    provider: {
      testprov: { models: { testmodel: { limit: { context: 100000 } } } },
    },
  },
};

function stepFinish(sessionID, input) {
  return {
    type: 'message.part.updated',
    properties: {
      part: {
        type: 'step-finish',
        id: 'part1',
        sessionID,
        messageID: 'msg1',
        reason: 'stop',
        cost: 0,
        tokens: { input, output: 0, reasoning: 0, cache: { read: 0, write: 0 } },
      },
    },
  };
}

async function setup(useConfig = true) {
  const dir = mkdtempSync(join(tmpdir(), 'handoff-test-'));
  const hooks = await plugin({ directory: dir });
  if (useConfig) await hooks.config(CONFIG);
  return { dir, hooks, handoffsDir: join(dir, '.orchestra', 'handoffs') };
}

async function bindModel(hooks, sessionID = 'ses1') {
  await hooks['chat.message'](
    { sessionID, model: { providerID: 'testprov', modelID: 'testmodel' } },
    { message: { role: 'user' }, parts: [{ type: 'text', text: 'hello' }] },
  );
}

function stubs(handoffsDir) {
  if (!existsSync(handoffsDir)) return [];
  return readdirSync(handoffsDir)
    .filter((f) => f.endsWith('.json'))
    .map((f) => JSON.parse(readFileSync(join(handoffsDir, f), 'utf8')));
}

test('soft tier at 70% writes checkpoint stub, none below 55%', async () => {
  const { hooks, handoffsDir } = await setup();
  await bindModel(hooks);
  await hooks.event({ event: stepFinish('ses1', 50000) }); // 50%
  assert.equal(stubs(handoffsDir).length, 0);
  await hooks.event({ event: stepFinish('ses1', 75000) }); // 75%
  const tiers = stubs(handoffsDir).map((s) => s.tier);
  assert.ok(tiers.includes('soft'), `expected soft stub, got ${tiers}`);
});

test('unknown window falls back to 120k absolute (hard at 130k)', async () => {
  const { hooks, handoffsDir } = await setup(false);
  await hooks.event({ event: stepFinish('ses9', 130000) });
  const tiers = stubs(handoffsDir).map((s) => s.tier);
  assert.ok(tiers.includes('hard'), `expected hard stub, got ${tiers}`);
});

test('standalone word "handoff" at low occupancy triggers manual handoff', async () => {
  const { hooks, handoffsDir } = await setup();
  await bindModel(hooks);
  await hooks.event({ event: stepFinish('ses1', 5000) }); // 5%
  const output = { message: { role: 'user' }, parts: [{ type: 'text', text: 'handoff' }] };
  await hooks['chat.message']({ sessionID: 'ses1' }, output);
  const texts = output.parts.map((p) => p.text || '').join('\n');
  assert.match(texts, /MANUAL/);
  assert.ok(stubs(handoffsDir).some((s) => s.tier === 'manual'));
});

test('word embedded in longer message does not trigger', async () => {
  const { hooks, handoffsDir } = await setup();
  const output = {
    message: { role: 'user' },
    parts: [{ type: 'text', text: 'please explain the handoff process' }],
  };
  await hooks['chat.message']({ sessionID: 'ses1' }, output);
  assert.equal(output.parts.length, 1);
  assert.ok(!stubs(handoffsDir).some((s) => s.tier === 'manual'));
});

test('manual trigger during running tool defers until tool drains', async () => {
  const { hooks } = await setup();
  await hooks['tool.execute.before'](
    { tool: 'bash', sessionID: 'ses1', callID: 'c1', args: {} },
    {},
  );
  const output = { message: { role: 'user' }, parts: [{ type: 'text', text: '/handoff' }] };
  await hooks['chat.message']({ sessionID: 'ses1' }, output);
  assert.equal(output.parts.length, 1, 'directive must be withheld while tool runs');

  await hooks['tool.execute.after'](
    { tool: 'bash', sessionID: 'ses1', callID: 'c1', args: {}, title: '', output: '', metadata: {} },
    { title: '', output: '', metadata: {} },
  );
  const txOutput = { messages: [{ info: { role: 'user' }, parts: [{ type: 'text', text: 'x' }] }] };
  await hooks['experimental.chat.messages.transform']({}, txOutput);
  const texts = txOutput.messages[0].parts.map((p) => p.text || '').join('\n');
  assert.match(texts, /MANUAL/);
});

test('hard tier at 82% queues STOP directive via messages transform', async () => {
  const { hooks } = await setup();
  await bindModel(hooks);
  await hooks.event({ event: stepFinish('ses1', 85000) }); // 85%
  const txOutput = { messages: [{ info: { role: 'user' }, parts: [{ type: 'text', text: 'x' }] }] };
  await hooks['experimental.chat.messages.transform']({}, txOutput);
  const texts = txOutput.messages[0].parts.map((p) => p.text || '').join('\n');
  assert.match(texts, /HARD/);
});

test('compacting hook injects handoff checklist; autocontinue blocked once after manual', async () => {
  const { hooks } = await setup();
  const cOutput = { context: [] };
  await hooks['experimental.session.compacting']({ sessionID: 'ses1' }, cOutput);
  assert.ok(cOutput.context.some((c) => /handoff/i.test(c)));

  const mOutput = { message: { role: 'user' }, parts: [{ type: 'text', text: 'handoff' }] };
  await hooks['chat.message']({ sessionID: 'ses1' }, mOutput);

  const a1 = { enabled: true };
  await hooks['experimental.compaction.autocontinue']({ sessionID: 'ses1' }, a1);
  assert.equal(a1.enabled, false);

  const a2 = { enabled: true };
  await hooks['experimental.compaction.autocontinue']({ sessionID: 'ses1' }, a2);
  assert.equal(a2.enabled, true, 'block consumed after first use');
});

function ledgerRows(handoffsDir) {
  const p = join(handoffsDir, 'ledger.jsonl');
  if (!existsSync(p)) return [];
  return readFileSync(p, 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l));
}

test('absolute token caps bind on 1M window (300k/450k/600k)', async () => {
  const { hooks, handoffsDir } = await setup(false);
  await hooks.config({
    config: { provider: { bigprov: { models: { bigmodel: { limit: { context: 1000000 } } } } } },
  });
  await hooks['chat.message'](
    { sessionID: 'sesB', model: { providerID: 'bigprov', modelID: 'bigmodel' } },
    { message: { role: 'user' }, parts: [{ type: 'text', text: 'hi' }] },
  );
  await hooks.event({ event: stepFinish('sesB', 320000) }); // >300k cap, <55% of 1M
  let tiers = ledgerRows(handoffsDir).map((r) => r.tier);
  assert.ok(tiers.includes('advisory'), `advisory cap must fire at 320k, got ${tiers}`);
  assert.ok(!tiers.includes('soft'));
  await hooks.event({ event: stepFinish('sesB', 500000) }); // >450k cap
  tiers = ledgerRows(handoffsDir).map((r) => r.tier);
  assert.ok(tiers.includes('soft'), `soft cap must fire at 500k, got ${tiers}`);
  await hooks.event({ event: stepFinish('sesB', 650000) }); // >600k cap, <82% of 1M
  tiers = ledgerRows(handoffsDir).map((r) => r.tier);
  assert.ok(tiers.includes('hard'), `hard cap must fire at 650k, got ${tiers}`);
});

test('ledger rows appended on tier crossing and manual trigger', async () => {
  const { hooks, handoffsDir } = await setup();
  await bindModel(hooks);
  await hooks.event({ event: stepFinish('ses1', 75000) });
  const out = { message: { role: 'user' }, parts: [{ type: 'text', text: 'handoff' }] };
  await hooks['chat.message']({ sessionID: 'ses1' }, out);
  const rows = ledgerRows(handoffsDir);
  assert.ok(rows.some((r) => r.kind === 'tier_crossing' && r.tier === 'soft' && r.model === 'testprov/testmodel'));
  assert.ok(rows.some((r) => r.kind === 'manual_handoff' && r.tier === 'manual'));
});
