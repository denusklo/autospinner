'use strict';

const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { detectOutline } = require('./puzzle-outline');
const { planPuzzle, verifyPuzzle, planCross, runeCounts } = require('./puzzle-route');

const DEFAULT_FLOOR = 5;
const LADDER_TOTAL_MS = 20000;   // whole ladder, shared by its steps (--time-ms replaces it)
const names = ['water', 'fire', 'wood', 'light', 'dark', 'heart'];
function parse(args) {
  const values = new Map();
  for (let i = 0; i < args.length; i++) {
    const key = args[i];
    if (values.has(key)) throw Error(`Duplicate option: ${key}`);
    if (key === '--dry') { values.set(key, true); continue; }
    if (!['--puzzle', '--puzzle-type', '--puzzle-image', '--first-combos', '--min-total-combos', '--beam', '--max-path', '--time-ms'].includes(key)) throw Error(`Unsupported puzzle option: ${key}`);
    const value = args[++i];
    if (!value || value.startsWith('--')) throw Error(`Missing value for ${key}`);
    values.set(key, value);
  }
  const integer = (key, def, min, max) => {
    const raw = values.get(key) ?? String(def);
    if (!/^\d+$/.test(raw) || +raw < min || +raw > max) throw Error(`Invalid ${key} (expected ${min}..${max})`);
    return +raw;
  };
  const raw = values.get('--puzzle');
  if (!raw) throw Error('Specify --puzzle auto, cross or a semicolon-separated list of col,row cells');
  let manual = null;
  const cross = raw === 'cross';
  if (raw !== 'auto' && !cross) {
    manual = raw.split(';').map(s => { if (!/^[0-5],[0-4]$/.test(s)) throw Error(`Invalid puzzle cell: ${s}`); return +s[2]*6 + +s[0]; }).sort((a,b)=>a-b);
    if (new Set(manual).size !== manual.length) throw Error('Repeated puzzle cell');
  }
  const type = values.has('--puzzle-type') ? names.indexOf(values.get('--puzzle-type').toLowerCase()) : null;
  if (type === -1) throw Error('Unknown puzzle rune type');
  // Work order 56: without --first-combos the combo floor is the plan's or the team's (--min-total-combos N, stage plan field
  // min_total_combos; default DEFAULT_FLOOR, the Pandora team needs 5) and the planner steps down N+, ..., 3+ and then to the
  // shape alone (1+). An explicit --first-combos N+ is ONE floor, no stepping down. The floor used is printed (PUZZLE_FLOOR=).
  if (values.has('--first-combos') && values.has('--min-total-combos')) throw Error('Use --first-combos (one floor) or --min-total-combos (stepping down), not both');
  const combos = values.get('--first-combos');
  if (combos !== undefined && !/^(?:[1-9]|10)\+$/.test(combos)) throw Error('Puzzle mode accepts a combo floor, e.g. --first-combos 5+');
  const team = integer('--min-total-combos', DEFAULT_FLOOR, 1, 10);
  const floors = combos !== undefined ? [parseInt(combos)] : [...new Set([...Array.from({length: Math.max(team - 2, 0)}, (_, i) => team - i).filter(n => n >= 3), 1])];
  const image = values.get('--puzzle-image'), dry = values.has('--dry');
  if (image && !dry) throw Error('--puzzle-image requires --dry; archived images cannot drive the phone');
  if (!dry) throw Error('Puzzle mode requires --dry until live input readiness is verified (no touch)');
  return { manual, cross, image, type, floors, beam:integer('--beam',700,1,4000), maxMoves:integer('--max-path',30,1,60),
    timeLimitMs:values.has('--time-ms') ? integer('--time-ms',0,1,60000) : undefined };
}

function archivedImage(file) {
  const png = fs.readFileSync(file);
  if (png.length < 24 || png.subarray(0,8).toString('hex') !== '89504e470d0a1a0a' || png.readUInt32BE(16)!==1080 || png.readUInt32BE(20)!==2340) throw Error('Expected a 1080x2340 PNG');
  const buf = execFileSync('ffmpeg',['-nostdin','-v','error','-f','image2pipe','-c:v','png','-i','pipe:0','-frames:v','1','-f','rawvideo','-pix_fmt','rgba','pipe:1'],{input:png,maxBuffer:16*1024*1024});
  if (buf.length!==1080*2340*4) throw Error('Incomplete decoded frame');
  return {buf,w:1080,h:2340,off:0};
}

async function runPuzzle(args, io) {
  const opt = parse(args);
  if (!opt.image && !process.env.ANDROID_SERIAL) throw Error('Set ANDROID_SERIAL to the verified game phone');
  function observe() {
    const im = opt.image ? archivedImage(opt.image) : io.capture();
    if (im.w!==1080 || im.h!==2340) throw Error('Unsupported puzzle screen geometry');
    const mask = opt.cross ? null : opt.manual ?? detectOutline((x,y)=>{const i=im.off+(y*im.w+x)*4;return [im.buf[i],im.buf[i+1],im.buf[i+2]];});
    return {mask,types:io.types(im)};
  }
  const start=observe();
  let sol = null, mask = null, floor = null;
  for (const f of opt.floors) {
    // one time budget for the whole ladder (review): each step gets an equal share
    const share = opt.floors.length === 1 ? opt.timeLimitMs : Math.max(1, Math.floor((opt.timeLimitMs ?? LADDER_TOTAL_MS) / opt.floors.length));
    const tried = {...opt, minCombos: f, timeLimitMs: share};
    const found = opt.cross ? planCross(start.types, tried) : planPuzzle(start.types, start.mask, tried);
    const m = opt.cross ? found?.mask : start.mask;
    if (found && verifyPuzzle(start.types, m, found.path, tried)) { sol = found; mask = m; floor = f; break; }
    mask = m ?? mask;
  }
  if (mask) console.log(`[TOS] PUZZLE_MASK=${mask.map(k=>`${k%6},${Math.floor(k/6)}`).join(';')} source=${opt.cross?'cross-search':opt.manual?'manual':'detected'}`);
  if (!sol) {
    const counts = runeCounts(start.types);
    const need = opt.cross ? 5 : (mask ?? start.mask).length;
    if (counts) {
      const have = opt.type === null ? Math.max(...counts) : counts[opt.type];
      const name = opt.type === null ? 'runes of one type' : names[opt.type][0].toUpperCase() + names[opt.type].slice(1);
      if (have < need) throw Error(`No verified puzzle route: need ${need} ${name}, board has ${have}: play a setup turn (no touch)`);
    }
    throw Error('No verified exact first-batch puzzle route within budget (no touch)');
  }
  console.log(`[TOS] PUZZLE_FLOOR=${floor === 1 && opt.floors.length > 1 ? 'shape-only(1+)' : floor + '+'} tried=${opt.floors.slice(0, opt.floors.indexOf(floor) + 1).map(n => n + '+').join(',')}${opt.floors.length > 1 && floor < Math.max(...opt.floors) ? ' stepped_down=yes' : ''}`);
  console.log(`[TOS] PUZZLE_PLAN=${names[sol.type]} first=${sol.combos} moves=${sol.path.length-1} path=${sol.path.map(p=>`${p.x},${p.y}`).join(' ')}`);
  console.log('[TOS] DRY_RUN=1 (no touch sent)');
  return sol;
}
module.exports = {runPuzzle};
