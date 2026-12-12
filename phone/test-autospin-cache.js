'use strict';
// Work order 78: tests of phone/autospin-cache.js (the cache of the offline solver searches). No phone, no network; a search is never started.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const cache = require('./autospin-cache');

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'autospin-cache-'));
const write = (name, text) => { const file = path.join(tmp, name); fs.writeFileSync(file, text); return file; };

test('the key follows every argument and the CONTENT of a board file, not its path or its line ends', () => {
  const a = write('a.board', 'w f g\nl d h\n');
  const b = write('b.board', 'w f g\r\nl d h\r\n');
  const c = write('c.board', 'w f g\nl d d\n');
  const k = args => cache.keyOf(args).key;
  assert.strictEqual(k(['--dry', '--board', a]), k(['--dry', '--board', a]));
  assert.strictEqual(k(['--dry', '--board', a]), k(['--dry', '--board', b]), 'other path, same text (CRLF): same key');
  assert.notStrictEqual(k(['--dry', '--board', a]), k(['--dry', '--board', c]), 'other board text: other key');
  assert.strictEqual(k([`--board=${a}`]), k([`--board=${b}`]));
  assert.notStrictEqual(k([`--board=${a}`]), k([`--board=${c}`]));
  assert.notStrictEqual(k(['--dry', '--first-combos=5+']), k(['--dry', '--first-combos=6+']));
  assert.notStrictEqual(k(['--dry', '--clear-all=f']), k(['--dry', '--clear-all', 'f', '--x']));
});

test('the closure covers autospin.js and what it loads', () => {
  const names = cache.requireClosure(path.join(__dirname, 'autospin.js')).map(f => path.basename(f));
  for (const needed of ['autospin.js', 'parallel.js', 'algorithm.js', 'puzzle-mode.js', 'puzzle-outline.js']) assert.ok(names.includes(needed), `${needed} in ${names.join(',')}`);
});

test('a change in a loaded file changes the closure digest; a change of line ends does not', () => {
  const main = write('main.js', "const x = require('./dep');\n");
  const dep = write('dep.js', 'module.exports = 1;\n');
  const before = cache.closureDigest(main);
  assert.strictEqual(cache.closureDigest(main), before);
  fs.writeFileSync(dep, 'module.exports = 1;\r\n');
  assert.strictEqual(cache.closureDigest(main), before, 'CRLF only');
  fs.writeFileSync(dep, 'module.exports = 22;\n');   // longer: the file size is part of the digest memo key
  assert.notStrictEqual(cache.closureDigest(main), before, 'changed dependency');
  const lazy = write('lazy.js', "function f() { return require('./late'); }\n");
  const late = write('late.js', 'module.exports = 1;\n');
  const d1 = cache.closureDigest(lazy);
  fs.writeFileSync(late, 'module.exports = 33;\n');
  assert.notStrictEqual(cache.closureDigest(lazy), d1, 'a require inside a function counts');
});

test('review L: a computed require() in a loaded file is refused; a comment is not', () => {
  const bad = write('bad.js', "const p = './x';\nmodule.exports = require(p);\n");
  assert.throws(() => cache.requireClosure(bad), /computed require\(\)/);
  const bad2 = write('bad2.js', "module.exports = require(path.join(__dirname, 'x'));\n");
  assert.throws(() => cache.requireClosure(bad2), /computed require\(\)/);
  const fine = write('fine.js', "// require(path) in a comment\nconst a = require('./fine2');\nconst b = x.require(y);\n");
  write('fine2.js', 'module.exports = 1;\n');
  assert.strictEqual(cache.requireClosure(fine).length, 2);
});

test('strict mode: a miss fails with the regeneration line; a call with a wall-clock cap runs for real and is not an error', async () => {
  const saved = process.env.FREEZE_CACHE;
  process.env.FREEZE_CACHE = 'strict';
  try {
    await assert.rejects(() => cache.runAutospin(['--dry', '--board', path.join(tmp, 'no-such.board'), '--first-combos=99+']), /cache miss[\s\S]*regen-test-caches\.js/);
    const real = await cache.runAutospin(['--dry', '--board', path.join(tmp, 'no-such.board'), '--search-ms=5']);
    assert.ok(typeof real.code === 'number' && typeof real.out === 'string');
    const real2 = await cache.runAutospin(['--dry', '--board', path.join(tmp, 'no-such.board'), '--search-ms', '5']);
    assert.ok(typeof real2.code === 'number');
  } finally {
    if (saved === undefined) delete process.env.FREEZE_CACHE; else process.env.FREEZE_CACHE = saved;
  }
});

(async () => {
  let failed = 0;
  for (const t of tests) {
    try { await t.fn(); console.log(`ok   ${t.name}`); } catch (error) { failed++; console.log(`FAIL ${t.name}\n${error.stack}`); }
  }
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
