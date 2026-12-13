'use strict';
/**
 * Enhanced race runes (the eye badge), kind `race_badge` (work order 85).
 *
 * The team of slot 1-28 and three preset teams turn runes into enhanced race runes: a round dark badge with an eye sits at the top right of the
 * cell. The user's rule (docs/game/rune-states.md): an enhanced rune plays as its base colour, race runes are known. The rule is DATA
 * (phone/tools/known-kinds.json, with its source); this module is the one reader that applies it. autospin.js (the solver's own check, ABORT=
 * unknown-or-special) and, through the BADGE_* log lines of autospin.js, the gates in special_cells.py, turn.py and status.py use its answer.
 *
 * Two tests, both positive:
 *  1. the picture of the badge: the mean absolute colour difference between the ring of the badge (the dark disc and the gold ring, the same for every race)
 *     and the template (phone/tools/badge-template.json) is below `picture.max_distance`. The emblem in the middle (the eye of the preset teams, the butterfly of the fairy
 *     race, any other race) is not part of the test; it is only NAMED when it is close to a known emblem (`emblem`), else `other`;
 *  2. the base colour under it: the saturated pixels of the cell outside the badge disc vote for the nearest hue band; the cell is read only
 *     when one colour has `min_share` of the votes, the second has at most `max_second_share`, and at least `min_pixels` pixels vote.
 * A badge whose colour is not read with confidence is NOT accepted here (readCell says accepted: false and why). autospin.js then makes ONE decision for the cell: refused and
 * named `Badge?A/B` (also for a cell that the old reader read as a plain colour), except that a Pandora skull keeps the old reading and the skull rule of the gates. Review round 2 added
 * the positive evidence that nothing else is on the cell (badge-overlays.js: envelope of a clean badge rune per colour, GO glyph, END spikes, skull).
 *
 * Sampling: every second pixel of the 1080x2340 frame from the corner of the cell (90x90 samples). A capture of the phone is 540x1170 and is
 * enlarged by nearest neighbour, so these are exactly its pixels.
 */
const fs = require('fs');
const path = require('path');
const overlays = require('./badge-overlays');

const POLICY_FILE = process.env.TOS_KNOWN_KINDS || path.join(__dirname, 'tools', 'known-kinds.json');   // the env name is for the tests of the policy (a copy with another rule)
const TYPE_OF = { water: 0, fire: 1, wood: 2, light: 3, dark: 4, heart: 5 };
const LETTER_OF = ['w', 'f', 'g', 'l', 'd', 'h'];
const NAME_OF = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const CELL = 90;
const WHITE_S = 90, WHITE_V = 170;   // a white stroke of an emblem: low saturation, high value

let loaded = null;

function load() {
  if (loaded) return loaded;
  const kind = JSON.parse(fs.readFileSync(POLICY_FILE, 'utf8')).kinds.race_badge;
  const tplFile = JSON.parse(fs.readFileSync(path.join(__dirname, 'tools', kind.picture.template_file), 'utf8'));
  const rgb = Buffer.from(tplFile.rgb_base64, 'base64');
  const { row0, col0, rows, cols } = tplFile.box;
  if (rgb.length !== rows * cols * 3) throw new Error('badge template: wrong size');
  // the picture test compares the RING (the dark disc and the gold ring, radius ring[0] to ring[1]): they are the same for every race; the emblem inside is only named
  const ringPixels = [], emblemPixels = {};
  for (const name of Object.keys(tplFile.emblems)) emblemPixels[name] = [];
  const emblemRgb = {};
  for (const [name, b64] of Object.entries(tplFile.emblems)) emblemRgb[name] = Buffer.from(b64, 'base64');
  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < cols; i++) {
      const y = row0 + j, x = col0 + i, k = (j * cols + i) * 3;
      const r = Math.hypot(x - tplFile.centre[0], y - tplFile.centre[1]);
      if (r > tplFile.ring[0] && r <= tplFile.ring[1]) ringPixels.push([x, y, rgb[k], rgb[k + 1], rgb[k + 2]]);
      if (r <= tplFile.emblem_radius) for (const name of Object.keys(emblemRgb)) {
        const [, sat, val] = hsv(emblemRgb[name][k], emblemRgb[name][k + 1], emblemRgb[name][k + 2]);
        emblemPixels[name].push([x, y, sat <= WHITE_S && val >= WHITE_V]);   // the white strokes of the emblem
      }
    }
  }
  loaded = { kind, ring: ringPixels, emblems: emblemPixels, centre: tplFile.centre, emblemRadius: tplFile.emblem_radius, bands: kind.colour.hue_bands.map(([from, name]) => [from, TYPE_OF[name]]) };
  return loaded;
}

function policy() {
  return load().kind;
}

/** Hue (0-179, as OpenCV), saturation and value (0-255) of one pixel. */
function hsv(r, g, b) {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  const v = max, s = max === 0 ? 0 : Math.round(255 * d / max);
  let h = 0;
  if (d !== 0) {
    if (max === r) h = 30 * (g - b) / d;
    else if (max === g) h = 60 + 30 * (b - r) / d;
    else h = 120 + 30 * (r - g) / d;
    if (h < 0) h += 180;
  }
  return [h, s, v];
}

function bandOf(h, bands) {
  let type = bands[0][1];
  for (const [from, t] of bands) if (h >= from) type = t;
  return type;
}

/**
 * Read one cell. PIXEL(x, y) -> [r, g, b] on the 1080x2340 frame; LEFT, TOP: the corner of the cell.
 * Returns { present, distance } when there is no badge, else
 * { present: true, distance, accepted, type, letter, share, second, pixels, candidates: [typeA, typeB], why }.
 */
function readCell(pixel, left, top) {
  const { kind, ring, emblems, bands, centre } = load();
  const distanceTo = pixels => {
    let sum = 0;
    for (const [x, y, tr, tg, tb] of pixels) {
      const [r, g, b] = pixel(left + 2 * x, top + 2 * y);
      sum += (Math.abs(r - tr) + Math.abs(g - tg) + Math.abs(b - tb)) / 3;
    }
    return sum / pixels.length;
  };
  const distance = distanceTo(ring);
  if (!(distance < kind.picture.max_distance)) return { present: false, distance };
  // The emblem decides which badge it is. Dice similarity of the white strokes against each known emblem (eye, butterfly ...). A badge of the same look with another
  // emblem (the skull of the Pandora, of briar, the curse badge) is NOT a race badge: it is no kind of ours and the cell keeps the old reading and the old rules.
  let emblem = null, dice = 0;
  for (const [name, pixels] of Object.entries(emblems)) {
    let both = 0, mine = 0, theirs = 0;
    for (const [x, y, white] of pixels) {
      const [r, g, b] = pixel(left + 2 * x, top + 2 * y);
      const [, sat, val] = hsv(r, g, b);
      const cellWhite = sat <= WHITE_S && val >= WHITE_V;
      if (cellWhite) mine++;
      if (white) theirs++;
      if (cellWhite && white) both++;
    }
    const d = (mine + theirs) ? 2 * both / (mine + theirs) : 0;
    if (d > dice) { dice = d; emblem = name; }
  }
  if (dice < kind.picture.min_emblem_dice) return { present: false, distance, unknownEmblem: true, dice };
  const c = kind.colour;
  const votes = [0, 0, 0, 0, 0, 0];
  let n = 0;
  const [cx, cy] = centre;
  for (let y = 0; y < CELL; y++) {
    for (let x = 0; x < CELL; x++) {
      if (Math.hypot(x - cx, y - cy) <= c.body_min_radius) continue;   // the badge itself
      const [r, g, b] = pixel(left + 2 * x, top + 2 * y);
      const [h, s, v] = hsv(r, g, b);
      if (s < c.min_saturation || v < c.min_value) continue;
      votes[bandOf(h, bands)]++;
      n++;
    }
  }
  const ranked = votes.map((count, type) => ({ type, share: n ? count / n : 0 })).sort((a, b) => b.share - a.share);
  const best = ranked[0], second = ranked[1];
  const out = { present: true, distance, emblem, dice, type: best.type, letter: LETTER_OF[best.type], share: best.share, second: second.share, pixels: n,
    candidates: n < c.min_pixels ? [] : [best.type, second.type], accepted: false, why: '' };   // too few votes: no candidates to name
  // Positive evidence that nothing else is on the cell (phone/badge-overlays.js): a clean badge rune of this colour (envelope), no GO tag, no END mark, no skull.
  // It runs whether or not the colour is sure: a skull dirties the vote and the caller must know why.
  const problem = overlays.overlayProblem(pixel, left, top, n >= c.min_pixels ? LETTER_OF[best.type] : null, kind);
  out.core = problem.stats;
  out.overlay = problem.kind;
  if (problem.why) out.why = problem.why;
  else if (n < c.min_pixels) out.why = `only ${n} coloured pixels under the badge (need ${c.min_pixels})`;
  else if (best.share < c.min_share) out.why = `best colour ${NAME_OF[best.type]} has ${best.share.toFixed(2)} of the votes (need ${c.min_share})`;
  else if (second.share > c.max_second_share) out.why = `second colour ${NAME_OF[second.type]} has ${second.share.toFixed(2)} of the votes (at most ${c.max_second_share})`;
  else if (!kind.accept) out.why = 'the policy phone/tools/known-kinds.json does not accept the kind';
  else if (kind.user_answer_needed) out.why = 'the policy phone/tools/known-kinds.json asks for a user answer for the kind (user_answer_needed): the answer store decides, not this reader';
  else out.accepted = true;
  return out;
}

module.exports = { readCell, policy, NAME_OF, LETTER_OF, TYPE_OF };

/**
 * Test and measurement entry (no device, no frame): `node phone/badge-runes.js --crops` reads N crops of 90x90 RGB bytes (24300 bytes each, row-major)
 * from stdin and prints one JSON line per crop: the reading of readCell for a cell whose sampled pixels are that crop.
 */
if (require.main === module) {
  if (process.argv[2] !== '--crops') {
    console.error('usage: node phone/badge-runes.js --crops < crops.rgb   (N crops of 90x90 RGB)');
    process.exit(2);
  }
  const buf = fs.readFileSync(0);
  const size = CELL * CELL * 3;
  if (buf.length === 0 || buf.length % size !== 0) {
    console.error(`stdin must hold whole 90x90 RGB crops (${size} bytes each), got ${buf.length}`);
    process.exit(2);
  }
  for (let k = 0; k < buf.length / size; k++) {
    const base = k * size;
    const pixel = (x, y) => { const i = base + ((y >> 1) * CELL + (x >> 1)) * 3; return [buf[i], buf[i + 1], buf[i + 2]]; };
    const r = readCell(pixel, 0, 0);
    console.log(JSON.stringify(r.present ? { present: true, emblem: r.emblem, dice: r.dice, accepted: r.accepted, letter: r.letter, share: r.share, second: r.second, pixels: r.pixels, distance: r.distance,
      candidates: r.candidates.map(t => NAME_OF[t]), why: r.why } : { present: false, distance: r.distance, unknownEmblem: !!r.unknownEmblem, dice: r.dice }));
  }
}
