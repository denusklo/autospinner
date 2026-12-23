'use strict';
/*
Work order 122, for test_gate_area.py: which rows of the frame does the cell reader read? `node -r ./bridge/track_reads.js phone/autospin.js --turn-frame ...` runs the reader unchanged; its input is wrapped, every
index that it asks is noted, and at the end the rows (of the 1080x2340 frame) and columns go to stderr as `READS top bottom left right count`.
*/
const fs = require('fs');
const read = fs.readFileSync;
const WIDTH = 1080;
let top = Infinity, bottom = -1, left = Infinity, right = -1, count = 0, other = new Set();
fs.readFileSync = function (file, ...more) {
  const data = read.call(fs, file, ...more);
  if (file !== 0) return data;
  return new Proxy(data, {
    get(target, name) {
      const i = typeof name === 'string' && /^\d+$/.test(name) ? Number(name) : -1;
      if (i < 0) {
        if (name !== 'length') other.add(String(name));   // a method could read everything: the test refuses it
        return Reflect.get(target, name);
      }
      const pixel = i >> 2, y = Math.floor(pixel / WIDTH), x = pixel % WIDTH;
      if (y < top) top = y;
      if (y > bottom) bottom = y;
      if (x < left) left = x;
      if (x > right) right = x;
      count++;
      return target[i];
    },
  });
};
process.on('exit', () => fs.writeSync(2, `READS ${top} ${bottom} ${left} ${right} ${count} ${[...other].join(',') || '-'}\n`));
