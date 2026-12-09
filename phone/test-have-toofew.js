'use strict';
// Work order 47: --first-wave-have with 3+ colours and a colour with too few runes answers at once (exit code 4), no search.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const LETTERS = 'wfgldh';
const rows = fs.readFileSync(path.join(__dirname, 'fixtures', 'have-c3-board.txt'), 'utf8').trim().split(/\r?\n/).map(r => r.trim().split(/\s+/));
let keep = 2;
const text = rows.map(r => r.map(t => (t === 'g' && keep-- <= 0 ? 'w' : t)).join(' ')).join('\n');   // leave 2 Wood
const file = path.join(os.tmpdir(), `have-few-${process.pid}.txt`);
fs.writeFileSync(file, text);
const t0 = Date.now();
const r = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--dry', '--board', file, '--first-wave-have=w,f,g,l,d'], { encoding: 'utf8' });
fs.unlinkSync(file);
const out = r.stdout + r.stderr;
assert.strictEqual(r.status, 4, out);
const lines = out.split(/\r?\n/).filter(l => /first-wave-have-too-few/.test(l));
assert.strictEqual(lines.length, 1, out);
assert.match(lines[0], /need 3 Wood, board has 2: play a setup turn/);
assert.ok(!/SOLVE /.test(out), 'no search ran');
assert.ok(Date.now() - t0 < 3000, 'answers at once');
// 2 colours with a short colour keep the old prompt path (--force drops it and goes on)
const r2 = spawnSync(process.execPath, [path.join(__dirname, 'autospin.js'), '--dry', '--board', path.join(__dirname, 'fixtures', 'have-c3-board.txt'), '--first-wave-have=w,f'], { encoding: 'utf8' });
assert.strictEqual(r2.status, 0, r2.stdout);
console.log('PASS test-have-toofew');
