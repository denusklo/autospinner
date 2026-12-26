'use strict';

const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { detectOutline, detectBrackets } = require('./puzzle-outline');
const { planPuzzle, verifyPuzzle, planCross, runeCounts, planPinned, verifyPinned, pinnedFeasibility } = require('./puzzle-route');
const { withWorkClock } = require('./work-clock');

const DEFAULT_FLOOR = 5;
const LADDER_TOTAL_MS = 20000;   // whole ladder, shared by its steps (--time-ms replaces it)
// Work order 70: --combo-policy auto tries the floors of POLICY_TOP_FLOORS above the plan's floor BEFORE the ladder (benchmark on the four recorded
// puzzle waves with the 120-cell route limit: 7+ exists on one of four, 5+ on three). A top floor gets the first two rungs with POLICY_RUNG_MS each
// (7+ was found in the first rung, 2 s of work). The ladder below then runs exactly as without the policy, with its own time: a floor above the plan
// floor never takes time from the floors of the plan.
const POLICY_TOP_FLOORS = [7];
const POLICY_RUNG_MS = 3000;
// Work order 59: without --beam and --max-path every floor is searched at a growing beam and route length before the planner
// steps down to the next floor (the user wants 5+ before 4+). The puzzle search runs against a clock (puzzle-route.js), so the
// work budget of one floor is its share of the time budget, split over the rungs. --max-moves N (cells, the route limit from the
// move time and touch profile) cuts every rung; without it the ladder grows the beam only and keeps the old 30-move route
// (a longer route is not known to fit the move time).
const PUZZLE_LADDER = [[700, 30], [1200, 45], [2000, 60]];
const DEFAULT_FLOOR_MS = 10000;
const NARROW_BELOW_MS = 2500;   // issue #97: a floor with less time than this begins with the narrow rung (measured: better at 500 to 2000 ms for each floor, not at 5000)
const MIN_RUNG_MS = 500;   // a wider rung with less time than this does not search: it is skipped and not printed
const names = ['water', 'fire', 'wood', 'light', 'dark', 'heart'];
function parse(args) {
  const values = new Map();
  for (let i = 0; i < args.length; i++) {
    const key = args[i];
    if (values.has(key)) throw Error(`Duplicate option: ${key}`);
    if (key === '--dry') { values.set(key, true); continue; }
    // Work order 131 (issue #4): --board FILE --start c,r --end c,r = a TYPED board with the GO and END cells of 起結有序 (all three together, see `pin` below).
    if (!['--puzzle', '--puzzle-type', '--puzzle-image', '--first-combos', '--min-total-combos', '--beam', '--max-path', '--max-moves', '--time-ms', '--combo-policy', '--board', '--start', '--end'].includes(key)) throw Error(`Unsupported puzzle option: ${key}`);
    const value = args[++i];
    if (!value || value.startsWith('--')) throw Error(`Missing value for ${key}`);
    values.set(key, value);
  }
  // Work order 131: --board, --start and --end come together or not at all. One or two of them is refused here, where an unknown option was refused before (so `--board FILE`
  // alone ends as it always did: "Unsupported puzzle option").
  const pinKeys = ['--board', '--start', '--end'].filter(key => values.has(key));
  if (pinKeys.length > 0 && pinKeys.length !== 3) throw Error(`Unsupported puzzle option: ${pinKeys[0]} without ${['--board', '--start', '--end'].filter(key => !values.has(key)).join(' and ')} (a typed board is planned only as a shape with the start and end cells: give --board FILE --start c,r --end c,r)`);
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
  const policy = values.get('--combo-policy') ?? 'off';
  if (!['auto', 'off'].includes(policy)) throw Error('Invalid --combo-policy (expected auto or off)');
  // An explicit --first-combos is one floor, and --beam or --max-path pin the search: the policy changes nothing then. The cross search is not in the benchmark.
  const policyOn = policy === 'auto' && combos === undefined && !values.has('--beam') && !values.has('--max-path') && !cross;
  const planFloors = [...new Set([...Array.from({length: Math.max(team - 2, 0)}, (_, i) => team - i).filter(n => n >= 3), 1])];
  const floors = combos !== undefined ? [parseInt(combos)] : planFloors;
  const topFloors = policyOn ? POLICY_TOP_FLOORS.filter(n => n > team) : [];
  const image = values.get('--puzzle-image'), dry = values.has('--dry');
  if (image && !dry) throw Error('--puzzle-image requires --dry; archived images cannot drive the phone');
  if (!dry) throw Error('Puzzle mode requires --dry until live input readiness is verified (no touch)');
  // Work order 131 (issue #4): the shape together with the start and end cells. Only on a typed board, and only with both cells: the reader of this mode refuses a GO or END
  // cell (it is not a plain rune), and a typed board without the marks was never an option of this mode.
  let pin = null;
  if (pinKeys.length === 3) {
    if (cross) throw Error('Unsupported puzzle option: --start and --end with --puzzle cross (a cross has no fixed cells; give the cells of the shape)');
    if (raw === 'auto' && !image) throw Error('A typed board has no outline: give the cells of the shape (--puzzle "c,r;c,r;...") or the capture that shows it (--puzzle-image PNG)');
    const cell = key => { const m = /^([0-5]),([0-4])$/.exec(values.get(key)); if (!m) throw Error(`Invalid ${key} (expected col,row with col 0-5 and row 0-4)`); return { x: +m[1], y: +m[2] }; };
    pin = { board: values.get('--board'), start: cell('--start'), end: cell('--end') };
  }
  const limitGiven = values.has('--max-moves'), limit = integer('--max-moves', 30, 1, 999);
  const pinned = values.has('--beam') || values.has('--max-path');
  return { manual, cross, image, type, floors, pinned, limit, policyOn, team, topFloors, pin,
     beam:integer('--beam',700,1,4000), maxMoves:Math.min(integer('--max-path',30,1,60), limitGiven ? limit : 999), limitGiven,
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
  if (!opt.image && !opt.pin && !process.env.ANDROID_SERIAL) throw Error('Set ANDROID_SERIAL to the verified game phone');
  function observe() {
    if (opt.pin) {
      // Work order 131: the colours are TYPED (io.board refuses a token that is not a plain rune). The capture, when given, is read for the outline only.
      const types = io.board(opt.pin.board);
      if (opt.manual) return { mask: opt.manual, types };
      const shown = archivedImage(opt.image);
      const at = (x, y) => { const i = shown.off + (y * shown.w + x) * 4; return [shown.buf[i], shown.buf[i + 1], shown.buf[i + 2]]; };
      return { mask: detectOutline(at, { brackets: detectBrackets(at) }), types };
    }
    const im = opt.image ? archivedImage(opt.image) : io.capture();
    if (im.w!==1080 || im.h!==2340) throw Error('Unsupported puzzle screen geometry');
    const mask = opt.cross ? null : opt.manual ?? (()=>{const at=(x,y)=>{const i=im.off+(y*im.w+x)*4;return [im.buf[i],im.buf[i+1],im.buf[i+2]];};return detectOutline(at,{brackets:detectBrackets(at)});})();   // work order 77: position brackets are no outline
    return {mask,types:io.types(im)};
  }
  const start=observe();
  let sol = null, mask = null, floor = null;
  const rungs = opt.pinned ? [[opt.beam, opt.maxMoves]]
    : PUZZLE_LADDER.map(([beam, moves]) => [beam, Math.min(moves, opt.limit)]).filter(([b, m], i, all) => all.findIndex(([b2, m2]) => b2 === b && m2 === m) === i);
  if (opt.limitGiven) console.log(`[TOS] MAX_MOVES=${opt.limit} (route limit in cells from the caller; the solver never returns a longer route)`);
  let reached = rungs[0];
  const allFloors = [...opt.topFloors, ...opt.floors];
  const cellText = c => `${c.x},${c.y}`;
  if (opt.pin) {
    // Work order 131: what counting says about the shape with this start and end, before any search. A reason of this kind is a proof (more search time cannot change it).
    console.log(`[TOS] PUZZLE_PIN=start:${cellText(opt.pin.start)} end:${cellText(opt.pin.end)} (typed GO and END cells: the route starts on the start cell and the held rune is released on the end cell)`);
    const feasible = pinnedFeasibility(start.types, start.mask, { type: opt.type, start: opt.pin.start, end: opt.pin.end, maxMoves: Math.max(...rungs.map(([, moves]) => moves)) });
    if (feasible.fatal || feasible.types.length === 0) {
      const reason = feasible.fatal || feasible.reasons.join('; ');
      // Issue #114: what kind of answer it is. `unsupported`: a route can exist, and this planner does not build it. A reason that rests on the rule of the planner is a proof under that rule only.
      const [kind, words] = feasible.unsupported ? ['unsupported', 'not a proof: a route that comes back to its start can exist, and it is not built']
        : ['by-count', feasible.underRule ? 'a proof by counting under the rule of this planner: no rune of the shape colour lies beside the shape. No longer search can change it, but the text of the game does not ask for that rule'
          : 'a proof by counting: no search can change it'];
      console.log(`[TOS] PUZZLE_MASK=${start.mask.map(k => `${k % 6},${Math.floor(k / 6)}`).join(';')} source=${opt.manual ? 'manual' : 'detected'}`);
      console.log(`[TOS] PUZZLE_CANNOT=${kind} ${reason} (${words})`);
      throw Error(`Cannot plan the shape together with the start and end cells: ${reason} (no touch)`);
    }
    if (feasible.reasons.length) console.log(`[TOS] PUZZLE_PIN_COLOURS=${feasible.types.map(t => names[t]).join(',')} can make the shape; ruled out by counting: ${feasible.reasons.join('; ')}`);
  }
  if (opt.policyOn) console.log(`[TOS] POLICY puzzle floors=${allFloors.map(n => n + '+').join(',')} (plan floor ${opt.team}+; the floors above it are tried first, one or two rungs each; a floor that is not met steps down)`);
  const attempt = (f, beam, moves, rungMs) => {
    const tried = {...opt, beam, maxMoves: moves, minCombos: f, timeLimitMs: rungMs};
    const pinOptions = opt.pin ? { ...tried, start: opt.pin.start, end: opt.pin.end } : null;
    const found = opt.pin ? planPinned(start.types, start.mask, pinOptions) : opt.cross ? planCross(start.types, tried) : planPuzzle(start.types, start.mask, tried);
    const m = opt.cross ? found?.mask : start.mask;
    const ok = found && (opt.pin ? verifyPinned(start.types, m, found.path, pinOptions) : verifyPuzzle(start.types, m, found.path, tried));
    if (!opt.pinned) console.log(`[TOS] ESCALATE beam=${beam} maxPath=${moves} result=${ok ? 'met' : 'short'} floor=${f}+ time_share_ms=${rungMs}`);
    reached = [beam, moves];
    mask = m ?? mask;
    if (ok) { sol = found; mask = m; floor = f; }
    return ok;
  };
  top: for (const f of opt.topFloors) {
    for (const [beam, moves] of rungs.slice(0, 2)) if (attempt(f, beam, moves, POLICY_RUNG_MS)) break top;
  }
  // Issue #97: the rungs of a floor. The first and narrowest one never ran here: its share was no whole number, and the search takes no other one (searchDeadline). With a share that is right it takes time from
  // the wide rungs. 100 cases of 28 recorded boards: in the 20 s that the tools give, fewer combos on 2 to 5 cases and more on 0 or 1 (route limits 23 to 120); with --time-ms 8000 or less, more combos in the
  // mean (3.3 to 3.8, and 1.4 to 2.3 for 2000). So a floor with little time begins with it, and the others begin with the second rung, as they did. The search with the start and end cells has all three.
  const floorMs = (opt.timeLimitMs ?? (opt.floors.length === 1 ? DEFAULT_FLOOR_MS : LADDER_TOTAL_MS)) / opt.floors.length;
  const own = opt.pin || rungs.length === 1 || floorMs < NARROW_BELOW_MS ? rungs : rungs.slice(1);
  const ladderEnd = performance.now() + (opt.timeLimitMs ?? LADDER_TOTAL_MS);
  search: for (const [fi, f] of (sol ? [] : opt.floors).entries()) {
    // one time budget for the whole ladder: each floor gets an equal share of the time that is LEFT (time that an early floor
    // does not use goes to the next ones; review 56 L)
    const share = opt.floors.length === 1 ? opt.timeLimitMs : Math.max(1, Math.floor((ladderEnd - performance.now()) / (opt.floors.length - fi)));
    // The rungs split the time that is left; a search that ends early (the beam is exhausted) leaves its time to the next one. The narrow rung, where it runs, may take the whole share.
    const floorEnd = performance.now() + (share ?? DEFAULT_FLOOR_MS);
    for (const [i, [beam, moves]] of own.entries()) {
      const left = Math.max(1, Math.floor(floorEnd - performance.now()));
      const rungMs = rungs.length === 1 ? share : own === rungs && i === 0 ? left : Math.max(1, Math.floor(left / (own.length - i)));
      if (i > 0 && rungMs < MIN_RUNG_MS) continue;
      if (attempt(f, beam, moves, rungMs)) break search;
    }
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
    console.log(opt.pinned
      ? `[TOS] NOT_FOUND with pinned beam=${reached[0]} maxPath=${reached[1]} (--beam/--max-path pin the search: no ladder ran, so this is not a proof)`
      : `[TOS] NOT_FOUND after ladder to beam=${reached[0]} maxPath=${reached[1]} (work budget used)`);
    if (opt.pin) {
      const budget = opt.timeLimitMs ?? (opt.floors.length === 1 ? DEFAULT_FLOOR_MS : LADDER_TOTAL_MS);
      console.log(`[TOS] PUZZLE_CANNOT=not-found no route of at most ${reached[1]} moves from the start ${cellText(opt.pin.start)} to the end ${cellText(opt.pin.end)} that makes the shape was found inside the budget of ${budget} ms = ${100 * budget} states (NOT a proof that none exists; counting does not rule it out)`);
      throw Error('Cannot plan the shape together with the start and end cells: no verified route within budget (no touch)');
    }
    throw Error('No verified exact first-batch puzzle route within budget (no touch)');
  }
  console.log(`[TOS] PUZZLE_FLOOR=${floor === 1 && allFloors.length > 1 ? 'shape-only(1+)' : floor + '+'} tried=${allFloors.slice(0, allFloors.indexOf(floor) + 1).map(n => n + '+').join(',')}${allFloors.length > 1 && floor < Math.max(...allFloors) ? ' stepped_down=yes' : ''}`);
  if (opt.policyOn && floor < opt.team) console.log(`[TOS] POLICY puzzle result is below the plan floor ${opt.team}+: floor reached ${floor === 1 ? 'shape-only(1+)' : floor + '+'}`);
  console.log(`[TOS] PUZZLE_PLAN=${names[sol.type]} first=${sol.combos} moves=${sol.path.length-1} path=${sol.path.map(p=>`${p.x},${p.y}`).join(' ')}`);
  console.log('[TOS] DRY_RUN=1 (no touch sent)');
  return sol;
}
/**
 * Issue #114: the search with the start and end cells (a typed board, dry only) is bounded by work and not by time: 1 ms of its budget stands for 100 states (work-clock.js). So a busy machine gives the same
 * plan, only later. Every other puzzle search reads the clock as before.
 */
const runMode = (args, io) => (args.includes('--start') && args.includes('--end') ? withWorkClock(() => runPuzzle(args, io)) : runPuzzle(args, io));
module.exports = {runPuzzle: runMode, PUZZLE_LADDER};
