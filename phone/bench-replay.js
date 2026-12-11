'use strict';
// Work order 70: independent replay of routes (solver_bench.py). stdin: JSON [{rows: [[type 0-5 x6] x5], path: [[x,y],...], sealed: [col]}];
// stdout: JSON [{first, total}] from BoardSimulator.resolve on the board after the drag (a fresh simulation, not the search's own bookkeeping).
const fs = require('fs');
const { Board, BoardSimulator } = require('../algorithm.js');

const jobs = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = jobs.map(({ rows, path, sealed }) => {
  const board = new Board(6, 5);
  board.fromArray(rows);
  for (let i = 1; i < path.length; i++) {
    if (Math.abs(path[i][0] - path[i - 1][0]) + Math.abs(path[i][1] - path[i - 1][1]) !== 1) return { error: 'step is not orthogonal' };
    board.swap(path[i - 1][0], path[i - 1][1], path[i][0], path[i][1]);
  }
  const sim = BoardSimulator.resolve(board, { sealedColumns: sealed || [] });
  return { first: sim.firstCombos, total: sim.totalCombos };
});
process.stdout.write(JSON.stringify(out));
