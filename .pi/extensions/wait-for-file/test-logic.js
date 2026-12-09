// Offline tests of the wait-for-file logic and of index.ts wiring (fake pi object, fake clock). Run: node .pi/extensions/wait-for-file/test-logic.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const logic = require('./logic.js');

let count = 0;
async function test(name, fn) { await fn(); count += 1; console.log('PASS ' + name); }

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
    w.tracker.start('b1', 'bash', { command: 'sleep 1; echo hi' });
    w.at(1000, () => w.tracker.end('b1'));
    const r = await logic.waitForRead({ path: 'nope.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'bash ended, file missing'); assert.ok(r.ms <= 1200);
  });

  await test('never appears and bash never ends: stops at the 120 s cap or the bash timeout', async () => {
    const w = world();
    w.tracker.start('b1', 'bash', { command: 'sleep 999' });
    let r = await logic.waitForRead({ path: 'x.png', cwd, tracker: w.tracker, fsApi: w.fsApi, sleep: w.sleep, now: w.now });
    assert.equal(r.reason, 'timeout'); assert.ok(r.ms >= 120000 && r.ms < 120300, String(r.ms));
    const w2 = world();
    w2.tracker.start('b2', 'bash', { command: 'sleep 999', timeout: 5 });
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
    w.tracker.start('b1', 'bash', { command: 'sleep 9' });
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
    setTimeout(() => fs.writeFileSync(file, png(100)), 1000);
    setTimeout(() => tracker.end('b1'), 3000);
    const r = await logic.waitForRead({ path: 'out.png', cwd: dir, tracker });
    assert.equal(r.reason, 'file ready'); assert.ok(r.ms >= 1250 && r.ms < 2500, String(r.ms));
    fs.rmSync(dir, { recursive: true, force: true });
  });

  await test('index.ts wiring: read is re-registered, tracked by execution events, falls back on errors', () => {
    const src = fs.readFileSync(path.join(__dirname, 'index.ts'), 'utf8');
    assert.match(src, /registerTool\(\{\s*\.\.\.base/);
    assert.match(src, /tool_execution_start/); assert.match(src, /tool_execution_end/);
    assert.match(src, /catch \{ \/\* fall back to the normal read \*\/ \}/);
    assert.doesNotMatch(src, /on\("tool_call"/);
    assert.match(src, /return base\.execute\(/);
  });

  console.log(count + ' tests passed');
})().catch((e) => { console.error(e); process.exit(1); });
