'use strict';
/**
 * Second layer of the kind race_badge (work order 85, review round 2): POSITIVE evidence that nothing else is on a badge cell.
 *
 * The badge reading (badge-runes.js) says "a race badge, and this colour". It may only turn a cell from refused into accepted when no other mark is on the
 * cell. The old mean-colour reader flags many clean badge cells with `^` (the white badge lifts the mean colour: 148 of 807 clean cells of the butterfly boards), so a flag
 * cannot tell a clean badge cell from a sticky glow, a shock, a GO tag, an END mark or a Pandora skull. So the cell must show what a clean badge cell of its colour shows:
 *
 *  1. ENVELOPE (sticky glow, shock, anything that washes out the rune): the saturation, the value and the gradient of the central disc must lie inside the range that the clean
 *     cells of the same colour of the recorded boards show (phone/tools/known-kinds.json, colour.envelope, written by phone/tools/measure_badge_envelope.py) plus a margin.
 *     A sticky glow (S 1 to 83, gradient 5 to 40) and a shock are far outside it.
 *  2. GO tag, END mark, Pandora skull: three alarms that do not depend on marks.py (ports of its tests, thresholds in known-kinds.json, marks): the white GO glyph (normalised
 *     correlation with the template), the bright-red spikes of the END mark (narrow runs on a ring around the cell) and the grey skull in the lower-right corner.
 *
 * Sampling as in badge-runes.js: every second pixel of the 1080x2340 frame from the corner of the cell, 90x90 samples.
 */
const fs = require('fs');
const path = require('path');

const CELL = 90;
let go = null;

function goTemplate() {
  if (go) return go;
  const file = JSON.parse(fs.readFileSync(path.join(__dirname, 'tools', 'badge-marks.json'), 'utf8')).go;
  const bytes = Buffer.from(file.gray_base64, 'base64');
  if (bytes.length !== file.rows * file.cols) throw new Error('badge-marks.json: wrong GO template size');
  let sum = 0, sum2 = 0;
  for (const b of bytes) { sum += b; sum2 += b * b; }
  go = { rows: file.rows, cols: file.cols, bytes, sum, sum2, n: bytes.length, whiteCount: bytes.filter(b => b > 127).length };
  return go;
}

function hsvInt(r, g, b) {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  const v = max, s = max === 0 ? 0 : Math.round(255 * d / max);
  let h = 0;
  if (d !== 0) {
    if (max === r) h = 30 * (g - b) / d;
    else if (max === g) h = 60 + 30 * (b - r) / d;
    else h = 120 + 30 * (r - g) / d;
    if (h < 0) h += 180;
  }
  return [Math.round(h) % 180, s, v];
}

/** The 90x90 cell as arrays: rgb samples. */
function sampleCell(pixel, left, top) {
  const out = new Array(CELL * CELL);
  for (let y = 0; y < CELL; y++) for (let x = 0; x < CELL; x++) out[y * CELL + x] = pixel(left + 2 * x, top + 2 * y);
  return out;
}

/** Mean S, mean V and mean Sobel gradient of the central disc (radius 20 around 45,45), the same numbers as state_kinds.haze(). */
function coreStats(cell) {
  const gray = new Array(CELL * CELL);
  for (let i = 0; i < gray.length; i++) { const [r, g, b] = cell[i]; gray[i] = (r * 4899 + g * 9617 + b * 1868 + 8192) >> 14; }
  let s = 0, v = 0, grad = 0, n = 0;
  for (let y = 0; y < CELL; y++) {
    for (let x = 0; x < CELL; x++) {
      if (Math.hypot(y - 45, x - 45) > 20) continue;
      const [r, g, b] = cell[y * CELL + x];
      const [, sat, val] = hsvInt(r, g, b);
      s += sat; v += val; n++;
      const p = (dy, dx) => gray[(y + dy) * CELL + x + dx];
      const gx = -p(-1, -1) + p(-1, 1) - 2 * p(0, -1) + 2 * p(0, 1) - p(1, -1) + p(1, 1);
      const gy = -p(-1, -1) - 2 * p(-1, 0) - p(-1, 1) + p(1, -1) + 2 * p(1, 0) + p(1, 1);
      grad += Math.hypot(gx, gy);
    }
  }
  return { s: s / n, v: v / n, g: grad / n };
}

/** Is the core of the cell inside the envelope of the clean badge cells of this colour (letter)? Returns null when it is, else the text. */
function envelopeProblem(stats, letter, policy) {
  const env = policy.colour.envelope && policy.colour.envelope.ranges[letter];
  if (!env) return `no clean badge cell of this colour was measured (${letter}): no envelope`;
  const m = policy.colour.envelope.margin;
  const out = [];
  for (const [key, name] of [['s', 'saturation'], ['v', 'value'], ['g', 'gradient']]) {
    const [lo, hi] = env[key];
    if (stats[key] < lo - m[key] || stats[key] > hi + m[key]) out.push(`${name} ${stats[key].toFixed(0)} outside ${(lo - m[key]).toFixed(0)}..${(hi + m[key]).toFixed(0)}`);
  }
  return out.length ? 'glow or overlay on the rune (the centre of the cell is not that of a clean badge rune): ' + out.join(', ') : null;
}

/** Normalised correlation (TM_CCOEFF_NORMED) of the white GO glyph template with the white mask of the cell; the best of all positions. */
function goScore(cell) {
  const t = goTemplate();
  const white = new Uint8Array(CELL * CELL);
  for (let i = 0; i < white.length; i++) { const [r, g, b] = cell[i]; const [, s, v] = hsvInt(r, g, b); white[i] = (s < 40 && v > 235) ? 255 : 0; }
  let whiteCount = 0;
  for (let i = 0; i < white.length; i++) if (white[i]) whiteCount++;
  if (whiteCount < 0.5 * t.whiteCount) return 0;   // the glyph is a big white block: a cell with far fewer white pixels cannot correlate
  let best = -1;
  const meanT = t.sum / t.n, varT = t.sum2 - t.sum * t.sum / t.n;
  if (varT <= 0) return 0;
  for (let oy = 0; oy + t.rows <= CELL; oy++) {
    for (let ox = 0; ox + t.cols <= CELL; ox++) {
      let sI = 0, sI2 = 0, sIT = 0;
      for (let j = 0; j < t.rows; j++) {
        const row = (oy + j) * CELL + ox, trow = j * t.cols;
        for (let i = 0; i < t.cols; i++) { const w = white[row + i]; if (w) { sI += w; sI2 += w * w; sIT += w * t.bytes[trow + i]; } else { sIT += 0; } }
      }
      const varI = sI2 - sI * sI / t.n;
      if (varI <= 0) continue;
      const score = (sIT - sI * meanT) / Math.sqrt(varI * varT);
      if (score > best) best = score;
    }
  }
  return best;
}

/** Narrow bright-red runs on a ring (radius 43 to 52) around the centre of the cell: the spikes of the END mark (the same test as marks.spike_runs). */
function spikeRuns(pixel, left, top) {
  const red = (xi, yi) => {
    const fx = left + 2 * Math.round(xi), fy = top + 2 * Math.round(yi);
    if (fx < 0 || fx >= 1080 || fy < 1240 || fy >= 2140) return false;   // outside the board: no spike (marks.py pads with zeros)
    const [r, g, b] = pixel(fx, fy);
    const [h, s, v] = hsvInt(r, g, b);
    return (h <= 8 || h >= 172) && s >= 110 && v >= 190;
  };
  const ring = new Array(120).fill(false);
  for (let a = 0; a < 120; a++) {
    const ang = (a * 3) * Math.PI / 180;
    for (const r of [43, 46, 49, 52]) if (red(45 + r * Math.cos(ang), 45 + r * Math.sin(ang))) ring[a] = true;
  }
  if (ring.every(Boolean) || !ring.some(Boolean)) return 0;
  const first = ring.indexOf(false);
  const rolled = ring.slice(first).concat(ring.slice(0, first));
  let runs = 0, len = 0;
  for (const on of [...rolled, false]) {
    if (on) len++;
    else { if (len > 0 && len <= 4) runs++; len = 0; }
  }
  return runs;
}

/** Share of grey bone pixels (S < 60, 90 < V < 210) in the lower-right corner: the Pandora skull (clean badge cells at most 0.03, the skull 0.18). */
function skullGrey(cell) {
  let n = 0, grey = 0;
  for (let y = 45; y < 88; y++) for (let x = 50; x < 88; x++) {
    const [r, g, b] = cell[y * CELL + x];
    const [, s, v] = hsvInt(r, g, b);
    n++;
    if (s < 60 && v > 90 && v < 210) grey++;
  }
  return grey / n;
}

/** Why the cell must not be accepted as a plain badge rune: { kind: 'glow' | 'skull' | 'end' | 'go' | null, why, stats }. The colour letter picks the envelope; with no letter
 *  (the colour vote is not sure) only the three mark alarms run. */
function overlayProblem(pixel, left, top, letter, policy) {
  const cell = sampleCell(pixel, left, top);
  const stats = coreStats(cell);
  const m = policy.marks;
  const skull = skullGrey(cell);
  if (skull >= m.skull_grey_min) return { kind: 'skull', why: `a grey skull look in the lower-right corner (${skull.toFixed(3)} against at most ${m.skull_grey_clean_max} on clean cells): Pandora skull`, stats };
  const runs = spikeRuns(pixel, left, top);
  if (runs >= m.end_runs_min) return { kind: 'end', why: `${runs} bright-red spikes around the cell (clean cells at most ${m.end_runs_clean_max}): END mark`, stats };
  const goCorr = goScore(cell);
  if (goCorr >= m.go_min) return { kind: 'go', why: `the white GO glyph (correlation ${goCorr.toFixed(2)}, clean cells at most ${m.go_clean_max}): GO tag`, stats };
  const glow = letter ? envelopeProblem(stats, letter, policy) : null;
  if (glow) return { kind: 'glow', why: glow, stats };
  return { kind: null, why: null, stats };
}

module.exports = { coreStats, envelopeProblem, goScore, spikeRuns, skullGrey, overlayProblem, sampleCell };
