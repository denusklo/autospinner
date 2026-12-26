'use strict';
const assert = require('node:assert/strict');
const {runPuzzle} = require('./puzzle-mode');
const {verifyPuzzle} = require('./puzzle-route');
const {withWorkClock} = require('./work-clock');   // work order 60: the time budgets of the search count work, not wall time
const darkTs = require('./fixtures/puzzle-route/dark-t.json');

withWorkClock(async () => {
  process.env.ANDROID_SERIAL = 'fixture';
  const cells = [...'FDGDDWFLWWDWLDWLLGWLGDWLFWHLHF'].map(k => 'WFGLDH'.indexOf(k));
  const flags = ['--puzzle','4,2;4,3;2,4;3,4;4,4','--first-combos','5+'];
  let frames=0, drags=0;
  const io = {capture: () => ({w:1080,h:2340, off:0, sequence:++frames}),
    types: () => cells,
    drag: () => {drags++;}};
  await runPuzzle([...flags,'--dry'],io); assert.equal(drags,0);
  await assert.rejects(runPuzzle([...flags,'--board','file'],io),/Unsupported/);
  await assert.rejects(runPuzzle([...flags,'--puzzle-image','archive.png'],io),/requires --dry/);
  await assert.rejects(runPuzzle([...flags,'--dry','--max-path','1'],io),/No verified/);
  frames=0;
  await assert.rejects(runPuzzle(flags,io),/requires --dry/); assert.equal(frames,0);
  await assert.rejects(runPuzzle([...flags,'--after-spin-kill'],io),/Unsupported/);
  assert.equal(drags,0);
  for (const {rows,mask,knownMoves} of darkTs) {
    const types = [...rows.join('')].map(c => 'wfgldh'.indexOf(c));
    const args = ['--puzzle',mask.map(i => `${i%6},${Math.floor(i/6)}`).join(';'),'--dry','--puzzle-type','dark','--first-combos','1+'];
    const input = {...io, types: () => types};
    const result = await runPuzzle([...args,'--time-ms','10000'],input);
    assert(result.path.length-1 <= knownMoves);
    assert.deepEqual(verifyPuzzle(types,mask,result.path,{type:4}), {type:4,combos:result.combos});
    const shortage = Array(30).fill(0);
    for (const i of mask.slice(0,4)) shortage[i] = 4;
    await assert.rejects(runPuzzle(args,{...io,types:()=>shortage}), /need 5 Dark, board has 4: play a setup turn/);
    await assert.rejects(runPuzzle([...args,'--max-path','1'],input), /within budget/);
    await assert.rejects(runPuzzle([...args,'--time-ms','0'],input), /Invalid --time-ms/);
  }
  const line = ['--puzzle','0,0;1,0;2,0;3,0;4,0;5,0','--dry'];
  await assert.rejects(runPuzzle(line,{...io,types:()=>Array.from({length:30},(_,i)=>i%6)}), /need 6 runes of one type/);
  await assert.rejects(runPuzzle(line,{...io,types:()=>Array(30)}), /within budget/);
  const cross = ['--puzzle','cross','--puzzle-type','light'];
  await assert.rejects(runPuzzle(cross,io),/requires --dry/);
  for (let y=1; y<4; y++) for (let x=1; x<5; x++) {
    const center=y*6+x, mask=[center-6,center-1,center,center+1,center+6];
    const types=Array.from({length:30},(_,i)=>(i%6+2*Math.floor(i/6))%3);
    for (const i of mask) types[i]=3;
    const result=await runPuzzle([...cross,'--dry','--max-path','1'],{...io,types:()=>types});
    assert.deepEqual(result.mask,mask); assert.equal(result.type,3);
  }
  await assert.rejects(runPuzzle([...cross,'--dry'],{...io,types:()=>Array(30).fill(1)}),/No verified/);
  // Work order 56: without --first-combos the floor steps down 5+, 4+, 3+, shape only, and says which one it used.
  // arena-1209 battle 1 wave 3 (Water outline 3,1;4,1;5,1;5,2;5,3): 5+ has no route, 3+ has one; the old default gave first=1.
  const logs = [], realLog = console.log; console.log = (...a) => logs.push(a.join(' '));
  const wave3 = JSON.parse(require('node:fs').readFileSync(__dirname + '/fixtures/puzzle-route/arena-1209-b1w3.json', 'utf8'));
  let ladder; try { ladder = await runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry'], {...io, types: () => wave3.types}); } finally { console.log = realLog; }
  assert(ladder.combos >= 3, 'default floor must reach 3+ on the tonight board');
  assert(logs.some(l => /^\[TOS\] PUZZLE_FLOOR=3\+ tried=5\+,4\+,3\+ stepped_down=yes/.test(l)), logs.join('|'));
  logs.length = 0; console.log = (...a) => logs.push(a.join(' '));
  try { await assert.rejects(runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry', '--first-combos', '5+'], {...io, types: () => wave3.types}), /No verified/);
        const shape = await runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry', '--min-total-combos', '2'], {...io, types: () => wave3.types});
        assert(shape.combos >= 1); } finally { console.log = realLog; }
  assert(logs.some(l => /^\[TOS\] PUZZLE_FLOOR=\d\+ tried=/.test(l)));
  // Work order 59: a floor that fails is searched at a growing beam (1200, 2000; issue #97: without the rung 700, which never ran) before the planner steps down; the 5+ floor
  // of this board has no route, and the single-floor run says NOT_FOUND after the ladder.
  const rung = (f) => logs.filter(l => l.startsWith('[TOS] ESCALATE ') && l.includes(' result=short floor=' + f + '+ ')).map(l => +l.match(/beam=(\d+)/)[1]);
  // A rung that has less than 500 ms left is skipped and not printed (review round 1): the printed rungs start at 1200, grow, and each had time.
  const r5 = rung(5);
  assert(r5.length >= 1 && r5[0] === 1200 && r5.every((b, i) => i === 0 || b > r5[i - 1]), logs.join('|'));
  assert(logs.filter(l => /^\[TOS\] ESCALATE /.test(l)).every(l => +l.match(/time_share_ms=(\d+)/)[1] >= 500 || /beam=1200 /.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND after ladder to beam=2000 maxPath=30 \(work budget used\)/.test(l)), logs.join('|'));
  assert(!logs.some(l => /ABORT|MISS|WARNING|INFEASIBLE/i.test(l)), 'ladder lines must not look like a refusal to turn.py');
  // --max-moves cuts every rung (the route limit from the move time and touch profile); the limit is printed
  logs.length = 0; console.log = (...a) => logs.push(a.join(' '));
  let limited; try { limited = await runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry', '--first-combos', '3+', '--max-moves', '20'], {...io, types: () => wave3.types}); } catch (e) { limited = e; } finally { console.log = realLog; }
  assert(logs.some(l => /^\[TOS\] MAX_MOVES=20 /.test(l)), logs.join('|'));
  assert(logs.filter(l => /ESCALATE/.test(l)).every(l => +l.match(/maxPath=(\d+)/)[1] <= 20), logs.join('|'));
  if (!(limited instanceof Error)) assert(limited.path.length - 1 <= 20);
  // explicit --beam / --max-path pin the search: one search, no ESCALATE line, and it says the result is not a proof
  logs.length = 0; console.log = (...a) => logs.push(a.join(' '));
  try { await assert.rejects(runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry', '--first-combos', '5+', '--beam', '300', '--time-ms', '3000'], {...io, types: () => wave3.types}), /No verified/); } finally { console.log = realLog; }
  assert(!logs.some(l => /ESCALATE/.test(l)), logs.join('|'));
  assert(logs.some(l => /^\[TOS\] NOT_FOUND with pinned beam=300 maxPath=30 /.test(l)), logs.join('|'));
  await assert.rejects(runPuzzle(['--puzzle', '3,1;4,1;5,1;5,2;5,3', '--dry', '--first-combos', '5+', '--min-total-combos', '5'], io), /not both/);
  assert.equal(drags,0);
  console.log('Puzzle dispatch checks passed (mock touch only)');
}).catch(err => {console.error(err);process.exitCode=1;});
