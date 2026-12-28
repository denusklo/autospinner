'use strict';
/*
Issue #155 (the last open point) and #193: what the search for the shapes of five runes (L, T, +: --l-groups, --shape-groups) gives on 60 recorded boards. A measurement, no product code: no tool, no service and
no solver file calls it. It runs the program itself (autospin.js), and an own replay judges each path: no code of the search counts here.

  node phone/bench-groups.js [--shapes=L,T,+] [--counts=1,2,3] [--moves=57] [--states=6000000 | --ms=2000] [--boards=60] [--jobs=2] [--out=FILE]     one line for each shape and number of groups
  node phone/bench-groups.js --compare=OLD,NEW                                                                                             two files of --out: the plans before and after a change

  --states   the work budget: the plans do not depend on the machine or on its load (6,000,000 is the budget of the fast speed). --ms: the real time limits of the tools instead.
  --moves    the route limit in cells (57: `Move time` 2.5 s, 45: 2 s, 32: 1.5 s)
The boards (fixtures/groups/boards.json) are 60 recorded ones as letters (w f g l d h, five rows of six): 40 of the tools and 20 of the owner's battles with the app.
*/
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const SHAPES = { L: [[0, 0], [0, 1], [0, 2], [1, 2], [2, 2]], T: [[0, 0], [1, 0], [2, 0], [1, 1], [1, 2]], '+': [[1, 0], [0, 1], [1, 1], [2, 1], [1, 2]] };
const drawn = cells => { const x = Math.min(...cells.map(c => c[0])), y = Math.min(...cells.map(c => c[1])); return cells.map(c => `${c[0] - x},${c[1] - y}`).sort().join(' '); };
const DRAWN = Object.fromEntries(Object.entries(SHAPES).map(([name, cells]) => [name, new Set([0, 1, 2, 3].map(turns => { let c = cells; for (let i = 0; i < turns; i++) c = c.map(([x, y]) => [-y, x]); return drawn(c); }))]));

/** The groups of the first batch of BOARD (30 letters): [[x, y], ...] each. */
function firstBatch(board) {
  const at = (x, y) => (x >= 0 && x < 6 && y >= 0 && y < 5 ? board[y * 6 + x] : null), clears = new Set(), groups = [];
  for (let y = 0; y < 5; y++) for (let x = 0; x < 6; x++) for (const [dx, dy] of [[1, 0], [0, 1]]) {
    if (at(x, y) === at(x + dx, y + dy) && at(x, y) === at(x + 2 * dx, y + 2 * dy)) for (let i = 0; i < 3; i++) clears.add(`${x + i * dx},${y + i * dy}`);
  }
  while (clears.size) {
    const group = [], todo = [clears.values().next().value];
    clears.delete(todo[0]);
    while (todo.length) {
      const [x, y] = todo.pop().split(',').map(Number);
      group.push([x, y]);
      for (const [u, v] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) if (at(u, v) === at(x, y) && clears.delete(`${u},${v}`)) todo.push(`${u},${v}`);
    }
    groups.push(group);
  }
  return groups;
}
/** What the PATH (`x,y x,y ...`) does on ROWS: { shapes, combos (first batch), corners, moves }. */
function judge(rows, route, shape) {
  const board = [...rows.replace(/\//g, '')], cells = route.split(' ').map(c => c.split(',').map(Number)), ways = [];
  for (let i = 1; i < cells.length; i++) {
    const [[x, y], [u, v]] = [cells[i - 1], cells[i]];
    if (Math.abs(x - u) + Math.abs(y - v) !== 1) throw Error(`a step that is not one cell: ${cells[i - 1]} to ${cells[i]}`);
    [board[y * 6 + x], board[v * 6 + u]] = [board[v * 6 + u], board[y * 6 + x]];
    ways.push(`${u - x},${v - y}`);
  }
  const groups = firstBatch(board);
  return { shapes: groups.filter(g => DRAWN[shape].has(drawn(g))).length, combos: groups.length, corners: ways.filter((way, i) => i > 0 && way !== ways[i - 1]).length, moves: ways.length };
}

/** One run of the program: { board, shape, count, path, seconds, cut, ...judge }. */
function run(folder, { name, rows }, shape, count, limits) {
  const file = path.join(folder, name.replace(/\W/g, '-') + '.txt'), began = performance.now();
  if (!fs.existsSync(file)) fs.writeFileSync(file, rows.split('/').map(r => [...r].join(' ')).join('\n') + '\n');
  const option = shape === 'L' ? `--l-groups=${count}` : `--shape-groups=${shape},${count}`;
  return new Promise((done, fail) => {
    const child = spawn(process.execPath, [path.join(__dirname, 'autospin.js'), '--board', file, '--dry', option, ...limits]), text = [];
    child.stdout.on('data', part => text.push(part));
    child.on('error', fail);
    child.on('close', () => {
      const said = Buffer.concat(text).toString('utf8'), route = (/^\[TOS\] PATH=(.*)$/m.exec(said) || [])[1] ?? null;
      done({ board: name, shape, count, path: route, seconds: Math.round((performance.now() - began) / 100) / 10, cut: said.includes('stopped_by=time'), why: route ? null : (/ABORT=[^\n]{0,120}/.exec(said) || ['no plan'])[0], ...(route ? judge(rows, route, shape) : {}) });
    });
  });
}
const mean = (list, name) => (list.reduce((n, r) => n + r[name], 0) / list.length).toFixed(name === 'combos' ? 2 : 1);
function line(rows) {
  const plans = rows.filter(r => r.path), wrong = plans.filter(r => r.shapes < r.count).length, { shape, count } = rows[0], seconds = rows.map(r => r.seconds).sort((a, b) => a - b);
  return `${shape} x${count}: a path on ${plans.length} of ${rows.length}` + (plans.length ? `, combos in the first batch ${mean(plans, 'combos')}, corners ${mean(plans, 'corners')}, steps ${mean(plans, 'moves')}` : '')
    + `, seconds ${seconds[seconds.length >> 1]} (${seconds.at(-1)} at most)${rows.some(r => r.cut) ? `, cut by the time ${rows.filter(r => r.cut).length}` : ''}${wrong ? `, WRONG ${wrong}` : ''}`;
}
/** Two files of --out, plan by plan. */
function compare(before, after) {
  const read = file => new Map(fs.readFileSync(file, 'utf8').trim().split('\n').map(l => JSON.parse(l)).map(r => [`${r.shape} x${r.count} ${r.board}`, r])), [old, now] = [read(before), read(after)], sets = new Map();
  for (const [key, was] of old) if (now.has(key)) sets.set(key.slice(0, 4), [...(sets.get(key.slice(0, 4)) ?? []), [was, now.get(key)]]);
  return [...sets].map(([set, pairs]) => {
    const both = pairs.filter(([a, b]) => a.path && b.path), n = test => both.filter(([a, b]) => test(a, b)).length;
    return `${set}: ${pairs.length} boards, a path before on ${pairs.filter(([a]) => a.path).length}, now on ${pairs.filter(([, b]) => b.path).length}; the same path ${n((a, b) => a.path === b.path)}; combos ${mean(both.map(p => p[0]), 'combos')} before, `
      + `${mean(both.map(p => p[1]), 'combos')} now (fewer on ${n((a, b) => b.combos < a.combos)}); corners ${mean(both.map(p => p[0]), 'corners')} before, ${mean(both.map(p => p[1]), 'corners')} now (more on ${n((a, b) => b.corners > a.corners)}); too few shapes ${n((a, b) => b.shapes < b.count)}`;
  });
}

async function main(args) {
  const value = (name, other) => { const found = args.find(a => a.startsWith(`--${name}=`)); return found === undefined ? other : found.slice(name.length + 3); };
  const wrong = args.find(a => !/^--(?:shapes|counts|moves|states|ms|boards|jobs|out|compare)=./.test(a));
  if (wrong) throw Error(`unknown option ${wrong}`);
  if (value('compare')) return compare(...value('compare').split(',')).forEach(l => console.log(l));
  const boards = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'groups', 'boards.json'), 'utf8')).slice(0, Number(value('boards', 60)));
  const limits = [`--max-moves=${value('moves', 57)}`, ...(value('ms') ? [`--search-ms=${value('ms')}`] : ['--search-ms=0', `--search-states=${value('states', 6000000)}`])], out = value('out'), folder = fs.mkdtempSync(path.join(os.tmpdir(), 'bench-groups-'));
  if (out) fs.writeFileSync(out, '');
  try {
    for (const shape of value('shapes', 'L,T,+').split(',')) for (const count of value('counts', '1,2,3').split(',').map(Number)) {
      const rows = [], todo = [...boards.entries()];
      await Promise.all(Array.from({ length: Number(value('jobs', 2)) }, async () => { for (let next; (next = todo.shift());) rows[next[0]] = await run(folder, next[1], shape, count, limits); }));
      console.log(line(rows));
      if (out) fs.appendFileSync(out, rows.map(r => JSON.stringify(r)).join('\n') + '\n');
    }
  } finally { fs.rmSync(folder, { recursive: true, force: true }); }
}
if (require.main === module) main(process.argv.slice(2)).catch(e => { console.error('bench-groups: ' + e.message); process.exitCode = 1; });
module.exports = { judge, line, compare };
