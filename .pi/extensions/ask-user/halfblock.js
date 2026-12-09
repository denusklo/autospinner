// Picture fallback for terminals without an image protocol (Herdr panes report none): draw a PNG with half-block
// characters. One text cell shows two pixels: "▀" (upper half block) with the foreground colour = the upper pixel and
// the background colour = the lower pixel. 24-bit colour when the terminal says so (COLORTERM=truecolor|24bit), else
// the 256-colour palette. No dependency: the PNG decoder below uses only node:zlib (8 and 16 bit, all colour types, all
// five filters, palette, tRNS ignored; alpha is blended over a dark background; Adam7 interlacing is refused).
// Pure functions; tested by test-form.js. Never used when the terminal can draw real images.
'use strict';

const zlib = require('node:zlib');

const SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const BACKGROUND = [18, 18, 22];        // what a transparent pixel is blended over
const MAX_PIXELS = 16_000_000;           // refuse absurd images (a crop is 180 x 180)

/** Decode a PNG buffer -> { width, height, rgb: Uint8Array(width*height*3) }. Throws an Error on anything it cannot read. */
function decodePng(buffer) {
  if (!Buffer.isBuffer(buffer) || buffer.length < 33 || !buffer.subarray(0, 8).equals(SIGNATURE)) throw new Error('not a PNG');
  let offset = 8;
  let header = null;
  let palette = null;
  const data = [];
  while (offset + 12 <= buffer.length) {
    const length = buffer.readUInt32BE(offset);
    const type = buffer.toString('latin1', offset + 4, offset + 8);
    const body = buffer.subarray(offset + 8, offset + 8 + length);
    if (body.length < length) throw new Error('truncated PNG');
    if (type === 'IHDR') {
      header = { width: body.readUInt32BE(0), height: body.readUInt32BE(4), depth: body[8], color: body[9], interlace: body[12] };
    } else if (type === 'PLTE') palette = body;
    else if (type === 'IDAT') data.push(body);
    else if (type === 'IEND') break;
    offset += 12 + length;
  }
  if (!header || !data.length) throw new Error('PNG without header or data');
  const { width, height, depth, color, interlace } = header;
  if (!width || !height || width * height > MAX_PIXELS) throw new Error('unsupported PNG size');
  if (interlace) throw new Error('interlaced PNG');
  const channels = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 }[color];
  if (!channels || ![1, 2, 4, 8, 16].includes(depth) || (color !== 0 && color !== 3 && depth < 8) || (color === 3 && !palette)) throw new Error('unsupported PNG type');
  const bitsPerPixel = channels * depth;
  const stride = Math.ceil((width * bitsPerPixel) / 8);
  const step = Math.max(1, bitsPerPixel >> 3);                 // bytes per pixel for the filters (1 for sub-byte depths)
  const raw = zlib.inflateSync(Buffer.concat(data));
  if (raw.length < (stride + 1) * height) throw new Error('PNG data too short');
  const image = Buffer.alloc(stride * height);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)];
    const line = raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1));
    const out = image.subarray(y * stride, (y + 1) * stride);
    const prev = y ? image.subarray((y - 1) * stride, y * stride) : null;
    for (let x = 0; x < stride; x++) {
      const a = x >= step ? out[x - step] : 0;
      const b = prev ? prev[x] : 0;
      const c = prev && x >= step ? prev[x - step] : 0;
      let value = line[x];
      if (filter === 1) value += a;
      else if (filter === 2) value += b;
      else if (filter === 3) value += (a + b) >> 1;
      else if (filter === 4) {
        const p = a + b - c;
        const pa = Math.abs(p - a);
        const pb = Math.abs(p - b);
        const pc = Math.abs(p - c);
        value += pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
      } else if (filter !== 0) throw new Error('bad PNG filter');
      out[x] = value & 255;
    }
  }
  const rgb = new Uint8Array(width * height * 3);
  const sample = (y, index) => {                                // sample number `index` of row y, scaled to 0..255 (or the raw index for a palette)
    const row = y * stride;
    if (depth === 8) return image[row + index];
    if (depth === 16) return image[row + index * 2];
    const bit = index * depth;
    return (image[row + (bit >> 3)] >> (8 - depth - (bit & 7))) & ((1 << depth) - 1);
  };
  const scaleGray = (v) => (depth < 8 ? Math.round((v * 255) / ((1 << depth) - 1)) : v);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let r;
      let g;
      let b;
      let alpha = 255;
      if (color === 2 || color === 6) {
        r = sample(y, x * channels); g = sample(y, x * channels + 1); b = sample(y, x * channels + 2);
        if (color === 6) alpha = sample(y, x * channels + 3);
      } else if (color === 3) {
        const i = sample(y, x) * 3;
        if (i + 2 >= palette.length) throw new Error('bad palette index');
        r = palette[i]; g = palette[i + 1]; b = palette[i + 2];
      } else {
        r = g = b = scaleGray(sample(y, x * channels));
        if (color === 4) alpha = sample(y, x * channels + 1);
      }
      const o = (y * width + x) * 3;
      if (alpha === 255) { rgb[o] = r; rgb[o + 1] = g; rgb[o + 2] = b; } else {
        rgb[o] = Math.round((r * alpha + BACKGROUND[0] * (255 - alpha)) / 255);
        rgb[o + 1] = Math.round((g * alpha + BACKGROUND[1] * (255 - alpha)) / 255);
        rgb[o + 2] = Math.round((b * alpha + BACKGROUND[2] * (255 - alpha)) / 255);
      }
    }
  }
  return { width, height, rgb };
}

/** Area-average resample of a decoded image to tw x th pixels. */
function resample(image, tw, th) {
  const { width, height, rgb } = image;
  if (tw === width && th === height) return rgb;
  const out = new Uint8Array(tw * th * 3);
  for (let y = 0; y < th; y++) {
    const y0 = Math.floor((y * height) / th);
    const y1 = Math.max(y0 + 1, Math.ceil(((y + 1) * height) / th));
    for (let x = 0; x < tw; x++) {
      const x0 = Math.floor((x * width) / tw);
      const x1 = Math.max(x0 + 1, Math.ceil(((x + 1) * width) / tw));
      let r = 0;
      let g = 0;
      let b = 0;
      let n = 0;
      for (let yy = y0; yy < y1 && yy < height; yy++) {
        for (let xx = x0; xx < x1 && xx < width; xx++) {
          const o = (yy * width + xx) * 3;
          r += rgb[o]; g += rgb[o + 1]; b += rgb[o + 2]; n += 1;
        }
      }
      const o = (y * tw + x) * 3;
      out[o] = Math.round(r / n); out[o + 1] = Math.round(g / n); out[o + 2] = Math.round(b / n);
    }
  }
  return out;
}

/**
 * The picture as a grid of text cells, each with the colour of its upper and lower pixel.
 * The picture keeps its aspect ratio and fits maxCols x maxRows cells (a cell is 1 pixel wide and 2 pixels high).
 * -> { cols, rows, cells: [row][col] = { top: [r,g,b], bottom: [r,g,b] | null } }
 */
function halfBlockGrid(buffer, maxCols, maxRows) {
  const cols = Math.floor(maxCols);
  const rows = Math.floor(maxRows);
  if (!(cols >= 1 && rows >= 1)) throw new Error('no room for a picture');
  const image = decodePng(buffer);
  const scale = Math.min(cols / image.width, (rows * 2) / image.height);
  const tw = Math.max(1, Math.min(cols, Math.round(image.width * scale)));
  const th = Math.max(1, Math.min(rows * 2, Math.round(image.height * scale)));
  const pixels = resample(image, tw, th);
  const at = (x, y) => [pixels[(y * tw + x) * 3], pixels[(y * tw + x) * 3 + 1], pixels[(y * tw + x) * 3 + 2]];
  const gridRows = Math.ceil(th / 2);
  const cells = [];
  for (let r = 0; r < gridRows; r++) {
    const row = [];
    for (let x = 0; x < tw; x++) row.push({ top: at(x, r * 2), bottom: r * 2 + 1 < th ? at(x, r * 2 + 1) : null });
    cells.push(row);
  }
  return { cols: tw, rows: gridRows, cells };
}

/** The xterm-256 palette index nearest to an RGB colour (grey ramp for greys, else the 6x6x6 cube). */
function color256([r, g, b]) {
  if (Math.abs(r - g) < 10 && Math.abs(g - b) < 10) {
    const v = Math.round((r + g + b) / 3);
    if (v < 4) return 16;
    if (v > 246) return 231;
    return 232 + Math.min(23, Math.round(((v - 8) * 23) / 230));
  }
  const level = (v) => Math.round((v / 255) * 5);
  return 16 + 36 * level(r) + 6 * level(g) + level(b);
}

/** True when the environment value says the terminal can show 24-bit colour. */
function isTruecolor(colorterm) {
  return /truecolor|24bit/i.test(String(colorterm || ''));
}

/** One text line per grid row: escape codes, then "▀" per cell, reset at the end. */
function toAnsi(grid, truecolor) {
  const fg = (c) => (truecolor ? `\x1b[38;2;${c[0]};${c[1]};${c[2]}m` : `\x1b[38;5;${color256(c)}m`);
  const bg = (c) => (truecolor ? `\x1b[48;2;${c[0]};${c[1]};${c[2]}m` : `\x1b[48;5;${color256(c)}m`);
  return grid.cells.map((row) => {
    let line = '';
    for (const cell of row) line += fg(cell.top) + (cell.bottom ? bg(cell.bottom) : '\x1b[49m') + '\u2580';
    return line + '\x1b[0m';
  });
}

/** Convenience: PNG buffer -> { lines, cols, rows } (lines are ready to print, `cols` cells wide). */
function render(buffer, maxCols, maxRows, truecolor) {
  const grid = halfBlockGrid(buffer, maxCols, maxRows);
  return { lines: toAnsi(grid, truecolor), cols: grid.cols, rows: grid.rows };
}

module.exports = { decodePng, resample, halfBlockGrid, toAnsi, color256, isTruecolor, render };
