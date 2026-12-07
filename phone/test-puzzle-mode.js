'use strict';
const assert = require('node:assert/strict');
const {runPuzzle} = require('./puzzle-mode');
const {verifyPuzzle} = require('./puzzle-route');
const darkTs = require('./fixtures/puzzle-route/dark-t.json');

(async () => {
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
    const args = ['--puzzle',mask.map(i => `${i%6},${Math.floor(i/6)}`).join(';'),'--dry','--puzzle-type','dark'];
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
  assert.equal(drags,0);
  console.log('Puzzle dispatch checks passed (mock touch only)');
})().catch(err => {console.error(err);process.exitCode=1;});
