// Offline tests of the no-kill-by-name extension (work order 111, issue #76): the decision function with EVERY refused and allowed form of the Codex
// test (the same table, .codex/hooks/kill-guard-cases.js), the handler with a fake pi event object, the failure mode, and index.ts wiring (fake pi).
// The command texts are only given as text; nothing is executed. Run: node .pi/extensions/no-kill-by-name/test-logic.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const logic = require('./logic.js');
const shared = require('../../../.codex/hooks/kill-by-name.js');
const guard = require('../../../.codex/hooks/pre-tool-use-guard.js');
const { REFUSED, ALLOWED } = require('../../../.codex/hooks/kill-guard-cases.js');

let count = 0;
async function test(name, fn) { await fn(); count += 1; console.log('PASS ' + name); }

// The event object has the shape of the pi documentation, "tool_call" (docs/extensions.md, section Tool Events):
//   pi.on("tool_call", async (event, ctx) => { // event.toolName - "bash", "read", "write", "edit", etc.
//     // event.toolCallId   // event.input - tool parameters (mutable)
//   and "Return values from `tool_call` control blocking via `{ block: true, reason?: string, terminate?: boolean }`".
let seq = 0;
const bashEvent = command => ({ type: 'tool_call', toolCallId: `call_${++seq}`, toolName: 'bash', input: { command } });
const list = logic.loadList();

(async () => {
  for (const command of REFUSED) {
    await test(`refused: ${command}`, async () => {
      const result = logic.decide('bash', { command }, list);
      assert.ok(result && result.block === true, 'the extension let the command through');
      // the same four checks as test-kill-guard.js
      assert.match(result.reason, /Corrective next step:.*process ID that you started/);
      assert.match(result.reason, /issue 69/);
      assert.match(result.reason, /only NAMES one of these words .* is refused too/);
      assert.match(result.reason, /look first \(a list of processes is one command\), then send the kill by number as a second command, never in the same command as the list/);
      assert.match(result.reason, /write such text with the write tool, or split the word/);
      assert.match(result.reason, /did NOT run/);
      assert.match(result.reason, /git commit -F FILE, gh issue create --body-file FILE, herdr agent prompt PANE "\$\(cat FILE\)"/);   // review 111 L3
    });
  }
  for (const command of ALLOWED) {
    await test(`allowed: ${command}`, async () => { assert.equal(logic.decide('bash', { command }, list), null); });
  }

  await test('both runtimes agree on every command of the table (Codex hook evaluate and pi decide)', async () => {
    for (const command of [...REFUSED, ...ALLOWED]) {
      const codex = guard.evaluate({ hook_event_name: 'PreToolUse', cwd: process.cwd(), tool_name: 'Bash', tool_input: { command } });
      const denied = !!(codex && codex.hookSpecificOutput && codex.hookSpecificOutput.permissionDecision === 'deny');
      assert.equal(!!logic.decide('bash', { command }, list), denied, command);
    }
  });
  await test('ONE source: the Codex hook and the extension use the same list object, and the Codex test reads the same table file', async () => {
    assert.strictEqual(guard.KILL_BY_NAME, shared.KILL_BY_NAME);
    assert.ok(logic.loadList().KILL_BY_NAME.length === shared.KILL_BY_NAME.length && shared.KILL_BY_NAME.length >= 20);
    const codexTest = fs.readFileSync(path.join(__dirname, '..', '..', '..', '.codex', 'hooks', 'test-kill-guard.js'), 'utf8');
    assert.match(codexTest, /= require\('\.\/kill-guard-cases\.js'\);/);
    assert.doesNotMatch(fs.readFileSync(path.join(__dirname, 'logic.js'), 'utf8'), /taskkill|pkill|killall/, 'the extension holds no pattern of its own');
  });

  await test('the Codex denial text is unchanged by the move of the list', async () => {
    const result = guard.evaluate({ hook_event_name: 'PreToolUse', cwd: process.cwd(), tool_name: 'Bash', tool_input: { command: 'taskkill /F /IM node.exe' } });
    assert.equal(result.hookSpecificOutput.permissionDecisionReason,
      `AUTOSPINNER_GUARD: taskkill by image name (/IM) is never allowed (a process is ended by its process ID only; issue 69). Corrective next step: ${shared.KILL_CORRECTIVE}`);
  });

  await test('tools other than bash and powershell pass unchanged, whatever the input says', async () => {
    for (const toolName of ['read', 'write', 'edit', 'grep', 'find', 'ls', 'ask_user', 'mcp_connect']) {
      assert.equal(logic.decide(toolName, { command: 'pkill node', path: 'pkill.md', content: 'taskkill /F /IM node.exe' }, list), null, toolName);
    }
    assert.ok(logic.decide('powershell', { command: 'Stop-Process -Name node -Force' }, list));
    assert.ok(logic.decide('Bash', { command: 'pkill node' }, list));
  });
  await test('a bash input without a command string passes (pi validates its own arguments)', async () => {
    for (const input of [undefined, null, {}, { command: 42 }, { command: null }, { command: ['pkill', 'node'] }]) assert.equal(logic.decide('bash', input, list), null);
  });

  await test('handler, fake pi event of the documented shape: a refused command is blocked, the input is not changed', async () => {
    const handler = logic.makeHandler(() => list, () => assert.fail('no warning expected'));
    const event = bashEvent('taskkill /F /IM node.exe');
    const before = JSON.stringify(event);
    const result = await handler(event, { hasUI: false });
    assert.equal(result.block, true);
    assert.equal(typeof result.reason, 'string');
    assert.equal(result.terminate, undefined);   // the agent reads the reason and continues
    assert.equal(JSON.stringify(event), before);
  });
  await test('handler: an allowed command and other tools return undefined (no block, no rewrite)', async () => {
    const handler = logic.makeHandler(() => list, () => assert.fail('no warning expected'));
    for (const event of [bashEvent('taskkill /PID 1234 /T /F'), bashEvent('git status --short'),
      { type: 'tool_call', toolCallId: 'r1', toolName: 'read', input: { path: 'a.txt' } },
      { type: 'tool_call', toolCallId: 'w1', toolName: 'write', input: { path: 'notes.md', content: 'pkill node is refused' } }]) {
      const before = JSON.stringify(event);
      assert.strictEqual(await handler(event, {}), undefined);
      assert.equal(JSON.stringify(event), before);
    }
  });

  // ---- failure mode: fail OPEN with a visible warning (pi would block EVERY tool call on a throwing handler) ----
  await test('failure: the list cannot be loaded -> bash passes, a warning line is shown, nothing throws', async () => {
    const warnings = [];
    const handler = logic.makeHandler(() => { throw new Error('boom: list missing'); }, (text, ctx) => warnings.push([text, ctx]));
    const ctx = { hasUI: true };
    assert.strictEqual(await handler(bashEvent('pkill node'), ctx), undefined);
    assert.equal(warnings.length, 1);
    assert.match(warnings[0][0], /OFF for this command \(it failed open\): boom: list missing/);
    assert.strictEqual(warnings[0][1], ctx);
    assert.strictEqual(await handler(bashEvent('pkill node'), ctx), undefined);
    assert.equal(warnings.length, 2, 'every unchecked bash call is announced');
  });
  await test('failure: a throwing pattern -> bash passes with a warning; other tools never warn', async () => {
    const warnings = [];
    const broken = { ...list, findKillByName() { throw new TypeError('bad pattern'); } };
    const handler = logic.makeHandler(() => broken, text => warnings.push(text));
    assert.strictEqual(await handler(bashEvent('echo hi'), {}), undefined);
    assert.strictEqual(await handler({ type: 'tool_call', toolCallId: 'r', toolName: 'read', input: {} }, {}), undefined);
    assert.equal(warnings.length, 1);
    assert.match(warnings[0], /bad pattern/);
  });
  await test('failure: even a throwing warning function, a null event and a throwing non-Error never escape', async () => {
    const handler = logic.makeHandler(() => { throw 'a string'; }, () => { throw new Error('warn broke'); });   // eslint-disable-line no-throw-literal
    assert.strictEqual(await handler(bashEvent('x'), undefined), undefined);
    assert.strictEqual(await handler(null, undefined), undefined);
    assert.strictEqual(await handler(undefined, undefined), undefined);
  });
  await test('failure: warnVisible uses ctx.ui.notify with "warning" when there is a UI, and never throws without one', async () => {
    const seen = [];
    const realWrite = process.stderr.write;
    process.stderr.write = chunk => { seen.push(String(chunk)); return true; };
    try {
      const notes = [];
      logic.warnVisible('hello', { hasUI: true, ui: { notify: (text, type) => notes.push([text, type]) } });
      assert.equal(notes.length, 1); assert.equal(notes[0][1], 'warning'); assert.match(notes[0][0], /WARNING hello/);
      assert.equal(seen.length, 0, 'with a UI nothing goes raw to stderr (review 111 L4)');
      logic.warnVisible('no ui', undefined);
      logic.warnVisible('ui throws', { hasUI: true, ui: { notify() { throw new Error('x'); } } });
      logic.warnVisible('first\nsecond line\nthird', { hasUI: false });
    } finally { process.stderr.write = realWrite; }
    assert.equal(seen.length, 3); assert.match(seen[0], /^AUTOSPINNER_GUARD \(pi extension no-kill-by-name\): WARNING no ui\n$/);
    assert.match(seen[2], /WARNING first\n$/, 'one line only (review 111 L4)');
  });
  await test('failure: the warning of a failed list load has the first line of the error only, at most 300 characters (review 111 L4)', async () => {
    const warnings = [];
    const handler = logic.makeHandler(() => { throw new Error("Cannot find module 'x'\nRequire stack:\n- a\n- b"); }, text => warnings.push(text));
    assert.strictEqual(await handler(bashEvent('echo hi'), {}), undefined);
    assert.equal(warnings.length, 1); assert.ok(!/Require stack|\n/.test(warnings[0])); assert.match(warnings[0], /Cannot find module 'x'$/);
    assert.ok(logic.firstLine('x'.repeat(1000)).length <= 303);
  });
  await test('a command with one very long line is not checked: it passes with a visible warning (review 111 L1)', async () => {
    const warnings = [];
    const handler = logic.makeHandler(() => list, text => warnings.push(text));
    for (const unit of ['ps aux | grep x; ', 'wmic process where x ', 'taskkill /PID 1 /F ']) {   // the shapes that make the patterns slow on one line
      const command = unit.repeat(Math.ceil(50000 / unit.length));
      assert.strictEqual(await handler(bashEvent(command), {}), undefined, unit);
    }
    assert.equal(warnings.length, 3); assert.match(warnings[0], /did NOT check this command \(a line is longer than 8000 characters\)/);
    // many short lines are checked as before, however long the whole text is; a refused word in a long text of short lines is still refused
    const manyLines = 'git status --short\n'.repeat(3000) + 'taskkill /F /IM node.exe\n';
    assert.ok(manyLines.length > logic.MAX_LINE && !logic.hasLongLine(manyLines));
    const blocked = await handler(bashEvent(manyLines), {});
    assert.ok(blocked && blocked.block === true);
    assert.equal(warnings.length, 3, 'a checked command does not warn');
    assert.equal(logic.hasLongLine('x'.repeat(logic.MAX_LINE)), false); assert.equal(logic.hasLongLine('x'.repeat(logic.MAX_LINE + 1)), true);
    assert.equal(logic.hasLongLine('short\r\n' + 'y'.repeat(logic.MAX_LINE + 1)), true);
  });
  await test('review 111 M1: the recorder stop inside adb shell is the ONE exception, in the shared list and in the extension', async () => {
    const stop = 'adb -s emulator-5554 shell pk' + 'ill -2 screen' + 'record';
    assert.strictEqual(logic.decide('bash', { command: stop }, list), null);
    assert.strictEqual(await logic.makeHandler(() => list, () => {})(bashEvent(stop), {}), undefined);
    const chained = await logic.makeHandler(() => list, () => {})(bashEvent(`${stop}; pk` + 'ill node'), {});
    assert.ok(chained && chained.block === true, 'a second command in the same line is checked');
    assert.equal(shared.findKillByName('pk' + 'ill -2 screen' + 'record'), 'pkill or killall (they match by name or pattern)');
    assert.equal(shared.findKillByName(stop), null);
    assert.equal(guard.evaluate({ hook_event_name: 'PreToolUse', cwd: process.cwd(), tool_name: 'Bash', tool_input: { command: stop } }), null);   // Codex: the same
  });

  await test('loadList: a missing file and a list of the wrong shape throw (so the handler fails open with a warning)', async () => {
    assert.throws(() => logic.loadList(path.join(__dirname, 'does-not-exist.js')));
    const bad = path.join(__dirname, 'logic.js');   // loads fine but has no findKillByName
    assert.throws(() => logic.loadList(bad), /unexpected shape/);
  });

  // ---- wiring ----
  await test('register: one tool_call handler; the list is loaded at the first bash call (lazy), once', async () => {
    const calls = []; let loads = 0;
    const pi = { on: (name, fn) => calls.push([name, fn]) };
    logic.register(pi, { load: () => { loads += 1; return list; }, warn: () => assert.fail('no warning expected') });
    assert.equal(calls.length, 1); assert.equal(calls[0][0], 'tool_call');
    assert.equal(loads, 0);
    await calls[0][1]({ type: 'tool_call', toolCallId: 'a', toolName: 'read', input: {} }, {});
    assert.equal(loads, 0, 'a read does not load the list');
    assert.equal((await calls[0][1](bashEvent('pkill node'), {})).block, true);
    assert.strictEqual(await calls[0][1](bashEvent('ls'), {}), undefined);
    assert.equal(loads, 1);
  });
  await test('register: a load that fails once is tried again at the next bash call (a repaired file works without a restart)', async () => {
    let n = 0; const warnings = [];
    const calls = []; logic.register({ on: (a, f) => calls.push(f) }, { load: () => { n += 1; if (n === 1) throw new Error('first try fails'); return list; }, warn: t => warnings.push(t) });
    assert.strictEqual(await calls[0](bashEvent('pkill node'), {}), undefined);
    assert.equal((await calls[0](bashEvent('pkill node'), {})).block, true);
    assert.equal(warnings.length, 1);
  });
  await test('independent of the current folder: loads and refuses from the root of the drive, and the list path lies in the repository of this file', async () => {
    const here = process.cwd();
    const repo = path.resolve(__dirname, '..', '..', '..');
    assert.equal(path.dirname(path.dirname(path.dirname(logic.SHARED_LIST))), repo);
    assert.ok(fs.existsSync(logic.SHARED_LIST));
    try {
      process.chdir(path.parse(here).root);
      const fresh = logic.loadList();
      assert.ok(logic.decide('bash', { command: 'killall node' }, fresh));
      assert.equal(logic.decide('bash', { command: 'git status' }, fresh), null);
    } finally { process.chdir(here); }
  });

  await test('index.ts (loaded with the type stripping of node) registers one tool_call handler through the fake pi object', async () => {
    const mod = await import(pathToFileURL(path.join(__dirname, 'index.ts')).href);
    const calls = []; mod.default({ on: (name, fn) => calls.push([name, fn]) });
    assert.equal(calls.length, 1); assert.equal(calls[0][0], 'tool_call');
    assert.equal((await calls[0][1](bashEvent('Stop-Process -Name node'), {})).block, true);
    assert.strictEqual(await calls[0][1](bashEvent('Stop-Process -Id 1234'), {}), undefined);
  });
  await test('index.ts: a pi object that throws in on() does not escape the default export', async () => {
    const mod = await import(pathToFileURL(path.join(__dirname, 'index.ts')).href);
    const realWrite = process.stderr.write; let line = '';
    process.stderr.write = chunk => { line += String(chunk); return true; };
    try { mod.default({ on() { throw new Error('pi on() broke'); } }); } finally { process.stderr.write = realWrite; }
    assert.match(line, /WARNING not loaded: pi on\(\) broke/);
  });

  console.log(`NO_KILL_BY_NAME_TESTS PASS ${count}`);
})().catch(error => { console.log(`FAIL: ${error && error.stack || error}`); console.log('NO_KILL_BY_NAME_TESTS FAIL'); process.exit(1); });
