'use strict';

const BOARD_COLUMNS = 6;
const BOARD_ROWS = 5;
const CELL_SIZE = 180;
const BOARD_TOP = 1240;
const SCREEN_WIDTH = 1080;
const EDGE_ANCHORS = [40, 60, 120, 140];

function isOutlineGold(rgb) {
  if (!Array.isArray(rgb) || rgb.length < 3) {
    throw new Error('Puzzle outline pixel must return an RGB array');
  }

  const [r, g, b] = rgb;
  if (![r, g, b].every(Number.isInteger) || r < 0 || r > 255 || g < 0 || g > 255 || b < 0 || b > 255) {
    throw new Error('Puzzle outline pixel returned an invalid RGB value');
  }

  return r >= 65 && r <= 180
    && g >= 45 && g <= 150
    && b <= 85
    && r * 100 >= g * 85
    && r * 10 <= g * 21
    && g * 100 >= b * 115
    && r + g - 2 * b >= 45;
}

function detectOutline(pixel, { allowMissing = false } = {}) {
  if (typeof pixel !== 'function') {
    throw new Error('Puzzle outline pixel must be a function');
  }

  const cache = new Map();
  function goldAt(x, y) {
    if (x < 0 || x >= SCREEN_WIDTH || y < 0 || y >= 2340) {
      throw new Error(`Puzzle outline sample is outside the screen: ${x},${y}`);
    }
    const key = `${x},${y}`;
    if (!cache.has(key)) cache.set(key, isOutlineGold(pixel(x, y)));
    return cache.get(key);
  }

  function allGold(points) {
    let result = true;
    for (const [x, y] of points) {
      if (!goldAt(x, y)) result = false;
    }
    return result;
  }

  const edges = [];
  function addEdge(ax, ay, bx, by) {
    edges.push({ a: `${ax},${ay}`, b: `${bx},${by}` });
  }

  for (let rowEdge = 0; rowEdge <= BOARD_ROWS; rowEdge++) {
    const y = BOARD_TOP + rowEdge * CELL_SIZE;
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      const x = column * CELL_SIZE;
      const points = [];
      for (const anchor of EDGE_ANCHORS) {
        points.push([x + anchor, y - 6]);
        if (rowEdge < BOARD_ROWS) points.push([x + anchor, y + 10]);
      }
      if (allGold(points)) addEdge(column, rowEdge, column + 1, rowEdge);
    }
  }

  for (let row = 0; row < BOARD_ROWS; row++) {
    const y = BOARD_TOP + row * CELL_SIZE;
    for (let columnEdge = 0; columnEdge <= BOARD_COLUMNS; columnEdge++) {
      const x = columnEdge * CELL_SIZE;
      const offsets = columnEdge === 0 ? [6] : (columnEdge === BOARD_COLUMNS ? [-6] : [-6, 6]);
      const points = [];
      for (const anchor of EDGE_ANCHORS) {
        for (const offset of offsets) points.push([x + offset, y + anchor]);
      }
      if (allGold(points)) addEdge(columnEdge, row, columnEdge, row + 1);
    }
  }

  if (edges.length === 0) {
    if (allowMissing) return null;
    throw new Error('Puzzle outline is missing');
  }

  const adjacency = new Map();
  function connect(vertex, edgeIndex) {
    if (!adjacency.has(vertex)) adjacency.set(vertex, []);
    adjacency.get(vertex).push(edgeIndex);
  }
  edges.forEach((edge, index) => {
    connect(edge.a, index);
    connect(edge.b, index);
  });

  const remaining = new Set(edges.map((_, index) => index));
  const components = [];
  while (remaining.size > 0) {
    const first = remaining.values().next().value;
    remaining.delete(first);
    const stack = [first];
    const component = [];

    while (stack.length > 0) {
      const edgeIndex = stack.pop();
      component.push(edgeIndex);
      const edge = edges[edgeIndex];
      for (const vertex of [edge.a, edge.b]) {
        for (const next of adjacency.get(vertex)) {
          if (remaining.delete(next)) stack.push(next);
        }
      }
    }
    components.push(component);
  }

  if (components.length !== 1) {
    throw new Error('Puzzle outline is ambiguous');
  }

  const component = components[0];
  const degrees = new Map();
  for (const edgeIndex of component) {
    const edge = edges[edgeIndex];
    degrees.set(edge.a, (degrees.get(edge.a) || 0) + 1);
    degrees.set(edge.b, (degrees.get(edge.b) || 0) + 1);
  }
  if (component.length !== degrees.size || [...degrees.values()].some(degree => degree !== 2)) {
    throw new Error('Puzzle outline border is partial or ambiguous');
  }

  const barriers = new Set(component.map(edgeIndex => edgeKey(edges[edgeIndex].a, edges[edgeIndex].b)));
  const outside = new Set();
  const queue = [];
  function visit(column, row) {
    const key = `${column},${row}`;
    if (!outside.has(key)) {
      outside.add(key);
      queue.push([column, row]);
    }
  }
  function blocked(a, b) {
    return barriers.has(edgeKey(a, b));
  }

  for (let row = 0; row < BOARD_ROWS; row++) {
    if (!blocked(`0,${row}`, `0,${row + 1}`)) visit(0, row);
    if (!blocked(`${BOARD_COLUMNS},${row}`, `${BOARD_COLUMNS},${row + 1}`)) visit(BOARD_COLUMNS - 1, row);
  }
  for (let column = 0; column < BOARD_COLUMNS; column++) {
    if (!blocked(`${column},0`, `${column + 1},0`)) visit(column, 0);
    if (!blocked(`${column},${BOARD_ROWS}`, `${column + 1},${BOARD_ROWS}`)) visit(column, BOARD_ROWS - 1);
  }

  while (queue.length > 0) {
    const [column, row] = queue.shift();
    if (column > 0 && !blocked(`${column},${row}`, `${column},${row + 1}`)) visit(column - 1, row);
    if (column + 1 < BOARD_COLUMNS && !blocked(`${column + 1},${row}`, `${column + 1},${row + 1}`)) visit(column + 1, row);
    if (row > 0 && !blocked(`${column},${row}`, `${column + 1},${row}`)) visit(column, row - 1);
    if (row + 1 < BOARD_ROWS && !blocked(`${column},${row + 1}`, `${column + 1},${row + 1}`)) visit(column, row + 1);
  }

  const result = [];
  for (let row = 0; row < BOARD_ROWS; row++) {
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      if (!outside.has(`${column},${row}`)) result.push(row * BOARD_COLUMNS + column);
    }
  }
  if (result.length === 0) throw new Error('Puzzle outline does not enclose a cell');
  return result;
}

function edgeKey(a, b) {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

module.exports = { detectOutline };
