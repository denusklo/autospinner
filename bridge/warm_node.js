'use strict';
/*
Work order 120: autospin.js in a node process that was started BEFORE the request (bridge/nodepool.py owns it). The tools start
`node phone/autospin.js ARGS` for every reading and every plan; here the start of node and the load of the solver files are done early.
autospin.js runs unchanged.

  node warm_node.js          one job, then the end, exactly as the process of the tools: used for a SEARCH. The solver keeps rules in
                             process-wide settings (the shield rule), so nothing of one move may stay for the next one.
  node warm_node.js reader   many jobs, one after the other, and only READINGS (--turn-frame --dry --inspect-cells): the module autospin.js is
                             loaded again for every job, the pure picture readers below it stay hot. A job that ends in any other way
                             than with a reading ends the process without a reply: nodepool.py then does the job in a new process.

A job on stdin: two numbers of 4 bytes (big endian), the length of the JSON text and of the input, then the JSON text {"script", "args"}
and the bytes that the script reads from its stdin. A reply of the reader: 4 bytes length, then the text that the script printed.
*/
const fs = require('fs');
const path = require('path');
const util = require('util');
const PHONE = path.join(__dirname, '..', 'phone');
const SCRIPT = path.join(PHONE, 'autospin.js');
for (const name of ['../algorithm.js', './parallel.js', './badge-runes.js', './dissolve-later.js', './puzzle-outline.js']) require(path.join(PHONE, name));

const read = fs.readFileSync;
let input = null;
fs.readFileSync = function (file, ...more) { return file === 0 ? input : read.call(fs, file, ...more); };

function start(job, data) {
  if (path.resolve(job.script) !== SCRIPT) throw Error('warm_node.js runs phone/autospin.js only');
  input = data;
  process.argv = [process.argv[0], SCRIPT, ...job.args];
  delete require.cache[SCRIPT];
  require(SCRIPT);
}

function reading(job, data) {
  if (!['--turn-frame', '--dry', '--inspect-cells'].every(f => job.args.includes(f))) process.exit(3);
  const log = console.log, lines = [];
  console.log = (...a) => { lines.push(util.format(...a)); };
  start(job, data);
  setImmediate(() => {
    console.log = log;
    if (!lines.some(l => /^\[TOS\] (?:ORDINARY_CELLS=|ABORT=)/.test(l))) process.exit(3);
    const text = Buffer.from(lines.map(l => l + '\n').join(''));
    const head = Buffer.alloc(4);
    head.writeUInt32BE(text.length);
    process.stdout.write(Buffer.concat([head, text]));
    next();
  });
}

const reader = process.argv[2] === 'reader';
let chunks = [], have = 0, busy = false;
function next() {
  busy = false;
  if (have < 8) return;
  if (chunks[0].length < 8) chunks = [Buffer.concat(chunks)];
  const textSize = chunks[0].readUInt32BE(0), dataSize = chunks[0].readUInt32BE(4), size = 8 + textSize + dataSize;
  if (have < size) return;
  const all = chunks.length === 1 ? chunks[0] : Buffer.concat(chunks);
  chunks = all.length > size ? [all.subarray(size)] : [];
  have = all.length - size;
  busy = true;
  const job = JSON.parse(all.subarray(8, 8 + textSize).toString('utf8')), data = all.subarray(8 + textSize, size);
  if (reader) reading(job, data); else start(job, data);
}
process.stdin.on('data', chunk => { chunks.push(chunk); have += chunk.length; if (!busy) next(); });
