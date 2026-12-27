'use strict';
/**
 * Order 163, review M1: the time limit of a search with a target of its own: --l-groups (mech-mode.js) and --shape-cells (shape-mode.js). One rule for both.
 *
 * The budget of such a search is a number of states. On a normal PC it ends the search after 1 to 6 s, so the plan is the same on every machine, and this limit does nothing. The limit is for a PC that is
 * very busy for a while (on 2026-12-26 one state took 14 times its usual time). It can only cut, and the best plan so far is the answer. The program must end before its caller gives up:
 *   - The app waits 41 s for a plan (Bridge.kt). In that time the service can start the program two times: the fast search (--search-ms=2000), and the default one (8000) when the fast one gave no plan.
 *   - turn.py waits 20 s for one start (--solver-seconds), with the default search.
 * So the limit counts from the START of the program: the reading of the frame is inside it. It is 5 x --search-ms, but never more than 18 s: 10 s for the fast search, 18 s for the default one, 28 s for the
 * two. The rest of a plan call took 0.4 s on the quiet PC of the owner and 4.0 s at most (102 recorded calls), so also 14 times the quiet time fits into the 41 s.
 * --search-ms=0: no limit (a hand run that wants more gives --search-states=N with it).
 */
const FACTOR = 5, MOST_MS = 18000;
/** The limit in ms from the start of the program for a value of --search-ms; 0 = none. */
const limitOf = searchMs => Math.min(FACTOR * searchMs, MOST_MS);

module.exports = { limitOf };
