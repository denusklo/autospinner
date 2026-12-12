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

// Work order 77 (user, 2026-12-12): yellow corner brackets around a cell mark a position of the wave (符石轉光); they are information only and no
// puzzle outline. Their olive glow lines pass the gold test (emulator tour 2, p01.png: two bracket cells made two lone gold edges and the
// outline became "ambiguous"). `brackets` is a Set of cell indexes (row * 6 + column, from detectBrackets): an edge on the border of such a
// cell is OWNED by the bracket. Owned edges never start an outline: a frame whose only gold edges are owned has no outline (unless they
// close one loop of their own, which stays an outline: the stricter side). They are used only to COMPLETE a loop that other edges
// started, so a real outline next to a bracket cell is still found, and when it cannot be completed it is refused, never hidden.
function detectOutline(pixel, { allowMissing = false, brackets = null } = {}) {
  if (typeof pixel !== 'function') {
    throw new Error('Puzzle outline pixel must be a function');
  }
  const owners = brackets instanceof Set ? brackets : new Set(brackets || []);
  const owned = (column, row) => owners.has(row * BOARD_COLUMNS + column);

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
  function addEdge(ax, ay, bx, by, isOwned) {
    edges.push({ a: `${ax},${ay}`, b: `${bx},${by}`, owned: !!isOwned });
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
      if (allGold(points)) addEdge(column, rowEdge, column + 1, rowEdge, (rowEdge > 0 && owned(column, rowEdge - 1)) || (rowEdge < BOARD_ROWS && owned(column, rowEdge)));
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
      if (allGold(points)) addEdge(columnEdge, row, columnEdge, row + 1, (columnEdge > 0 && owned(columnEdge - 1, row)) || (columnEdge < BOARD_COLUMNS && owned(columnEdge, row)));
    }
  }

  const plain = edges.filter(edge => !edge.owned);
  if (plain.length === 0) {
    // Only bracket-owned edges (or none): bracket glow, not an outline, unless the owned edges close one loop by themselves.
    if (edges.length > 0) {
      try {
        return outlineOf(edges);
      } catch (e) {
        // Round 2 (L2): lone glow edges are no outline, but a closed loop among them plus stray owned edges is as uncertain as it was before: refuse.
        for (const part of splitEdges(edges)) {
          let closed = false;
          try {
            outlineOf(part);
            closed = true;
          } catch (inner) {
            closed = false;
          }
          if (closed) throw e;
        }
      }
    }
    if (allowMissing) return null;
    throw new Error('Puzzle outline is missing');
  }
  try {
    return outlineOf(plain);
  } catch (e) {
    if (plain.length === edges.length) throw e;
    return outlineOf(edges);   // the owned edges may complete the loop of a real outline next to a bracket cell; otherwise this throws too
  }
}

// The connected parts of a list of edges (each part is a list of edges).
function splitEdges(edges) {
  const parent = new Map();
  const find = vertex => {
    let root = vertex;
    while (parent.get(root) !== root) root = parent.get(root);
    parent.set(vertex, root);
    return root;
  };
  for (const edge of edges) {
    for (const vertex of [edge.a, edge.b]) if (!parent.has(vertex)) parent.set(vertex, vertex);
    parent.set(find(edge.a), find(edge.b));
  }
  const parts = new Map();
  for (const edge of edges) {
    const root = find(edge.a);
    if (!parts.has(root)) parts.set(root, []);
    parts.get(root).push(edge);
  }
  return [...parts.values()];
}

function outlineOf(edges) {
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

// Work order 77: the yellow corner brackets of a position (符石轉光 "specified positions"; user, 2026-12-12: information only, the rune inside plays
// normally). Emulator tour 2, p01.png (game 2026.701, 1080x2340): four olive-yellow blocks (about 30 px) sit on the corners of the cell,
// RGB (175,168,13); 82 to 90 % of the pixels of each 24 px corner patch pass the colour test, the next cell only up to 18 %. A Light rune
// (hue 14 to 36 but a gold body, S below 210 at the corner) and plain runes show none. A cell has a bracket when at least three of its four
// corner patches are yellow (the bottom corners can be washed out by the fade of the board). marks.py has the same test on the 540x1170 frame.
const BRACKET_PATCH = 24;
const BRACKET_INSET = 4;
const BRACKET_STEP = 6;
const BRACKET_SHARE = 0.6;
const BRACKET_CORNERS = 3;

function isBracketYellow(rgb) {
  if (!Array.isArray(rgb) || rgb.length < 3) {
    throw new Error('Position bracket pixel must return an RGB array');
  }
  const [r, g, b] = rgb;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  if (max < 120 || max === min || (max - min) * 255 < 170 * max) return false;
  let hue;
  if (max === r) hue = 60 * (((g - b) / (max - min)) % 6);
  else if (max === g) hue = 60 * ((b - r) / (max - min) + 2);
  else hue = 60 * ((r - g) / (max - min) + 4);
  if (hue < 0) hue += 360;
  return hue >= 44 && hue <= 76;
}

function detectBrackets(pixel) {
  if (typeof pixel !== 'function') {
    throw new Error('Position bracket pixel must be a function');
  }
  const found = new Set();
  const last = CELL_SIZE - BRACKET_INSET - BRACKET_PATCH;
  for (let row = 0; row < BOARD_ROWS; row++) {
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      let corners = 0;
      for (const oy of [BRACKET_INSET, last]) {
        for (const ox of [BRACKET_INSET, last]) {
          let yellow = 0;
          let total = 0;
          for (let dy = 2; dy < BRACKET_PATCH; dy += BRACKET_STEP) {
            for (let dx = 2; dx < BRACKET_PATCH; dx += BRACKET_STEP) {
              total++;
              if (isBracketYellow(pixel(column * CELL_SIZE + ox + dx, BOARD_TOP + row * CELL_SIZE + oy + dy))) yellow++;
            }
          }
          if (yellow >= BRACKET_SHARE * total) corners++;
        }
      }
      if (corners >= BRACKET_CORNERS) found.add(row * BOARD_COLUMNS + column);
    }
  }
  return found;
}

function edgeKey(a, b) {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

module.exports = { detectOutline, detectBrackets };
