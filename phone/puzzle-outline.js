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

// Issue #132: the GOLD border at the size of the recorder (540x1170, the size that the app sends). There 1 to 4 of its 10 to 14 edges have one or two points that are too light or too dark for isOutlineGold
// (blue 99 to 131, the limit is 85), and the whole border read as uncertain. Such an edge is WEAK: GOLD_WEAK of its 8 points or more are gold (recorded borders: 6 or 7; every edge beside them at most 5)
// and the others are the same warm light (isNearGold). A point that is dark is a gap of the border, as before.
// Like the weak edge of the silver rail below, it proves nothing and starts nothing: it only closes the gaps between the loose ends of strong edges (all points gold). So a board without a strong edge reads
// as before (no new stop), and a border that is complete without a weak edge keeps its cells. At most GOLD_GAPS weak edges, GOLD_STRONG strong ones or more, no position bracket on the board, and only when every
// way to close the border gives the same cells; else the refusal of before stands. The answer then has the number of weak edges in `gaps` (not enumerable), for a caller that wants a border without one.
const GOLD_WEAK = 6;
const GOLD_GAPS = 4;
const GOLD_STRONG = 7;

function isNearGold([r, g, b]) {   // recorded: r 62 to 178, g 45 to 146, b 23 to 132
  return r >= 60 && r <= 185 && g >= 45 && g <= 150 && b <= 135 && b < r;
}

// Work order 77 (user, 2026-12-12): yellow corner brackets around a cell mark a position of the wave (符石轉光); they are information only and no
// puzzle outline. Their olive glow lines pass the gold test (emulator tour 2, p01.png: two bracket cells made two lone gold edges and the
// outline became "ambiguous"). `brackets` is a Set of cell indexes (row * 6 + column, from detectBrackets): an edge on the border of such a
// cell is OWNED by the bracket. Owned edges never start an outline: a frame whose only gold edges are owned has no outline (unless they
// close one loop of their own, which stays an outline: the stricter side). They are used only to COMPLETE a loop that other edges
// started, so a real outline next to a bracket cell is still found, and when it cannot be completed it is refused, never hidden.
//
// Issue #184: the glow of a LOCKED rune (弱化符石) lies on the brown wood beside it too, and lit wood passes the gold test: 29 of 155 recorded readings of boards with locked runes had such an edge, most of them on
// the left border of the board, where only 4 points are read, and the plan stopped with `puzzle_outline_uncertain`. `locked` has the cell indexes of the locked runes that the caller names. An edge of such a cell
// is judged by what lit wood does not have: the bright lines of the metal (`shines`). A light only adds, so a border below it shines too, a gold one and a silver one: its edge counts, also when the light took it
// out of the gold range, and a real outline on a board with locked runes still stops. The lower border of the board lies on the metal frame of the board, which shines everywhere: there the gold test stays, and
// an edge of a locked cell starts no outline (as one that a bracket owns). Issue #207: the slime of a sticky rune lights the wood in the same way (3 of 57 recorded pictures of such boards had such an edge), so the caller
// names these cells too.
const SHINE = 110;       // red and green of the brightest pixel at each anchor. Recorded: a border has 147 or more (gold or silver; below the glow 141; 73 where a skull covers it), the wood of a still board with locked runes 81 or less
const SHINE_REACH = 4;   // so many pixels on each side of the edge line are looked at
function detectOutline(pixel, { allowMissing = false, brackets = null, locked = null } = {}) {
  if (typeof pixel !== 'function') {
    throw new Error('Puzzle outline pixel must be a function');
  }
  const owners = brackets instanceof Set ? brackets : new Set(brackets || []);
  const owned = (column, row) => owners.has(row * BOARD_COLUMNS + column);
  const locks = new Set(locked || []);
  const lit = (column, row) => column >= 0 && column < BOARD_COLUMNS && locks.has(row * BOARD_COLUMNS + column);

  const cache = new Map();
  function goldAt(x, y) {
    if (x < 0 || x >= SCREEN_WIDTH || y < 0 || y >= 2340) {
      throw new Error(`Puzzle outline sample is outside the screen: ${x},${y}`);
    }
    const key = `${x},${y}`;
    if (!cache.has(key)) cache.set(key, isOutlineGold(pixel(x, y)));
    return cache.get(key);
  }

  function shines(column, row, across) {   // the edge from the corner COLUMN, ROW on, to the right (ACROSS) or down
    return EDGE_ANCHORS.every(anchor => {
      for (let far = -SHINE_REACH; far <= SHINE_REACH; far++) {
        const x = column * CELL_SIZE + (across ? anchor : far), y = BOARD_TOP + row * CELL_SIZE + (across ? far : anchor);
        if (x >= 0 && x < SCREEN_WIDTH && Math.min(...pixel(x, y).slice(0, 2)) >= SHINE) return true;
      }
      return false;
    });
  }

  const edges = [];
  const weak = [];   // issue #132
  function addEdge(points, ax, ay, bx, by, isOwned) {
    const beside = ay === by ? lit(ax, ay - 1) || lit(ax, ay) : lit(ax - 1, ay) || lit(ax, ay);   // issue #184
    if (beside && (ay !== by || ay < BOARD_ROWS)) {
      if (shines(ax, ay, ay === by)) edges.push({ a: `${ax},${ay}`, b: `${bx},${by}`, owned: !!isOwned });
      return;
    }
    const rest = points.filter(([x, y]) => !goldAt(x, y));
    if (rest.length === 0) edges.push({ a: `${ax},${ay}`, b: `${bx},${by}`, owned: !!isOwned || beside });
    else if (points.length - rest.length >= GOLD_WEAK && rest.every(([x, y]) => isNearGold(pixel(x, y)))) weak.push({ a: `${ax},${ay}`, b: `${bx},${by}` });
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
      addEdge(points, column, rowEdge, column + 1, rowEdge, (rowEdge > 0 && owned(column, rowEdge - 1)) || (rowEdge < BOARD_ROWS && owned(column, rowEdge)));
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
      addEdge(points, columnEdge, row, columnEdge, row + 1, (columnEdge > 0 && owned(columnEdge - 1, row)) || (columnEdge < BOARD_COLUMNS && owned(columnEdge, row)));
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
    const silver = silverOutline(pixel, owned);   // work order 80: no gold rail at all: the silver rail of the arena plates
    if (silver) return silver;
    if (allowMissing) return null;
    throw new Error('Puzzle outline is missing');
  }
  try {
    return outlineOf(plain);
  } catch (e) {
    if (plain.length !== edges.length) return outlineOf(edges);   // the owned edges may complete the loop of a real outline next to a bracket cell; otherwise this throws too
    const closed = plain.length >= GOLD_STRONG && owners.size === 0 ? closeGold(plain, weak) : null;
    if (closed) return closed;
    throw e;
  }
}

// Issue #132: the cells of the border of the STRONG gold edges when WEAK ones close its gaps, or null (it stays open, or two ways give other cells).
function closeGold(strong, weak) {
  const found = new Map();
  (function close(list, gaps) {
    const degrees = new Map();
    for (const edge of list) for (const vertex of [edge.a, edge.b]) degrees.set(vertex, (degrees.get(vertex) || 0) + 1);
    const loose = [...degrees].find(([, degree]) => degree % 2 === 1);
    if (loose === undefined) {
      try {
        const cells = outlineOf(list);
        found.set(cells.join(), Object.defineProperty(cells, 'gaps', { value: gaps }));
      } catch (e) {
        // two loops, or a loop with a branch: no border
      }
    } else if (gaps < GOLD_GAPS) {
      for (const edge of weak) if ((edge.a === loose[0] || edge.b === loose[0]) && !list.includes(edge)) close([...list, edge], gaps + 1);
    }
  })(strong, 0);
  return found.size === 1 ? [...found.values()][0] : null;
}

// Work order 80 (the arena of 2026-12-12/13): the outline of an ARENA puzzle plate is a SILVER rail (thin, with a dark core and purple gems at the joints), not the
// gold of the relic stages. `--puzzle auto` said "Puzzle outline is missing" 4 of 4 times. The gold test looks at 8 pixels per edge at y-6 and y+10, which fall on
// the dark outer edge of the silver rail and on the board behind it, so it never fires.
//
// Silver edge: on each of the 4 anchors along an edge, 4 to 10 of the 21 pixels across the nominal edge line (+-10 px) are silver (value 140 to 225, the three
// channels within 45 of each other; recorded rail 5 to 7, the board frame at the bottom 9, a Light rune or a UI panel more). The true edges of 10 recorded silver plates
// (3 of sat-1212, 3 of arena-1209, 4 of the 高階 arena; 22 frames) have at least 5 on each anchor, 2 to 3 under a skull; 673 other battle frames give at most 2 stray strong
// edges (the position brackets of work order 77 and an editor screen give 5). An edge on the left or right border of the screen is cut by the screen: 2 to 10.
//
// The BOTTOM border of the board (the lower edge of row 4) is the metal frame of the board: it has silver pixels everywhere (9 on every anchor) whether a rail runs
// there or not, so it is not read. A shape that touches the bottom is closed there: the loose ends of the rail on that line are joined in pairs from left to right
// (the rail is one closed loop; the part along the board frame is the only part that cannot be seen).
//
// Evidence: fewer than SILVER_MIN_EDGES (6) edges that no bracket owns are no outline at all (stray UI edges); that many or more must close one loop, else the plate is
// refused as partial or ambiguous (never read as a shorter shape, never as no shield).
const SILVER_HALF = 10;
const SILVER_MIN_EDGES = 6;
const SILVER_MIN = 4;
const SILVER_MIN_BORDER = 2;
const SILVER_MAX = 10;

function isRailSilver(rgb) {
  if (!Array.isArray(rgb) || rgb.length < 3) {
    throw new Error('Puzzle outline pixel must return an RGB array');
  }
  const [r, g, b] = rgb;
  if (![r, g, b].every(Number.isInteger) || r < 0 || r > 255 || g < 0 || g > 255 || b < 0 || b > 255) {
    throw new Error('Puzzle outline pixel returned an invalid RGB value');
  }
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  return max >= 140 && max <= 225 && max - min <= 45;
}

function silverOutline(pixel, owned, debug = false) {
  const cache = new Map();
  function silverAt(x, y) {
    if (x < 0 || x >= SCREEN_WIDTH || y < 0 || y >= 2340) return false;
    const key = `${x},${y}`;
    if (!cache.has(key)) cache.set(key, isRailSilver(pixel(x, y)));
    return cache.get(key);
  }
  // 'strong': every anchor has SILVER_MIN to SILVER_MAX silver pixels across the edge line. 'weak': at most SILVER_MAX everywhere and two anchors with SILVER_MIN
  // (a Pandora skull or a spark lies over the middle of the rail: the recorded corner cells of arena-1209 and sat-1212 give 6 2 2 6 and 4 2 0 0). A weak edge never
  // starts or proves an outline; it only closes a gap between two loose ends of strong edges.
  function railAt(anchors, minimum) {
    const counts = anchors.map(([x0, y0, dx, dy]) => {
      let count = 0;
      for (let k = -SILVER_HALF; k <= SILVER_HALF; k++) if (silverAt(x0 + dx * k, y0 + dy * k)) count++;
      return count;
    });
    if (counts.some(count => count > SILVER_MAX)) return null;
    if (counts.every(count => count >= minimum)) return 'strong';
    return counts.filter(count => count >= minimum).length >= 2 ? 'weak' : null;
  }
  const edges = [];
  function addEdge(ax, ay, bx, by, isOwned, quality) {
    edges.push({ a: `${ax},${ay}`, b: `${bx},${by}`, owned: !!isOwned, weak: quality === 'weak' });
  }
  for (let rowEdge = 0; rowEdge < BOARD_ROWS; rowEdge++) {   // the lower border (rowEdge = BOARD_ROWS) is the board frame: not read
    const y = BOARD_TOP + rowEdge * CELL_SIZE;
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      const x = column * CELL_SIZE;
      const quality = railAt(EDGE_ANCHORS.map(anchor => [x + anchor, y, 0, 1]), SILVER_MIN);
      if (quality) addEdge(column, rowEdge, column + 1, rowEdge, (rowEdge > 0 && owned(column, rowEdge - 1)) || owned(column, rowEdge), quality);
    }
  }
  for (let row = 0; row < BOARD_ROWS; row++) {
    const y = BOARD_TOP + row * CELL_SIZE;
    for (let columnEdge = 0; columnEdge <= BOARD_COLUMNS; columnEdge++) {
      const x = columnEdge * CELL_SIZE;
      const border = columnEdge === 0 || columnEdge === BOARD_COLUMNS;
      const quality = railAt(EDGE_ANCHORS.map(anchor => [x, y + anchor, 1, 0]), border ? SILVER_MIN_BORDER : SILVER_MIN);
      if (quality) addEdge(columnEdge, row, columnEdge, row + 1, (columnEdge > 0 && owned(columnEdge - 1, row)) || (columnEdge < BOARD_COLUMNS && owned(columnEdge, row)), quality);
    }
  }
  if (debug) return edges;
  const strong = edges.filter(edge => !edge.weak);
  const plain = strong.filter(edge => !edge.owned);
  if (plain.length < SILVER_MIN_EDGES) return null;
  const gaps = edges.filter(edge => edge.weak);
  try {
    return closeLoop(plain, gaps, 0);
  } catch (e) {
    if (plain.length === strong.length) throw e;
    return closeLoop(strong, gaps, 0);   // a bracket-owned edge may complete the loop of a real outline next to a bracket cell; otherwise this throws too
  }
}

// outlineOf after the bottom closure; when that fails with loose ends above the bottom border, one weak edge at a loose end is tried (at most SILVER_GAPS in all).
const SILVER_GAPS = 3;
function closeLoop(list, gaps, depth) {
  try {
    return outlineOf(closeAlongBottom(list));
  } catch (e) {
    if (depth >= SILVER_GAPS) throw e;
    const degrees = new Map();
    for (const edge of list) for (const vertex of [edge.a, edge.b]) degrees.set(vertex, (degrees.get(vertex) || 0) + 1);
    const loose = [...degrees].filter(([vertex, degree]) => degree % 2 === 1 && Number(vertex.split(',')[1]) !== BOARD_ROWS).map(([vertex]) => vertex);
    if (loose.length === 0) throw e;
    for (const gap of gaps.filter(edge => (edge.a === loose[0] || edge.b === loose[0]) && !list.includes(edge))) {
      try {
        return closeLoop([...list, gap], gaps, depth + 1);
      } catch (inner) {
        // try the next weak edge at this loose end
      }
    }
    throw e;
  }
}

// Join the loose ends of the rail that lie on the lower border of the board in pairs from left to right. A loose end anywhere else, or an odd number of them, is a
// partial rail: the edges are returned unchanged and outlineOf refuses them.
function closeAlongBottom(edges) {
  const degrees = new Map();
  for (const edge of edges) {
    for (const vertex of [edge.a, edge.b]) degrees.set(vertex, (degrees.get(vertex) || 0) + 1);
  }
  const loose = [...degrees].filter(([, degree]) => degree % 2 === 1).map(([vertex]) => vertex.split(',').map(Number));
  if (loose.length === 0 || loose.length % 2 !== 0 || loose.some(([, row]) => row !== BOARD_ROWS)) return edges;
  loose.sort((p, q) => p[0] - q[0]);
  const closed = edges.slice();
  for (let i = 0; i < loose.length; i += 2) {
    for (let column = loose[i][0]; column < loose[i + 1][0]; column++) {
      closed.push({ a: `${column},${BOARD_ROWS}`, b: `${column + 1},${BOARD_ROWS}`, owned: false });
    }
  }
  return closed;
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
// Work order 93 (item 5, issue #8): the brackets PULSE. At the dim end of the pulse the two BOTTOM corner blocks fade (0.14 to 0.48 of the patch on the phone frames of 為歌姬獻上喝采 地獄級 W1,
// 2026-12-15 and 2026-12-16: gods-night/b m90, m110, m130, m150, m170, m190, m210) while the two TOP blocks stay at 0.82 to 0.92. The old test (3 of 4 corners) then saw no bracket, the olive
// glow lines of the cell passed the gold test, and the reader stopped with `puzzle_outline_uncertain` on a board that has no outline. marks.py (work order 89) already had this dim rule
// for the gate; the reader gets the same one: both top patches at BRACKET_DIM_TOP or more and the two bottom patches together at BRACKET_DIM_BOTTOM or more. How it differs from the
// glow lines of a real outline: an outline is a thin line along the cell borders, it never fills BOTH top corner blocks (24 px square, at least 0.75 of their pixels) of one cell and
// at the same time part of the bottom ones; test-puzzle-outline.js keeps every recorded outline (gold, silver, emulator and phone) and adds the dim-phase frames of W1.
const BRACKET_DIM_TOP = 0.6;
const BRACKET_DIM_BOTTOM = 0.3;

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
      const share = {};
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
          share[`${oy},${ox}`] = yellow / total;
          if (yellow >= BRACKET_SHARE * total) corners++;
        }
      }
      const top = Math.min(share[`${BRACKET_INSET},${BRACKET_INSET}`], share[`${BRACKET_INSET},${last}`]);
      const bottom = share[`${last},${BRACKET_INSET}`] + share[`${last},${last}`];
      if (corners >= BRACKET_CORNERS || (top >= BRACKET_DIM_TOP && bottom >= BRACKET_DIM_BOTTOM)) found.add(row * BOARD_COLUMNS + column);
    }
  }
  return found;
}

function edgeKey(a, b) {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

// The pixels that the silver test reads (tests answer them with the dark board unless they paint a rail): [x, y] pairs in the order of silverOutline.
function silverSamplePoints() {
  const points = [];
  for (let rowEdge = 0; rowEdge < BOARD_ROWS; rowEdge++) {
    for (let column = 0; column < BOARD_COLUMNS; column++) {
      for (const anchor of EDGE_ANCHORS) for (let k = -SILVER_HALF; k <= SILVER_HALF; k++) points.push([column * CELL_SIZE + anchor, BOARD_TOP + rowEdge * CELL_SIZE + k]);
    }
  }
  for (let row = 0; row < BOARD_ROWS; row++) {
    for (let columnEdge = 0; columnEdge <= BOARD_COLUMNS; columnEdge++) {
      for (const anchor of EDGE_ANCHORS) {
        for (let k = -SILVER_HALF; k <= SILVER_HALF; k++) {
          const x = columnEdge * CELL_SIZE + k;
          if (x >= 0 && x < SCREEN_WIDTH) points.push([x, BOARD_TOP + row * CELL_SIZE + anchor]);
        }
      }
    }
  }
  return points;
}

module.exports = { detectOutline, detectBrackets, silverSamplePoints, silverEdges: (pixel, owned = () => false) => silverOutline(pixel, owned, true) };
