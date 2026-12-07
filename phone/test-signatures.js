// Static recognition checks for phone/autospin.js (no device, no module load).
// Run: node phone/test-signatures.js   Exit 0 = pass.
// Replaces prose rules from .claude/harness LESSONS L2/L7/L8/L31/L32/L38/L47/L51/L72
// and PROJECT-FACTS F2/P5/P25/P63: signature collisions, unconfirmed entries,
// one classification path, display precision, binary adb redirects.
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..');
const src = fs.readFileSync(path.join(__dirname, 'autospin.js'), 'utf8');
const lines = src.split(/\r?\n/);
let failures = 0;
function check(name, ok, detail) {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok || !detail ? '' : ': ' + detail}`);
  if (!ok) failures++;
}

// --- parse SIGNATURES ---
const a = lines.findIndex(l => l.startsWith('const SIGNATURES = ['));
let b = a;
while (b < lines.length && !lines[b].startsWith('];')) b++;
const sigs = [];
for (let i = a + 1; i < b; i++) {
  const m = /^\s*\{ type: (\d), (.*)rgb: \[([\d.]+), *([\d.]+), *([\d.]+)\] *\}/.exec(lines[i]);
  if (m) {
    sigs.push({
      line: i + 1, type: +m[1], flags: m[2],
      rgb: [+m[3], +m[4], +m[5]],
      disabled: /disabled: *true/.test(m[2]),
      plain: !/(thorn: *true|shield|electric|iced|frozen)/.test(m[2]),
    });
  } else if (/^\s*\{/.test(lines[i])) {
    check(`SIGNATURES line ${i + 1} parses`, false, lines[i].trim());
  }
}
check('SIGNATURES parsed (>=30 entries)', sigs.length >= 30, `got ${sigs.length}`);
check('rgb values within 0..255', sigs.every(s => s.rgb.every(v => v >= 0 && v <= 255)));

// F2: rune type encoding
check('TYPE_NAMES order is Water,Fire,Wood,Light,Dark,Heart (F2)',
  /const TYPE_NAMES = \['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'\];/.test(src));

// every element has an active plain base signature (L2/L8)
for (let t = 0; t < 6; t++) {
  check(`type ${t} has an active plain base signature`, sigs.some(s => s.type === t && s.plain && !s.disabled));
}

// L51/P45: iced signatures were never validated end to end; none may be active
check('no active iced signature (L51/P45)', !sigs.some(s => /iced: *true/.test(s.flags) && !s.disabled));

// L38/L47/L72/P63: cross-type collision ratchet among ACTIVE signatures.
// Known close pairs (type pair) are allowed below 30; nothing may be closer than 16.
const act = sigs.filter(s => !s.disabled);
const allowed = new Set(['1-5', '4-5', '1-3']);
let minD = Infinity, minPair = '';
const badClose = [];
for (let i = 0; i < act.length; i++) {
  for (let j = i + 1; j < act.length; j++) {
    const p = act[i], q = act[j];
    if (p.type === q.type) continue;
    const d = Math.hypot(p.rgb[0] - q.rgb[0], p.rgb[1] - q.rgb[1], p.rgb[2] - q.rgb[2]);
    if (d < minD) { minD = d; minPair = `lines ${p.line}/${q.line}`; }
    const key = [p.type, q.type].sort().join('-');
    if (d < 30 && !allowed.has(key)) badClose.push(`${key} lines ${p.line}/${q.line} d=${d.toFixed(1)}`);
  }
}
check('min cross-type signature distance >= 16', minD >= 16, `min ${minD.toFixed(1)} at ${minPair}`);
check('no new cross-type pair closer than 30 (allowed: Fire/Heart, Dark/Heart, Fire/Light)',
  badClose.length === 0, badClose.join('; '));

// L32: one classification path. Outside comments, `classify(` is called only from
// classifyBoardCell (plus its own definition).
const code = lines.map(l => l.replace(/\/\/.*$/, '')).join('\n').replace(/\/\*[\s\S]*?\*\//g, '');
const calls = (code.match(/(?<![\w.])classify\(/g) || []).length;
check('classify( has one definition and one call (inside classifyBoardCell) (L32)', calls === 2, `found ${calls}`);

// L31: display precision for chromaticity distances
const ds = /^const distStr = (.*);$/m.exec(src);
if (ds) {
  const distStr = eval(ds[1]); // eslint-disable-line no-eval
  check('distStr shows 4 decimals for chromaticity cells (L31)', distStr({ edgeNoClear: true, dist: 0.12 }) === '0.1200');
  check('distStr shows whole units for raw RGB cells', distStr({ dist: 12.4 }) === '12');
} else {
  check('distStr defined (L31)', false);
}

// L7: no PowerShell/shell redirect of adb binary output
const scanDirs = ['phone', 'phone/tools'];
const bad = [];
for (const d of scanDirs) {
  const dir = path.join(root, d);
  if (!fs.existsSync(dir)) continue;
  for (const f of fs.readdirSync(dir)) {
    if (!/\.(js|py|ps1|sh)$/.test(f)) continue;
    const t = fs.readFileSync(path.join(dir, f), 'utf8');
    if (/adb\s+(exec-out|shell)\s+screencap[^\n|]*\s>\s*\S+/.test(t)) bad.push(`${d}/${f}`);
  }
}
check('no adb screencap output redirected with > (L7)', bad.length === 0, bad.join(', '));

console.log(failures === 0 ? '\nALL SIGNATURE CHECKS PASSED' : `\n${failures} CHECK(S) FAILED`);
process.exit(failures === 0 ? 0 : 1);
