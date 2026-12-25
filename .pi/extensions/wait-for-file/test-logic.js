// Offline tests of the wait-for-file logic and of index.ts wiring (fake pi object, fake clock). Run: node .pi/extensions/wait-for-file/test-logic.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const logic = require('./logic.js');
const { platformSkip } = require('../../../docs/shared-harness/platform.js');   // work order 135: the named tests that run on Windows only

let count = 0;
async function test(name, fn) {
  const skip = platformSkip(__filename, name);
  if (skip) { console.log(`SKIP ${name} :: ${skip}`); return; }
  await fn(); count += 1; console.log('PASS ' + name);
}

// Fake clock: sleep advances time and runs scheduled events (file writes, bash end).
function world() {
  let t = 1000;
  const files = new Map(); // abs -> Buffer
  const events = [];
  const tracker = logic.createTracker(() => t);
  const run = () => { for (const e of events) if (!e.done && e.at <= t) { e.done = true; e.fn(); } };
  return {
    tracker, files, now: () => t,
    at(ms, fn) { events.push({ at: t + ms, fn }); },
    sleep: async (ms) => { t += ms; run(); },
    fsApi: {
      statSync(p) { const b = files.get(p); if (!b) throw Object.assign(new Error('ENOENT'), { code: 'ENOENT' }); return { size: b.length, isFile: () => true }; },
      readFileSync(p) { const b = files.get(p); if (!b) throw new Error('ENOENT'); return b; },
    },
  };
}
const cwd = path.resolve(os.tmpdir(), 'wff-cwd');
const png = (extra = 0) => Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0, 0, 0, 0]), Buffer.alloc(extra), Buffer.from('IEND'), Buffer.alloc(4)]);

(async () => {
  await test('file appears after 2 s: the read waits, then goes on', async () => {
    const w = world(); const f = path.join(cwd, 's4.png');
    w.tracker.start('b1', 'bash', { command: 'sleep 2; adb exec-out screencap -p > s4.png' });
    w.at(2000, () => w.files.set(f, png(50)));
    w.at(5000, () => w.tracker.end('b1'));
    const r = await logic.waitForRead({ path: 's4.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.waited, true); assert.equal(r.reason, 'file ready');
    assert.ok(r.ms >= 2300 && r.ms < 2700, String(r.ms));
  });

  await test('file never appears: wait ends when the bash ends, normal error follows (read not blocked)', async () => {
    const w = world();
    w.tracker.start('b1', 'bash', { command: 'sleep 1; echo hi > nope.png' });
    w.at(1000, () => w.tracker.end('b1'));
    const r = await logic.waitForRead({ path: 'nope.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'bash ended, file missing'); assert.ok(r.ms <= 1200);
  });

  await test('never appears and bash never ends: stops at the 120 s cap or the bash timeout', async () => {
    const w = world();
    w.tracker.start('b1', 'bash', { command: 'sleep 999; cp a x.png' });
    let r = await logic.waitForRead({ path: 'x.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'timeout'); assert.ok(r.ms >= 120000 && r.ms < 120300, String(r.ms));
    const w2 = world();
    w2.tracker.start('b2', 'bash', { command: 'sleep 999 > x.png', timeout: 5 });
    r = await logic.waitForRead({ path: 'x.png', cwd, tracker: w2.tracker, fsApi: w2.fsApi, sleep: w2.sleep, now: w2.now });
    assert.equal(r.reason, 'timeout'); assert.ok(r.ms >= 5000 && r.ms < 5300, String(r.ms));
  });

  await test('truncated PNG is not read until IEND is there (and the size is stable)', async () => {
    const w = world(); const f = path.join(cwd, 'a.png');
    w.tracker.start('b1', 'bash', { command: 'cap > a.png' });
    w.at(0, () => w.files.set(f, png(500).subarray(0, 300)));
    w.at(1500, () => w.files.set(f, png(500)));
    w.at(5000, () => w.tracker.end('b1'));
    const r = await logic.waitForRead({ path: 'a.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'file ready'); assert.ok(r.ms >= 1800, String(r.ms));
  });

  await test('growing file waits for a stable size; complete JPEG needs FFD9', async () => {
    const w = world(); const f = path.join(cwd, 'a.jpg');
    w.tracker.start('b1', 'bash', { command: 'x > a.jpg' });
    w.at(0, () => w.files.set(f, Buffer.from([0xff, 0xd8, 1, 2, 3, 4])));
    w.at(800, () => w.files.set(f, Buffer.from([0xff, 0xd8, 1, 2, 3, 4, 5, 0xff, 0xd9])));
    const r = await logic.waitForRead({ path: 'a.jpg', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'file ready'); assert.ok(r.ms >= 1100 && r.ms < 1300, String(r.ms));
    assert.equal(logic.isComplete('x.txt', Buffer.from('abc')), true);
    assert.equal(logic.isComplete('x.png', png(3)), true);
    assert.equal(logic.isComplete('x.png', Buffer.from('hello world, no end')), false);
  });

  await test('no bash in flight: no wait at all (a typo fails at once); other tools are ignored', async () => {
    const w = world();
    let r = await logic.waitForRead({ path: 'typo.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.deepEqual([r.waited, r.ms], [false, 0]);
    w.tracker.start('e1', 'edit', { command: 'x' });
    r = await logic.waitForRead({ path: 'typo.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.waited, false);
    w.tracker.start('b1', 'bash', {}); w.tracker.end('b1');
    r = await logic.waitForRead({ path: 'typo.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.waited, false);
  });

  await test('existing file that a running bash names is read only after that bash ends; unrelated bash: no wait', async () => {
    const w = world(); const f = path.join(cwd, 'run17', 's4.png');
    w.files.set(f, png(10));
    w.tracker.start('b1', 'bash', { command: 'adb exec-out screencap -p > run17/s4.png' });
    w.at(3000, () => w.tracker.end('b1'));
    let r = await logic.waitForRead({ path: 'run17/s4.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'bash ended'); assert.ok(r.ms >= 3000 && r.ms < 3200, String(r.ms));
    const w2 = world(); w2.files.set(f, png(10));
    w2.tracker.start('b2', 'bash', { command: 'sleep 5; echo other.png' });
    r = await logic.waitForRead({ path: 'run17/s4.png', cwd, tracker: w2.tracker, fsApi: w2.fsApi, sleep: w2.sleep, now: w2.now });
    assert.equal(r.waited, false);
  });

  await test('M4: an existing text log is read at once; an existing image or other binary file still waits for the writer', async () => {
    const written = (name, content) => {
      const w = world(); const f = path.join(cwd, name);
      w.files.set(f, content);
      w.tracker.start('b1', 'bash', { command: 'python run.py > ' + name });
      w.at(3000, () => w.tracker.end('b1'));
      return logic.waitForRead({ path: name, cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    };
    for (const name of ['run.log', 'out.txt', 'result.json', 'notes.md', 'rows.csv']) {
      const r = await written(name, Buffer.from('partial output\n'));
      assert.deepEqual([r.waited, r.ms], [false, 0], name);
    }
    for (const name of ['s4.png', 'shot.jpg', 'clip.mp4', 'frame.raw', 'a.zip']) {
      const r = await written(name, Buffer.from([1, 2, 3, 0, 4]));
      assert.equal(r.reason, 'bash ended', name);
      assert.ok(r.ms >= 3000, name);
    }
    // unknown extension: a NUL byte means binary, plain text means text
    let r = await written('dump.xyz', Buffer.from([65, 0, 66]));
    assert.equal(r.reason, 'bash ended');
    r = await written('dump.xyz', Buffer.from('plain text'));
    assert.equal(r.waited, false);
    // review 64: a file that a writer has just truncated to 0 bytes counts as binary (the bash that writes it is waited for) ...
    r = await written('dump.xyz', Buffer.alloc(0));
    assert.equal(r.reason, 'bash ended');
    // ... and a big file with an unknown extension is judged from its first 8 KB, not read whole
    const big = path.join(os.tmpdir(), `wff-big-${process.pid}.xyz`);
    fs.writeFileSync(big, Buffer.concat([Buffer.alloc(16 * 1024, 97), Buffer.from([0])]));   // the NUL is beyond the first 8 KB
    const spy = { ...fs, readFileSync() { throw new Error('the whole file must not be read'); } };
    assert.equal(logic.isBinaryTarget(big, spy), false);
    fs.writeFileSync(big, Buffer.concat([Buffer.from([0]), Buffer.alloc(16 * 1024, 97)]));
    assert.equal(logic.isBinaryTarget(big, spy), true);
    fs.unlinkSync(big);
    // a missing file is still waited for whatever the extension (the log does not exist yet)
    const w = world();
    w.tracker.start('b1', 'bash', { command: 'sleep 1; echo x > new.log' });
    w.at(1000, () => w.files.set(path.join(cwd, 'new.log'), Buffer.from('x\n')));
    w.at(1100, () => w.tracker.end('b1'));
    r = await logic.waitForRead({ path: 'new.log', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.waited, true);
    assert.equal(logic.isBinaryTarget('x.PNG', w.fsApi), true);
    assert.equal(logic.isBinaryTarget('x.Log', w.fsApi), false);
  });

  await test('path normalisation: slashes, case, Git Bash drive paths, absolute vs relative', () => {
    const win = 'win32';
    const abs = 'C:\\Projects\\autospinner\\phone\\screenshots\\run17\\s4.png';
    const c = 'C:\\Projects\\autospinner';
    assert.ok(logic.commandNames('adb ... > phone/screenshots/run17/s4.png', abs, c, win));
    assert.ok(logic.commandNames('adb ... > phone\\screenshots\\RUN17\\S4.png', abs, c, win));
    assert.ok(logic.commandNames('adb ... > /c/Projects/autospinner/phone/screenshots/run17/s4.png', abs, c, win));
    assert.ok(logic.commandNames('adb > "C:/Projects/autospinner/phone/screenshots/run17/s4.png"', abs, c, win));
    assert.ok(logic.commandNames('adb > ./phone/screenshots/run17/s4.png', abs, c, win));
    assert.ok(!logic.commandNames('adb > phone/screenshots/run17/s5.png', abs, c, win));
    assert.equal(logic.norm('C:\\A\\b', 'win32'), 'c:/a/b');
    assert.equal(logic.norm('/c/Users/x', 'linux'), 'c:/Users/x');
  });

  await test('aborted signal ends the wait; a leading @ in the path is ignored', async () => {
    const w = world(); const f = path.join(cwd, 'q.png');
    w.tracker.start('b1', 'bash', { command: 'sleep 9 > q.png' });
    const ac = new AbortController(); ac.abort();
    const r = await logic.waitForRead({ path: '@q.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now, signal: ac.signal });
    assert.equal(r.reason, 'aborted');
    assert.equal(logic.resolveReadPath('@q.png', cwd), f);
  });

  await test('real file system: file written by a real delayed process after 1 s', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wff-'));
    const tracker = logic.createTracker();
    tracker.start('b1', 'bash', { command: 'node writer > out.png' });
    const file = path.join(dir, 'out.png');
    // Work order 60: no upper bound on the elapsed time (a loaded machine delays timers). The bash call ends only after 60 s, so
    // reason 'file ready' proves that the wait ended because of the file, not because of the bash call or the time limit.
    const writer = setTimeout(() => fs.writeFileSync(file, png(100)), 1000);
    const ender = setTimeout(() => tracker.end('b1'), 60000);
    const r = await logic.waitForRead({ path: 'out.png', cwd: dir, tracker });
    clearTimeout(writer); clearTimeout(ender);
    assert.equal(r.reason, 'file ready'); assert.ok(r.ms >= 1250, String(r.ms));
    fs.rmSync(dir, { recursive: true, force: true });
  });

  await test('M1: a missing file that no running bash names does not wait (typo next to a long build)', async () => {
    const w = world();
    w.tracker.start('b1', 'bash', { command: 'pytest -x tests/' });
    const r = await logic.waitForRead({ path: 'notes.md', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.deepEqual([r.waited, r.ms], [false, 0]);
  });

  await test('M2: whole-path match only; an existing file is waited for only when the command writes it', async () => {
    const abs = path.join(cwd, 'run17', 's4.png');
    const n = (cmd, write) => logic.commandNames(cmd, abs, cwd, process.platform, write);
    assert.equal(n('cp a.png run17/data.png', false), false);
    assert.equal(n('cp a.png xrun17/s4.png', false), false);
    assert.equal(n('cat run17/s4.png.bak', false), false);
    assert.equal(n('cat run17/s4.png', false), true);
    assert.equal(n('python analyze.py run17/s4.png', true), false);
    assert.equal(n('cat run17/s4.png | wc', true), false);
    assert.equal(n('adb exec-out screencap -p > run17/s4.png', true), true);
    assert.equal(n('adb exec-out screencap -p >run17/s4.png', true), true);
    assert.equal(n('cmd >> "run17/s4.png"', true), true);
    assert.equal(n('curl -o run17/s4.png http://x', true), true);
    assert.equal(n('x | tee run17/s4.png', true), true);
    assert.equal(n('cp /tmp/a.png run17/s4.png; echo ok', true), true);
    assert.equal(n('cp run17/s4.png /tmp/b.png', true), false);
    assert.equal(n('dd of=run17/s4.png', true), true);
    // existing file, bash only reads it: no wait
    const w = world(); w.files.set(abs, png(10));
    w.tracker.start('b1', 'bash', { command: 'python analyze.py run17/s4.png' });
    return logic.waitForRead({ path: 'run17/s4.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now }).then((r) => assert.equal(r.waited, false));
  });

  await test('M3: ~ and unicode-space paths are never waited for', async () => {
    for (const p of ['~/x.png', '@~/x.png', 'shot\u202F1.png', 'a\u00A0b.png']) {
      const w = world();
      w.tracker.start('b1', 'bash', { command: 'sleep 5 > ' + p });
      const r = await logic.waitForRead({ path: p, cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
      assert.equal(r.waited, false, p);
    }
  });

  await test('L2: realSleep leaves no abort listener behind', async () => {
    const ac = new AbortController();
    let added = 0; let removed = 0;
    const add = ac.signal.addEventListener.bind(ac.signal); const rem = ac.signal.removeEventListener.bind(ac.signal);
    ac.signal.addEventListener = (...a) => { added += 1; return add(...a); };
    ac.signal.removeEventListener = (...a) => { removed += 1; return rem(...a); };
    // waitForRead without sleep option uses the real sleep; one poll then the bash ends
    const tracker = logic.createTracker();
    tracker.start('b1', 'bash', { command: 'x > l2.png' });
    setTimeout(() => tracker.end('b1'), 250);
    await logic.waitForRead({ path: 'l2.png', cwd, tracker, signal: ac.signal });
    assert.ok(added >= 2); assert.equal(added, removed);
  });

  await test('L3: the registered execute() (fake pi): waits, notifies, falls back, delegates', async () => {
    const calls = [];
    const base = async (...a) => { calls.push(a); return { content: 'READ' }; };
    const notes = [];
    const ctx = { cwd, ui: { notify: (m, k) => notes.push([m, k]) } };
    // 1) wait of 0.3 s: notice + base called
    let tracker = logic.createTracker();
    tracker.start('b1', 'bash', { command: 'sleep 0.3 > ex.png' });
    setTimeout(() => tracker.end('b1'), 300);
    let fakeLogic = { waitForRead: async () => ({ waited: true, ms: 6200 }) };
    let exec = logic.makeExecute(base, tracker, () => fakeLogic);
    let res = await exec('id', { path: 'dir/s4.png' }, undefined, null, ctx);
    assert.equal(res.content, 'READ'); assert.deepEqual(notes, [['read waited 6.2 s for s4.png', 'info']]);
    assert.equal(calls[0][0], 'id');
    // 2) short wait (< 200 ms): no notice
    notes.length = 0;
    fakeLogic = { waitForRead: async () => ({ waited: true, ms: 150 }) };
    exec = logic.makeExecute(base, tracker, () => fakeLogic);
    await exec('id', { path: 's.png' }, undefined, null, ctx);
    assert.equal(notes.length, 0);
    // 3) the wait throws: plain read still runs
    fakeLogic = { waitForRead: async () => { throw new Error('boom'); } };
    exec = logic.makeExecute(base, tracker, () => fakeLogic);
    assert.equal((await exec('id', { path: 's.png' }, undefined, null, ctx)).content, 'READ');
    // 4) getLogic throws, notify throws, ctx missing: still plain read
    exec = logic.makeExecute(base, tracker, () => { throw new Error('x'); });
    assert.equal((await exec('id', { path: 's.png' }, undefined, null, undefined)).content, 'READ');
    fakeLogic = { waitForRead: async () => ({ waited: true, ms: 5000 }) };
    exec = logic.makeExecute(base, tracker, () => fakeLogic);
    assert.equal((await exec('id', { path: 's.png' }, undefined, null, { cwd, ui: { notify() { throw new Error('n'); } } })).content, 'READ');
    // 5) no tracker: plain read
    exec = logic.makeExecute(base, null, () => fakeLogic);
    assert.equal((await exec('id', { path: 's.png' }, undefined, null, ctx)).content, 'READ');
  });

  await test('index.ts wiring: read re-registered through makeExecute, no tool_call handler', () => {
    const src = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
    assert.match(src, /registerTool\(\{\s*\.\.\.base/);
    assert.match(src, /makeExecute\(/);
    assert.match(src, /tool_execution_start/); assert.match(src, /tool_execution_end/);
    assert.doesNotMatch(src, /on\("tool_call"/);
  });

  await test('Windows path forms with real path.win32 (only on Windows)', () => {
    const c = 'C:\\Projects\\autospinner';
    const abs = path.resolve(c, 'phone\\screenshots\\run17\\s4.png');
    assert.equal(logic.commandNames('adb > phone\\screenshots\\RUN17\\S4.png', abs, c, 'win32', true), true);
    assert.equal(logic.commandNames('adb > /c/Projects/autospinner/phone/screenshots/run17/s4.png', abs, c, 'win32', true), true);
  });

  console.log(count + ' tests passed');
})().catch((e) => { console.error(e); process.exit(1); });
