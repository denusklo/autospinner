/**
 * Phone auto-spinner: drives the real TOS Android game over adb + MaaTouch.
 *
 * Pipeline: raw screencap (RGBA8888, no PNG decode) -> per-cell patch color
 * classification -> Board -> DoraSolver -> grid path -> interpolated touch
 * path -> MaaTouch (minitouch protocol on stdin).
 *
 * Usage:
 *   Automated callers must use spin.sh or turn.py. Direct live Node input is deprecated.
 *   node phone/autospin.js --legacy-live      # manual legacy input only
 *   For multiple approved turns, use turn.py on a verified wave. See
 *   .agents/skills/tos-phone-tour/scripts/help/drag.txt (drag.py --help). Do not retry an uncertain move.
 *   node phone/autospin.js --puzzle auto --dry # detect and solve an exact outlined match; see docs/game/puzzle-shield.md
 *   node phone/autospin.js --puzzle "3,0;3,1;3,2;3,3;3,4" --board B --start 2,0 --end 0,4 --dry   # work order 131 (issue #4): a shape together with the GO and END cells of
 *                                             # 起結有序 on a TYPED board (plain runes; all three options together; --puzzle auto --puzzle-image PNG reads the outline from a
 *                                             # capture, the colours stay typed). The route starts on --start, ends on --end and leaves the exact shape, or the tool says why
 *                                             # not: PUZZLE_CANNOT=by-count ... (a proof by counting), =not-found ... (nothing inside the budget of states) or =unsupported ... (not built): no proofs.
 *   node phone/autospin.js --spin-frame --dry --raw-board-log --shape-cells=3,1+4,1+5,1+5,2+5,3:h   # work order 163 (issue #129, phone/shape-mode.js): a shape shield as a target of
 *                                             # the frame mode (the frame on stdin; also --turn-frame, or --board FILE). The marked cells (3 to 9, each in a line of three marked cells) hold ONE
 *                                             # type when the finger lifts (w f g l d h; a = any type, Heart is tried last) and dissolve in the first batch as ONE group, exactly these cells.
 *                                             # Then as many combos as the search finds in its budget. Beside it only: --max-moves=N, --first-combos=N+ (a demand), --search-ms=N (stands for
 *                                             # N x 100 states; default 8000), --search-states=N, --mark-cells=... No plan: ABORT=shape-with-rule, shape-cells, shape-differs (the border on
 *                                             # the frame is round other cells), shape-unread, shape-count (a proof by counting) or shape-not-found (no proof). SHAPE_RESULT=... ok: the
 *                                             # plan was replayed by code that is not the search. Replay-proven only, NOT proven on the phone. docs/game/puzzle-shield.md
 *   node phone/autospin.js --dry              # everything except the touch
 *   node phone/autospin.js --turn-frame --dry # ordinary-turn solver: read one 1080x2340 RGBA frame from stdin, never ADB
 *   node phone/autospin.js --confirm          # print recognized board + path, then
 *                                             # wait for Enter before actually spinning.
 *                                             # By default, re-captures the board on
 *                                             # Enter and re-solves if it changed while
 *                                             # you were reading (BOARD_CHANGED=true) —
 *                                             # add --no-stale-check to skip that re-check
 *                                             # and just spin the originally solved plan
 *                                             # (useful if it keeps false-positiving on a
 *                                             # busy/animated board and you already know
 *                                             # nothing really moved).
 *   node phone/autospin.js --first-combos 4      # EXACTLY 4 first-wave combos (combo-shield
 *                                                # mode; overshoot rejected too)
 *   node phone/autospin.js --first-combos 7+     # at least 7 first-wave combos
 *   node phone/autospin.js --first-combos max    # highest achievable (never aborts)
 *   node phone/autospin.js --total-combos 8+     # work order 112 (issue #7): at least 8 combos in ALL batches of the drag (the ladder first; a miss is searched again by
 *                                                # WIDE rungs, beam 6000 then 20000, steered toward 8 first-batch combos; WIDE_RUNG / WIDE_WORK lines; 5 s more wall time than
 *                                                # the 8 s cap unless --search-ms is given)
 *   node phone/autospin.js --total-combos 6      # EXACTLY 6 combos in all batches, counted on the board the drag leaves and followed through every batch of the runes that are on it
 *                                                # (no skyfall; a cascade of the plan's own runes counts). TOTAL_COMBOS_RESULT re-derives it from the original board and the route.
 *                                                # With --first-combos 6 as well: 6 in the first batch and no combo after it. A count the colour counts rule out (at most
 *                                                # sum of floor(runes of a colour / 3)) is refused at once: ABORT=total-combos-infeasible. --total-combos max: as before.
 *                                                # --first-combos N (exact) that the ladder misses is searched again by the same wide rungs. So is N+ with --2-match (issue #151).
 *   node phone/autospin.js --first-attr-combos 6 # EXACTLY 6 first-wave ATTRIBUTE combos
 *                                                # (首消N屬: non-Heart groups; repeats of one
 *                                                # attribute count; Heart groups allowed but
 *                                                # not counted). 6+ = at least 6. No max mode.
 *   node phone/autospin.js --convert wood:5      # touch-conversion card skill: the first 5
 *                                                # runes the finger TOUCHES while dragging
 *                                                # (not the picked-up rune, which always keeps
 *                                                # its own type) turn into Wood as touched.
 *                                                # --convert water:max converts the whole path.
 *   node phone/autospin.js --board B --dry --convert start:10 --convert-link usb   # work order 131 (issue #5, phone/convert-start.js): the touch conversion of the forced
 *                                                # team P2 (公主 ‧ 夜刀神十香 as leader): moves 1 to 10 turn the rune that the finger ENTERS into the colour of the START rune
 *                                                # (counted by move; the start rune is not counted), every entered rune becomes an enhanced race rune. The planner picks the
 *                                                # start rune itself (Wood, Light or Dark: the start colours that were recorded) and asks for 10 or more runes in the first
 *                                                # batch (the bonus line of the team skill, TEXT ONLY; --first-runes N or N+ changes the count). Typed board and --dry only;
 *                                                # also accepted: --max-moves N, --search-states N, --start c,r, --end c,r, --raw-board-log. Anything else, a start on Water,
 *                                                # Fire or Heart, a count other than 10, a cell that is not a plain rune, or --convert-link wifi is an ABORT with its reason
 *                                                # (no plan): the recordings do not cover it. Lines: CONVERT_RULE, CONVERT_START_TYPES, CONVERT_START, CONVERT_CONVERTED,
 *                                                # CONVERT_TOUCHED, CONVERT_REENTRY, CONVERT_BONUS, CONVERT_RESULT (the plan is replayed by code that does not use the solver). Replay-proven on
 *                                                # the recorded moves (node phone/convert-start.js --replay-recorded), NOT proven by a planned move on the phone.
 *   node phone/autospin.js --want-group water:5  # BEST-EFFORT (never aborts): want a match
 *                                                # group of EXACTLY 5 Water cells somewhere
 *                                                # across ANY cascade wave, not just wave 1.
 *   node phone/autospin.js --rearrange            # 排珠: several SEPARATE drags, no dissolve
 *                                                # until the stage timer expires (User-
 *                                                # confirmed: unlimited drags, no gravity
 *                                                # between releases, full cascade at time-up).
 *                                                # Composes with --clear-all/--want-group/
 *                                                # --first-combos/etc (same demand semantics,
 *                                                # solved via best PERMUTATION not a drag
 *                                                # path). Incompatible with --start/--end/
 *                                                # --fire-route/--drag-from (no single-path
 *                                                # meaning). --rearrange-beam N / --rearrange-
 *                                                # steps N tune quality vs time (default
 *                                                # 60/40, per movable component).
 *                                                # --rearrange-pause-ms N sets the gap
 *                                                # between one drag's release and the next
 *                                                # drag's touch-down (default 350, raised
 *                                                # from 150 after a live failure: fast
 *                                                # --move-ms + many chained drags let
 *                                                # consecutive drags bleed into each other,
 *                                                # so the real board diverged from the
 *                                                # simulated BOARD_AFTER_ROW* starting
 *                                                # partway through the sequence — this gap
 *                                                # is what to raise, NOT --move-ms, since it
 *                                                # is the recognition gap BETWEEN drags, not
 *                                                # the speed WITHIN one. Live-confirmed
 *                                                # working (2026-07-11/12, User's device) at
 *                                                # both --move-ms 100 and --move-ms 80 paired
 *                                                # with --rearrange-pause-ms 50 (well below
 *                                                # the 350 default) — full 22-drag
 *                                                # rearrangement, real board matched
 *                                                # BOARD_AFTER_ROW* exactly both times:
 *                                                #   node phone/autospin.js --rearrange
 *                                                #     --convert wood:max --first-runes 30
 *                                                #     --confirm --rearrange-beam 160
 *                                                #     --rearrange-steps 60
 *                                                #     --rearrange-conversion-candidates 200
 *                                                #     --move-ms 80 --rearrange-pause-ms 50
 *                                                #     --screenshot-after-spin --no-final
 *   node phone/autospin.js --rearrange --convert wood:max
 *                                                # --convert composes with --rearrange
 *                                                # (User-confirmed): ONLY the FIRST physical
 *                                                # drag converts its touched cells (the
 *                                                # picked-up rune still never converts);
 *                                                # count may be a number or max/all.
 *   node phone/autospin.js --rearrange --first-runes 30
 *                                                # dissolve the WHOLE board in wave 1. If
 *                                                # RearrangeSolver's swap-beam misses,
 * # RearrangeCoveragePlanner escalates
 *                                                # automatically — it TILES the movable
 *                                                # region directly (no routing needed, unlike
 *                                                # single-drag mode: any constructed
 *                                                # permutation is exactly realizable). Also
 *                                                # escalates for --clear-all/--first-wave-have/
 *                                                # --first-combos/--first-attr-combos misses
 *                                                # under --rearrange. --rearrange-coverage-
 *                                                # attempts N raises its search budget
 *                                                # (default 300000) for stubborn boards; a MISS
 *                                                # is a search-budget report, NOT proof the
 *                                                # target is impossible.
 *   node phone/autospin.js --first-runes 20      # clear EXACTLY 20 RUNES in the first wave
 *                                                # (楊玉環 "NUM N" boss: read N off the enemy
 *                                                # badge; distinct from combo COUNT)
 *   node phone/autospin.js --first-runes 20+     # at least 20 first-wave runes
 *                                                # Work order 61: an exact count that the ordinary beam misses is searched
 *                                                # again by ExactRunesSearch (a beam scored by the distance to N, one beam per
 *                                                # start cell, inside the same work budget and --max-moves limit); a count that
 *                                                # colour counts rule out is reported at once (NOT_FOUND by count: ...).
 *   node phone/autospin.js --stop-rows 0,4       # work order 61: a touch on a cell of these rows ENDS the move (enemy shot rows).
 *   node phone/autospin.js --stop-cell 2,3       # same for one cell (repeatable, or x,y+x,y; a board file marks them with the suffix s). The route
 *                                                # may END on such a cell (the swap counts) and never passes through or starts on one.
 *   node phone/autospin.js --no-end-cell 2,3     # work order 105 (issue #73): the route may NOT END on this cell (repeatable, or x,y+x,y). Default off: without it every plan is as before.
 *                                                # Together with --stop-cell on the same cell the finger never ENTERS it (an entry is the only way to end on a cell, and the swap is the
 *                                                # only way to move its rune): a SHOCKED rune (電擊: 「被電擊的符石一經觸碰，即時停止移動符石」) is then never touched, moved or swapped.
 *                                                # A plan is searched for with this rule in every solver rung; none found = ABORT=no-end-cell-route (no touch sent). An explicit --end on
 *                                                # such a cell is refused (ABORT=no-end-cell-end). With --rearrange the cell is not touched at all. Replay-proven only, NOT phone-proven.
 *   node phone/autospin.js --first-wave-have-enhanced=w,f,g,l,d   # work order 61: each listed colour must clear an ENHANCED rune in
 *                                                # the first wave (enemy skill 3233). The reader sees enhanced Water, Fire, Light,
 *                                                # Dark, Heart (signatures); mark others with --enhanced-cell x,y (repeatable, or x,y+x,y; a
 *                                                # board file uses the suffix e). --enhanced-only: only the marked cells are enhanced, whatever the reader sees (the tools read them: work order 179).
 *                                                # Not with --first-combos max, --rearrange or --convert.
 *   node phone/autospin.js --first-wave-no=f,g   # first wave must NOT dissolve
 *                                                # Fire or Wood; those types may
 *                                                # still dissolve after gravity
 *                                                # With --first-combos N+ (or N): a number that the other types
 *                                                # cannot make is refused by count, before any search (ABORT=keep-count)
 *   node phone/autospin.js --convert=start:5     # work order 173 (issue #167, 轉化, phone/turn-runes.js): each of the first 5 MOVES turns the rune that the finger enters into the type of the START rune (the
 *                                                # start rune does not count, a rune that is entered again counts again), before the first batch clears. Also in the frame modes. N 1 to 99, each of the six types
 *                                                # as the start rune: the search picks it, for the most combos or for the demands of the wave (every other rule goes beside it but --rearrange, --dissolve-later,
 *                                                # --first-wave-have-enhanced and the modes with a list of their own). --no-turn-cell=x,y+x,y: cells that no turning move may enter (a mark that the caller sees);
 *                                                # an enhanced rune, a frozen, locked or shielded one and each other mark is such a cell by itself. A kept type (--keep) and one that must clear (--clear-all) loses
 *                                                # no rune by it. Lines: CONVERT_TARGET=start:5, NO_TURN_CELLS=, CONVERT_ROOM=first:N all:N, CONVERT_RESULT=start:5 Heart from 2,3: ... ok (or MISS: ABORT=convert-replay).
 *                                                # ABORT=convert-count, convert-no-start: proofs by count. convert-start-marked: a pinned start on a rune with a mark. convert-combined.
 *   node phone/autospin.js --keep=f,w            # work order 170 (issue #157): no rune of these types clears in ANY batch of the move, so they stay on the board (letters or
 *                                                # names; also in the frame modes). Strict: each search obeys it and a miss starts the ladder. With --2-match a pair of a kept type
 *                                                # is a clear too, and a plan that clears nothing is no plan. New runes that fall in from above are not known. Lines: KEEP=,
 *                                                # KEEP_ROOM=first:N all:N (the most combos that the colour counts allow beside the kept types), KEEP_RESULT=kept f,w ok or
 *                                                # MISS (ABORT=keep). By count, before any search: ABORT=keep-all (all six types), keep-too-few (no other type has runes for a
 *                                                # combo), keep-count (a number of combos out of reach). ABORT=keep-conflict: a type that another option wants to clear;
 *                                                # keep-unsupported: --rearrange. The mechanic targets and --shape-cells refuse it by its name.
 *                                                # Part 2 (天降): new runes are random, so among the plans that meet every demand the search takes one with a small risk that
 *                                                # they clear a kept rune (a price in combos: BoardSimulator.keepPrice of algorithm.js), and the log says the rest:
 *                                                # KEEP_RISK=f stays in 93% of 400 falls (combos 5). Played here with one seed, not the falls that chose the plan. --fall-chances=1,3,1,1,1,1:
 *                                                # how often each type falls in (Water, Fire, Wood, Light, Dark, Heart; default all equal: the tool does not know the team).
 *   node phone/autospin.js --prefer=w,f          # work order 170 (issue #158): a WISH and no rule: among the plans that meet every demand, one that clears many runes of these types in the
 *                                                # whole move and still makes good combos (the price of a rune in combos: BoardSimulator.preferPrice of algorithm.js). Never a reason
 *                                                # for "no plan": the search of before runs first, and the worth rungs after it (WORTH_RUNG, WORTH_WORK) can only bring a better plan.
 *                                                # PREFER_RESULT=w,f 14 of 16 (first batch 9) ok. --prefer-when=first: only the first batch counts (the green grid). Beside --first-combos
 *                                                # max the wish has no say. Refused: a type of --keep, --rearrange, the mechanic targets, --shape-cells.
 *   node phone/autospin.js --type-runes=w,6      # work order 179 (issue #183, phone/shield-demands.js): three demands of an enemy's shield, beside the other rules of a wave (also in the frame modes). At
 *                                                # least 6 Water runes clear in the whole move, all groups together (≥6 粒水符石盾); a plan that has them in the first batch comes first.
 *                                                # `,first` behind the value (also of --most-combos): only the first batch clears (the green grid).
 *                          --equal-groups=w,f    # the first batch has the same number of groups of each of these types, one at least (水火連擊相等盾). Two types to six.
 *                          --most-combos=4       # at most 4 combos in the whole move (≤4 連擊盾). The runes that fall in can make more: the search takes a small risk (the price of a sure number in
 *                                                # combos: BoardSimulator.mostPrice of algorithm.js), and MOST_COMBOS_RISK= says in how many of 400 played falls the number holds.
 *                                                # Strict: each search obeys them and a miss starts the ladder. Lines: TYPE_RUNES=, EQUAL_GROUPS=, MOST_COMBOS= and the same with _RESULT= ... ok
 *                                                # (or MISS: ABORT=type-runes, equal-groups, most-combos). By count, before any search: ABORT=type-runes-count, equal-groups-too-few,
 *                                                # most-combos-count. ABORT=demand-conflict: a type that another rule keeps back; demand-unsupported: --rearrange, --dissolve-later.
 *   node phone/autospin.js --dissolve-later 5,0  # work order 86: the rune of this cell (a SHOCKED rune of an arena defender) must
 *                                                # dissolve in batch 2 or later, never in the first batch (repeatable, or x,y+x,y). Use it with
 *                                                # --first-wave-no X (the colour of the defender): batch 1 then holds no group of X. The route never
 *                                                # enters the cell (a touch on it ends the move). Predicted WITHOUT skyfall by the same simulation as
 *                                                # every other result (phone/dissolve-later.js: a bounded depth-first search over the routes, rungs of
 *                                                # 6 to 14 moves inside --search-states / --search-ms / --max-moves). Result line
 *                                                # DISSOLVE_LATER_RESULT=5,0:batch2 ok or MISS (MISS = ABORT, no touch sent). Fewer than 3 runes of the
 *                                                # colour on the board: DISSOLVE_LATER_STALL (cannot dissolve this turn: play a stall move without this flag).
 *     For first-wave constraints: DoraSolver tries first, TargetPlanner constructs the
 *     arrangement if the beam misses, abort only if impossible/unroutable
 *     (no touch sent on abort). --first-min-combos N = legacy alias for N+.
 *   node phone/autospin.js --board B --dry --raw-board-log --touch-route --touch-steps 120   # default target: columns 0, 1, 5 to 100 points each
 *                                                # work order 88 (phone/touch-route.js, phone/touch-mode.js, docs/game/touch-route.md): a route for the 心動值 teams that
 *                                                # touches the chosen board columns many times in ONE move. The solver finds the NET route (all demands: --first-wave-no,
 *                                                # --clear-all, --stop-cell ... as usual), then a walk out and back over the same cells inside the chosen columns is inserted;
 *                                                # the swaps of that walk undo themselves, so the release board and every result line are the solver's. Lines: TOUCH_ROUTE,
 *                                                # TOUCH_COUNT, TOUCH_POINTS, TOUCH_RESULT (ok or MISS: drag.py refuses MISS). --touch-points 0:100,... --touch-gain 3 --touch-have --touch-cap --touch-attackers give the
 *                                                # points instead of touches; --touch-rule enter|distinct (enter is proven on the emulator, not on the phone); --touch-priority touches|demands;
 *                                                # --touch-members 0:w,1:w (colour letters: a first-batch score only); --animated c,r+c,r (never entered). The budget is the
 *                                                # steps the move allows (--touch-steps, measured by the operator) or the route limit of drag.py (--touch-budget from touch_budget.py). No group after the drag = MISS. Dry only, plain runes only, --board only.
 *   node phone/autospin.js --board B --dry --raw-board-log --touch-two-phase --touch-hearts 0:200,1:200,5:100 --touch-target 200 --touch-steps 120   # work order 88, item 7: phase 1 farms
 *                                                # only the attacker columns under the target (fewest steps), phase 2 is the solver from the held rune with ALL the remaining steps
 *   node phone/autospin.js --board B --dry --touch-probe=10 --touch-probe-col 3   # the probe: ONE column touched exactly N times, nothing else; says what to read
 *   node phone/autospin.js --first-wave-have=w,g # first wave must dissolve AT LEAST
 *                                                # ONE Water AND at least one Wood rune
 *                                                # (does NOT need to clear ALL of a
 *                                                # type — that's --clear-all). "all" =
 *                                                # require all 6 types (very likely
 *                                                # infeasible most rounds — expected).
 *                                                # If a listed type has too few on the
 *                                                # board to ever form a group this round
 *                                                # (<3, or <2 for a 2-match type), prints
 *                                                # FIRST_WAVE_HAVE_INFEASIBLE and asks
 *                                                # [y/N] to drop it and continue with the
 *                                                # rest (--force-partial-first-wave-have
 *                                                # skips the prompt). When a type IS
 *                                                # dropped, the remaining achievable
 *                                                # type(s) get a RESERVE FLOOR: this wave
 *                                                # may not drain them below their own
 *                                                # min-run (3, or 2 for 2-match) worth,
 *                                                # so a future spin can still pair them
 *                                                # once the dropped type is replenished
 *                                                # by skyfall. If DoraSolver's beam can't
 *                                                # find all listed types at once (a much
 *                                                # tighter target than 1-2 types — a real
 *                                                # local optimum, not a bug), TargetPlanner
 *                                                # CONSTRUCTS coverage the same way it does
 *                                                # for --clear-all (one small group per type,
 * # not full clearance). Live example:
 *                                                # --first-wave-have=w,g,f,l,d (5 types,
 *                                                # sealed cols 0/5) only got 2/5 via
 *                                                # DoraSolver alone at --beam 6400; the
 *                                                # TargetPlanner construction fix solved
 *                                                # all 5 in ~11.6s (combos=6).
 *   node phone/autospin.js --clear-all heart      # first wave must dissolve EVERY
 *                                                # heart on the board (boss 首批消除
 *                                                # 所有X符石). Comma list for several
 *                                                # types: --clear-all heart,water
 *                                                # (letters w/f/g/l/d/h or digits 0-5
 *                                                # work too). STRICT about thorn/sealed
 *                                                # columns: required runes there must be
 *                                                # dragged out and dissolved; fewer than
 *                                                # 3 of a type on the board = provably
 *                                                # impossible: prints CLEAR_ALL_INFEASIBLE
 *                                                # and interactively asks [y/N] whether to
 *                                                # drop it and solve normally with every
 *                                                # other flag intact (--force-partial-clear-all
 *                                                # skips the prompt and auto-continues; default
 *                                                # is abort, no touch, if not a TTY). Composes
 *                                                # with --first-combos/-runes, --sealed,
 *                                                # --start/--end. Clear-all alone CLUMPS the
 *                                                # required runes into one big group (1 combo);
 *                                                # add --first-combos N+ to split them into
 *                                                # multiple 3-groups for more combos (e.g.
 *                                                # --clear-all dark --first-combos 5+ turned a
 *                                                # 6-dark blob into [3,3] = 8 total combos). If
 *                                                # clear-all MISSes, raise --beam (8000+), keep
 *                                                # --max-path ~60 (a long path does not help).
 *   node phone/autospin.js --beam 800            # wider beam search (default 200; slower, finds more)
 *   node phone/autospin.js --max-path 40         # longer drag budget (default 30 moves)
 *   node phone/autospin.js --workers 4           # the SPLIT of the search: N shards (default 15, a constant: the same on every machine, work order 134).
 *                                                # It decides the plan (beam of a shard = beam / N). --workers 1 = exact sequential solve.
 *   node phone/autospin.js --threads 4           # how many shards run at the same time (default: CPU cores - 1, at most the split).
 *                                                # Speed only: the plan is the same with any value (proof: phone/test-split-134.js).
 *   node phone/autospin.js --max-moves 25        # route limit in cells (turn.py / spin.sh pass it from the move time and the touch
 *                                                # profile: conservative 23, fast-hold 120 at 5 s). The solver never returns a longer route.
 *                                                # Without --beam / --max-path a missed floor (first-combos, clear-all, first-wave-have/-no,
 *                                                # first-runes, start/end) is retried by itself up a ladder of beam/max-path (300/60, 600/90,
 *                                                # 1200/90, 2000/120) inside one work budget: --search-states N (default 4000000 states) and
 *                                                # --search-ms N (default 8000; 0 = no time cap). One ESCALATE line per step. --beam or
 *                                                # --max-path pins the search (no ladder) unless --ladder is given (turn.py with a stage plan: they are then the first search). NOT_FOUND after ladder ... = the ladder ran.
 * # (--workers: default 15, see above). --workers 1 =
 *                                                # exact sequential solve. Sharded results can
 *                                                # differ slightly from sequential either way;
 *                                                # for clear-all keep total --beam ~16000 so
 *                                                # each shard stays wide enough (~1000+).
 *   node phone/autospin.js --move-ms 215         # ms per CELL move (decimals ok) — the direct,
 *                                                # fine speed knob. The game drops the rune below
 *                                                # a sharp cell-traversal time (~205ms on the
 *                                                # shock stage); dial just above it. Default 240.
 *   node phone/autospin.js --step-ms 24          # alt: per-touch-point time (× steps-per-cell
 *                                                # = per move). Whole numbers jump 10ms/move, so
 *                                                # prefer --move-ms near the drop threshold.
 *   node phone/autospin.js --steps-per-cell 10   # touch points per cell (default 10 = 18px steps)
 *   node phone/autospin.js --check            # capture + recognize, write phone/check.html
 *                                             # (captured board beside detected 6x5 grid) — no solve, no touch
 *   node phone/autospin.js --raw-board-log    # legacy comma-separated BOARD_ROW<n>/
 *                                             # BOARD_AFTER_ROW<n>/FINAL_ROW<n> output
 *   node phone/autospin.js --board my.txt     # manual board (skips recognition), then spin
 *   node phone/autospin.js --board my.txt --dry
 *   node phone/autospin.js --start 5,1        # pin the drag's START cell (col,row,
 *                                             # 0-indexed: col 0-5, row 0-4)
 *   node phone/autospin.js --end 5,1          # pin the drag's END cell; --start and
 *                                             # --end are independent (may differ) and
 *                                             # compose with every other flag below.
 *                                             # Repeat --end to allow MULTIPLE end cells
 *                                             # (--end 5,1 --end 0,4): the rune may land
 *                                             # on ANY of them, and the solver picks
 *                                             # whichever gives the best combo outcome.
 *                                             # If no end can be reached within
 *                                             # --max-path the run aborts (no touch).
 *   node phone/autospin.js --fire-route       # drag leaves a fire trail: the last 6 cells
 *                                             # the finger LEFT stay on fire and cannot be
 *                                             # re-entered (self-avoiding within a sliding
 *                                             # window; oldest releases as you advance).
 *                                             # --fire-route N sets the trail length. Composes
 *                                             # with all other flags; may reduce combos.
 *   node phone/autospin.js --one-touch        # issue #170 (黏腐之軌, also in the frame modes): each rune that the finger touched is sticky at once, and the second touch of a rune ends the move. So the
 *                                             # route enters no cell two times, the start included: 29 moves at most. Every other rule goes beside it that goes beside --fire-route. Lines: ONE_TOUCH=on
 *                                             # and ONE_TOUCH_RESULT=N moves, no cell two times ok (or MISS: ABORT=one-touch).
 *   node phone/autospin.js --2-match=h,f      # named rune types dissolve at a run of TWO
 *                                             # instead of three (boss); a 2-run counts as a
 *                                             # full combo everywhere (scoring, first-wave
 *                                             # counts, clear-all). Types NOT listed still
 *                                             # need 3. Letters w/f/g/l/d/h or digits 0-5.
 *                                             # Composes with every other flag but --no-solvable of the same
 *                                             # type and the mechanic targets. Work order 168: the frame modes
 *                                             # take it too (letters or names): 2消 of the team, from the app.
 *                                             # --2-match-when=all|first|later: in every batch (default), in
 *                                             # the first batch only, or in every batch but the first.
 *   node phone/autospin.js --sealed 0,5       # force sealed columns; --sealed none disables
 *   node phone/autospin.js --shock-bases l    # set electric-rune base element(s) when the
 *                                             # bright glow defeats auto-detection: one letter
 *                                             # for all, or a comma list mapping to the
 *                                             # ELECTRIC_CELLS row-major order (e.g. w,l,d)
 *   node phone/autospin.js --drag-from=2      # drag from card 2 (1-6, left to right) instead
 *                                             # of a board cell: auto-reads that card's element
 *                                             # badge (live screen capture, required even with
 *                                             # --board) and drops a rune of that element at
 *                                             # (card-1, 0), displacing whatever was read there,
 *                                             # BEFORE solving. One continuous drag (card -> that
 *                                             # cell -> the rest of the solved path) — forces
 *                                             # --start to (card-1,0), overriding any --start
 *                                             # you pass. Unrecognized card badge = abort, no
 *                                             # touch sent (add its color to CARD_SIGNATURES).
 *   node phone/autospin.js --no-solvable-type=fire # override the locked element for the
 *                                             # board-wide no-solvable prohibition-ring overlay
 *                                             # (any cell, `%` suffix; auto-detected but the ring
 *                                             # color can't be reliably read — default Wood).
 *   node phone/autospin.js --cell 2,3=g --cell 4,0=w # declare a cell's TRUE rune type when a
 *                                             # boss FAKE-turns it (surface shows one element,
 *                                             # the rune really is another — fake runes render
 *                                             # pixel-identical to real ones, so recognition
 *                                             # can't tell; matching in the real game uses the
 *                                             # TRUE type). Repeatable, any cell; markers
 *                                             # (briar/shield/thorn/...) are preserved, only
 *                                             # the element changes; the truth follows the rune
 *                                             # through drags automatically in simulation.
 *   node phone/autospin.js --briar-base 0,4=d # correct ONE briar cell's base element when the
 *                                             # known briar+thorn ambiguous pairs (Dark/Heart,
 *                                             # Fire/Light — see BRIAR_AMBIGUOUS warnings) pick
 *                                             # wrong. Repeatable; errors on non-briar cells.
 *   node phone/autospin.js --shield-cell 5,0  # manually mark a cell SHIELDED — fallback for
 *                                             # when auto-detection misses (shield under the
 *                                             # fire-hazard overlay IS auto-detected via the
 *                                             # shield's pale bottom point, but that was
 *                                             # calibrated from one example). Repeatable.
 *   node phone/autospin.js --ignore-shield    # drop the shield floor entirely: shielded runes
 *                                             # become normal runes of their element (all may
 *                                             # dissolve; no ">=1 must survive" constraint).
 *   node phone/autospin.js --shield-rule=clear_all|keep_one|keep:N|clear_none
 *                                             # work order 74: the glass shield (加護, one state; a shielded rune
 *                                             # ALWAYS dissolves when matched in three) and what the WAVE wants done
 *                                             # with such runes (the enemy skill decides, never a default):
 *                                             # clear_all = every shielded rune dissolves in the FIRST batch;
 *                                             # keep_one / keep:N = shielded runes may dissolve, at least N remain after
 *                                             # the whole drag; clear_none = no shielded rune in any group of any batch.
 *                                             # Per RUNE (the shield travels with the rune: a shielded Dark and a plain
 *                                             # Dark differ). Board file token `d+` = shielded Dark; turn.py passes
 *                                             # --mark-cells=x,y:d@. The log ends with SHIELD_RESULT=cleared k of n
 *                                             # (first batch j); rule R ok|MISS (MISS: ABORT=shield-rule). Without the
 *                                             # flag the old floor stays (every colour keeps >= 1 shielded rune).
 *   node phone/autospin.js --after-spin-kill  # ignores every other flag/solver: after recognizing
 *                                             # the board, moves ONE cell into any free neighbor,
 *                                             # holds (never sends the release), screenshots it
 *                                             # (phone/screenshots/<timestamp>_mid-hold.png), then
 *                                             # force-stops the game while still held, restarts,
 *                                             # taps through the resulting "戰鬥尚未結束" resume
 *                                             # dialog (Continue), and waits for the board to
 *                                             # settle again (2nd screenshot: ..._post-continue.png).
 *                                             # Verified live: the board comes back byte-for-byte
 *                                             # identical to right before the move — nothing is
 *                                             # ever committed, so this is a safe repeatable probe
 *                                             # for "does the kill/restart/resume cycle still work"
 *                                             # on a real account, independent of solving. Composes
 *                                             # with --rounds (each round re-probes after reverting).
 *   node phone/autospin.js --screenshot-after-spin  # after the spin's drag(s) finish (works for
 *                                             # both normal single-drag mode and --rearrange's
 *                                             # multi-drag mode), saves a screenshot to
 *                                             # phone/screenshots/<timestamp>_after-spin.png. Off
 *                                             # by default (no option — plain on/off flag).
 *
 * Shield overlay (`+` suffix, live 2026-07-10): per-rune status — cannot
 * dissolve even at a match of 3+, but CAN be picked up and dragged/passed
 * through freely, and the shield TRAVELS WITH THE RUNE when dragged (User-
 * confirmed) — NOT positional like sealed columns. Modeled the same way as
 * the FROZEN ice mechanic: the solver board gets the per-rune FROZEN
 * value at that cell (never matches, moves/falls normally), while the
 * display label keeps the real element (`Wood+`). Auto-detected via a
 * dedicated signature; only confirmed on Wood so far — other elements are
 * unmeasured (unknown-guard refuses).
 *
 * Hurricane zone (`Hurricane` label, live 2026-07-10): an opaque positional
 * column effect. Its hidden runes cannot dissolve, be picked up, touched,
 * entered, or passed through. Auto-detected from the neutral-gray cyclone
 * texture and modeled with NO_DISSOLVE|NO_PICKUP|NO_SWAP on every zone cell.
 *
 * Board file: 5 lines x 6 tokens (comma/space separated). Tokens: w=Water
 * f=Fire g=Wood(green) l=Light d=Dark h=Heart or digits 0-5. Suffixes
 * (combinable): `*` thorn/sealed-column marker, `!` locked (cannot pick up or
 * drag through: CELL_FLAGS NO_PICKUP|NO_SWAP), `x` this cell cannot dissolve
 * (CELL_FLAGS NO_DISSOLVE), `^` electric (interrupts the drag if touched
 * or passed through, still dissolves with its base element, and clearing it
 * first-wave gets a big solver bonus — token g^ = electric Wood), `#` frozen
 * (ice mechanic: an ICED rune is fully normal — dissolvable — but if it
 * survives a spin round it FREEZES for 3 rounds: can move / be dragged /
 * pass-through, the ice travels WITH the rune, but it cannot dissolve until
 * the freeze expires. `#` marks the FROZEN state, solved as the per-rune
 * FROZEN value 6, not a positional flag. The dissolvable iced pre-state needs
 * no marker — it plays as its base element). Work order 73 (user, 2026-12-12): a frozen rune can be moved
 * (start cell, route, swaps), never dissolves in one drag and BLOCKS a line it sits in (the other two do not
 * dissolve through it; three or more unfrozen runes in a row dissolve as usual). `#1` `#2` `#3` = level, the
 * turns until it thaws: logged (FROZEN_LEVELS), no effect on the drag; FROZEN_RESULT=frozen:n/n ok says that
 * no frozen rune dissolved in any batch. --mark-cells=x,y:w# (or w#2) passes a frozen cell of turn.py.
 * Work order 61: `s` a touch on this cell ENDS the move (an enemy shot row, a sticky rune): the route may END on it (the last
 * step enters it and the swap counts) and may never pass through it or start on it (CELL_FLAGS TOUCH_ENDS); `e` the rune is an
 * enhanced rune (white sparkle), used by --first-wave-have-enhanced (the mark travels with the rune). Issue #114: `b` the rune is an
 * enhanced race rune (the eye badge of a team): it plays as its colour, and only --convert start:N (phone/convert-start.js) reads the mark.
 * Example line:  f* l w! g^ h f#   or   ws ws gs fs ls ds   (a shot row)
 *
 * Sealed columns (special-card mode): thorn-overlaid runes mark columns that
 * cannot dissolve but can be dragged through. Auto-detected from the thorn
 * overlay (>=3 thorned cells in a column); override with --sealed.
 *
 * Device facts (Mi 9T Pro, 1080x2340): board cells are 180px; column centers
 * x=90+180*gx, row centers y=1330+180*gy. MaaTouch coords are 1:1 screen px.
 * Real-game channel: demo account only; board geometry and signatures below.
 */
const STARTED = performance.now();   // order 163, M1: the start of this program, for the time limits of search-limit.js (bridge/warm_node.js waits for its job first and loads this file anew for each one)
const { execSync, execFileSync, spawn } = require('child_process');
let manualSerial;
function bindManualDevice() {
  const serial = process.env.TOS_SERIAL || '';
  const endpoint = /^([0-9.]+):([0-9]{1,5})$/.exec(serial);
  const usb = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(serial) && !/^\d+(?:\.\d+){3}$/.test(serial);
  if (!usb && !(endpoint && require('net').isIPv4(endpoint[1]) && +endpoint[2] > 0 && +endpoint[2] <= 65535)) {
    throw Error('Set TOS_SERIAL to the verified USB serial or IPv4:PORT. No touch.');
  }
  if (process.env.ANDROID_SERIAL && process.env.ANDROID_SERIAL !== serial) {
    throw Error('TOS_SERIAL and ANDROID_SERIAL differ. No touch.');
  }
  // All ADB children, including shell captures and cleanup commands, inherit this ADB selector.
  process.env.ANDROID_SERIAL = serial;
  if (execFileSync('adb', ['-s', serial, 'get-serialno'], {encoding: 'utf8', timeout: 5000}).trim() !== serial) {
    throw Error('ADB did not confirm TOS_SERIAL. No touch.');
  }
  manualSerial = serial;
}
function manualTouch(fromFile = false) {
  if (!manualSerial) throw Error('Manual touch requires a verified serial.');
  const cmd = 'CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App';
  return spawn('adb', ['-s', manualSerial, 'shell', cmd + (fromFile ? ' < /data/local/tmp/tos_spin.txt' : '')],
    {stdio: [fromFile ? 'ignore' : 'pipe', 'ignore', 'ignore']});
}
const fs = require('fs');
const path = require('path');
const badgeRunes = require('./badge-runes');   // work order 85: enhanced race runes (eye badge), the one reader of the kind race_badge
const { DissolveLaterSearch, trackMarks, stallInfo } = require('./dissolve-later.js');
const turnRunes = require('./turn-runes.js');   // work order 173: --convert=start:N, the first N touched runes turn into the type of the start rune
const shieldDemands = require('./shield-demands.js');   // work order 179: --type-runes, --equal-groups, --most-combos
const { Board, BoardSimulator, DoraSolver, HaveSearch, ExactRunesSearch, TargetPlanner, RearrangeSolver, RearrangeCoveragePlanner, decomposeRearrangement, solveRearrangeConvertAware, CELL_FLAGS, FROZEN, SHIELD_BASE, CURSE_BASE, ENHANCED_BASE, baseType, parseShieldRule, computeMaxTotalCombosBound, keepOk, playFalls, planWorth, FALL_SEED, wishedOf, applyDragSwap, demandsOk, groupsEach, needsLater, fallLimit } = require('../algorithm.js');
const { solveDoraParallel, solveExactRunesParallel, solveClearAllParallel, solveHaveParallel, solveMaxFirstCombosParallel, solveRearrangeConvertAwareParallel, defaultWorkers, setThreads } = require('./parallel.js');

const COLS = [90, 270, 450, 630, 810, 990];
const ROWS = [1330, 1510, 1690, 1870, 2050];
const PATCH_HALF = 55, PATCH_STEP = 5;

// --after-spin-kill (2026-07-10): kill+restart+resume trick, verified live.
// Real TOS package/activity (this device): force-stopping mid-battle and
// relaunching shows a "戰鬥尚未結束" (battle not ended) resume dialog;
// tapping Continue reloads the board at its last checkpoint. Verified this
// checkpoint is BEFORE an in-flight, never-released drag: touch-down + move
// without ever sending the MaaTouch release, then force-stop while still
// held, reverted to a byte-for-byte identical board (same HP/CD/currency) —
// so the safe way to use this trick is to hold, never release, then kill.
const TOS_PKG = 'com.madhead.tos.zh';
const TOS_ACTIVITY = 'com.unity3d.player.UnityPlayerActivity';
// Continue-button tap point, as a FRACTION of screen size (measured live on
// this 1080x2340 device at (339,1375) — resolution-independent so it survives
// a different device/DPI). Scaled against a live `adb shell wm size` read.
const CONTINUE_BUTTON_FRAC = { x: 0.314, y: 0.588 };
const SCREENSHOT_DIR = path.join(__dirname, 'screenshots');

// --drag-from card geometry (Mi 9T Pro, live-measured 2026-07-10). The 6
// character cards sit in a row above the board; their horizontal centers
// align with the board's own COLS (confirmed: card box left edges measured
// at 10,192,... i.e. exactly a 180px cell width apart, box center ~= COLS).
// CARD_TOUCH_Y = card box vertical center (1020-1178), used as the physical
// touch-down point. CARD_BADGE_X/Y = the small element-icon badge in each
// card's top-left corner (offset from the box, NOT centered on COLS), used
// only for color sampling — measured center (34,1042) for card 1, spaced by
// the same 180px column width.
const CARD_TOUCH_Y = 1099;
const CARD_BADGE_X = [34, 214, 394, 574, 754, 934];
const CARD_BADGE_Y = 1042;
const CARD_PATCH_HALF = 10, CARD_PATCH_STEP = 2;
// Drag pacing: PC-side deadline-scheduled writes. The held rune TRAILS the
// finger and cuts corners at speed (into shock cells); human-like
// pacing plus turn dwells (gridPathToScreenPath) keep it on the finger's
// path. Instant injection is only safe on hazard-free boards.
const STEP_MS = 24;          // per touch point -> 240ms/move at 10 points/cell
const STEPS_PER_CELL = 10;   // 18px per event on 180px cells

// Rune encoding: 0=Water 1=Fire 2=Wood 3=Light 4=Dark 5=Heart.
// Signatures calibrated from live screenshots (Mi 9T Pro, 2026-07-07).
// Thorn = black web overlay shown on runes sitting in sealed columns.
// HARD RULE: every entry must be a LIVE-MEASURED patch average.
// Never extrapolate — a wrong signature misreads silently, an absent one makes
// the unknown-guard refuse to spin and print the measured rgb/dark% to add here.
// Known-missing variant (never observed yet): enhanced (white sparkle) Wood.
const SIGNATURES = [
  { type: 0, thorn: false, rgb: [68, 146, 202] },  // Water
  { type: 1, thorn: false, rgb: [213, 36, 16] },   // Fire
  { type: 2, thorn: false, rgb: [30, 178, 39] },   // Wood
  { type: 3, thorn: false, rgb: [194, 144, 11] },  // Light
  { type: 4, thorn: false, rgb: [180, 33, 208] },  // Dark
  { type: 5, thorn: false, rgb: [229, 92, 168] },  // Heart
  { type: 0, thorn: false, enhanced: true, rgb: [118, 193, 239] }, // Water enhanced (white sparkle)
  { type: 1, thorn: false, enhanced: true, rgb: [246, 101, 67] },  // Fire enhanced (white sparkle)
  { type: 3, thorn: false, enhanced: true, rgb: [241, 188, 51] },  // Light enhanced (white sparkle)
  { type: 4, thorn: false, enhanced: true, rgb: [225, 77, 237] },  // Dark enhanced (white sparkle)
  { type: 5, thorn: false, enhanced: true, rgb: [253, 183, 204] }, // Heart enhanced (white sparkle)
  { type: 0, thorn: false, electric: true, rgb: [172, 248, 247] }, // Electric rune (flicker phase A)
  { type: 0, thorn: false, electric: true, rgb: [191, 251, 250] }, // Electric rune (flicker phase B)
  // ICED pre-freeze state: still dissolves as its base element this turn, but
  // should be prioritized because survivors become FROZEN for later rounds.
  // DISABLED 2026-07-10: unlike every other
  // calibration this session, these 3 had no "User-confirmed at (x,y)"
  // citation — just a bare "live 2026-07-10" comment. A live board's plain
  // Water cell (5,0) matched Iced Water by a WIDE, confident margin (dist
  // 23.9 vs 51.2+ to any real Water variant — not a narrow tiebreak like the
  // Dark/Heart pair), and the User confirmed they have never actually seen a
  // genuine iced-then-frozen rune. Same root cause as the frozen entries
  // (mislabeled at capture time): kept `disabled:true` with the historical
  // rgb so a future GENUINELY confirmed sighting (one that later turns into
  // a frozen shell, closing the loop end to end) can be compared and
  // re-enabled, rather than losing the data and recalibrating from zero.
  { type: 4, thorn: false, iced: true, disabled: true, rgb: [168, 110, 225] }, // Iced Dark, live 2026-07-10 — UNCONFIRMED, see disable note above
  { type: 5, thorn: false, iced: true, disabled: true, rgb: [190, 140, 206] }, // Iced Heart, live 2026-07-10 — UNCONFIRMED, see disable note above
  { type: 0, thorn: false, iced: true, disabled: true, rgb: [115, 162, 217] }, // Iced Water, live 2026-07-10 — UNCONFIRMED, see disable note above
  // Dim plain-Water variant (live 2026-07-10, User-confirmed): after
  // disabling the unconfirmed Iced-Water entry above, this same cell's
  // NEXT-nearest match was the disabled-adjacent-but-still-ENABLED "Frozen
  // Fire shell round 1" signature (176,171,210, dist 49.3, well under
  // MAX_SIG_DIST) — worse than iced (would have blocked a normal Water from
  // dissolving at all). The cell genuinely renders dimmer than the
  // enhanced-Water cluster on this board (r+10/g-24/b-28 vs (118,193,239))
  // by a wide, uniform margin, frame-stable across 8 captures — not
  // animation flicker. No structural cause found (not a thorn/corner/edge
  // positional effect: sibling row-0/col-5 cells read normally). Adding the
  // measured value directly as a 3rd plain-Water reference point, same
  // per-instance-variance pattern.
  { type: 0, thorn: false, rgb: [128.7, 164.8, 197.6] }, // Water (dim variant)
  // FROZEN rune (ice mechanic). Two states: an ICED rune is fully normal
  // and dissolvable (dissolve it that round or it freezes!); if it survives a
  // spin round it becomes FROZEN for 3 rounds — can move/drag/pass-through
  // (the ice travels WITH the rune) but cannot dissolve. This signature is
  // the FROZEN white-crystal shell, whose appearance CHANGES each of its 3
  // rounds — later-round shells and the dissolvable iced look are UNMEASURED
  // (unknown-guard will refuse and print rgb to add here). The shell fully
  // masks the base element: all 5 frozen cells on the live board read an
  // identical (176,171,210) regardless of base (Fire underneath per the
  // User). Frame-stable (delta 0) and NOT an electric-glow candidate (only b
  // clears its threshold). main() puts the per-rune FROZEN value (6) on the
  // solver board instead of a positional flag; the placeholder type here is
  // display-only. Measured live 2026-07-08.
  { type: 1, thorn: false, frozen: true, rgb: [176, 171, 210] },     // Frozen (shell, round 1 of 3)
  // SOFT-DISABLED 2026-07-10 (live User report), NOT deleted —
  // `disabled:true` makes classify() skip these as match candidates while
  // keeping the historical rgb/comment, so a future genuine sighting can be
  // compared against them (and re-enabled by removing the flag) instead of
  // starting calibration from zero. Both "2 rounds left" entries below sat
  // closer, by raw-RGB distance, to User-confirmed plain thorn-Water AND
  // plain thorn-Heart cells (on a board with NO frost active at all,
  // User-confirmed) than those cells' own correct signatures — misreading 6
  // live cells as "Fire#" (frozen). `classify()` searches ALL signatures
  // regardless of the cell's own detected thorn state, so even the
  // thorn:false entry was reachable for a thorn-darkened cell. Colliding with
  // two DIFFERENT unrelated confirmed types is strong evidence both samples
  // were themselves mislabeled plain thorn cells, not real frozen
  // calibrations — re-verify with the User (not just visual impression)
  // before re-enabling either.
  { type: 1, thorn: false, frozen: true, disabled: true, rgb: [178, 112, 123] }, // Frozen Fire shell, 2 rounds left, brighter crystal, live 2026-07-10
  { type: 1, thorn: true, frozen: true, disabled: true, rgb: [114, 112, 130] },  // Frozen + thorn/fence overlay, live 2026-07-09
  { type: 1, thorn: true, frozen: true, rgb: [115, 90, 95] },         // Frozen Fire + thorn/fence overlay, 2 rounds left, live 2026-07-10 — NOT shown to collide on today's board (dist ~47-55 from all 6 disputed cells) so left enabled, but shares the same suspect "2 rounds left" provenance and was never independently User-confirmed as frozen; treat a future match with suspicion
  { type: 0, thorn: true, rgb: [70, 98, 119] },    // Water + thorn
  { type: 1, thorn: true, rgb: [129, 61, 53] },    // Fire + thorn
  { type: 2, thorn: true, rgb: [59, 116, 62] },    // Wood + thorn
  { type: 3, thorn: true, rgb: [118, 98, 52] },    // Light + thorn
  { type: 4, thorn: true, rgb: [115, 58, 124] },   // Dark + thorn
  { type: 5, thorn: true, rgb: [140, 79, 113] },   // Heart + thorn
  // SHIELD overlay (new mechanic, live 2026-07-10, User-stated): a per-cell
  // status — cannot dissolve even at a match of 3+, but CAN be picked up and
  // dragged/passed through freely. Structurally identical to the existing
  // sealed/fence NO_DISSOLVE semantics, just positional-per-rune
  // instead of whole-column, and confirmed a HARD engine-level block (unlike
  // the fire-hazard's post-hoc rejection) — reuses CELL_FLAGS
  // NO_DISSOLVE directly, no new solver semantics needed. Visually: a pale
  // translucent shield-shaped border + white shamrock watermark over the
  // base rune; NOT a darkening overlay (measured dark%~1, vs thorn's >20%) so
  // it doesn't interact with thorn detection. Whole-cell average is stable
  // and consistent across 3 live cells (101,190,113)/(102,190,113) — a clean
  // ~104-unit distance from plain Wood, well past MAX_SIG_DIST, so it needs
  // its own signature entry rather than being recovered via chromaticity.
  // Only confirmed on Wood so far — shield on other elements is UNMEASURED
  // (unknown-guard will refuse and print rgb, same as every other
  // unmeasured variant in this table).
  { type: 2, thorn: false, shield: true, rgb: [101, 190, 113] }, // Wood + shield
  // Shield + thorn/fence combo (live 2026-07-10, User-confirmed at (5,1)/
  // (5,2), both in the sealed edge column): the plain-shield signature above
  // was ~71 units away (past MAX_SIG_DIST) once thorn-darkened, and the
  // nearest OTHER match was Water+thorn at dist 40.3 — close enough to be
  // silently accepted as Water rather than refused. Two live samples
  // (88,123,93)/(87,123,93) agree tightly, consistent with thorn darkening
  // the plain-shield rgb by roughly the same ratio seen on other types.
  { type: 2, thorn: true, shield: true, rgb: [88, 123, 93] }, // Wood + shield + thorn
  // Shielded Dark (live 2026-07-10, User-confirmed on 9 cells). Two
  // distinct plain clusters on the same board (per-instance brightness
  // variance, same phenomenon as the earlier card badges), both dark%~0 like all
  // shield variants. Without these entries the cells silently matched the
  // ICED signatures (Dark~/Heart~) — wrong element AND wrong solver
  // semantics. The thorn variant sits only ~20 raw units from live thorn-
  // Heart cells — disambiguated by the r-b family discriminator in
  // classify(), not by raw distance alone.
  { type: 4, shield: true, rgb: [185, 112, 207] },             // Dark + shield (cluster A)
  { type: 4, shield: true, rgb: [215, 151, 230] },             // Dark + shield (cluster B, brighter)
  { type: 4, thorn: true, shield: true, rgb: [133, 114, 140] }, // Dark + shield + thorn
  // Bright-drifted thorn palette (live 2026-07-10): this stage renders
  // thorn cells ~38 units brighter than the original thorn calibration —
  // live confirmed Water*/Heart* cells sat dist 38.9 from their own
  // signatures, close enough that the shield-Dark+thorn point above stole a
  // real Water* cell by <1 unit. Second calibration points at the drifted
  // values restore confident raw matches (the original points stay for the
  // original stage/lighting).
  { type: 0, thorn: true, rgb: [96, 121, 137] },   // Water + thorn (bright stage)
  { type: 5, thorn: true, rgb: [143, 116, 123] },  // Heart + thorn (bright stage)
  // Bright-stage Dark+thorn and Fire+thorn (live 2026-07-12, User-confirmed
  // at (0,0)/(0,4) and (5,1)): without their own points, bright plain
  // Dark+thorn (132,89,134) matched Dark+SHIELD+thorn at dist 26 (false
  // `+`), and bright plain Fire+thorn (129,92,83) matched the suspect
  // "Frozen Fire + thorn, 2 rounds left" entry at 18.5 (false `#` — that
  // entry's suspicion note strikes again; left enabled per minimal
  // change, but this is its second offense). With these points each plain
  // read matches its own at ~0-1.
  { type: 4, thorn: true, rgb: [132, 89, 134] },   // Dark + thorn (bright stage)
  { type: 1, thorn: true, rgb: [129, 92, 83] },    // Fire + thorn (bright stage)
  // Adding the Fire point above STOLE the same stage's Light+thorn cells
  // ((5,3)/(5,4), previously matching the original Light+thorn point at
  // 35.3 by luck; the Fire point sat 25.8) — caught by comparing the full
  // board against the pre-change output (the earlier re-check-the-siblings
  // lesson). Each now matches its own point at ~0; Fire/Light bright-thorn
  // sit 26.3 apart — comfortable.
  { type: 3, thorn: true, rgb: [137, 116, 76] },   // Light + thorn (bright stage)
  // Bright plain Wood+thorn (live 2026-07-10, User-confirmed): a plain
  // thorn-Wood cell measured (78,103,78) while its SIBLING on the same board
  // measured (64,113,65) (spot-on the original Wood* signature) — per-
  // instance brightness variance, NOT a uniform stage
  // drift. The bright instance sat 27.1 from Wood+shield+thorn vs 28.4 from
  // plain Wood* — misread as shielded by 1.3 units. Whitish-pixel-fraction
  // was probed as a shield discriminator and does NOT separate (plain
  // Hearts overlap non-thorn shields); the signature point is the fix.
  { type: 2, thorn: true, rgb: [78, 103, 78] },    // Wood + thorn (bright instance)
  // Shielded Heart (live 2026-07-12, User-confirmed on 3 cells — (4,0)/(4,1)/
  // (5,1) — all measuring an identical (218,140,189), r-b=+29, cleanly in the
  // Heart-family direction per the r-b discriminator above). No Heart+shield
  // entry existed yet, so nearest-match fell through to the closest available
  // shield signature (Dark+shield cluster B, dist 42.6) — silently wrong
  // element. This point sits far enough from both Dark+shield clusters
  // (dist 42.6/46.9) that the existing r-b family discriminator (scoped to
  // thorn cells only) isn't needed here; these are plain non-thorn shields.
  { type: 5, shield: true, rgb: [218, 140, 189] }, // Heart + shield
  // Fire+shield (live 2026-07-12, User-confirmed at (3,0)/(4,1)/(3,3), all
  // measuring an identical (221.7,162.2,141)): sat 53 from Heart+shield —
  // inside MAX_SIG_DIST, so it silently misread as Heart until this entry
  // existed (same gap as the earlier missing Heart+shield). Shield coverage now:
  // Wood/Dark/Heart/Fire (+thorn variants for Wood/Dark/Fire); Water/Light
  // shield still unmeasured — unknown-guard refuses.
  { type: 1, shield: true, rgb: [221.7, 162.2, 141] }, // Fire + shield
  // Fire+shield+thorn (live 2026-07-12, User-reported at (5,0)/(5,1)/(0,1),
  // crops confirm white shield + orange flame under the thorn web): the
  // plain Fire+shield point above sits ~97 away once thorn-darkened, so
  // nearest-match fell through to Heart+thorn(bright) at dist 16-18 —
  // silently wrong element, third time this exact shield+thorn gap has
  // opened (Wood, Dark, now Fire). Point = mean of the two clean
  // cells (137.0,115.7,108.0)/(136.3,115.1,107.7); the third cell carries a
  // briar skull badge diluting green and still matches at ~9. Nearest
  // competitor is Heart+thorn(bright) at 16.4 — modest margin, and r-b here
  // (+29) overlaps the Heart family's range (+15.7..+27), so the thorn-cell
  // family discriminator could NOT rescue this pair. The predicted knife-
  // edge was hit the SAME DAY: a briar-badged Heart+thorn measured
  // (132.1,108.9,117.2) — 12.2 from this point vs 14.2 from its own — and
  // was stolen. Raw distance cannot separate this pair at all; the
  // shield-rim region probe in classifyBoardCell (fireShieldRimFrac) is the
  // real separator, this point only routes candidates into that race.
  { type: 1, thorn: true, shield: true, rgb: [136.7, 115.4, 107.9] }, // Fire + shield + thorn
];
const MAX_SIG_DIST = 60;

// Chromaticity (r,g,b normalized to sum=1): brightness-invariant color, same
// principle as electricBase's glare-floor subtraction. Defined here (used by
// EDGE_HAZARD_SIGNATURES below, evaluated at module load) and again by
// classifyEdgeHazardBase per live sample.
function chroma(rgb) {
  const s = rgb[0] + rgb[1] + rgb[2];
  return [rgb[0] / s, rgb[1] / s, rgb[2] / s];
}

// Fiery edge-hazard overlay (left/right columns): the flame masks the normal
// board signature, so classify the hidden base from the center patch only.
// Live-calibrated from user-confirmed labels, 2026-07-10. Classified in
// CHROMATICITY space, not raw RGB: the flame's brightness varies by scene
// lighting/animation phase, and two live captures of the SAME board (~13%
// apart in absolute brightness) gave the SAME chromaticity per cell but
// different (wrong) nearest-signature results under raw Euclidean RGB
// distance — confirming the hazard's base type is a fixed per-cell property
// (never changes turn-to-turn) that raw-RGB matching was failing to read
// consistently.
// ⚠️ Heart and Water are NOT reliably separable at this overlay (found live
// 2026-07-10): on one board, User-confirmed (5,2)=Heart and (0,3)=Water
// measured (169,86,67) and (169,86,67) — literally under 1 RGB unit apart at
// every patch size tested (10/20/35/50), not a sampling artifact. Whatever
// visually distinguishes them here isn't average color. Both entries are
// kept (better to sometimes guess wrong between Heart/Water than refuse and
// block settling), but a nearest-match hit on either should be treated as
// LOW CONFIDENCE for that specific distinction — Dark/Fire/Light stay well
// separated (0.10+ margin) so cross-matching into those remains rare.
const EDGE_HAZARD_SIGNATURES = [
  { type: 1, rgb: [149, 60, 30], chroma: chroma([149, 60, 30]) }, // Fire
  { type: 3, rgb: [145, 74, 29], chroma: chroma([145, 74, 29]) }, // Light
  { type: 4, rgb: [146, 55, 59], chroma: chroma([146, 55, 59]) }, // Dark
  { type: 5, rgb: [156, 60, 52], chroma: chroma([156, 60, 52]) }, // Heart
  { type: 0, rgb: [149, 94, 74], chroma: chroma([149, 94, 74]) }, // Water (earlier board, User-confirmed 2026-07-10)
  { type: 5, rgb: [169, 86, 67], chroma: chroma([169, 86, 67]) }, // Heart (5,2), User-confirmed 2026-07-10
  { type: 0, rgb: [169, 86, 67], chroma: chroma([169, 86, 67]) }, // Water (0,3), User-confirmed 2026-07-10 — see ambiguity note above
  { type: 4, rgb: [167, 88, 79], chroma: chroma([167, 88, 79]) }, // Dark (5,3), User-confirmed 2026-07-10
  { type: 5, rgb: [167, 86, 66], chroma: chroma([167, 86, 66]) }, // Heart (0,4), User-confirmed 2026-07-10
  // ⚠️ This stage's Fire peek-through (2026-07-12, User-confirmed at (0,0))
  // lands chroma-dist 0.028 from the Heart entry directly above — the
  // documented Heart/Water ambiguity zone now includes Fire from a
  // brighter-lit stage. Each true class still matches its own point at ~0;
  // a sample landing BETWEEN them can guess wrong (accepted, same
  // trade-off: better than blocking settling) — `--cell x,y=t` is the
  // universal per-run correction when the eye disagrees.
  { type: 1, rgb: [166, 88, 57], chroma: chroma([166, 88, 57]) }, // Fire (0,0), User-confirmed 2026-07-12 (bright stage)
  // Bright-stage Light ((5,3)/(5,4), User-confirmed 2026-07-12): 0.025 from
  // the bright-Fire point above — Fire/Light join the ambiguity cluster on
  // this stage (each true class matches its own point at ~0; between =
  // may guess wrong; --cell x,y=t corrects).
  { type: 3, rgb: [177, 96, 53], chroma: chroma([177, 96, 53]) }, // Light (5,3)/(5,4), User-confirmed 2026-07-12 (bright stage)
];
// Raised 0.035->0.08 (2026-07-10) to include the new calibration points
// above (measured 0.044-0.073 from the nearest PRE-EXISTING signature) —
// still a comfortable margin under the nearest WRONG-type distance (Fire/
// Light stayed 0.11+ away in the same measurement), so this doesn't create
// new false-positive risk, it just accepts the Heart/Water ambiguity above.
const MAX_EDGE_HAZARD_DIST = 0.08;

// "Briar" overlay (new mechanic, live 2026-07-12, User-stated): a dark rose/
// thorn-ring texture, POSITIONAL (stays with the CELL, confirmed by the
// User — unlike shield/curse which travel with the rune). Behavior
// (User-confirmed): touching/dragging THROUGH is fine, dissolving is fine —
// the ONLY rule is the drag must never END on one of these cells. This is a
// pure solver-eligibility filter (DoraSolver/TargetPlanner avoidEndCells,
// the inverse of the existing endCells/--end mechanism), not a dissolve
// constraint, so it needs no CELL_FLAGS/board-value trick at all — the
// board keeps the cell's ordinary type.
//
// COMPLETE per-base palette (2026-07-12, reconciled across THREE live boards
// + a direct User re-confirmation): the briar tint maps
// 1:1 to the base element and is rock-stable per cell (±3 units across 15
// captures over ~10s, no animation). Earlier sessions each rebuilt this
// table from ONE board's labels and threw away the previous board's
// confirmations, which made every new board look like a contradiction; lining
// up ALL confirmed labels across boards showed a single consistent palette
// with exactly one conflicting label — re-asked, and the User confirmed it
// was a slip ((4,4) is Water, not Light). The tint visibly tracks the base
// hue (blue-ish Water, yellow-ish Light, green-ish Wood, pure-red Fire,
// pink Heart, purple Dark).
//
// Thorn/sealed-column variants are darkened DIFFERENTLY (not a fixed
// multiple) — each needs its own live-measured entry; Heart+thorn and
// Wood+thorn measured so far, the other four refuse via the unknown-guard
// until seen. Briar detection itself stays structural (darkPct>0.45).
const BRIAR_SIGNATURES = [
  { type: 0, rgb: [51, 25, 34] },              // Water briar (boards A+C, User re-confirmed)
  { type: 1, rgb: [71, 9, 7] },                // Fire briar (boards B+C)
  { type: 2, rgb: [45, 29, 9] },               // Wood briar (boards A+C)
  { type: 3, rgb: [67, 22, 6] },               // Light briar (boards B+C)
  { type: 4, rgb: [66, 9, 33] },               // Dark briar (boards A+C)
  // Second Dark cluster (board H (2,4), User-confirmed 2026-07-12): plain
  // Dark briar showed per-instance brightness variance —
  // (71,13,36) sat 6.8-7.1 from the point above and was correctly refused;
  // nearest OTHER type from here is Heart at 9.9, so no silent cross-type
  // flip, but runner-up warnings may fire for samples landing between.
  { type: 4, rgb: [71, 13, 36] },              // Dark briar (bright instance)
  { type: 5, rgb: [74, 18, 28] },              // Heart briar (boards A+B+C)
  { type: 5, thorn: true, rgb: [60, 15, 20] }, // Heart briar + thorn (board B (0,4))
  { type: 2, thorn: true, rgb: [49, 20, 13] }, // Wood briar + thorn (board C (0,4), User-confirmed)
  // ⚠️ KNOWN AMBIGUOUS PAIR (2026-07-12, board D, User-confirmed): Dark
  // and Heart briar+thorn measure only ~4.8 apart (whole-cell) and ~4.5
  // apart even at cell CORNERS — a genuine sensor limit (same class as
  // the earlier edge-hazard Heart/Water pair), NOT a threshold problem. Both
  // entries stay so nearest-match picks the closer one; when the runner-up
  // of a DIFFERENT type is within the same tolerance, a BRIAR_AMBIGUOUS
  // warning is logged and --briar-base can correct the specific cell.
  { type: 4, thorn: true, rgb: [56.3, 12.4, 21.5] }, // Dark briar + thorn (board D (0,4), User-confirmed)
  // The thorn-variant cluster is CROWDED: Fire/Heart/Dark+thorn all sit
  // within ~8.6-9.9 of each other (vs the plain palette's 13+ separation) —
  // the BRIAR_AMBIGUOUS warning + --briar-base override are load-bearing
  // for all three of these, not just the original Dark/Heart pair.
  { type: 1, thorn: true, rgb: [59, 12, 12] },       // Fire briar + thorn (board E (0,4), User-confirmed 2026-07-12)
  // ⚠️ only 7.7 from Dark+thorn (midpoint ~3.9, inside per-cell noise ±3) —
  // BRIAR_AMBIGUOUS/--briar-base are the safety net.
  { type: 0, thorn: true, rgb: [51, 18, 22] },       // Water briar + thorn (board F (0,4), User-confirmed 2026-07-12)
  // ⚠️ only 5.5 from Fire+thorn — INSIDE the 6 tolerance (it silently
  // misread as Fire before this entry existed, board G). With its own point
  // each class matches at ~0 and the other appears as a <6 runner-up, so
  // BRIAR_AMBIGUOUS fires on every Fire/Light thorn read — expected noise,
  // trust the eye / --briar-base when they disagree. Thorn palette COMPLETE
  // (all 6 bases measured).
  { type: 3, thorn: true, rgb: [56.1, 16.6, 11.6] }, // Light briar + thorn (board G (0,4), User-confirmed 2026-07-12)
];
// Closest cross-type pair among PLAIN entries is Dark/Heart at 13.0
// (Fire/Light at 13.6) — ambiguity midpoint 6.5, per-cell noise <=3-4, so 6
// refuses at the midpoint while real same-type reads (dist <=4) pass. The
// thorn-variant Dark/Heart pair sits INSIDE this tolerance (see above) —
// handled by the ambiguity warning + override rather than the threshold.
const MAX_BRIAR_DIST = 6;
function classifyBriarBase(stats) {
  let best = null, bestDist = Infinity, runnerType = null, runnerDist = Infinity;
  for (const sig of BRIAR_SIGNATURES) {
    const d = Math.hypot(stats.rgb[0] - sig.rgb[0], stats.rgb[1] - sig.rgb[1], stats.rgb[2] - sig.rgb[2]);
    if (d < bestDist) { bestDist = d; best = sig; }
  }
  for (const sig of BRIAR_SIGNATURES) {
    if (sig.type === best.type) continue; // runner-up must be a DIFFERENT element
    const d = Math.hypot(stats.rgb[0] - sig.rgb[0], stats.rgb[1] - sig.rgb[1], stats.rgb[2] - sig.rgb[2]);
    if (d < runnerDist) { runnerDist = d; runnerType = sig.type; }
  }
  return { type: best.type, thorn: best.thorn ?? false, dist: bestDist, runnerType, runnerDist };
}
// Detection: darkPct alone cleanly separates briar cells (measured live
// 56-92%) from every other known state on the same board (plain cells
// 4.7-10.2%, and this project's OTHER darkPct-gated overlays — thorn >0.20,
// fire-hazard >0.20 — top out at ~0.39 in all prior live measurements this
// session) — 0.45 sits with comfortable margin above every other overlay's
// observed ceiling and below briar's own observed floor.
function hasBriarOverlay(stats) {
  return stats.darkPct > 0.45;
}

// --drag-from card-badge signatures (separate palette from board SIGNATURES
// above — the UI icon's colors are brighter/more saturated than in-board
// runes; a badge Dark sample is ~115 units from the board Dark signature,
// well past MAX_SIG_DIST, so reusing SIGNATURES would misclassify). Same
// nearest-signature convention: HARD RULE every entry is a LIVE patch
// average, never extrapolated. Dark confirmed by the User directly (3 cards,
// same element, notably different brightness/saturation per card — this
// game renders Dark's badge with real per-character variance, not one fixed
// color, hence 3 entries for one type). Wood/Water are inferred from
// standard icon shape (leaf / wave) but NOT explicitly User-confirmed like
// Dark was. Fire/Light added 2026-07-11 (User swapped in Fire/Light cards):
// live-sampled, stable across 2 captures, icon shape confirms (flame / gold
// cross matching the board Light rune's own shape). Heart is still UNMEASURED
// — the unknown-guard below refuses and prints the measured rgb to add it.
// IMPORTANT (found while adding Fire/Light): Light's rgb sits only 73-76
// units from BOTH Wood entries below — under the old Wood-only table this
// would have silently misclassified as Wood (MAX_CARD_SIG_DIST=90). Adding
// the real Light entry fixes it (exact match, dist=0), but it means this
// table has little headroom left — if a future card badge classifies as Wood
// unexpectedly, re-measure it rather than trusting the nearest-match blindly.
const CARD_SIGNATURES = [
  { type: 4, rgb: [219.7, 141.1, 211.3] }, // Dark (card 1), confirmed
  { type: 4, rgb: [192.0, 110.5, 186.8] }, // Dark (card 4), confirmed
  { type: 4, rgb: [192.5, 76.5, 202.4] },  // Dark (card 6), confirmed
  { type: 2, rgb: [102.0, 170.5, 51.0] },  // Wood (card 2), inferred from leaf icon
  { type: 2, rgb: [98.3, 165.3, 49.2] },   // Wood (card 3), inferred from leaf icon
  { type: 0, rgb: [77.2, 148.1, 204.4] },  // Water (card 5), inferred from wave icon
  { type: 1, rgb: [209.8, 88.3, 70.2] },   // Fire (card 3), live 2026-07-11, flame icon
  { type: 3, rgb: [140.4, 110.2, 25.8] },  // Light (card 4), live 2026-07-11, gold cross icon
];
const MAX_CARD_SIG_DIST = 90; // Dark's own internal spread reaches ~71; cross-type distance is 200+
const TYPE_NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'];
const TYPE_LETTERS = ['w', 'f', 'g', 'l', 'd', 'h'];
const TYPE_CSS = ['#44a0e0', '#e03020', '#30c040', '#d0a020', '#a040d0', '#e060a0'];

// Edge-hazard cells are classified against a DIFFERENT signature table
// in CHROMATICITY units (MAX_EDGE_HAZARD_DIST=0.035, vs the board's raw-RGB
// MAX_SIG_DIST=60) — a flat MAX_SIG_DIST check would silently pass a truly
// unknown edge-hazard base whose chromaticity distance is actually large.
const cellUnknown = c => c.dist > (c.edgeNoClear ? MAX_EDGE_HAZARD_DIST : c.briar ? MAX_BRIAR_DIST : MAX_SIG_DIST);

// Bug found live 2026-07-10: displaying an edge-hazard cell's chromaticity
// distance (scale ~0.01-0.1) with .toFixed(0) always prints "d=0" — even for
// a genuinely-failing distance like 0.08 — making a real classification
// failure look like a confidently-suppressed dist=0. Use enough decimals for
// the scale actually in play.
const distStr = c => c.edgeNoClear ? c.dist.toFixed(4) : c.briar ? c.dist.toFixed(1) : c.dist.toFixed(0);

const sleep = ms => new Promise(r => setTimeout(r, ms));
const cellLabel = c => c.stopKind ? STOP_KINDS[c.stopKind].label   // work order 116: a cell that no plan may use (fog, 淨化印記, a dark board)
  : c.hurricane ? 'Hurricane'
  : c.badgeRefused ? 'Badge?' + c.badgeRefused.map(t => TYPE_NAMES[t]).join('/')   // (no candidates: `Badge?`)   // work order 85: an eye badge whose colour is not read with confidence: kind and the two candidates
  : (c.unknownBase ? 'Shock?' : TYPE_NAMES[c.type] + (c.electric ? '^' : '') + (c.iced ? '~' : '') + (c.frozen ? '#' : '') + (c.noSolvable ? '%' : '') + (c.edgeNoClear ? '$' : '') + (c.shield ? '+' : '') + (c.curse ? '&' : '') + (c.briar ? '!' : '')) + (c.thorn ? '*' : '') + (c.go ? '@' : '');

// Fixed-width terminal board renderer shared by recognition, settle errors,
// simulated post-drag boards, and final reads. The legacy comma rows remain
// available for scripts via --raw-board-log.
function logBoard(title, labelRows, rawPrefix, rawLabelRows = labelRows) {
  if (process.argv.includes('--raw-board-log')) {
    rawLabelRows.forEach((row, gy) => console.log(`[TOS] ${rawPrefix}${gy}=${row.join(',')}`));
    return;
  }
  const cellWidth = Math.max(10, ...labelRows.flat().map(s => String(s).length));
  const rule = '-'.repeat(cellWidth + 2);
  console.log(`[TOS] ${title}`);
  console.log('[TOS]       +' + labelRows[0].map(() => rule).join('+') + '+');
  console.log('[TOS]       |' + labelRows[0].map((_, gx) => ` ${String('c' + gx).padEnd(cellWidth)} |`).join(''));
  console.log('[TOS]       +' + labelRows[0].map(() => rule).join('+') + '+');
  labelRows.forEach((row, gy) => {
    console.log(`[TOS] r${gy}    |` + row.map(label => ` ${String(label).padEnd(cellWidth)} |`).join(''));
  });
  console.log('[TOS]       +' + labelRows[0].map(() => rule).join('+') + '+');
}

// ---------- capture + recognition ----------

function captureRaw() {
  const rawPath = path.join(__dirname, 'screen.raw');
  execSync('adb shell screencap /sdcard/tos_screen.raw');
  execSync(`adb pull /sdcard/tos_screen.raw "${rawPath}"`, { stdio: 'pipe' });
  const buf = fs.readFileSync(rawPath);
  const w = buf.readUInt32LE(0), h = buf.readUInt32LE(4);
  let off = 12;
  if (buf.length - 16 === w * h * 4) off = 16;
  if (buf.length - off !== w * h * 4) throw new Error(`unexpected raw size: ${buf.length} for ${w}x${h}`);
  return { buf, w, h, off };
}

// `adb exec-out` streams the PNG straight to stdout in ONE adb invocation —
// unlike `adb shell screencap -p <path>` + a separate `adb pull` (two full
// adb round-trips: device-side write, then a separate transfer), this skips
// the on-device file entirely (bug found + fixed 2026-07-12,: the old
// two-step approach was the main cost of --screenshot-after-spin's hold
// time). `exec-out` (unlike plain `adb shell`) does not allocate a PTY, so
// binary output isn't corrupted by newline translation — no encoding needs
// to be passed to execSync, so it returns a raw Buffer, written to outFile
// as-is. maxBuffer raised well above the default 1MB (a screenshot PNG can
// exceed that).
function capturePng(outFile) {
  const buf = execSync('adb exec-out screencap -p', { maxBuffer: 64 * 1024 * 1024 });
  fs.writeFileSync(outFile, buf);
}

function cellStats(img, cx, cy, half = PATCH_HALF, step = PATCH_STEP) {
  let r = 0, g = 0, b = 0, n = 0, dark = 0;
  for (let dy = -half; dy <= half; dy += step) {
    for (let dx = -half; dx <= half; dx += step) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const pr = img.buf[i], pg = img.buf[i + 1], pb = img.buf[i + 2];
      r += pr; g += pg; b += pb; n++;
      if (pr + pg + pb < 120) dark++;
    }
  }
  return { rgb: [r / n, g / n, b / n], darkPct: dark / n };
}

// Fire+shield+thorn vs Heart+thorn separator (live 2026-07-12):
// these two are inseparable by whole-cell average (a briar-badged Heart
// measured 12.2 from the Fire+shield+thorn point vs 14.2 from its own), but
// the shield sprite has a saturated-RED bottom rim the Heart rune completely
// lacks. Sampled in the bottom-LEFT quadrant only: the briar skull badge
// sits bottom-right and erases the rim there (measured: full-bottom red
// fraction drops 0.235→0.032 on a briar-badged shield cell, while the
// bottom-left quadrant keeps 0.111). Ground truth across two live boards,
// 10 cells: Fire+shield+thorn 0.111-0.204, Heart+thorn 0.000-0.003 —
// threshold 0.05 has >2x margin both ways. ⚠️ Calibrated with the briar
// badge only ever seen bottom-right; a badge overlaying the bottom-LEFT
// corner would break this (revisit with --cell override if seen live).
function fireShieldRimFrac(img, cx, cy) {
  let n = 0, red = 0;
  for (let dy = 20; dy <= 80; dy += 2) {
    for (let dx = -80; dx <= -20; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      n++;
      if (r > 170 && g < 75 && b < 75) red++;
    }
  }
  return red / n;
}

function cellCornerStats(img, cx, cy) {
  let r = 0, g = 0, b = 0, n = 0, dark = 0;
  for (let dy = -PATCH_HALF; dy <= PATCH_HALF; dy += PATCH_STEP) {
    for (let dx = -PATCH_HALF; dx <= PATCH_HALF; dx += PATCH_STEP) {
      if (Math.abs(dx) <= 25 || Math.abs(dy) <= 25) continue;
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const pr = img.buf[i], pg = img.buf[i + 1], pb = img.buf[i + 2];
      r += pr; g += pg; b += pb; n++;
      if (pr + pg + pb < 120) dark++;
    }
  }
  return { rgb: [r / n, g / n, b / n], darkPct: dark / n };
}

// Hurricane zone (live 2026-07-10): an opaque neutral-gray cyclone with a
// black center emblem. It occupies a whole column and completely hides the
// rune underneath. The hidden element is both unreadable and irrelevant:
// hurricane cells cannot dissolve, be picked up, be entered, or be passed
// through. Two live captures gave a wide separation from ordinary runes:
// hurricane grayPct=0.30..0.65 and saturatedPct=0.00..0.04, versus ordinary
// cells grayPct<=0.06 and saturatedPct>=0.55. Detect the column structurally
// (>=3 of its 5 cells) and mark all five cells, so one pale rune cannot create
// a false hurricane and animation at one row cannot make the column flicker.
function hurricaneOverlayStats(img, cx, cy) {
  let gray = 0, saturated = 0, n = 0;
  for (let dy = -70; dy <= 70; dy += 2) {
    for (let dx = -70; dx <= 70; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      const spread = Math.max(r, g, b) - Math.min(r, g, b);
      const mean = (r + g + b) / 3;
      n++;
      if (spread < 28 && mean > 85 && mean < 230) gray++;
      if (spread > 80) saturated++;
    }
  }
  return { grayPct: gray / n, saturatedPct: saturated / n };
}

// ---------- work order 116: cells that stop every plan ----------
// Four looks that the colour signatures cannot read. The reader gives them a name of their own (never a colour), the frame modes stop on them BEFORE --mark-cells, and a live run stops
// after the board settled. phone/tools/state_kinds.py has the same tests for `fogged` and `purify_mark` with the same limits (test_wo116_kinds.py compares the numbers).
// All limits: measured on the recorded full-size frames of phone/screenshots (tables in the report of work order 116, rounds 1 and 2).
//   Fog         迷霧 / 霧化: a grey cloud over the whole cell. Inner square: neutral grey, no saturated and no dark pixel; the border of the cell is grey too. Round 2,
//               measured with the sampling of this reader on every recorded fog board: phone (row fog of 撒達, enota9) mean value 131.1 to 165.3, emulator 迷霧 141.8 to 158.7; grey 0.86 to 1.00,
//               border 0.61 to 0.99. A hurricane (whirl in a whole column) also passes the grey tests on many cells but is darker (mean value 101 to 120), so it stays `Hurricane`. The limit 125 is
//               between the two: 6 below the darkest fog cell, 5 above the brightest whirl. Before: `Hurricane`, `Dark+` or, on one cell of the phone row, plain `Water`.
//   Fog?        the same grey look, but one number is outside the limits of fog (a darker cloud, fog under the pointing hand of a selection prompt: grey 0.54 to 0.58,
//               before read as plain `Heart`) and the cell is not in a hurricane column: unknown, a STOP, never a colour. On 9,594 recorded board frames only fog and hurricane cells look like
//               this. The border limit keeps black-and-white boards out (grey 0.90, border at most 0.26).
//   PurifyMark  淨化印記: a pale coin with a gold rim at the top right of the rune (陰之氣 bosses). 63 cells of two phone waves: pale disc 0.79 to 0.87, gold rim 0.57 to 0.76; no other cell of a
//               battle board has both above 0.6 and 0.4. Before: a plain `Light` (or `Fire` under a no-entry sign): the plan did not know the mark.
//   Dim         the whole screen is darkened: a story dialog, the fade at the end of a turn, a menu page. At least DARK_BOARD.cells cells have (almost) no pixel above half brightness. No colour is read
//               there: the dark pixels looked like thorn (`Wood*`, `Fire*`). The playable dimmed board of a buoy move (起動浮標) is brighter, but its Wood runes are ON the limit (share 0.046
//               to 0.134): at most 3 such cells were recorded; a buoy board with 15 or more Wood runes could read `Dim`. A lighter dim (an enemy skill animation) is not `Dim`.
const STOP_KINDS = {
  fogged: { label: 'Fog', line: 'FOG_CELLS', text: 'hidden by fog: the rune is not visible; the tools stop on any fog (owner decision 2026-12-22)' },
  unclear_fog: { label: 'Fog?', line: 'UNCLEAR_FOG_CELLS', text: 'a grey cell that is not clearly fog and not in a hurricane column: no rune is read; capture again' },
  purify_mark: { label: 'PurifyMark', line: 'PURIFY_CELLS', text: 'rune with the purify mark (state purify_mark): no plan until a live wave shows its rule' },
  dark: { label: 'Dim', line: 'BOARD_DARK', text: 'the board is darkened (a story dialog, a fade or a page that is no board): no rune is read; capture again when the board is clear' },
};
const FOG = { grey: 0.80, border: 0.50, saturated: 0.05, dark: 0.02, value: 125 };
const UNCLEAR_FOG = { grey: 0.45, border: 0.45, saturated: 0.15, dark: 0.25, value: 0 };
const PURIFY = { pale: 0.60, gold: 0.40 };
const DARK_BOARD = { value: 129, share: 0.05, cells: 15 };

// Every second pixel of the 180x180 cell: the 90x90 cell of a 540x1170 frame. visit(x, y, r, g, b) with x, y in 0..89.
function eachCellSample(img, cx, cy, visit) {
  for (let y = 0; y < 90; y++) {
    let i = img.off + ((cy - 90 + 2 * y) * img.w + cx - 90) * 4;
    for (let x = 0; x < 90; x++, i += 8) visit(x, y, img.buf[i], img.buf[i + 1], img.buf[i + 2]);
  }
}

/** 'fogged', 'unclear_fog' (the grey look of a cloud, but one number is outside the limits of fog: the caller leaves out a hurricane column) or null. */
function fogLook(img, cx, cy) {
  let inner = 0, grey = 0, saturated = 0, dark = 0, value = 0, border = 0, borderGrey = 0;
  eachCellSample(img, cx, cy, (x, y, r, g, b) => {
    const hi = Math.max(r, g, b), spread = hi - Math.min(r, g, b), mean = (r + g + b) / 3;
    const isGrey = spread < 28 && mean > 85 && mean < 230;
    if (Math.abs(x - 45) <= 35 && Math.abs(y - 45) <= 35) {
      inner++; value += hi;
      if (isGrey) grey++;
      if (spread > 80) saturated++;
      if (mean < 40) dark++;
    } else if (Math.abs(x - 45) > 36 || Math.abs(y - 45) > 36) {
      border++;
      if (isGrey) borderGrey++;
    }
  });
  const within = t => grey / inner >= t.grey && borderGrey / border >= t.border && saturated / inner <= t.saturated && dark / inner <= t.dark && value / inner >= t.value;
  return within(FOG) ? 'fogged' : within(UNCLEAR_FOG) ? 'unclear_fog' : null;
}

function hasPurifyMark(img, cx, cy) {
  let disc = 0, pale = 0, rim = 0, gold = 0;
  eachCellSample(img, cx, cy, (x, y, r, g, b) => {
    const d = Math.hypot(x - 75, y - 22);
    if (d > 14) return;
    const hi = Math.max(r, g, b), spread = hi - Math.min(r, g, b), s = hi ? 255 * spread / hi : 0;
    if (d <= 9) { disc++; if (hi >= 185 && s <= 80) pale++; }
    if (d >= 10) {
      rim++;
      const hue = !spread ? -1 : hi === r ? 60 * (g - b) / spread : hi === g ? 120 + 60 * (b - r) / spread : 240;   // degrees; only 20 to 72 matters
      if (hue >= 20 && hue <= 72 && s >= 70 && hi >= 110) gold++;
    }
  });
  return pale / disc >= PURIFY.pale && gold / rim >= PURIFY.gold;
}

function boardIsDark(img) {
  let darkCells = 0;
  for (const cy of ROWS) for (const cx of COLS) {
    let n = 0, bright = 0;
    eachCellSample(img, cx, cy, (x, y, r, g, b) => {
      if (Math.abs(x - 45) > 35 || Math.abs(y - 45) > 35) return;
      n++;
      if (Math.max(r, g, b) > DARK_BOARD.value) bright++;
    });
    if (bright / n <= DARK_BOARD.share) darkCells++;
  }
  return darkCells >= DARK_BOARD.cells;
}

function applyStopKinds(img, cells) {
  const isDark = boardIsDark(img);
  for (let gy = 0; gy < 5; gy++) for (let gx = 0; gx < 6; gx++) {
    const cell = cells[gy][gx];
    let kind = isDark ? 'dark' : fogLook(img, COLS[gx], ROWS[gy]);
    if (kind === 'unclear_fog' && cell.hurricane) kind = null;   // the whirl of a hurricane column: it keeps its own name
    if (!kind && hasPurifyMark(img, COLS[gx], ROWS[gy])) kind = 'purify_mark';
    if (!kind) continue;
    const { rgb, darkPct } = cell;
    const under = cellLabel(cell) + (cellUnknown(cell) ? '?' : '');   // what the reader says without the mark (PURIFY_UNDER): the gate looks for a second state there
    // dist 999 (unknown) on a dark board: waitForStableBoard waits for the dialog or the fade to go. Fog and the mark stay, so the board settles and the run stops with the reason.
    cells[gy][gx] = { type: 0, thorn: false, electric: false, stopKind: kind, dist: kind === 'dark' ? 999 : 0, rgb, darkPct, under };
  }
}

/** The log lines of the cells that stop every plan and the first of them, or null when the board has none. */
function stopKindReport(cells) {
  const found = {};
  cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.stopKind) (found[c.stopKind] = found[c.stopKind] || []).push(`${gx},${gy}`); }));
  const kinds = Object.keys(STOP_KINDS).filter(kind => found[kind]);
  if (!kinds.length) return null;
  const where = kind => (kind === 'dark' ? 'yes' : found[kind].join(' '));
  const lines = kinds.map(kind => `[TOS] ${STOP_KINDS[kind].line}=${where(kind)} (${STOP_KINDS[kind].text})`);
  if (found.purify_mark) lines.push('[TOS] PURIFY_UNDER=' + found.purify_mark.map(at => { const [x, y] = at.split(','); return `${at}:${cells[y][x].under}`; }).join(' '));
  return { lines, first: `${found[kinds[0]][0]}:${STOP_KINDS[kinds[0]].label}` };
}

function detectHurricaneColumns(img) {
  const columns = new Set();
  for (let gx = 0; gx < 6; gx++) {
    let hits = 0;
    for (let gy = 0; gy < 5; gy++) {
      const s = hurricaneOverlayStats(img, COLS[gx], ROWS[gy]);
      if (s.grayPct > 0.20 && s.saturatedPct < 0.10 && fogLook(img, COLS[gx], ROWS[gy]) !== 'fogged') hits++;   // work order 116: three fog cells in a column are no hurricane
    }
    if (hits >= 3) columns.add(gx);
  }
  return columns;
}

function hurricaneCell(stats) {
  return {
    type: 0, thorn: false, electric: false, iced: false, frozen: false,
    shield: false, noSolvable: false, edgeNoClear: false, curse: false, briar: false, hurricane: true,
    dist: 0, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct,
  };
}

function isGoOverlayStats(stats) {
  const [r, g, b] = stats.rgb;
  return (g > 190 && r >= 70 && r <= 150 && b >= 70 && b <= 160 && stats.darkPct < 0.12)
    || (g > 160 && r >= 80 && r <= 155 && b >= 80 && b <= 155
      && Math.abs(r - b) <= 30 && g - Math.max(r, b) >= 25 && stats.darkPct < 0.30);
}

function classifyGoCoveredCell(stats) {
  const [r, g, b] = stats.rgb;
  if (g - Math.max(r, b) >= 25 && Math.abs(r - b) <= 30) {
    const thorn = stats.darkPct > 0.2;
    const sig = thorn ? SIGNATURES.find(s => s.type === 2 && s.thorn)
                      : SIGNATURES.find(s => s.type === 2 && !s.thorn && !s.iced && !s.frozen && !s.electric);
    const dist = Math.hypot(r - sig.rgb[0], g - sig.rgb[1], b - sig.rgb[2]);
    return { type: 2, thorn, electric: false, iced: false, frozen: false, dist, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct };
  }
  return classifyNormal(stats);
}

function noSolvableOverlayStats(img, cx, cy) {
  let muted = 0, brown = 0, darkGreen = 0, n = 0;
  for (let dy = -70; dy <= 70; dy += 2) {
    for (let dx = -70; dx <= 70; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      n++;
      if (r >= 60 && r <= 150 && g >= 75 && g <= 170 && b >= 45 && b <= 130
          && Math.abs(g - r) < 70 && g >= b) muted++;
      if (r >= 90 && r <= 170 && g >= 55 && g <= 140 && b >= 25 && b <= 100
          && r >= g && g >= b) brown++;
      if (r >= 25 && r <= 100 && g >= 70 && g <= 150 && b >= 25 && b <= 100
          && g - r > 25 && g - b > 25) darkGreen++;
    }
  }
  return { mutedPct: muted / n, brownPct: brown / n, darkGreenPct: darkGreen / n };
}

function hasNoSolvableOverlay(img, cx, cy) {
  const s = noSolvableOverlayStats(img, cx, cy);
  // brownPct leg REMOVED (2026-07-12, live User report): this stage's rings
  // render without the brown background pixels the original calibration had
  // — 3 genuine ring cells measured brownPct 0.032-0.039 (failing the old
  // >0.06 leg) while passing darkGreen 0.194-0.226 and muted 0.126-0.152.
  // Safety was re-verified against every archived negative before dropping
  // it: plain Wood (bright green, out of darkGreen's range) = 0.000,
  // thorn-dimmed Wood (the likely original reason for the brown guard —
  // its dimmed green lands inside darkGreen's per-pixel range but covers
  // far too little area) = 0.000-0.018, fire-only hazard cells ~0.012,
  // arbitrary other cells = 0.000 — a 10x margin below the 0.18 gate.
  return s.darkGreenPct > 0.18 && s.mutedPct > 0.08;
}

/**
 * Secondary, lower-threshold green check for a cell that ALSO has the fire
 * overlay: a cell can carry BOTH the no-solvable ring AND the fire
 * texture at once (User-confirmed live 2026-07-10), and the flame obscures
 * most of the ring — hasNoSolvableOverlay's wide-area percentage thresholds
 * never cross (measured live: darkGreenPct ~0.012 on 3 confirmed dual-hazard
 * cells, vs its 0.18 requirement). Green pixels peeking through flame gaps
 * are real but sparse: measured live 0.042-0.047 on the 3 dual cells vs
 * 0.005 on a genuinely fire-only cell and 0.55 on an unobscured ring — a
 * comfortable margin above the fire-only baseline, well below a full ring.
 */
function hasGreenTintUnderFire(img, cx, cy) {
  let green = 0, n = 0;
  for (let dy = -70; dy <= 70; dy += 2) {
    for (let dx = -70; dx <= 70; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      n++;
      if (g > r && g > b && g > 60) green++;
    }
  }
  return (green / n) > 0.02;
}

// "Curse" badge (new mechanic, live 2026-07-10, User-stated + live-measured):
// a small circular badge in the cell's TOP-RIGHT corner — magenta/pink ring,
// white background, red chrysanthemum-flower icon — distinct from the
// pre-existing plain black-circle/white-butterfly badge on every OTHER cell
// (confirmed cosmetic, correctly ignored). User-confirmed semantics
// match the fire-hazard mechanic exactly: dissolvable at a normal
// match of 3+, but the dissolve should be AVOIDED across every cascade wave
// (not just wave 1); fully draggable/pass-through, touching is fine. User
// was NOT sure this stays locked to one element in future battles (this
// capture: all 5 instances were on Dark runes, zero on any other element) —
// so this is detected and modeled PER-CELL (like the fire-hazard overlay),
// not as a type-global constraint, and merged into the SAME hazardPositions
// mechanism rather than adding a new one. Live-measured badge-patch average
// (offset +52,-52 from cell center, half=18): (206,101,167) on 4/5 samples;
// the 5th sample (also thorn-sealed, whose overlay dims everything ~0.55x
// measured (181,98,150), dist ~30 from the signature — still a
// comfortable margin from the plain-badge cluster (measured (109-114,
// 106-113,89-100) across 16 samples spanning thorn/non-thorn/every visible
// element, dist ~120+ from the curse signature).
const CURSE_BADGE_RGB = [206, 101, 167];
const MAX_CURSE_BADGE_DIST = 55;
// A HEART rune's own top-right lobe fills the badge patch with almost the
// same pink as the curse badge (live 2026-07-10): every Heart on a
// curse-free board measured (239-241,130-133,199-202) — dist 54-59 from
// CURSE_BADGE_RGB, straddling the 55 threshold (one Heart at 54.2 was
// falsely flagged cursed). Fix: the patch must be NEARER the badge
// signature than this heart-corner reference to count as a badge. A real
// badge on a Heart still detects fine — the opaque badge replaces the
// corner pixels (dist ~0-30 to the badge signature vs ~55-83 to this).
const HEART_CORNER_RGB = [240, 131, 200];
function curseBadgeStats(img, cx, cy) {
  const bx = cx + 52, by = cy - 52;
  let r = 0, g = 0, b = 0, n = 0;
  for (let dy = -18; dy <= 18; dy += 2) {
    for (let dx = -18; dx <= 18; dx += 2) {
      const i = img.off + ((by + dy) * img.w + (bx + dx)) * 4;
      r += img.buf[i]; g += img.buf[i + 1]; b += img.buf[i + 2]; n++;
    }
  }
  return [r / n, g / n, b / n];
}
function hasCurseOverlay(img, cx, cy) {
  const rgb = curseBadgeStats(img, cx, cy);
  const dBadge = Math.hypot(rgb[0] - CURSE_BADGE_RGB[0], rgb[1] - CURSE_BADGE_RGB[1], rgb[2] - CURSE_BADGE_RGB[2]);
  const dHeartCorner = Math.hypot(rgb[0] - HEART_CORNER_RGB[0], rgb[1] - HEART_CORNER_RGB[1], rgb[2] - HEART_CORNER_RGB[2]);
  return dBadge < MAX_CURSE_BADGE_DIST && dBadge < dHeartCorner;
}

function edgeNoClearOverlayStats(img, cx, cy) {
  let fire = 0, yellow = 0, dark = 0, n = 0;
  for (let dy = -70; dy <= 70; dy += 2) {
    for (let dx = -70; dx <= 70; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      n++;
      if (r > 150 && g > 45 && g < 170 && b < 90 && r - b > 80) fire++;
      if (r > 180 && g > 120 && b < 90) yellow++;
      if (r + g + b < 120) dark++;
    }
  }
  return { firePct: fire / n, yellowPct: yellow / n, darkPct: dark / n };
}

function hasEdgeNoClearOverlay(img, cx, cy) {
  const s = edgeNoClearOverlayStats(img, cx, cy);
  // darkPct threshold lowered 0.28->0.20 (bug found live 2026-07-10): all 10
  // genuine fire-hazard cells on a live board measured darkPct 0.272-0.303,
  // but 3 of them fell just under the old 0.28 cutoff, causing flaky
  // detection (flip-flopping true/false across captures -> the board could
  // never settle). The closest false-positive risk (a plain Light gem, whose
  // own warm color satisfies firePct/yellowPct) measured darkPct 0.173 —
  // 0.20 keeps a comfortable margin on both sides.
  return s.firePct > 0.18 && s.yellowPct > 0.05 && s.darkPct > 0.20;
}

/**
 * Shield detection UNDER the fire-hazard overlay (2026-07-12):
 * whole-cell and narrow-patch color/brightness metrics are useless here (a
 * shielded and an unshielded hazard cell were indistinguishable in every
 * whole-region probe), but the shield's pale BOTTOM POINT protrudes below
 * where the two flame blobs end — region-restricted desaturation there
 * separates cleanly: the one confirmed shielded hazard cell measured 0.382
 * vs 0.000-0.075 across all 9 unshielded hazard cells on the same board
 * (5x gap; threshold 0.20 leaves ~2.7x margin both ways). Calibrated from
 * ONE positive example — if a future board shows a shielded hazard cell
 * missing its `+`, or a false `+` on an unshielded one, re-measure before
 * touching the threshold; `--shield-cell` remains the manual override.
 */
function hasShieldUnderHazard(img, cx, cy) {
  let n = 0, pale = 0;
  for (let dy = 55; dy <= 80; dy += 2) {
    for (let dx = -35; dx <= 35; dx += 2) {
      const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
      const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
      const mn = Math.min(r, g, b), mx = Math.max(r, g, b);
      n++;
      if (mx - mn < 45 && mx > 90) pale++;
    }
  }
  return (pale / n) > 0.20;
}

function classifyEdgeHazardBase(img, cx, cy) {
  const stats = cellStats(img, cx, cy, 35, 4);
  const c = chroma(stats.rgb);
  let best = null, bestDist = Infinity;
  for (const sig of EDGE_HAZARD_SIGNATURES) {
    const d = Math.hypot(c[0] - sig.chroma[0], c[1] - sig.chroma[1], c[2] - sig.chroma[2]);
    if (d < bestDist) { bestDist = d; best = sig; }
  }
  return { type: best.type, dist: bestDist, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct };
}

/**
 * Classify the element badge of card `cardIdx` (0-indexed, 0-5) via nearest
 * CARD_SIGNATURES match. Same unknown-guard convention as board cells: a
 * distance past MAX_CARD_SIG_DIST means no calibrated signature is close
 * enough — the caller must refuse rather than guess.
 */
function readCardBadge(img, cardIdx) {
  const stats = cellStats(img, CARD_BADGE_X[cardIdx], CARD_BADGE_Y, CARD_PATCH_HALF, CARD_PATCH_STEP);
  let best = null, bestDist = Infinity;
  for (const sig of CARD_SIGNATURES) {
    const d = Math.hypot(stats.rgb[0] - sig.rgb[0], stats.rgb[1] - sig.rgb[1], stats.rgb[2] - sig.rgb[2]);
    if (d < bestDist) { bestDist = d; best = sig; }
  }
  return { type: best ? best.type : -1, dist: bestDist, rgb: stats.rgb.map(Math.round) };
}

// Electric glow rule: arcs push at least TWO channels near-white —
// cyan arcs (wood/water base): g+b high, dims to (98,233,218); magenta arcs
// (dark base): r+b high, g swings 135-207. Enhanced runes light up only ONE
// channel pair partially (enhanced dark (225,77,237) is the near-miss — it
// passes this candidate rule and is rejected later by the flicker test:
// electric cells swing up to ~60/frame, all normal runes are frame-stable).
const isElectricGlow = rgb => ((rgb[0] > 210 ? 1 : 0) + (rgb[1] > 210 ? 1 : 0) + (rgb[2] > 205 ? 1 : 0)) >= 2;

function classify(stats, skipGlow = false) {
  // Electric runes: near-white cyan, flickering arcs. Interrupt the
  // spin when touched or passed through. NOTE: single-frame whiteness can be
  // a GHOST (arc flare bleeding from a neighboring shock) — final electric
  // status requires persistence across frames (readBoardFromScreen).
  // skipGlow=true forces a pure nearest-signature match: the burst path uses
  // it once a glow candidate has FAILED the flicker test, so an enhanced
  // (bright) rune is classified by its real color instead of leaking through
  // as the type:0 placeholder this early-return would otherwise return
  // (an enhanced Heart was misread as electric, then as Water).
  if (!skipGlow && isElectricGlow(stats.rgb)) {
    return { type: 0, thorn: false, electric: true, dist: 0, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct };
  }
  let best = null, bestDist = Infinity;
  for (const sig of SIGNATURES) {
    if (sig.disabled) continue; // see SIGNATURES comment: unconfirmed/retracted entries, kept for history only
    const d = Math.hypot(stats.rgb[0] - sig.rgb[0], stats.rgb[1] - sig.rgb[1], stats.rgb[2] - sig.rgb[2]);
    if (d < bestDist) { bestDist = d; best = sig; }
  }
  // Two independent thorn signals: nearest signature + dark-pixel share.
  // Trust the dark-pixel metric when they disagree.
  const thorn = stats.darkPct > 0.2;
  let type = best.type;
  // Dark-family vs Heart family discriminator for thorn cells (
  // — this exact pair has misread 4 times). Whole-cell
  // raw-RGB nearest-match is UNRELIABLE here: thorn-Dark, thorn-Heart and
  // thorn-shield-Dark all sit within ~20-45 units of each other, and adding
  // the shield-Dark+thorn signature put a Dark-family point only ~20
  // units from live confirmed Heart* cells. The feature that separates the
  // FAMILIES cleanly across every live data point ever recorded is r-b
  // (purple runes have blue>red, pink runes red>blue): Dark family -9..-2
  // (incl. shield variants), Heart family +15.7..+27 — an ~18-unit gap.
  // (The previous g-b signal had overlapping ranges and failed once,.)
  // Only invoked when the cross-family raw race is CLOSE; gate=30
  // chosen from live data: races needing the override measured gap 10-27,
  // confident same-family matches measured 36+. Both family distances are
  // MIN over all active signatures of that family so shield variants
  // participate, and the winning family's nearest signature supplies the
  // flags (shield in particular).
  if ((best.type === 4 || best.type === 5) && best.thorn) {
    let dDark = Infinity, dHeart = Infinity, darkSig = null, heartSig = null;
    for (const s of SIGNATURES) {
      if (s.disabled || !s.thorn || (s.type !== 4 && s.type !== 5)) continue;
      const d = Math.hypot(stats.rgb[0] - s.rgb[0], stats.rgb[1] - s.rgb[1], stats.rgb[2] - s.rgb[2]);
      if (s.type === 4 && d < dDark) { dDark = d; darkSig = s; }
      if (s.type === 5 && d < dHeart) { dHeart = d; heartSig = s; }
    }
    if (Math.abs(dDark - dHeart) < 30) {
      const rb = stats.rgb[0] - stats.rgb[2];
      best = rb < 7 ? darkSig : heartSig;
      type = best.type;
      bestDist = rb < 7 ? dDark : dHeart;
    }
  }
  return { type, thorn, electric: best.electric ?? false, iced: best.iced ?? false, frozen: best.frozen ?? false, shield: best.shield ?? false, enhanced: best.enhanced ?? false, dist: bestDist, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct };
}

function classifyNormal(stats) {
  let best = null, bestDist = Infinity;
  for (const sig of SIGNATURES) {
    if (sig.electric || sig.iced || sig.frozen) continue;
    const d = Math.hypot(stats.rgb[0] - sig.rgb[0], stats.rgb[1] - sig.rgb[1], stats.rgb[2] - sig.rgb[2]);
    if (d < bestDist) { bestDist = d; best = sig; }
  }
  const thorn = stats.darkPct > 0.2;
  return { type: best.type, thorn, electric: false, iced: false, frozen: false, enhanced: best.enhanced ?? false, dist: bestDist, rgb: stats.rgb.map(Math.round), darkPct: stats.darkPct };
}

/**
 * Base element of an electric rune via TEMPORAL MINIMUM. The arcs
 * only ADD light, so the per-pixel minimum across many frames strips the
 * transient glare and leaves the base. Then subtract the lowest channel (the
 * white/glare floor) and read the residual hue — this cleanly separates all
 * six elements for both normal runes AND shocks (measured temporal-min bases:
 * Wood(22,121,16) Water(33,72,115) Dark(103,4,126) Light(102,61,1)
 * Fire(148,18,2) Heart(194,34,110); Light shocks land at the same yellow
 * residual (70,37,0)). Needs >=~8 frames to converge; returns -1 only if the
 * residual is too weak to call.
 * @param imgs array of >=8 captured frames
 */
function electricBase(imgs, cx, cy) {
  // dense grid; per point take the darkest (min sum) sample across frames
  const pts = [];
  for (let dy = -60; dy <= 60; dy += 8) {
    for (let dx = -60; dx <= 60; dx += 8) {
      let best = null, bestSum = Infinity;
      for (const img of imgs) {
        const i = img.off + ((cy + dy) * img.w + (cx + dx)) * 4;
        const r = img.buf[i], g = img.buf[i + 1], b = img.buf[i + 2];
        if (r + g + b < bestSum) { bestSum = r + g + b; best = [r, g, b]; }
      }
      pts.push(best);
    }
  }
  // average the darkest 40% of temporal-min points (edges catch base best)
  pts.sort((a, b) => (a[0] + a[1] + a[2]) - (b[0] + b[1] + b[2]));
  const keep = pts.slice(0, Math.ceil(pts.length * 0.4));
  const m = [0, 1, 2].map(ch => keep.reduce((s, p) => s + p[ch], 0) / keep.length);
  // strip the glare floor: subtract the lowest channel, read residual hue
  const lo = Math.min(m[0], m[1], m[2]);
  const r = m[0] - lo, g = m[1] - lo, b = m[2] - lo; // one of these is 0
  const chroma = Math.max(r, g, b);
  if (chroma < 20) return -1; // too washed to call
  if (b < 1) {                 // blue is floor -> warm (Wood/Light/Fire)
    if (g > r) return 2;                 // Wood
    // Light/Fire cutoff LOWERED 0.30->0.12 (live 2026-07-10,
    // same pattern as the Dark/Heart fix): a User-confirmed live Light
    // shock at (1,3) was resampled 9 times across independent 18-frame
    // captures — g/r = 0.176, 0.438, 0.509, 0.445, 0.419, 0.243, 0.292,
    // 0.416, 0.441 — genuinely noisy, with the observed floor (0.176) itself
    // already below the old 0.30 cutoff (3 of 9 samples misclassified as
    // Fire). 0.12 clears the observed Light floor with margin; the original
    // Fire reference (residual g/r near 0) is UNVERIFIED this session —
    // no live Fire shock was available to resample, so this margin is a
    // one-sided estimate, same caveat as the earlier Dark reference.
    return g / r > 0.12 ? 3 : 1;         // Light (yellow) vs Fire (red)
  }
  if (g < 1) {                 // green floor -> Dark / Heart / Fire-shock
    // A Fire SHOCK's arc lifts blue over green (green becomes floor) but the
    // residual stays nearly pure red: b/r ~0.04-0.18. Heart sits ~0.47, Dark
    // ~1.2 (original calibration). Cutoff RAISED 0.75->1.05 in two steps
    // (live 2026-07-10): a User-confirmed live Heart shock at
    // (3,4) was resampled 6 times across independent 18-frame captures and
    // measured b/r = 0.791, 0.869, 0.980, 0.867, 0.895, 0.976 — a genuinely
    // NOISY signal (not a single miscalibrated constant), with 2 of 6 samples
    // already past a first-attempt cutoff of 0.95. 1.05 clears the observed
    // Heart max (0.980) by margin while staying below the original Dark
    // reference (1.2, UNVERIFIED this session — no live Dark shock was
    // available to resample; if a real Dark shock is ever misread as Heart,
    // that reference itself likely needs re-measuring this session, same
    // pattern as the thorn-color drift seen elsewhere today).
    const br = b / (r || 1);
    if (br > 1.05) return 4;              // Dark (blue comparable to/above red)
    if (br > 0.30) return 5;             // Heart (pink)
    return 1;                            // Fire (red, blue only mildly lifted)
  }
  // Red floor: assumed Water-only until live 2026-07-10 — a
  // User-confirmed Wood shock at (2,3) also landed here (residual r=0,
  // g=88.4, b=25.7), not the "blue-floor" case the Wood branch above assumed
  // was the only route to Wood. Water's own red-floor residual (measured
  // earlier this session, (3,1): g=39.7, b=114.3) is blue-dominant — the
  // opposite relationship — so g vs b cleanly discriminates within this
  // floor too, mirroring the g-vs-r check already used in the blue-floor
  // branch above.
  return g > b ? 2 : 0;                  // red floor -> Wood (green-dominant) or Water (blue-dominant)
}

// The no-solvable prohibition-ring overlay locks a single element for the
// whole stage — its color can't be reliably recovered from the ring's
// translucent tint (see hasNoSolvableOverlay call site), so the type is an
// explicit default, overridable with --no-solvable-type=X (letter/name/digit,
// same convention as --clear-all/--2-match) rather than a per-cell guess.
function noSolvableTypeOverride() {
  const raw = argValue('--no-solvable-type');
  if (raw === null) return 2; // Wood — User-confirmed default (boss skill text), 2026-07-10
  const tok = raw.trim().toLowerCase();
  const t = /^[0-5]$/.test(tok) ? Number(tok)
    : TYPE_LETTERS.indexOf(tok) !== -1 ? TYPE_LETTERS.indexOf(tok)
    : TYPE_NAMES.map(n => n.toLowerCase()).indexOf(tok);
  if (t === -1) throw new Error(`--no-solvable-type: unknown rune type "${raw}" (use ${TYPE_NAMES.join('/')}, ${TYPE_LETTERS.join('/')}, or 0-5)`);
  return t;
}

/**
 * Full layered classification for one board cell against a single captured
 * frame: base signature match -> go-overlay -> no-solvable ring -> edge fire
 * hazard. Shared by BOTH the normal first pass below AND the electric-
 * burst reclassification pass, which used to call plain classify() directly
 * and silently DISCARD every overlay layer for every non-electric cell on
 * the board the moment ANY cell anywhere looked like an electric candidate
 * (bug found live 2026-07-10). skipGlow mirrors classify.
 */
function classifyBoardCell(img, gx, gy, noSolvableType, skipGlow = false, hurricaneColumns = null) {
  const cx = COLS[gx], cy = ROWS[gy];
  const stats = cellStats(img, cx, cy);
  if (hurricaneColumns && hurricaneColumns.has(gx)) return hurricaneCell(stats);
  let c = classify(stats, skipGlow);
  // Fire+shield+thorn vs Heart+thorn tie-break: whenever the raw
  // nearest-match race between the Fire+shield+thorn point and the nearest
  // Heart+thorn point is close (same 30-unit gate as the Dark/Heart family
  // discriminator in classify()), decide by the shield's red bottom rim
  // instead — raw distance genuinely cannot separate this pair (see the
  // SIGNATURES comment and fireShieldRimFrac). Runs here, not in classify(),
  // because the rim probe needs the image, which classify() never sees.
  // ⚠️ If a Heart+shield+thorn variant ever appears live (unmeasured), the
  // rim probe will read its shield rim and report Fire — that's the
  // unknown-variant gap, not a failure of this tie-break.
  if (!c.frozen && !c.electric && c.thorn && (c.type === 1 && c.shield || c.type === 5)) {
    let dFire = Infinity, dHeart = Infinity, heartSig = null, fireSig = null;
    for (const s of SIGNATURES) {
      if (s.disabled || !s.thorn) continue;
      const d = Math.hypot(stats.rgb[0] - s.rgb[0], stats.rgb[1] - s.rgb[1], stats.rgb[2] - s.rgb[2]);
      if (s.type === 1 && s.shield && d < dFire) { dFire = d; fireSig = s; }
      if (s.type === 5 && !s.shield && d < dHeart) { dHeart = d; heartSig = s; }
    }
    if (fireSig && heartSig && Math.abs(dFire - dHeart) < 30 && Math.min(dFire, dHeart) <= MAX_SIG_DIST) {
      const rim = fireShieldRimFrac(img, cx, cy);
      const isFire = rim > 0.05;
      c.type = isFire ? 1 : 5;
      c.shield = isFire;
      c.dist = isFire ? dFire : dHeart;
      c.frozen = false; c.iced = false;
    }
  }
  if (c.dist > MAX_SIG_DIST && isGoOverlayStats(stats)) {
    const edge = classifyGoCoveredCell(cellCornerStats(img, cx, cy));
    if (edge.dist <= MAX_SIG_DIST) c = {...edge, go: true};
  }
  // Briar overlay (2026-07-12): checked early, mirroring the no-solvable
  // ring's priority — both are strong, whole-cell-dominating overlays that
  // should override the base classify() result entirely rather than layer on
  // top of it. darkPct>0.45 has not been observed to co-occur with any other
  // known overlay's own darkPct range (all stay <=0.39), so no interaction
  // guard against thorn/fire-hazard/no-solvable has been needed yet — revisit
  // if a live board ever shows briar combined with another overlay.
  if (!c.frozen && hasBriarOverlay(stats)) {
    const briarBase = classifyBriarBase(stats);
    c.type = briarBase.type;
    c.dist = briarBase.dist;
    c.thorn = briarBase.thorn;
    c.briar = true;
    // A different-element runner-up inside the same tolerance = the known
    // Dark/Heart briar+thorn sensor limit — flag it so main can log
    // BRIAR_AMBIGUOUS and the User can correct with --briar-base if needed.
    if (briarBase.runnerDist <= MAX_BRIAR_DIST) {
      c.briarAmbiguous = { runnerType: briarBase.runnerType, dist: briarBase.dist, runnerDist: briarBase.runnerDist };
    }
    c.electric = false; c.iced = false; c.noSolvable = false; c.edgeNoClear = false; c.shield = false; c.curse = false;
    return c;
  }
  if (!c.frozen && hasNoSolvableOverlay(img, cx, cy)) {
    // The prohibition ring is a TRANSLUCENT TINT of the underlying gem's own
    // color (verified live 2026-07-10 via zoomed crop: green ring on a Wood
    // gem, not a fixed color), but unlike the fire overlay there is no
    // clean gap showing pure base color — the ring's white outline/slash
    // lines dilute the whole-cell average pervasively. Measured live: raw-RGB
    // nearest match landed on Wood but at dist~98 (past MAX_SIG_DIST);
    // CHROMATICITY nearest match flipped to Light (also a poor, ambiguous
    // fit) — neither whole-cell-average approach reliably recovers the true
    // type under THIS overlay. Since the locked element is a single
    // STAGE-WIDE constant (User-confirmed: Wood here, from the boss's own
    // skill text — far more reliable than pixel-guessing), use an explicit
    // default with a CLI override (--no-solvable-type) rather than a fragile
    // per-cell color guess.
    // ⚠️ hasNoSolvableOverlay's own detection thresholds are calibrated
    // ONLY for a GREEN-tinted ring — a differently-colored ring (a future
    // stage locking a different element) may not be DETECTED at all (a
    // silent miss, not a misclassification) until recalibrated live.
    c.type = noSolvableType;
    c.electric = false;
    c.iced = false;
    c.frozen = false;
    c.noSolvable = true;
    c.dist = 0;
  }
  // NOT restricted to columns 0/5 (User correction, 2026-07-10): this fiery
  // no-dissolve overlay can appear on ANY cell(s), not just edge columns.
  if (hasEdgeNoClearOverlay(img, cx, cy)) {
    c.edgeNoClear = true;
    c.thorn = false;
    // A cell can carry BOTH overlays at once (live-confirmed 2026-07-10:
    // User reported (0,0)/(0,3)/(5,2) as Wood-locked-ring cells that also
    // show the fire texture; direct pixel comparison confirmed a green
    // ring/cross visible through the flame gaps, absent on a genuinely
    // fire-only cell). When noSolvable already fired, its type is a
    // reliable STAGE-WIDE CONSTANT — don't let classifyEdgeHazardBase
    // clobber it, especially since EDGE_HAZARD_SIGNATURES has no Wood entry
    // at all, so a Wood+fire cell would always misclassify as whichever of
    // Fire/Light/Dark/Heart is nearest (observed: Light).
    // hasNoSolvableOverlay itself MISSES this case (the flame dilutes its
    // wide-area green-percentage below its own 0.18 threshold — measured
    // ~0.012 on the 3 confirmed dual cells) — hasGreenTintUnderFire is a
    // lower-threshold secondary check for exactly this combination.
    if (!c.noSolvable && !c.frozen && hasGreenTintUnderFire(img, cx, cy)) {
      c.type = noSolvableType;
      c.noSolvable = true;
      c.dist = 0;
    }
    if (!c.noSolvable) {
      // The flame overlay dominates the whole-cell patch average (classify()
      // above is unreliable here) but the true base color reliably peeks
      // through the gap between the two flame blobs (live-confirmed
      // 2026-07-10: Fire/Heart/Dark/Light all showed their own tint through
      // that gap) — classifyEdgeHazardBase samples that narrow band instead.
      const edgeBase = classifyEdgeHazardBase(img, cx, cy);
      c.type = edgeBase.type; c.dist = edgeBase.dist; c.rgb = edgeBase.rgb;
    }
    // Shield under the flame: whole-cell metrics can't see it, but the
    // shield's pale bottom point protrudes below the flame blobs (see
    // hasShieldUnderHazard). --shield-cell stays as the manual override.
    if (hasShieldUnderHazard(img, cx, cy)) c.shield = true;
  }
  // Curse badge (2026-07-10, User-stated): a SMALL corner icon, unlike the
  // fire overlay it does NOT obscure the base rune at all — no reclassify
  // needed, just the flag. Independent of every check above (can coexist
  // with thorn/edgeNoClear/noSolvable; not yet observed live combined with
  // frozen/shield/electric, so no interaction guard beyond the flag itself).
  if (hasCurseOverlay(img, cx, cy)) c.curse = true;
  return c;
}

/**
 * Work order 85: the kind race_badge (enhanced race rune, the eye badge at the top right of the cell), applied to every cell of a board read.
 * The rule is data (phone/tools/known-kinds.json, source rune-states.md) and badge-runes.js is its one reader: a cell with the badge picture and a
 * confidently read base colour becomes a plain rune of that colour (c.badge = the reading); a badge whose colour is not confident becomes an unknown
 * cell named `Badge?A/B` (c.badgeRefused). The old mean-colour read of such a cell is wrong or lucky (the badge is dark and the enhanced look is
 * white-hot: enhanced Dark was read as Water^), so the badge reading replaces it, whatever the old label was. A hurricane column hides the cell.
 */
function applyBadgeKind(img, cells, hurricaneColumns) {
  const pixel = (x, y) => { const i = img.off + (y * img.w + x) * 4; return [img.buf[i], img.buf[i + 1], img.buf[i + 2]]; };
  for (let gy = 0; gy < 5; gy++) {
    for (let gx = 0; gx < 6; gx++) {
      if (hurricaneColumns && hurricaneColumns.has(gx)) continue;
      const read = badgeRunes.readCell(pixel, COLS[gx] - 90, ROWS[gy] - 90);
      if (!read.present) continue;
      const old = cells[gy][gx];
      // The old mean-colour reading is kept as a cross-check and as the fallback: this kind only ADDS what the old reader could not read, it never takes away a reading that the
      // old rules accepted. `oldPlain`: the old label was a plain colour name.
      const oldPlain = !cellUnknown(old) && TYPE_NAMES.includes(cellLabel(old));
      // Another mark on the same cell (the policy list refused_with): the readers of the old overlays decide (they look at the geometry of the mark, not at the colour of the cell):
      // the no-entry slash, the flame of the edge hazard, the curse badge, the dark web of thorn (dark share above the old limit 0.2).
      if (read.accepted) {
        const other = [];
        if (hasNoSolvableOverlay(img, COLS[gx], ROWS[gy])) other.push('no-entry sign (no_solvable)');
        if (hasEdgeNoClearOverlay(img, COLS[gx], ROWS[gy])) other.push('flame (edge hazard)');
        if (hasCurseOverlay(img, COLS[gx], ROWS[gy])) other.push('curse badge');
        if (old.darkPct > 0.2) other.push('dark web (thorn)');
        if (other.length) { read.accepted = false; read.why = 'another mark on the cell: ' + other.join(', '); }
      }
      if (read.accepted && oldPlain && old.type !== read.type) {
        // the two readers of the colour disagree: the cell is refused and named with both colours (never a silent choice)
        read.accepted = false;
        read.candidates = [read.type, old.type];
        read.why = `the colour under the badge is ${TYPE_NAMES[read.type]} by the badge reader and ${TYPE_NAMES[old.type]} by the mean-colour reader`;
      }
      if (read.accepted) {
        cells[gy][gx] = { type: read.type, thorn: false, electric: false, iced: false, frozen: false, shield: false, enhanced: true, badge: read,
          dist: 0, rgb: old.rgb, darkPct: old.darkPct };
      } else if (cellUnknown(old) || (oldPlain && read.overlay !== 'skull')) {
        // ONE decision, in the solver and in the gates: a badge that is not accepted is refused and named, whatever the old plain reading was. The one exception is a Pandora
        // skull (it dirties the colour vote): the old reading stays and the skull rule of the gates judges the cell (the plan colour must be the colour under the skull).
        cells[gy][gx] = { ...old, electric: false, badge: read, badgeRefused: read.candidates, dist: 999 };
      } else if (oldPlain) {
        cells[gy][gx] = { ...old, badge: read, badgeUnsure: read.candidates };
      }
      // else: the old reader flagged the cell (shield, skull, thorn ...) and the badge reading is not sure: the old reading and the old rules stay
    }
  }
}

/** The BADGE_* log lines (work order 85): which cells are enhanced race runes, with what colour, which badges were refused and why. */
function badgeLines(cells) {
  const ok = [], refused = [], unsure = [], detail = [];
  cells.forEach((row, gy) => row.forEach((c, gx) => {
    if (!c.badge) return;
    const b = c.badge;
    detail.push(`${gx},${gy}:${b.accepted ? b.letter : '?'}:${b.share.toFixed(3)}:${b.second.toFixed(3)}:${b.pixels}:${b.distance.toFixed(1)}:${b.emblem}`);
    if (b.accepted) ok.push(`${gx},${gy}:${b.letter}`);
    else if (c.badgeUnsure) unsure.push(`${gx},${gy}:${b.candidates.map(t => TYPE_NAMES[t]).join('/') || '?'} (${b.why})`);
    else refused.push(`${gx},${gy}:${b.candidates.map(t => TYPE_NAMES[t]).join('/') || '?'} (${b.why})`);
  }));
  const lines = [];
  if (ok.length) lines.push('[TOS] BADGE_CELLS=' + ok.join(' ') + ` (kind race_badge: enhanced race rune, the eye badge; plays as its base colour; rule and source: phone/tools/known-kinds.json)`);
  if (refused.length) lines.push('[TOS] BADGE_REFUSED=' + refused.join('; '));
  if (unsure.length) lines.push('[TOS] BADGE_UNSURE=' + unsure.join('; ') + ' (the old reading of the cell stays; the badge rule does not cover it)');
  if (detail.length) lines.push('[TOS] BADGE_READ=' + detail.join(' ') + ' (x,y:colour:share:second share:coloured pixels:picture distance:emblem)');
  return lines;
}

// quick=true skips the 18-frame electric-burst confirmation below (
// a full read normally costs one capture, but any electric-glow
// candidate anywhere on the board balloons that to 18 captures (needed for
// accurate electric-type classification). That precision is wasted on a
// "did the board obviously change" staleness check — it only needs to
// notice a GROSS change (wave transition, dialog, defeat screen), and a
// slightly-off electric read there just means a conservative false-positive
// re-solve (safe), not a wrong spin. quick=true trades that precision for
// staying at ~1 capture regardless of board content, so the CONFIRM prompt
// (2026-07-10, User-reported "sometimes it takes quite a while to start
// dragging") is instant instead of blocking on the full burst.
function readBoardFromScreen(quick = false, img = captureRaw()) {
  const noSolvableType = noSolvableTypeOverride();
  const hurricaneColumns = detectHurricaneColumns(img);
  const cells = [];
  let anyCandidate = false;
  for (let gy = 0; gy < 5; gy++) {
    const row = [];
    for (let gx = 0; gx < 6; gx++) {
      const c = classifyBoardCell(img, gx, gy, noSolvableType, false, hurricaneColumns);
      if (c.electric) anyCandidate = true;
      row.push(c);
    }
    cells.push(row);
  }
  if (anyCandidate && !quick) {
    // Electric anywhere -> capture a burst. Persistence across frames rejects
    // one-frame neighbor-flare ghosts; the burst also feeds electricBase
    // the temporal minimum it needs to read the base under glare. ~10
    // frames converges the min; the arcs move fast so short spacing is fine.
    // ~18 frames: fewer under-converges the temporal min and pulls Light's
    // residual down toward Fire's (measured: 10 frames misread a Light shock
    // as Fire; 18-20 gives Light g/r ~0.45 vs Fire ~0.11).
    const imgs = [img];
    for (let k = 0; k < 17; k++) imgs.push(captureRaw());
    const hurricaneColumnsPerFrame = imgs.map(detectHurricaneColumns);
    for (let gy = 0; gy < 5; gy++) {
      for (let gx = 0; gx < 6; gx++) {
        // The opaque column-level hurricane read outranks transient bright
        // pixels that can resemble an electric arc in individual frames.
        if (cells[gy][gx].hurricane) continue;
        const statsPerFrame = imgs.map(im => cellStats(im, COLS[gx], ROWS[gy]));
        const candFrames = statsPerFrame.filter(s => isElectricGlow(s.rgb)).length;
        let maxDelta = 0;
        for (let k = 1; k < statsPerFrame.length; k++) {
          const a = statsPerFrame[k - 1].rgb, b = statsPerFrame[k].rgb;
          maxDelta = Math.max(maxDelta, Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]));
        }
        // Electric confirmation = glow candidate in >=2 frames AND FLICKER.
        // Flicker is the sole reliable discriminator: shocks swing maxDelta
        // up to ~60 across a burst, while every normal AND enhanced rune is
        // frame-stable (<=15). The old "|| meanMin > 90" fallback assumed no
        // enhanced rune lifts all channels — false for enhanced (white-sparkle)
        // Heart, measured live at (244,172,210): a glow candidate (r,b over
        // threshold) with all channels high (meanMin 172) yet dead-stable
        // (maxDelta ~7). It was misread as an electric Heart, flagged
        // NO_PICKUP, and blocked --start on that cell. Requiring
        // flicker removes the false positive and leaves real shocks (which do
        // flicker) detected.
        if (candFrames >= 2 && maxDelta > 25) {
          const c = { type: 0, thorn: false, electric: true, dist: 0, rgb: statsPerFrame[0].rgb.map(Math.round), darkPct: statsPerFrame[0].darkPct };
          const base = electricBase(imgs, COLS[gx], ROWS[gy]);
          if (base === -1) { c.dist = 999; c.unknownBase = true; } // refuse loudly
          else c.type = base;
          cells[gy][gx] = c;
        } else {
          // not electric: classify from the least-white FRAME to dodge flares
          // (bug found live 2026-07-10,: this used to classify the
          // stats directly, discarding the go-overlay/no-solvable/edge-hazard
          // layers for EVERY non-electric cell on the board the moment ANY
          // cell anywhere looked like a candidate — now routed through the
          // same classifyBoardCell() as the first pass, on the chosen frame).
          // skipGlow=true so a bright glow-candidate that failed the flicker
          // test is matched to its real signature (enhanced Heart -> Heart),
          // not returned as the type:0 electric placeholder.
          let bestIdx = 0, bestVal = Infinity;
          for (let k = 0; k < statsPerFrame.length; k++) {
            const v = Math.min(statsPerFrame[k].rgb[1], statsPerFrame[k].rgb[2]);
            if (v < bestVal) { bestVal = v; bestIdx = k; }
          }
          const c = classifyBoardCell(imgs[bestIdx], gx, gy, noSolvableType, true, hurricaneColumnsPerFrame[bestIdx]);
          c.electric = false; // transient flare suppressed
          cells[gy][gx] = c;
        }
      }
    }
  }
  applyBadgeKind(img, cells, hurricaneColumns);
  applyStopKinds(img, cells);
  if (process.argv.includes('--debug-briar')) {
    const debug = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => {
      if (c.briar || c.darkPct > 0.45) {
        debug.push(`${gx},${gy}:${cellLabel(c)}:d=${distStr(c)}:rgb=${c.rgb.join('/')}:dark=${Math.round(c.darkPct * 100)}%`);
      }
    }));
    console.log('[TOS] BRIAR_DEBUG=' + debug.join(' '));
  }
  return cells;
}

/**
 * Capture until the board is fully recognizable AND unchanged between two
 * consecutive captures — protects against reading mid-animation frames
 * (clear/skyfall) and against spinning while a dialog covers the board.
 */
async function waitForStableBoard(timeoutMs = 30000, allowUnknownShocks = false) {
  const t0 = Date.now();
  let prevKey = null, last = null;
  while (Date.now() - t0 < timeoutMs) {
    const cells = readBoardFromScreen();
    last = cells;
    // With a --shock-bases override pending, a bright shock whose base can't
    // be read is NOT a blocker — the override supplies it after settle.
    const allKnown = cells.every(row => row.every(c =>
      !cellUnknown(c) || (allowUnknownShocks && c.electric && c.unknownBase)));
    if (allKnown) {
      const key = cells.map(r => r.map(cellLabel).join(',')).join('|');
      if (key === prevKey) return cells;
      prevKey = key;
    } else {
      prevKey = null;
    }
    await sleep(800);
  }
  // Dump the last capture so the log shows WHY it never settled (new rune
  // variant -> SETTLE_UNKNOWN gives the measured value to add to SIGNATURES)
  if (last) {
    logBoard('BOARD — LAST SETTLE ATTEMPT', last.map(row => row.map(cellLabel)), 'SETTLE_LAST_ROW');
    const unk = [];
    last.forEach((row, gy) => row.forEach((c, gx) => {
      if (cellUnknown(c)) unk.push(`(${gx},${gy})d=${distStr(c)}rgb=(${c.rgb})dark=${Math.round(c.darkPct * 100)}%`);
    }));
    if (unk.length) console.log('[TOS] SETTLE_UNKNOWN=' + unk.join(';'));
  }
  throw new Error('board did not settle within 30s — see SETTLE_* lines: unknown rune variant, battle over, or a dialog covering the board');
}

// ---------- manual board input ----------

function readBoardFromFile(file) {
  const text = fs.readFileSync(file, 'utf8');
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#'));
  if (lines.length !== 5) throw new Error(`board file needs 5 rows, got ${lines.length}`);
  return lines.map((line, gy) => {
    const tokens = line.split(/[\s,]+/).filter(Boolean);
    if (tokens.length !== 6) throw new Error(`row ${gy} needs 6 cells, got ${tokens.length}`);
    return tokens.map((tok, gx) => {
      let core = tok.toLowerCase(), thorn = false, electric = false, iced = false, frozen = false, enhanced = false, eyeBadge = false, shield = false, flags = 0, frozenLevel = null;
      // Work order 73: `#1`, `#2`, `#3` = frozen with that level (turns until it thaws). The level has no effect on one drag; it is logged.
      const levelMatch = /#([123])$/.exec(core);
      if (levelMatch) { frozenLevel = Number(levelMatch[1]); core = core.slice(0, -1); }
      while (/[*!x^~#seb+]$/.test(core)) {
        const s = core.slice(-1);
        if (s === 's') flags |= CELL_FLAGS.TOUCH_ENDS;   // work order 61: a touch ends the move here (shot row, sticky rune)
        if (s === 'e') enhanced = true;                   // work order 61: enhanced rune (white sparkle)
        if (s === 'b') eyeBadge = true;                   // issue #114: enhanced race rune (the eye badge): plays as its colour; only --convert start:N reads the mark
        if (s === '+') shield = true;                     // work order 74: glass shield (加護); the same suffix as the label `Dark+`
        if (s === '*') thorn = true;
        if (s === '!') flags |= CELL_FLAGS.NO_PICKUP | CELL_FLAGS.NO_SWAP;
        if (s === 'x') flags |= CELL_FLAGS.NO_DISSOLVE;
        if (s === '^') electric = true;
        if (s === '~') iced = true;
        if (s === '#') frozen = true; // flags added in main(), same as electric
        core = core.slice(0, -1);
      }
      const type = /^[0-5]$/.test(core) ? Number(core) : TYPE_LETTERS.indexOf(core);
      if (type === -1) throw new Error(`bad token "${tok}" at (${gx},${gy})`);
      return { type, thorn, electric, iced, frozen, frozenLevel, enhanced, eyeBadge, shield, flags, dist: 0, rgb: null, darkPct: null };
    });
  });
}

// ---------- sealed-column inference ----------

function inferSealedColumns(cells) {
  const sealed = [];
  for (let gx = 0; gx < 6; gx++) {
    const thorns = cells.reduce((n, row) => n + (row[gx].thorn ? 1 : 0), 0);
    if (thorns >= 3) sealed.push(gx);
  }
  return sealed;
}

// ---------- touch execution ----------

/**
 * Grid path -> screen points. The held rune TRAILS the finger; at speed it
 * cuts corners diagonally through cells the finger never visits. So dwell
 * (hold position) at every turn, and longer when the cell neighbors a cell
 * in `dwellCells`, letting the trailing rune settle before direction
 * changes. Two distinct reasons feed the same cell list: an
 * electric cell forbids touching it at all — cutting a corner through it is
 * an instant interrupt; a fire-hazard cell allows touching/dragging through
 * freely, but a corner-cut swap can still drift the ACTUAL final rune
 * arrangement away from the verified-safe PLANNED one (User-reported live
 * 2026-07-10: a hazard cell's rune dissolved on a real spin even though the
 * planned path was independently confirmed to never dissolve it).
 * The dwell MECHANISM (settle before turning) fixes both; only the reason
 * differs, so callers just pass the union of both cell sets.
 */
function gridPathToScreenPath(gridPath, stepsPerCell = STEPS_PER_CELL, dwellCells = []) {
  const centers = gridPath.map(p => ({ x: COLS[p.x], y: ROWS[p.y] }));
  const nearDwellCell = p => dwellCells.some(e => Math.abs(e.x - p.x) + Math.abs(e.y - p.y) === 1);
  const out = [];
  for (let i = 0; i < centers.length - 1; i++) {
    let dwell = 0;
    if (i > 0) {
      const turned = (centers[i].x - centers[i - 1].x) !== (centers[i + 1].x - centers[i].x)
        || (centers[i].y - centers[i - 1].y) !== (centers[i + 1].y - centers[i].y);
      if (turned) dwell = 4;
      if (nearDwellCell(gridPath[i])) dwell = Math.max(dwell, 8);
    }
    for (let k = 0; k < dwell; k++) out.push({ x: centers[i].x, y: centers[i].y });
    for (let j = 0; j < stepsPerCell; j++) {
      const t = j / stepsPerCell;
      out.push({
        x: Math.round(centers[i].x + (centers[i + 1].x - centers[i].x) * t),
        y: Math.round(centers[i].y + (centers[i + 1].y - centers[i].y) * t),
      });
    }
  }
  out.push(centers[centers.length - 1]);
  return out;
}

/**
 * --drag-from: touch-down on card `cardIdx` (0-indexed) and interpolate up
 * to the board's (cardIdx, 0) cell center — ONE continuous drag, no lift.
 * Does NOT include the final (cardIdx,0) point: the solved path's own first
 * point is exactly that cell (enforced by forcing startCells to it), so the
 * caller concatenates this prefix directly before gridPathToScreenPath's
 * output with no duplicate/gap.
 */
function cardDragPrefix(cardIdx, stepsPerCell = STEPS_PER_CELL) {
  const startY = CARD_TOUCH_Y, endY = ROWS[0], x = COLS[cardIdx];
  const steps = Math.max(1, Math.round(stepsPerCell * Math.abs(endY - startY) / 180));
  const out = [];
  for (let j = 0; j < steps; j++) {
    out.push({ x, y: Math.round(startY + (endY - startY) * (j / steps)) });
  }
  return out;
}

/**
 * Paced stdin dispatch + unconditional release.
 *
 * CRITICAL: the busy-wait to each deadline MUST yield (setImmediate)
 * each spin, else libuv never flushes the stdin pipe and adb ships the whole
 * drag as a ~0.4ms burst -> the game sees an instant jump and drops the rune
 * (the false "too fast" threshold). Old note below (frame-sampling theory)
 * was wrong; kept only for history:
 * The game samples touch per rendered frame: an instant burst works on light
 * scenes (counter-exact 27/27, 29/29) but drops the rune when heavy boss
 * effects stretch frame times (4/22 on æ˜Ÿæ–—ç ç›¤Â·ç«). MaaTouch has no `w`
 * command, so pacing must happen at the sender: deadline-scheduled writes
 * every stepMs. Jitter/stalls are harmless — a stationary held rune never
 * drops — the only fatal error is discarding the tail of the script, so:
 * generous grace after the final write, and afterwards ALWAYS run a one-shot
 * file-redirected `u 0` script (self-exiting), making a stuck touch
 * impossible regardless of what happened to the streaming session.
 */
// Paced down+move dispatch shared by executeTouchPath and the
// --after-spin-kill hold variant below — the deadline/yield pacing is
// identical either way; only what happens after the last point differs
// (release vs. hold-and-kill).
async function dispatchTouchPath(w, screenPath, stepMs) {
  w(`d 0 ${screenPath[0].x} ${screenPath[0].y} 100`); w('c');
  const t0 = performance.now();
  for (let i = 1; i < screenPath.length; i++) {
    const deadline = t0 + i * stepMs;
    const lead = deadline - performance.now();
    if (lead > 20) await sleep(lead - 18);
    // Busy-wait to the exact deadline, but YIELD each spin (setImmediate) so
    // libuv flushes the stdin pipe to adb between points. A pure busy-wait
    // (which happened whenever lead <= 20, i.e. fast speeds) never yields, so
    // Node batched every write and the device received them as one 0.4ms
    // burst -> the game saw an instant jump and dropped the rune.
    while (performance.now() < deadline) { await new Promise(setImmediate); }
    w(`m 0 ${screenPath[i].x} ${screenPath[i].y} 100`); w('c');
  }
  return t0;
}

async function executeTouchPath(screenPath, stepMs, screenshotAfterSpin) {
  // Hygiene: a lingering injector from a killed session could still hold or
  // replay touch state — clear the field before every drag (root available).
  try { execSync('adb shell su -c "pkill -f MaaTouch"', { stdio: 'pipe' }); } catch { /* none running */ }
  const p = manualTouch();
  await sleep(1500); // MaaTouch boot
  const w = s => p.stdin.write(s + '\n');
  const t0 = await dispatchTouchPath(w, screenPath, stepMs);
  // Capture BEFORE releasing, while still held at the final point — NOT after
  // release (bug found + fixed 2026-07-11, from a SECOND live User
  // report: even capturing immediately after 'u 0' still showed "4 Combo!!"
  // already playing). The game starts resolving/dissolving the instant it
  // sees the release, and that cascade animation runs faster than an adb
  // screencap+pull round-trip (~200-500ms) can race — there is no post-
  // release moment fast enough to catch the board before it starts
  // dissolving. The only way to see the completed, pre-dissolve arrangement
  // is to screenshot WHILE STILL HELD, same principle as --after-spin-kill's
  // "mid-hold" screenshot (which also captures before ever releasing). A
  // short settle sleep first lets the trailing rune stop visually drifting
  // (same 300ms used by executeTouchPathAndKill's mid-hold capture).
  if (screenshotAfterSpin) {
    await sleep(300);
    saveNamedScreenshot('after-spin');
  }
  w('u 0'); w('c');
  const dragMs = performance.now() - t0;
  await sleep(2000); // grace: only the 2-line tail can be in flight
  p.kill();

  // Unconditional forced release: one-shot script, runs to EOF and self-exits.
  const localScript = path.join(__dirname, 'spin_script.txt');
  fs.writeFileSync(localScript, 'u 0\nc\n');
  execSync(`adb push "${localScript}" /data/local/tmp/tos_spin.txt`, { stdio: 'pipe' });
  await new Promise(resolve => {
    const q = manualTouch(true);
    const timer = setTimeout(() => { q.kill(); resolve(); }, 8000);
    q.once('exit', () => { clearTimeout(timer); resolve(); });
  });
  return dragMs;
}

/**
 * --rearrange: dispatch SEVERAL SEPARATE drags in one MaaTouch
 * session, reusing dispatchTouchPath per drag. Spawning MaaTouch has a
 * ~1.5s boot cost (executeTouchPath's `await sleep(1500)`) — calling
 * executeTouchPath once per drag would pay that on EVERY drag (a 20-drag
 * rearrangement would burn 30+s in boot overhead alone, working against
 * the whole point of a stage-timer-limited mechanic). Boot ONCE, dispatch
 * every drag's down+move+release to the SAME open stdin, clean up ONCE at
 * the end — same shape as executeTouchPath, just looped.
 *
 * No settle-wait/re-capture between drags (User-confirmed model: no
 * gravity or dissolve happens until the stage timer expires, so there is
 * nothing to observe between drags — only the FINAL board matters).
 *
 * pauseMs (default 150, see --rearrange-pause-ms): gap between one drag's
 * release and the next drag's touch-down, so the game reads it as a NEW
 * gesture rather than a continuation of the last one. This is INDEPENDENT
 * of stepMs/--move-ms — --move-ms only paces points WITHIN a single drag's
 * movement, it never touches this gap. Live-confirmed 2026-07-11 (22-drag
 * rearrangement at --move-ms 60): the default 150ms pause was NOT enough —
 * BOARD_AFTER_ROW* (the simulated end state) diverged from the real
 * post-spin board starting from an early drag, then every later drag
 * (planned against the assumed-correct intermediate board) compounded the
 * error into a totally different final arrangement. Root cause is the gap,
 * not drag speed: raising --rearrange-pause-ms lets --move-ms stay fast.
 */
async function executeMultiDragPath(screenPaths, stepMs, screenshotAfterSpin, pauseMs = 150) {
  try { execSync('adb shell su -c "pkill -f MaaTouch"', { stdio: 'pipe' }); } catch { /* none running */ }
  const p = manualTouch();
  await sleep(1500); // MaaTouch boot — ONCE for the whole batch
  const w = s => p.stdin.write(s + '\n');
  let totalMs = 0;
  for (const screenPath of screenPaths) {
    const t0 = await dispatchTouchPath(w, screenPath, stepMs);
    w('u 0'); w('c');
    totalMs += performance.now() - t0;
    await sleep(pauseMs);
  }
  // Capture right after the LAST release, before this function's own 2s
  // grace sleep + forced-release cleanup below — same reasoning as
  // executeTouchPath's fix (those steps are touch-hygiene, unrelated to the
  // game, and run well after the fact if left before the screenshot).
  if (screenshotAfterSpin) saveNamedScreenshot('after-spin');
  await sleep(2000); // grace: only the tail can be in flight
  p.kill();

  // Same unconditional forced-release cleanup as executeTouchPath, run once
  // for the whole batch (a stuck touch after the LAST drag is the only risk
  // once every prior drag already sent its own 'u 0').
  const localScript = path.join(__dirname, 'spin_script.txt');
  fs.writeFileSync(localScript, 'u 0\nc\n');
  execSync(`adb push "${localScript}" /data/local/tmp/tos_spin.txt`, { stdio: 'pipe' });
  await new Promise(resolve => {
    const q = manualTouch(true);
    const timer = setTimeout(() => { q.kill(); resolve(); }, 8000);
    q.once('exit', () => { clearTimeout(timer); resolve(); });
  });
  return totalMs;
}

// ---------- --after-spin-kill: hold-and-revert ----------

function timestampPrefix() {
  const d = new Date();
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
}

// Saves under phone/screenshots/<timestamp>_<label>.png (folder created on
// first use). Kept as its own capture (not reusing capturePng's fixed path)
// so repeated calls within one run/round don't overwrite each other.
function saveNamedScreenshot(label) {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const outFile = path.join(SCREENSHOT_DIR, `${timestampPrefix()}_${label}.png`);
  capturePng(outFile);
  console.log('[TOS] SCREENSHOT=' + outFile);
  return outFile;
}

function screenSize() {
  const out = execSync('adb shell wm size', { stdio: 'pipe' }).toString();
  const m = out.match(/(\d+)x(\d+)/);
  return m ? { w: Number(m[1]), h: Number(m[2]) } : { w: 1080, h: 2340 };
}

function continueTapPoint() {
  const { w, h } = screenSize();
  return { x: Math.round(w * CONTINUE_BUTTON_FRAC.x), y: Math.round(h * CONTINUE_BUTTON_FRAC.y) };
}

/**
 * Force-stop -> restart -> dismiss the "戰鬥尚未結束" resume dialog -> wait
 * for the board to reappear. The dialog's appearance time varies (measured
 * 8-14s live), so instead of a fixed sleep this retaps Continue every ~2.5s
 * — harmless while the loading screen is still black/transitioning (verified
 * live: a tap during that window is a no-op) — until the board recognizes as
 * mostly-known, then hands off to the existing waitForStableBoard() settle
 * wait. Verified live 2026-07-10: the board this returns to is a byte-for-
 * byte match of the board right before the kill, PROVIDED the drag that
 * preceded it was held and never released (see the note at TOS_PKG above).
 */
async function killRestartContinue() {
  console.log('[TOS] AFTER_SPIN_KILL=force-stop');
  try { execSync(`adb shell am force-stop ${TOS_PKG}`, { stdio: 'pipe' }); } catch { /* best-effort */ }
  await sleep(1500);
  console.log('[TOS] AFTER_SPIN_KILL=restart');
  execSync(`adb shell am start -n ${TOS_PKG}/${TOS_ACTIVITY}`, { stdio: 'pipe' });

  const { x: tapX, y: tapY } = continueTapPoint();
  const deadline = Date.now() + 45000;
  let taps = 0;
  while (Date.now() < deadline) {
    await sleep(2500);
    try { execSync(`adb shell input tap ${tapX} ${tapY}`, { stdio: 'pipe' }); } catch { /* best-effort */ }
    taps++;
    try {
      const cells = readBoardFromScreen();
      const known = cells.flat().filter(c => !cellUnknown(c)).length;
      if (known >= 25) break; // board is back (allow a couple mid-animation misreads)
    } catch { /* still on a dialog/loading screen */ }
  }
  console.log(`[TOS] AFTER_SPIN_KILL=continue-tapped taps=${taps} point=${tapX},${tapY}`);
  const cells = await waitForStableBoard();
  console.log('[TOS] AFTER_SPIN_KILL=reverted');
  return { cells, taps };
}

/**
 * --after-spin-kill: dispatch the drag but NEVER send the release ('u 0') —
 * hold at the final point, screenshot for the record, then force-stop the
 * game while still held. Verified live: this is what makes the revert exact
 * (a completed/released drag's revertibility was NOT tested — see the
 * conversation notes; holding-then-killing is the confirmed-safe path).
 */
async function executeTouchPathAndKill(screenPath, stepMs) {
  try { execSync('adb shell su -c "pkill -f MaaTouch"', { stdio: 'pipe' }); } catch { /* none running */ }
  const p = manualTouch();
  await sleep(1500); // MaaTouch boot
  const w = s => p.stdin.write(s + '\n');
  const t0 = await dispatchTouchPath(w, screenPath, stepMs);
  const dragMs = performance.now() - t0;

  await sleep(300); // let the trailing rune visually settle at the held point
  saveNamedScreenshot('mid-hold');

  console.log('[TOS] AFTER_SPIN_KILL=killing-while-held (no release sent)');
  try { execSync(`adb shell am force-stop ${TOS_PKG}`, { stdio: 'pipe' }); } catch { /* best-effort */ }
  try { p.kill(); } catch { /* already gone */ }
  try { execSync('adb shell su -c "pkill -f MaaTouch"', { stdio: 'pipe' }); } catch { /* none running */ }

  const { taps } = await killRestartContinue();
  saveNamedScreenshot('post-continue');
  return { dragMs, taps };
}

// ---------- recognition check page ----------

function writeCheckHtml(cells, sealedCols, outFile) {
  const pngFile = path.join(__dirname, 'check_screen.png');
  capturePng(pngFile);
  const b64 = fs.readFileSync(pngFile).toString('base64');
  const SCALE = 0.5;
  const sourceLeft = COLS[0] - 90;
  const sourceTop = ROWS[0] - 90;
  const sourceRight = COLS[COLS.length - 1] + 90;
  const sourceBottom = ROWS[ROWS.length - 1] + 90;
  const boardWidth = (sourceRight - sourceLeft) * SCALE;
  const boardHeight = (sourceBottom - sourceTop) * SCALE;
  const cellSize = 180 * SCALE;
  const escapeHtml = value => String(value)
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
  const badgeNames = c => [
    c.briar && 'BRIAR', c.thorn && 'SEALED', c.electric && 'ELECTRIC',
    c.iced && 'ICED', c.frozen && 'FROZEN', c.noSolvable && 'NO-SOLVE',
    c.edgeNoClear && 'FIRE', c.shield && 'SHIELD', c.curse && 'CURSE',
    c.go && 'GO', cellUnknown(c) && 'UNRELIABLE',
  ].filter(Boolean);
  let capturedCells = '';
  let detectedCells = '';
  for (let gy = 0; gy < 5; gy++) {
    for (let gx = 0; gx < 6; gx++) {
      const c = cells[gy][gx];
      const suspect = cellUnknown(c);
      const color = c.hurricane ? '#d8d8d8' : TYPE_CSS[c.type];
      const name = c.hurricane ? 'Hurricane' : (c.unknownBase ? 'Shock?' : TYPE_NAMES[c.type]);
      const badges = badgeNames(c).map(badge => `<span>${escapeHtml(badge)}</span>`).join('');
      capturedCells += `<div class="capture-cell${suspect ? ' suspect' : ''}" style="left:${gx * cellSize}px;top:${gy * cellSize}px;border-color:${color}">` +
        `<small class="coord">${gx},${gy}</small><strong>${escapeHtml(cellLabel(c))}</strong></div>`;
      detectedCells += `<div class="detected-cell${suspect ? ' suspect' : ''}" style="--type-color:${color}">` +
        `<small class="coord">c${gx}, r${gy}</small><strong>${escapeHtml(name)}</strong>` +
        `<div class="badges">${badges}</div><small class="distance">d=${escapeHtml(distStr(c))}</small></div>`;
    }
  }
  const html = `<!doctype html><meta charset="utf-8"><title>TOS recognition check</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}
body{font-family:Inter,Segoe UI,sans-serif;background:#11151b;color:#e9edf3;margin:0;padding:24px}
main{max-width:1160px;margin:0 auto}
h1{font-size:24px;margin:0 0 8px}
h2{font-size:15px;letter-spacing:.04em;text-transform:uppercase;color:#aeb8c7;margin:0 0 10px}
p{color:#bec7d4;line-height:1.5;margin:0 0 18px}
.compare{display:flex;gap:24px;align-items:flex-start}
.pane{min-width:${boardWidth}px}
.board-frame{width:${boardWidth}px;height:${boardHeight}px;border:1px solid #465265;border-radius:8px;overflow:hidden;background:#080b10;box-shadow:0 10px 28px #0008}
.captured-board{position:relative}
.captured-board>img{position:absolute;width:${1080 * SCALE}px;max-width:none;left:${-sourceLeft * SCALE}px;top:${-sourceTop * SCALE}px}
.capture-cell{position:absolute;width:${cellSize}px;height:${cellSize}px;border:2px solid;display:flex;flex-direction:column;justify-content:space-between;padding:4px;box-shadow:inset 0 0 0 1px #0008}
.capture-cell .coord{align-self:flex-start;background:#090c11cc;border-radius:3px;padding:1px 4px;color:#fff}
.capture-cell strong{align-self:center;background:#090c11dd;border-radius:4px;padding:2px 5px;font-size:11px;color:#fff;text-shadow:0 1px 2px #000}
.detected-board{display:grid;grid-template-columns:repeat(6,${cellSize}px);grid-template-rows:repeat(5,${cellSize}px)}
.detected-cell{position:relative;min-width:0;padding:7px 6px 5px;border:1px solid #343e4d;background:linear-gradient(145deg,#1d2530,#141a22);box-shadow:inset 0 4px 0 var(--type-color);display:flex;flex-direction:column;align-items:center;text-align:center}
.detected-cell .coord{position:absolute;top:7px;left:6px;color:#78869a;font-size:9px}
.detected-cell>strong{margin-top:15px;font-size:14px;color:var(--type-color)}
.badges{display:flex;flex-wrap:wrap;justify-content:center;align-content:center;gap:2px;margin-top:5px;min-height:24px}
.badges span{font-size:8px;line-height:1.3;padding:1px 3px;border:1px solid #5d6a7d;border-radius:3px;color:#dce3ed;background:#283241}
.distance{margin-top:auto;color:#8e9bad;font-size:9px}
.suspect{border-color:#fff!important;animation:blink .65s infinite alternate}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:#9eabba;margin:14px 0 0}
.legend i{display:inline-block;width:10px;height:10px;margin-right:5px;border:2px solid #fff;vertical-align:-1px}
details{margin-top:24px;color:#bec7d4}
summary{cursor:pointer;font-weight:600}
.full-screen{display:block;width:${1080 * SCALE}px;max-width:100%;margin-top:12px;border:1px solid #465265;border-radius:8px}
@keyframes blink{to{opacity:.4}}
@media(max-width:1180px){.compare{flex-direction:column}.pane{min-width:0}.board-frame{max-width:100%}}
</style>
<main><h1>TOS recognition check</h1>
<p>The captured board and detected board use the same 6×5 dimensions for direct cell-by-cell comparison.
Color borders identify the rune type; detected modifiers use full names. Sealed columns: <b>[${sealedCols.join(', ')}]</b>.</p>
<div class="compare">
  <section class="pane"><h2>Captured board</h2><div class="board-frame captured-board">
    <img src="data:image/png;base64,${b64}" alt="Captured game board">${capturedCells}
  </div></section>
  <section class="pane"><h2>Detected board</h2><div class="board-frame detected-board">${detectedCells}</div></section>
</div>
<div class="legend"><span><i></i>Blinking white = unreliable</span><span>d = classifier distance (lower is more confident)</span>
<span>limits: normal ${MAX_SIG_DIST}, briar ${MAX_BRIAR_DIST}, edge hazard ${MAX_EDGE_HAZARD_DIST}</span></div>
<details><summary>Show full captured screenshot</summary><img class="full-screen" src="data:image/png;base64,${b64}" alt="Full captured game screen"></details>
</main>`;
  fs.writeFileSync(outFile, html);
}

// ---------- main ----------

function argValue(flag) {
  // Accept both "--flag value" and "--flag=value" (the latter is what a shell
  // produces from --start="5,1"). The "=" form is matched first; flag+"="
  // never collides with a longer flag name (e.g. --first= vs --first-runes=).
  const eq = process.argv.find(a => a.startsWith(flag + '='));
  if (eq !== undefined) return eq.slice(flag.length + 1);
  const i = process.argv.indexOf(flag);
  return i === -1 ? null : process.argv[i + 1];
}

function parseCellStr(flag, raw) {
  const parts = String(raw).split(',').map(s => Number(s.trim()));
  if (parts.length !== 2 || !parts.every(Number.isInteger)
      || parts[0] < 0 || parts[0] > 5 || parts[1] < 0 || parts[1] > 4) {
    throw new Error(`${flag} must be "col,row" with col 0-5 and row 0-4 (got "${raw}")`);
  }
  return { x: parts[0], y: parts[1] };
}

// Parse a "col,row" cell argument (x=column 0-5, y=row 0-4) — the same
// convention the board grid and [TOS] PATH use. Returns {x,y} or null.
function argCell(flag) {
  const raw = argValue(flag);
  return raw == null ? null : parseCellStr(flag, raw);
}

// Parse a flag given MULTIPLE times (e.g. --end 3,4 --end 1,2) into an array
// of {x,y} cells — the held rune must land on ANY ONE of them (2026-07-10,
// User-requested multi-end support). Returns null if the flag was never
// given, so callers keep the existing "null = no constraint" convention.
function argCells(flag) {
  const raw = [];
  process.argv.forEach((a, i) => {
    if (a === flag) { if (process.argv[i + 1] != null) raw.push(process.argv[i + 1]); }
    else if (a.startsWith(flag + '=')) raw.push(a.slice(flag.length + 1));
  });
  return raw.length === 0 ? null : raw.map(s => parseCellStr(flag, s));
}

function parseRuneTypeList(flag, { allowAll = false } = {}) {
  const raw = argValue(flag);
  if (!raw) return [];
  if (allowAll && raw.trim().toLowerCase() === 'all') return [0, 1, 2, 3, 4, 5];
  return [...new Set(String(raw).split(',').filter(Boolean).map(s => {
    const tok = s.trim().toLowerCase();
    const t = /^[0-5]$/.test(tok) ? Number(tok)
      : TYPE_LETTERS.indexOf(tok) !== -1 ? TYPE_LETTERS.indexOf(tok)
      : TYPE_NAMES.map(n => n.toLowerCase()).indexOf(tok);
    if (t === -1) throw new Error(`${flag}: unknown rune type "${s.trim()}" (use ${TYPE_NAMES.join('/')}, ${TYPE_LETTERS.join('/')}, or 0-5)`);
    return t;
  }))];
}

function askEnter(msg) {
  return new Promise(resolve => {
    const rl = require('readline').createInterface({ input: process.stdin, output: process.stdout });
    rl.question(msg, () => { rl.close(); resolve(); });
  });
}

// Defaults to NO (safe: preserves the old always-abort behavior unless the
// User explicitly opts in) and skips the prompt entirely when stdin isn't a
// TTY (scripted/piped runs) so an unattended run can't hang forever.
function askYesNo(msg) {
  if (!process.stdin.isTTY) return Promise.resolve(false);
  return new Promise(resolve => {
    const rl = require('readline').createInterface({ input: process.stdin, output: process.stdout });
    rl.question(msg, answer => {
      rl.close();
      resolve(/^y(es)?$/i.test(answer.trim()));
    });
  });
}

// Work order 59: escalation ladder. When a constrained target (first-combos floor, clear-all, first-wave-have/-no, first-runes,
// start/end pin) is missed, the search is repeated by itself with a wider beam and a longer route, inside ONE work budget.
// The budget counts scored states (the same on every machine); the time cap is the second guard (--search-ms, 0 = none).
// Measured on the development machine (15 workers, fa5 board, --max-moves 26): 3.16 million states in 8.1 s, so 4 million states
// is about 8-10 s of search; the time cap stops a slower machine (or a single worker) first.
const SEARCH_LADDER = [[300, 60], [600, 90], [1200, 90], [2000, 120]];
// Work order 61: ExactRunesSearch rungs (beam per start cell, max route). Measured on the relic wave 6 board (23 runes, 18 start cells):
// beam 800 finds a 46-move route with 1.9 million states, beam 400 does not.
const EXACT_BEAMS = [800, 2500];
const EXACT_PATHS = [60, 90];
const DEFAULT_SEARCH_STATES = 4000000;
const DEFAULT_SEARCH_MS = 8000;
// Work order 112 (issue #7): the wide rungs after the ladder (see the comment at WIDE_RUNG). Measured on the development machine (15 workers): beam 6000 = 0.38 million states, about 2.3 s;
// beam 20000 = 1.2 million states, about 4.2 s, so the ladder (3.5 s) and both rungs fit in 8 s + WIDE_EXTRA_MS (13 s in all; the solver timeout of turn.py is 20 s).
const WORTH_LADDER = [[200, 30], [600, 60], [1200, 90], [2000, 120]];   // work order 170 (--keep, --prefer): the worth rungs, after the search of before
// Work order 173: the rungs of each ladder with turned runes. There a wide beam and a long route bring combos up to the end (24 boards, N 5, one beam: 600/60 8.1 combos, 2000/90 9.2, 4000/90 9.6, 6000/120 9.7 of 9.75
// that the type counts allow), so each rung is four times the one before it: 78, 387 and 1,545 thousand states, and the last one is the most of the work.
const TURN_LADDER = [[600, 60], [2000, 90], [6000, 120]];
// Issue #170 (--one-touch): a route that enters no cell two times ends after 17 steps in the mean, so a wide beam is cheap there (4,000 wide: 150,000 states), and it brings combos up to the widest one.
const ONE_TOUCH_LADDER = [[1000, 30], [4000, 30], [12000, 30], [30000, 30]];
const WIDE_BEAMS = [6000, 20000];
const WIDE_MAX_PATH = 120;   // cut to --max-moves like every rung
const WIDE_EXTRA_MS = 5000;

// ---------- Work order 70: combo policy (--combo-policy=auto) ----------
// ONE flag that spin.sh and turn.py pass for an ordinary wave. Without an explicit target (--first-combos, --first-runes,
// --first-attr-combos, --total-combos, --rearrange, --convert, --want-group) and without a pin (--beam / --max-path without --ladder)
// the policy CLIMBS: it solves the wave with a first-batch floor that is cheap, then with a floor one higher than what it got, and so on,
// keeping the best plan, until a floor is not met, the floor ceiling for the route limit is reached or the work budget is used. A last
// step (--total-combos=max, with the first batch that the climb reached as its floor) spends part of what is left on the total count. The plan with the most total combos (then the most first-batch
// combos, then the fewest moves) is printed, so the policy never ends below a plan that it already had; it never undercuts a floor because
// it has none. Each step is a complete solve with its own flags (the same code path as a typed target, so every gate and check is the
// same) inside ONE budget: --search-states and --search-ms are shared by all steps, the route limit (--max-moves) holds for all.
// A step whose floor is not met costs its whole share, so the table starts low and rises. The table comes from the benchmark of work order
// 70 (solver_bench.py, docs/game/combo-policy.md). Words in POLICY lines avoid ABORT, MISS, WARNING and INFEASIBLE: turn.py refuses a log with them.
//   start: the first floor (a number) or 'base' (the constraints of the wave alone); down: floors to try when start is not met;
//   climb: go on upward; total: finish with --total-combos=max.
const POLICY_TARGET_FLAGS = ['--first-combos', '--first-min-combos', '--first-runes', '--first-attr-combos', '--total-combos', '--rearrange', '--convert', '--want-group'];
const COMBO_POLICY = {
  // plain: 5+ is found in every recorded plain board (17 thousand states), 6+ and 7+ at a long route limit too; 4+ and 3+ are the way down
  'plain': {start: 5, down: [4, 3], climb: true, total: true},
  // a wave with colour conditions, clear-all or a start/end pin (review 70 round 1, M2): its own constraints FIRST, with 40 % of the budget (a plan at once,
  // the same plan as the old default: the replay of the recorded five-colour shield needs it with a budget of 1 million states), then the typed floor 5+ with
  // 90 % of what is left after the quarter for the total step (a first step with 30 % of 8 s cut the recorded relic wave 1 short: typed 5+ needs 950 thousand
  // states and 2.7 s). A floor that is not met ends the climb. So the policy is not below the old default, and not below what one typed 5+ finds
  // inside the same budget.
  'colour-shield': {start: 'base', baseShare: 0.4, climbFrom: 5, climbShare: 0.9, climb: true, total: true},
  'clear-all': {start: 'base', baseShare: 0.4, climbFrom: 5, climbShare: 0.9, climb: true, total: true},
  'start-end': {start: 'base', baseShare: 0.4, climbFrom: 5, climbShare: 0.9, climb: true, total: true},
  // issue #96 (--avoid-clear, locked runes): the plain search FIRST, which counts the penalty, so the policy never clears more locked runes than it; then the same climb
  'locked': {start: 'base', baseShare: 0.4, climbFrom: 5, climbShare: 0.9, climb: true, total: true},
  // work order 170 (--keep): the rules of the wave FIRST (a plan at once), then the floor 5+ or the highest one that the counts allow (the line KEEP_ROOM of the first step), and a floor that is not met is
  // followed by the lower ones that are still above the plan: beside kept runes 5 combos in the first batch are often too many. (With `plain` the floors used up the budget and one of 14 boards had no plan.)
  // Issue #161: AGAIN: a first step without a plan is followed by one that asks for this many combos in the first batch, with all that is left. (Beside the rules alone the beam has no aim: a board that clears nothing gets
  // no credit for two free runes side by side. 2 of 56 recorded boards with five kept types had a path, and the answer was "no path" after 40 percent of the time.) FULLER: a plan with as many combos as the counts allow is
  // not the end while more of them fit into the first batch, which is certain.
  'keep': {start: 'base', again: 1, fuller: true, baseShare: 0.4, climbFrom: 5, lower: [4, 3, 2], climbShare: 0.5, climb: true, total: true},   // 30 boards, 400,000 states: a plan on each one, with 91 to 96 percent of the combos that the counts allow
  // work order 173 (--convert=start:N): the turned runes lift what the type counts allow from 8 combos to 9 or 10, and the climb of a plain wave comes not near it (24 boards, 1,000,000 states, N 5: 7.4 combos in the
  // first batch and 8.0 in all). So the first step gets most of the work and looks for the most combos of the whole move with the rules of the wave alone (BASE; TURN_LADDER). What is left looks for as many combos with
  // one more of them in the first batch.
  // With a wish (--prefer) the first step gets 0.4, because the step that looks for the wished runes comes after it (12 boards, 1,500,000 states, N 5 and 10: 9.5 and 17.6 wished runes clear, with 0.75 9.5 and 16.6, and without
  // that step 6.8 and 10.1; a rune more of them costs combos: 8.5 and 7.8 in all in the place of 9.3 and 9.1).
  'turned': {start: 'base', base: ['--total-combos=max'], baseShare: 0.75, wishShare: 0.4, climbShare: 0.9, climb: true, total: false},
  // work order 86 (--dissolve-later): ONE step with the whole budget; the search of phone/dissolve-later.js keeps the best plan by total combos itself
  'dissolve-later': {start: 'base', baseShare: 1, climb: false, total: false},
  // work order 179 (--most-combos): no climb: more combos are what the shield forbids. The rules of the wave give a plan at once, and then the worth rungs look for a smaller risk (AGAIN: as for `keep`).
  'most': {start: 'base', again: 1, baseShare: 0.4, climb: false, total: false},
  // work order 179 (--type-runes, --equal-groups, and an enhanced rune of three types or more): as `colour-shield`, but the first step can use nearly the whole budget. An easy board needs a small part of it all the
  // same, and on a hard one a path is worth more than what is left for the climb. (60 boards, five enhanced types, 1,000,000 states: with 0.4 the policy missed 9 of the first 26 paths, with 0.9 one of 32.)
  'demand': {start: 'base', baseShare: 0.9, climbFrom: 5, climbShare: 0.9, climb: true, total: true},
};
// The highest first-batch floor the climb tries for a route limit in cells (benchmark: with 23 cells 7+ in 6 of 24 boards at 1.7 million states for each miss and 8+ never;
// with 120 cells 8+ in 15 of 28 plain boards).
const policyCeiling = limit => limit === null || limit >= 60 ? 9 : limit >= 40 ? 8 : 6;
// Work order 112: replay a route on the ORIGINAL board (swap by swap, the same applyDragSwap as the solver) and resolve the result through every batch (no skyfall).
function replayPlan(board, path, simOptions, convertType = null, convertCount = 0) {
  const b = board.clone();
  for (let i = 1; i < path.length; i++) applyDragSwap(b, path[i - 1].x, path[i - 1].y, path[i].x, path[i].y, i, convertType, convertCount);
  return { board: b, sim: BoardSimulator.resolve(b.clone(), simOptions) };
}
function policyKind(args) {
  const has = name => args.some(a => a === name || a.startsWith(name + '='));
  if (has('--dissolve-later')) return 'dissolve-later';   // work order 86: its own search ranks the plans (combos, then moves); no floor climb
  if (has('--most-combos')) return 'most';
  if (turnRunes.asked(args)) return 'turned';
  if (has('--keep')) return 'keep';
  if (has('--clear-all')) return 'clear-all';
  if (has('--start') || has('--end')) return 'start-end';
  if (has('--avoid-clear')) return 'locked';
  if (has('--type-runes') || has('--equal-groups') || args.some(a => /^--first-wave-have-enhanced=\w+,\w+,/.test(a))) return 'demand';
  if (has('--first-wave-have') || has('--first-wave-no') || has('--first-wave-have-enhanced') || has('--shield-rule')) return 'colour-shield';
  return 'plain';
}
const WORTH_LEFT = 0.25;   // work order 170: no further step when the counts say that a plan can be worth at most this much more, in combos
const POLICY_STEP_DOWN = /ABORT=(first-combos|total-combos|first-attr-combos|first-runes|clear-all|shield-rule|first-wave|start-end|no-route|keep |type-runes |equal-groups |most-combos )|NOT_FOUND/;   // (`keep ` is the search that broke the rule; keep-all and keep-too-few hold for every target)
// Work order 170 (天降): beside --keep a plan is worth its combos less the risk that new runes clear a kept one (the line KEEP_RISK of its log; planWorth of algorithm.js). Without --keep: its combos, as before.
// Issue #96: and less a price for each locked rune that it clears (--avoid-clear, the line AVOID_CLEAR_RESULT) that no number of combos makes good.
let policyStep = false;   // a step of the combo policy solves now (issue #188)
const policyBetter = (a, b) => b === null || a.worth > b.worth || (a.worth === b.worth && (a.first > b.first || (a.first === b.first && a.moves < b.moves)));
async function runComboPolicy(args) {
  const flagList = args.filter(a => a.startsWith('--combo-policy'));
  // --min-total-combos N: the floor of the plan (stage plan field min_total_combos). The policy never lowers it: a result below it is printed
  // (it is a TOTAL floor, so it does not change the first-batch ceiling). Only the policy reads it.
  const planFloor = Number((args.find(a => a.startsWith('--min-total-combos=')) || '=0').split('=')[1]);
  const rest = args.filter(a => !a.startsWith('--combo-policy') && !a.startsWith('--min-total-combos'));
  const value = flagList.length === 1 && flagList[0].startsWith('--combo-policy=') ? flagList[0].slice('--combo-policy='.length) : null;
  if (!['auto', 'off'].includes(value)) {
    console.log('[TOS] ABORT=combo-policy use --combo-policy=auto or --combo-policy=off, once (no touch sent)');
    return;
  }
  const turned = turnRunes.asked(rest);   // work order 173: --convert=start:N is no target of the search: it says what the route does to the runes
  const pinnedBy = rest.find(a => POLICY_TARGET_FLAGS.some(f => (a === f || a.startsWith(f + '=')) && !(turned && f === '--convert')))
    ?? (!rest.includes('--ladder') ? rest.find(a => a.startsWith('--beam') || a.startsWith('--max-path')) : undefined);
  const dryMode = rest.includes('--dry') && (rest.includes('--board') || rest.some(a => a.startsWith('--board=')) || rest.includes('--spin-frame') || rest.includes('--turn-frame'));
  if (value === 'off' || pinnedBy || !dryMode) {
    if (value === 'auto') console.log(`[TOS] POLICY off: ${pinnedBy ? `${pinnedBy} pins the search` : 'the policy plans dry runs only (--dry with --board, --spin-frame or --turn-frame)'}`);
    else console.log('[TOS] POLICY off (--combo-policy=off)');
    process.argv = [process.argv[0], process.argv[1], ...rest];
    return mainSolve();
  }
  const kind = policyKind(rest);
  const spec = COMBO_POLICY[kind];
  const numArg = (name, def) => { const a = rest.find(x => x.startsWith(name + '=')); return a ? Number(a.slice(name.length + 1)) : def; };
  const totalStates = numArg('--search-states', DEFAULT_SEARCH_STATES), totalMs = numArg('--search-ms', DEFAULT_SEARCH_MS);
  const base = rest.filter(a => !a.startsWith('--search-states=') && !a.startsWith('--search-ms='));
  const limit = numArg('--max-moves', null);
  let ceiling = policyCeiling(limit);   // the plan floor is a TOTAL floor: it does not raise the first-batch ceiling (review 70 round 1, M3)
  console.log(`[TOS] POLICY auto kind=${kind} start=${spec.start} climb=${spec.climb ? 'yes' : 'no'} total=${spec.total ? 'yes' : 'no'} floor ceiling=${ceiling}+${planFloor ? ` plan floor=${planFloor}` : ''} work budget ${totalStates} states${totalMs > 0 ? ` and ${totalMs} ms` : ', no time cap'}${limit ? `, route limit ${limit} moves` : ''}`);
  // A frame is read from stdin once; every step solves the same frame.
  const fsMod = require('fs'), realRead = fsMod.readFileSync;
  const frame = rest.includes('--spin-frame') || rest.includes('--turn-frame') ? realRead.call(fsMod, 0) : null;
  fsMod.readFileSync = function (p, ...more) { return p === 0 && frame ? frame : realRead.call(fsMod, p, ...more); };
  const realLog = console.log, realArgv = process.argv, realExit = process.exitCode;
  const started = Date.now();
  let statesLeft = totalStates, best = null, last = null, count = 0, reachedFirst = 0, missed = Infinity, climbed = false, worthMost = Infinity;
  // The total finisher keeps a quarter of the budget: a climb step that is not met costs its whole share, and must not use up what the last step needs.
  const keepStates = spec.total ? Math.floor(totalStates * 0.25) : 0, keepMs = spec.total && totalMs > 0 ? Math.floor(totalMs * 0.25) : 0;
  // Work order 170 (--keep, --prefer): the steps up to the first plan know nothing of the worth rungs (and nothing of the wish: it is never a reason for "no plan"). Then comes one step of nothing but them, and then
  // the climb goes on. The worth ranks the plans of all steps (policyBetter), and no step runs when the counts say that hardly anything is left to gain.
  // (Work order 179: --most-combos and --type-runes give a plan a worth too.)
  const ranked = rest.some(a => /^--(?:prefer|keep|most-combos|type-runes)=/.test(a));
  const attempt = async (asked, share, final = false, keep = false) => {
    const flags = !ranked || asked.some(f => f.startsWith('--worth-rungs=')) ? asked : [...asked, '--worth-rungs=off'];
    count++;
    const msLeft = totalMs > 0 ? Math.max(1, totalMs - (Date.now() - started) - (keep ? keepMs : 0)) : 0;
    const stLeft = Math.max(1, statesLeft - (keep ? keepStates : 0));
    const states = final ? statesLeft : Math.min(stLeft, Math.max(300000, Math.floor(stLeft * share)));
    const ms = totalMs > 0 ? (final ? Math.max(1, totalMs - (Date.now() - started)) : Math.max(1, Math.floor(msLeft * share))) : 0;
    const out = [];
    console.log = (...a) => { out.push(require('util').format(...a)); };
    process.argv = [realArgv[0], realArgv[1], ...base, ...flags, `--search-states=${Math.max(1, states)}`, `--search-ms=${ms}`, '--work-log'];
    process.exitCode = undefined;
    let error = null;
    policyStep = true;
    try { await mainSolve(); } catch (e) { error = e; }
    policyStep = false;
    console.log = realLog;
    const text = out.join('\n');
    const locked = Number((/\[TOS\] AVOID_CLEAR_RESULT=\S+ locked_cleared=(\d+) /.exec(text) || [])[1] || 0), tooMany = best !== null && locked > best.locked;   // issue #96: such a plan is none
    const met = /\[TOS\] DRY_RUN=1/.test(text) && !/\[TOS\] ABORT=/.test(text) && !error && !tooMany;
    const work = Number((text.match(/\[TOS\] SEARCH_WORK states=(\d+)/) || text.match(/\[TOS\] LADDER_WORK states=(\d+)/) || [])[1] || 0);
    const solve = text.match(/\[TOS\] SOLVE ms=\d+ .* moves=(\d+) first=(\d+) .* combos=(\d+)/);
    statesLeft = Math.max(0, statesLeft - work);
    const shown = flags.filter(f => f !== '--worth-rungs=off').join(' ').replace(/--/g, '') || 'constraints only';
    const reasonText = error ? error.message : tooMany ? `the plan clears ${locked} locked rune(s), the best one so far ${best.locked}` : ((text.match(/\[TOS\] (ABORT=[^\n]{0,90}|NOT_FOUND[^\n]{0,90})/) || [])[1] || 'no plan');
    const why = met ? '' : ` reason=${reasonText.replace(/ABORT=/g, 'stopped:').replace(/MISS|WARNING|INFEASIBLE|SETTLE_|UNKNOWN_CELLS|did not settle/gi, '...')}`;   // turn.py refuses a log with these words
    const cand = {met, text, shown, step: count, error, locked, exitCode: process.exitCode, first: solve ? Number(solve[2]) : 0, combos: solve ? Number(solve[3]) : 0, moves: solve ? Number(solve[1]) : 0,
      stepDown: POLICY_STEP_DOWN.test(text) || !!(error && /NOT_FOUND/.test(error.message))};
    const stays = /\[TOS\] KEEP_CHOICE=(\d+)% /.exec(text), wished = /\[TOS\] PREFER_RESULT=\S+ (\d+) of /.exec(text);
    const holds = /\[TOS\] MOST_CHOICE=(\d+)% /.exec(text), typed = /\[TOS\] TYPE_RUNES_RESULT=\w+ \d+ of (\d+) at least \(first batch (\d+)\)/.exec(text);   // work order 179
    cand.later = typed !== null && Number(typed[2]) < Number(typed[1]);
    cand.worth = planWorth(cand.combos, stays ? 1 - Number(stays[1]) / 100 : 0, wished ? Number(wished[1]) : 0, locked, holds ? 1 - Number(holds[1]) / 100 : 0, cand.later);   // (its combos without --keep, --prefer, --avoid-clear, --most-combos and --type-runes)
    cand.wished = wished ? Number(wished[1]) : 0;
    realLog(`[TOS] POLICY step ${count} target=${shown} result=${met ? 'met' : 'short'}${solve ? ` first=${cand.first} combos=${cand.combos} moves=${cand.moves}` : ''}${stays ? ` stays=${stays[1]}%` : ''}${holds ? ` holds=${holds[1]}%` : ''}${cand.later ? ' runes=later' : ''}${wished ? ` wished=${wished[1]}` : ''} states=${work} left=${statesLeft}${why}`);
    last = cand;
    if (met && best !== null && locked < best.locked) reachedFirst = 0;   // (issue #96: a first batch that costs more locked runes is no floor for the next steps)
    if (met && better(cand, best)) best = cand;
    if (met) reachedFirst = Math.max(reachedFirst, cand.first);
    return cand;
  };
  // Issue #161, L2 (`fuller`): of two plans that are both worth the most that the counts allow, the one with more combos in the first batch.
  const full = plan => worthMost - plan.worth < WORTH_LEFT;
  const better = (a, b) => (spec.fuller && b !== null && a.first !== b.first && full(a) && full(b) ? a.first > b.first : policyBetter(a, b));
  const floor = n => [`--first-combos=${n}+`, ...(kind === 'turned' ? [`--total-combos=${best.combos}+`] : [])];   // (work order 173: a plan with fewer combos than the best one is none there)
  const room = () => statesLeft > 0 && (totalMs <= 0 || Date.now() - started < totalMs);
  try {
    const share = (rest.some(a => a.startsWith('--prefer=')) ? spec.wishShare : undefined) ?? spec.baseShare ?? 0.3;
    let r = spec.start === 'base' ? await attempt(spec.base ?? [], share) : await attempt(floor(spec.start), 0.3);
    const keepRoom = /\[TOS\] (?:KEEP|CONVERT)_ROOM=first:(\d+) all:(\d+)/.exec(r.text);   // work order 170: the most combos that the counts allow beside the kept types (work order 173: with the turned runes). No step asks for more
    if (keepRoom) { ceiling = Math.min(ceiling, Number(keepRoom[1])); worthMost = Number(keepRoom[2]); }
    if (!r.met && r.stepDown && spec.start !== 'base') missed = spec.start;   // (a start floor that was not met)
    for (const n of spec.down ?? []) { if (r.met || !r.stepDown || !room()) break; r = await attempt(floor(n), 0.5); if (!r.met && r.stepDown) missed = Math.min(missed, n); }
    if (!r.met && spec.start !== 'base' && r.stepDown && room()) r = await attempt([], 1, true);
    if (!r.met && spec.again && r.stepDown && statesLeft < totalStates && !/NOT_FOUND by count/.test(r.text) && room()) r = await attempt(floor(spec.again), 1, true);   // (not after a proof: no search, or a count)
    if (!best && !r.stepDown) realLog(`[TOS] POLICY stops: step ${count} failed for a reason that no other target changes`);
    const wishRoom = /\[TOS\] PREFER_ROOM=(\d+) of the wished runes and (\d+) combos /.exec(best ? best.text : '');   // what can clear at all, by count
    if (wishRoom) worthMost = planWorth(Number(wishRoom[2]), 0, Number(wishRoom[1]));
    if (kind === 'most' && !wishRoom) worthMost = Math.min(worthMost, parseInt(rest.find(a => a.startsWith('--most-combos=')).slice(14), 10));   // (work order 179: so many combos, and all of it sure. Issue #205: with a wish that is not all, its runes count too)
    if (best && ranked && (keepRoom || kind === 'most' || best.later || best.wished < Number(wishRoom?.[1] ?? 0)) && worthMost - best.worth >= WORTH_LEFT && room()) {
      // A wish keeps the first floor of this policy (5+), or what the plan so far has of it: without a floor it took its runes from the later batches, and the first batch fell from 5.9 to 4.0 combos (30 boards).
      const least = wishRoom ? Math.min(reachedFirst, spec.climbFrom ?? (spec.start === 'base' ? 5 : spec.start)) : 0;
      await attempt(['--worth-rungs=only', ...(least > 0 ? [`--first-combos=${least}+`] : [])], 0.7);   // (the worth ranks these plans, so they need no other flag)
    }
    // Climb: the next floor is one above the highest first batch of any plan so far (not of the best plan: the best has the most TOTAL combos); a
    // floor that is not met ends the climb (the plan so far stays). A met floor gives first >= floor, so every step rises and the loop ends.
    while (best && spec.climb && room()) {
      if (worthMost - best.worth < WORTH_LEFT && (kind !== 'turned' || wishRoom)) break;   // (work order 170: no plan is worth more. Without --keep and --prefer nothing is known, and the climb goes on as before. With turned runes the same number with more in the first batch is better)
      let n = climbed || !spec.climbFrom ? reachedFirst + 1 : spec.climbFrom;   // the first climb step of a constrained wave is the typed floor 5+, even when its own constraints gave a first batch of 5 (the 5+ plan can have more total combos)
      if (spec.lower) {   // work order 170: 5+ or what the counts allow; after a floor that was not met the next lower one that is above the plan
        n = climbed && missed < Infinity ? spec.lower.find(f => f < missed && f > reachedFirst) ?? Infinity : climbed ? reachedFirst + 1 : Math.max(reachedFirst + 1, Math.min(n, ceiling));
      }
      if (n > ceiling || n >= missed) break;   // a floor that was not met is not tried again, and no higher one is
      if (statesLeft - keepStates < 100000 || (totalMs > 0 && totalMs - (Date.now() - started) - keepMs < 300)) break;   // what is left belongs to the finisher
      const c = await attempt(floor(n), spec.climbShare ?? 0.5, false, true);
      climbed = true;
      if (!c.met) { if (!spec.lower || !c.stepDown) break; missed = Math.min(missed, n); }
    }
    while (best && spec.fuller && full(best) && best.first < ceiling && room()) {
      const had = best;
      await attempt(['--worth-rungs=only', ...floor(had.first + 1), `--total-combos=${had.combos}+`], 0.5);   // (the worth rungs: they look on for a small risk, and the ladder takes the first plan that it meets)
      if (best === had) break;
    }
    // Finish: the total count. A plan from this step only replaces the best one when it has more total combos (or as many and more first-batch combos).
    if (best && worthMost - best.worth >= WORTH_LEFT && spec.total && room() && statesLeft >= 250000) await attempt(['--total-combos=max', `--first-combos=${Math.max(1, reachedFirst)}+`], 0.6);   // review 70 round 2: the total step keeps the first batch that the climb reached (a first batch of 2 for 1 more total combo was the live finding on arena u1)
    // Review 70 round 2, M1: the step above keeps the first batch, so it can have fewer total combos than a plain total step. A plan with a total floor
    // (min_total_combos) that is still below its floor gets one more total step without the first-batch floor; the better plan stays.
    if (best && planFloor && best.combos < planFloor && spec.total && room() && statesLeft >= 100000) await attempt(['--total-combos=max'], 1, true);
    // Review 70 round 2, M1: the step above keeps the first batch, so it can have fewer total combos than a plain total step. A plan with a total floor
    // (min_total_combos) that is still below its floor gets one more total step without the first-batch floor; the better plan stays.
    if (best && planFloor && best.combos < planFloor && spec.total && room() && statesLeft >= 100000) await attempt(['--total-combos=max'], 1, true);
  } finally {
    console.log = realLog; process.argv = realArgv; fsMod.readFileSync = realRead;
  }
  const result = best ?? last;
  if (!best && last.error) throw last.error;   // an error of the solver itself (bad option, unreadable board) ends as it would without the policy: [TOS] ERROR=, exit 1
  if (best && planFloor && best.combos < planFloor) realLog(`[TOS] POLICY result is below the plan floor ${planFloor} total combos: combos=${best.combos} (the floor is not lowered; the caller decides)`);
  if (best) realLog(`[TOS] POLICY chosen step ${best.step} of ${count} target=${best.shown} first=${best.first} combos=${best.combos} moves=${best.moves} work=${totalStates - statesLeft} of ${totalStates} states`);
  else realLog('[TOS] POLICY no step produced a plan; the output of the last step follows as it would without the policy');
  const lines = result.text.split('\n').filter(l => !/^\[TOS\] (?:SEARCH_WORK |KEEP_CHOICE=|MOST_CHOICE=)/.test(l));
  if (rest.includes('--work-log')) lines.splice(lines.findIndex(l => /^\[TOS\] PATH=/.test(l)) + 1, 0, `[TOS] SEARCH_WORK states=${totalStates - statesLeft} of ${totalStates}`);
  realLog(lines.join('\n'));
  process.exitCode = result.exitCode !== undefined ? result.exitCode : realExit;
}

async function main() {
  process.argv = process.argv.map(a => (a === '--one-touch=yes' ? '--one-touch' : a));   // issue #170: a stage plan and turn.py write a value behind each option
  const args = process.argv.slice(2);
  if (args.some(a => /^--shape(?!-groups=)/i.test(a))) return require('./shape-mode').run(args, { solve: mainSolve, readBoard: readBoardFromFile, cellLabel, logBoard, started: STARTED });   // work order 163 (issue #129): --shape-cells, its own list of accepted options, dry only
  // Work order 88: a touch route or probe (phone/touch-mode.js) runs the ordinary solve (solveDispatch) with its own route limit and adds the padding walk inside it.
  // Work order 131 (issue #5): --convert start:10 --convert-link usb (the forced team P2, with its bonus and its badges) is planned by phone/convert-start.js on a typed board, dry only, with its own list of
  // accepted options. Without the link --convert=start:N is an option of the ordinary solve (work order 173, phone/turn-runes.js). The ordinary --convert TYPE:N (a fixed colour) runs as before.
  const convertStart = require('./convert-start');
  if (convertStart.requested(args)) { convertStart.run(args, { readBoard: readBoardFromFile, cellLabel, logBoard }); return; }
  if (args.some(a => a === '--touch-route' || a === '--touch-two-phase' || a === '--touch-probe' || a.startsWith('--touch-probe='))) return require('./touch-mode').runTouch(args, solveDispatch);
  return solveDispatch(args);
}

async function solveDispatch(args) {
  if (args.some(a => /^--(?:l-groups|shape-groups|squares|colour-runes)=/.test(a)) && args.some(a => a.startsWith('--combo-policy'))) throw Error('A mechanic target (--l-groups, --shape-groups, --squares, --colour-runes) has no combo policy (work order 75)');
  if (!args.some(a => a.startsWith('--puzzle')) && args.some(a => a.startsWith('--combo-policy'))) return runComboPolicy(args);   // a puzzle search has its own --combo-policy (puzzle-mode.js)
  return mainSolve();
}

async function mainSolve() {
  const args = process.argv.slice(2);
  // --cell-rgb is an offline inspection add-on: it needs the offline frame mode in full, and is
  // rejected before any device access or subprocess otherwise (it must never reach ADB).
  // Any spelling counts (--cell-rgb=true, --cell_rgb, --CELL-RGB, repeated): only the exact, single flag
  // together with the three offline flags is accepted; everything else is rejected up front.
  const cellRgbArgs = args.filter(a => /^--cell[-_]?rgb/i.test(a));
  if (cellRgbArgs.length && (cellRgbArgs.length !== 1 || cellRgbArgs[0] !== '--cell-rgb' ||
      !['--turn-frame', '--dry', '--inspect-cells'].every(f => args.includes(f)))) {
    throw Error('Use --cell-rgb only with --turn-frame --dry --inspect-cells');
  }
  const loud = args.find(a => /^--[^=]*[A-Z]/.test(a));   // issue #195, L7: nobody read such a rule (--SHAPE-GROUPS=T,1), and an ordinary path came without a word
  if (loud) throw Error(`${loud}: no option has this name, all of them have small letters only`);
  let turnCells;
  const spinFrame = args.includes('--spin-frame');
  if (args.some(s => s.startsWith('--turn-frame') || s.startsWith('--spin-frame'))) {
    // This mode has no capture fallback, manual overrides, prompts or live options.
    if (!args.includes('--dry') || !args.includes(spinFrame ? '--spin-frame' : '--turn-frame') || !args.every(s =>
      (spinFrame ? ['--dry', '--spin-frame', '--raw-board-log', '--no-final', '--work-log', '--outline-ignored', '--enhanced-only', '--one-touch'] :
        ['--dry', '--turn-frame', '--raw-board-log', '--inspect-cells', '--cell-rgb', '--work-log', '--outline-ignored', '--one-touch']).includes(s) ||
      (spinFrame && /^--(?:(?:start|end)=[0-5],[0-4]|shock-bases=[wfgldh](?:,[wfgldh])*)$/.test(s)) ||
      // Work order 44 (turn.py, from marks.py): pinned start/end of a GO/END shield, plain-colour override of the cells
      // under a known mark (GO, END, skull, no-entry sign, lock glow), blocked colour, soft-avoided colour.
      // Work order 52: --mark-cells also works with --spin-frame (an enhanced rune read as Water^ that turn.py or spin_one.py confirmed).
      (!spinFrame && /^--(?:start|end)=[0-5],[0-4]$/.test(s)) ||
      (/^--mark-cells=[0-5],[0-4]:[wfgldh](?:#[1-3]?|@)?(?:\+[0-5],[0-4]:[wfgldh](?:#[1-3]?|@)?){0,29}$/.test(s)) ||
      /^--shield-rule=(?:clear_all|keep_one|clear_none|keep:[1-9])$/.test(s) ||   // work order 74: what the wave wants done with the glass-shield (加護) runes
      /^--(?:l-groups|squares|colour-runes)=[a-z0-9,]+$/.test(s) || /^--shape-groups=[T+],[1-3](?:,[wfgldh])?$/.test(s) ||   // work orders 75 and 177 (phone/mech-mode.js)
      /^--(?:beam|max-path|first-combos|first-runes|first-attr-combos|first-wave-no|first-wave-have|first-wave-have-enhanced|clear-all|no-solvable|avoid-clear|avoid-clear-penalty|max-moves|route-room|search-states|search-ms|total-combos|combo-policy|min-total-combos)=[a-z0-9+,]+$/.test(s) ||
      /^--2-match=(?:[wfgldh]|water|fire|wood|light|dark|heart)(?:,(?:[wfgldh]|water|fire|wood|light|dark|heart)){0,5}$/.test(s) || /^--2-match-when=(?:all|first|later)$/.test(s) ||   // work order 168: 2消, the colours that the team clears in twos, and in which batch
      /^--keep=(?:[wfgldh]|water|fire|wood|light|dark|heart)(?:,(?:[wfgldh]|water|fire|wood|light|dark|heart)){0,5}$/.test(s) || /^--fall-chances=\d{1,3}(?:,\d{1,3}){5}$/.test(s) ||   // work order 170: the types that clear in no batch of the move, and how often each type falls in
      /^--prefer=(?:[wfgldh]|water|fire|wood|light|dark|heart)(?:,(?:[wfgldh]|water|fire|wood|light|dark|heart)){0,5}$/.test(s) || /^--prefer-when=(?:all|first)$/.test(s) || /^--worth-rungs=(?:off|only)$/.test(s) ||   // work order 170: the types of which many runes should clear (a wish), and what a step of the policy does with the worth rungs
      /^--(?:type-runes=[wfgldh],\d{1,2}(?:,first)?|equal-groups=[wfgldh](?:,[wfgldh]){1,5}|most-combos=\d{1,2}(?:,first)?)$/.test(s) ||   // work order 179 (phone/shield-demands.js)
      // Work order 61: cells where a touch ends the move (shot rows), enhanced runes that the plan or the operator marked.
      /^--convert=start:[1-9][0-9]?$/.test(s) || /^--no-turn-cell=[0-5],[0-4](?:\+[0-5],[0-4]){0,29}$/.test(s) ||   // work order 173 (phone/turn-runes.js)
      /^--stop-rows=[0-4](?:,[0-4]){0,4}$/.test(s) || /^--(?:(?:stop|enhanced|no-end)-cell|lit-cells)=[0-5],[0-4](?:\+[0-5],[0-4]){0,29}$/.test(s) || /^--dissolve-later=[0-5],[0-4](?:\+[0-5],[0-4]){0,5}$/.test(s) || s === '--ladder')) {
      throw Error('Use --turn-frame only with --dry and ordinary solver targets');
    }
    const buf = fs.readFileSync(0);
    if (buf.length !== 1080 * 2340 * 4) throw Error('Incomplete turn frame');
    // Only a frame with no detected puzzle edges is eligible for ordinary play.
    const { detectOutline, detectBrackets } = require('./puzzle-outline');
    const outlineIgnored = args.includes('--outline-ignored');
    // Issue #184: the locked runes that the caller names (turn.mark_info: their cells in --mark-cells, their colours in --avoid-clear): their glow on the wood is no border.
    // Issue #207: nor is the light of the slime of the sticky runes, on the cells that the tools name in --lit-cells (turn.lit_flag). Nothing else reads that option.
    const lockedTypes = parseRuneTypeList('--avoid-clear').map(t => TYPE_LETTERS[t]);
    const locked = (argValue('--mark-cells') ?? '').split('+').filter(part => lockedTypes.includes(part.slice(4))).concat((argValue('--lit-cells') ?? '').split('+').filter(Boolean)).map(part => Number(part[0]) + 6 * Number(part[2]));
    try {
      const pixelAt = (x, y) => {
        const i = (1080 * y + x) * 4;
        return [buf[i], buf[i + 1], buf[i + 2]];
      };
      // Work order 77: yellow position brackets (符石轉光) are information only and no outline (puzzle-outline.js).
      const brackets = detectBrackets(pixelAt);
      if (brackets.size) console.log('[TOS] POSITION_CELLS=' + [...brackets].sort((a, b) => a - b).map(i => `${i % 6},${Math.floor(i / 6)}`).join(' ') + ' (yellow position brackets: information only, the runes inside play as their colour; the wave rule is a plan note)');
      const outline = detectOutline(pixelAt, { allowMissing: true, brackets, locked });
      if (outline !== null) {
        // Work order 90: --outline-ignored (turn.py / special_cells.py, only when the team profile has phone evidence that the team ignores
        // the shape rule of this wave) does not stop: the cells are read below by the same reader and every cell must pass its own check.
        if (!outlineIgnored) {
          console.log(`[TOS] ABORT=puzzle_outline cells=${outline.join(',')}`);
          return;
        }
        // Issue #132: a gold border that only weak edges close is read, but the decision of the profile keeps its word of before: only a border without a gap is `complete` for it.
        console.log(outline.gaps ? `[TOS] OUTLINE_SEEN=uncertain: ${outline.gaps} weak edge(s) of the gold border cells=${outline.join(',')}` : `[TOS] OUTLINE_SEEN=complete cells=${outline.join(',')}`);
      }
    } catch (e) {
      if (!outlineIgnored) {
        console.log(`[TOS] ABORT=puzzle_outline_uncertain: ${e.message}`);
        return;
      }
      console.log(`[TOS] OUTLINE_SEEN=uncertain: ${e.message}`);
    }
    turnCells = readBoardFromScreen(true, {buf, w:1080, h:2340, off:0});
    for (const line of badgeLines(turnCells)) console.log(line);   // work order 85: before every ABORT or answer of this mode, so a caller reads the kind
    // Only with --inspect-cells --cell-rgb (freeze_live): the label and mean colour of every cell,
    // so a caller can judge an enhanced rune that a single frame reads as an electric candidate.
    const logCellRgb = () => {
      if (!args.includes('--inspect-cells') || !args.includes('--cell-rgb')) return;
      console.log('[TOS] CELL_RGB=' + turnCells.flat().map(k => `${cellLabel(k)}:${(k.rgb || []).map(Math.round).join('.')}:${cellUnknown(k) ? 1 : 0}`).join(','));
    };
    // Work order 116: fog, 淨化印記 or a dark board stops here, before --mark-cells, so that no caller can put a colour on such a cell.
    const stop = stopKindReport(turnCells);
    if (stop) {
      stop.lines.forEach(line => console.log(line));
      logCellRgb();
      console.log(`[TOS] ABORT=unknown-or-special ${stop.first}`);
      return;
    }
    // --mark-cells=x,y:c+x,y:c : turn.py found a known mark (marks.py) on these cells and read the rune colour under
    // it itself; the reader's own label there (Water^, Fire#, Wood+ ...) is a misreading of the mark.
    const markArg = args.find(s => s.startsWith('--mark-cells='));
    if (markArg) {
      const placed = [];
      for (const part of markArg.slice('--mark-cells='.length).split('+')) {
        const [pos, letterPart] = part.split(':');
        const [mx, my] = pos.split(',').map(Number);
        // Work order 73: `w#` / `w#2` = a frozen rune (turn.py: kind frozen, state_kinds.py) of that base colour and optional level.
        const frozenMark = /^([wfgldh])#([123])?$/.exec(letterPart);
        // Work order 74: `d@` = a glass-shield (加護) rune of that base colour (turn.py: kind blessed, state_kinds.py, and the user's answer).
        const shieldMark = /^([wfgldh])@$/.exec(letterPart);
        const letter = frozenMark ? frozenMark[1] : shieldMark ? shieldMark[1] : letterPart;
        turnCells[my][mx] = { type: TYPE_LETTERS.indexOf(letter), marked: true, thorn: false, electric: false, iced: false, shield: !!shieldMark, shieldMarked: !!shieldMark, frozen: !!frozenMark, frozenMarked: !!frozenMark, frozenLevel: frozenMark && frozenMark[2] ? Number(frozenMark[2]) : null, flags: 0, dist: 0, rgb: null, darkPct: null };
        placed.push(`${mx},${my}:${letterPart}`);
      }
      console.log('[TOS] MARK_CELLS=' + placed.join(' ') + ' (reader label replaced by the plain colour that marks.py read under a known mark)');
    }
    for (const [y, row] of turnCells.entries()) for (const [x, c] of row.entries()) {
      if (!c.frozenMarked && !c.shieldMarked && (cellUnknown(c) || !TYPE_NAMES.includes(cellLabel(c)))) {   // work order 73: a frozen mark of turn.py is the one label with a `#`; work order 74: a shield mark has `+`
        logCellRgb();
        console.log(`[TOS] ABORT=unknown-or-special ${x},${y}:${cellLabel(c)}`);
        return;
      }
    }
    if (args.includes('--inspect-cells')) {
      console.log('[TOS] ORDINARY_CELLS=' + turnCells.flat().map(cell => cellLabel(cell)).join(','));
      return; // Post-release inspection has no route, solver, or device I/O.
    }
  } else if (args.includes('--inspect-cells')) {
    throw Error('Use --inspect-cells only with --turn-frame --dry');
  }
  if (args.some(s => s.startsWith('--puzzle'))) {
    return require('./puzzle-mode').runPuzzle(process.argv.slice(2), {
      // Work order 131 (issue #4): the typed board of a shape with start and end cells (--board FILE --start c,r --end c,r). Plain runes only: a token with a suffix is refused.
      board(file) {
        return readBoardFromFile(file).flat().map((c, k) => {
          if (cellLabel(c) !== TYPE_NAMES[c.type] || (c.flags ?? 0) !== 0 || c.thorn || c.enhanced || c.eyeBadge) throw Error(`Uncertain or modified puzzle cell ${k % 6},${Math.floor(k / 6)} in the typed board (plain runes only; no touch)`);
          return c.type;
        });
      },
      capture() {
        const activity = execSync('adb shell dumpsys activity activities', { encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
        if (!activity.split('\n').some(line => /(?:mResumedActivity|topResumedActivity).*com\.madhead\.tos\.zh\//.test(line))) {
          throw Error('Tower of Saviors is not the resumed activity (no touch)');
        }
        return captureRaw();
      },
      types(img) {
        const hurricane = detectHurricaneColumns(img);
        return Array.from({ length: 30 }, (_, k) => {
          const c = classifyBoardCell(img, k % 6, Math.floor(k / 6), 2, false, hurricane);
          if (cellUnknown(c) || fogLook(img, COLS[k % 6], ROWS[Math.floor(k / 6)]) || hasPurifyMark(img, COLS[k % 6], ROWS[Math.floor(k / 6)]) || ['go','electric','iced','frozen','thorn','shield','curse','briar','hurricane','noSolvable','edgeNoClear'].some(key => c[key])) {
            throw Error(`Uncertain or modified puzzle cell ${k % 6},${Math.floor(k / 6)} (no touch)`);
          }
          return c.type;
        });
      },
    });
  }
  const dry = process.argv.includes('--dry');
  const checkOnly = process.argv.includes('--check');
  const afterSpinKill = process.argv.includes('--after-spin-kill');
  const screenshotAfterSpin = process.argv.includes('--screenshot-after-spin');
  // --after-spin-kill precedes --check in the legacy path. A check flag must not enable a drag.
  if (!dry && (!checkOnly || afterSpinKill) && !args.includes('--legacy-live')) {
    throw Error('Direct live input is deprecated. Use spin.sh or turn.py. Manual use requires --legacy-live.');
  }
  if (args.includes('--legacy-live')) {
    if (dry || checkOnly) throw Error('Do not combine --legacy-live with --dry or --check.');
    bindManualDevice();
  }
  const boardFile = argValue('--board');
  let rounds = Math.max(1, Math.floor(Number(argValue('--rounds') ?? 1) || 1));
  if ((dry || checkOnly || boardFile) && rounds > 1) {
    console.log('[TOS] ROUNDS_FORCED=1 (--rounds only applies to live spin mode)');
    rounds = 1;
  }

  for (let round = 1; round <= rounds; round++) {
    if (rounds > 1) console.log(`[TOS] ROUND=${round}/${rounds}`);

    const cells = turnCells ?? (boardFile ? readBoardFromFile(boardFile)
      : await waitForStableBoard(30000, !!argValue('--shock-bases')));
    // Work order 116: a live board with fog or 淨化印記 settles (the names do not flicker), is printed and stops; --check ends here too.
    const liveStop = turnCells || boardFile ? null : stopKindReport(cells);
    if (liveStop) {
      logBoard('BOARD — DETECTED', cells.map(row => row.map(cellLabel)), 'BOARD_ROW');
      liveStop.lines.forEach(line => console.log(line));
      console.log(`[TOS] ABORT=unknown-or-special ${liveStop.first}`);
      return;
    }

    // --shock-bases override: bright shocks (esp. Light) defeat pixel base
    // detection. Supply the base elements for the detected electric
    // cells (row-major order): one letter applies to all, or a comma list
    // maps in order. e.g. --shock-bases l  or  --shock-bases w,l,d
    const shockArg = argValue('--shock-bases');
    if (shockArg) {
      const elecCells = [];
      cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.electric) elecCells.push(c); }));
      const bases = shockArg.split(',').map(s => s.trim().toLowerCase());
      elecCells.forEach((c, i) => {
        const tok = bases.length === 1 ? bases[0] : bases[i];
        const t = tok !== undefined && (/^[0-5]$/.test(tok) ? Number(tok) : TYPE_LETTERS.indexOf(tok));
        if (t === -1 || t === undefined || t === false) throw new Error(`--shock-bases: bad/missing element for shock #${i + 1} (need ${elecCells.length} value(s))`);
        c.type = t; c.dist = 0; c.unknownBase = false;
      });
      console.log(`[TOS] SHOCK_BASES_OVERRIDE=${elecCells.length} cell(s) set to [${bases.join(',')}]`);
    }

    // sealedCols computed BEFORE display (moved 2026-07-12):
    // inferSealedColumns only needs the >=3-per-column threshold from
    // UNAFFECTED cells to reach the right answer even when another overlay
    // (briar/fire-hazard) has wiped a few cells' own thorn flag — same
    // ambiguity as fire+thorn, now recurring for briar+thorn. Once
    // sealedCols is known (inferred OR forced via --sealed), it is COLUMN-
    // INDEX ground truth — the solver's own sealedColumns enforcement
    // already uses column membership, not the per-cell c.thorn flag, so
    // decorating c.thorn=true for every cell in a sealed column is not a
    // guess, it's restoring an already-true fact for DISPLAY that a cell's
    // own darkening overlay had incidentally overwritten. This is a
    // ONE-DIRECTION decoration (only ever sets thorn TRUE, never false) so
    // it cannot introduce a NEW wrong inference — inferSealedColumns already
    // ran using the pre-decoration values above.
    const sealedArg = argValue('--sealed');
    const sealedCols = sealedArg === 'none' ? []
      : sealedArg ? sealedArg.split(',').map(Number)
      : inferSealedColumns(cells);
    console.log('[TOS] SEALED_COLS=' + JSON.stringify(sealedCols) + (sealedArg ? ' (forced)' : ' (inferred from thorn overlay)'));
    if (sealedCols.length) {
      cells.forEach(row => sealedCols.forEach(gx => { row[gx].thorn = true; }));
    }

    // --briar-base x,y=t (repeatable): correct one briar cell's base element
    // when the known Dark/Heart briar+thorn ambiguity picks wrong —
    // applied BEFORE the board display and board build so both see the
    // corrected type.
    for (let i = 0; i < process.argv.length; i++) {
      if (process.argv[i] !== '--briar-base' && !process.argv[i].startsWith('--briar-base=')) continue;
      const raw = process.argv[i].startsWith('--briar-base=') ? process.argv[i].slice(13) : process.argv[i + 1];
      const m = /^(\d),(\d)=([a-z0-5])$/i.exec(raw ?? '');
      if (!m) throw new Error(`--briar-base: expected col,row=type (e.g. 0,4=d), got "${raw}"`);
      const bx = Number(m[1]), by = Number(m[2]);
      const tok = m[3].toLowerCase();
      const t = /^[0-5]$/.test(tok) ? Number(tok) : TYPE_LETTERS.indexOf(tok);
      if (t === -1 || bx > 5 || by > 4) throw new Error(`--briar-base: bad cell/type in "${raw}"`);
      if (!cells[by][bx].briar) throw new Error(`--briar-base: (${bx},${by}) is not a detected briar cell`);
      console.log(`[TOS] BRIAR_BASE_OVERRIDE=(${bx},${by}) ${TYPE_NAMES[cells[by][bx].type]} -> ${TYPE_NAMES[t]}`);
      cells[by][bx].type = t;
      cells[by][bx].dist = 0;
      delete cells[by][bx].briarAmbiguous;
    }

    // --cell x,y=t (repeatable): declare a cell's TRUE rune type when it
    // differs from what's on screen — the "fake turn" boss mechanic
    // (2026-07-12, User-stated): an enemy disguises some runes as another
    // element (surface shows Water, the rune is really Wood); matching uses
    // the TRUE type, so a fake-Water in a Water run breaks that run in the
    // real game. The disguise is per-RUNE and rendered pixel-identically to
    // a real rune of the surface type, so recognition CANNOT detect it —
    // the User supplies the truth per cell, and since board values travel
    // through swaps in simulation, the corrected type follows the rune
    // wherever the drag moves it (no extra machinery needed). Works on any
    // cell (unlike --briar-base, which validates briar-ness); markers
    // (shield/curse/briar/etc.) are preserved — only the element changes.
    for (let i = 0; i < process.argv.length; i++) {
      if (process.argv[i] !== '--cell' && !process.argv[i].startsWith('--cell=')) continue;
      const raw = process.argv[i].startsWith('--cell=') ? process.argv[i].slice(7) : process.argv[i + 1];
      const m = /^(\d),(\d)=([a-z0-5])$/i.exec(raw ?? '');
      if (!m) throw new Error(`--cell: expected col,row=type (e.g. 2,3=g), got "${raw}"`);
      const bx = Number(m[1]), by = Number(m[2]);
      const tok = m[3].toLowerCase();
      const t = /^[0-5]$/.test(tok) ? Number(tok) : TYPE_LETTERS.indexOf(tok);
      if (t === -1 || bx > 5 || by > 4) throw new Error(`--cell: bad cell/type in "${raw}"`);
      if (cells[by][bx].frozen || cells[by][bx].hurricane) {
        console.log(`[TOS] CELL_OVERRIDE_NOOP=(${bx},${by}) is frozen/hurricane — its element is irrelevant to the solver (never matches); override ignored`);
        continue;
      }
      console.log(`[TOS] CELL_OVERRIDE=(${bx},${by}) ${TYPE_NAMES[cells[by][bx].type]} -> ${TYPE_NAMES[t]} (true type; on-screen appearance differs)`);
      cells[by][bx].type = t;
      cells[by][bx].dist = 0;
    }

    // --shield-cell x,y (repeatable): manually mark a cell SHIELDED when
    // recognition can't see it — the shield watermark is fully covered by
    // the fire-hazard overlay (measured 2026-07-12: a shielded and an
    // unshielded hazard cell were indistinguishable in every probed metric),
    // so shield-under-hazard is User-supplied.
    for (let i = 0; i < process.argv.length; i++) {
      if (process.argv[i] !== '--shield-cell' && !process.argv[i].startsWith('--shield-cell=')) continue;
      const raw = process.argv[i].startsWith('--shield-cell=') ? process.argv[i].slice(14) : process.argv[i + 1];
      const m = /^(\d),(\d)$/.exec(raw ?? '');
      if (!m) throw new Error(`--shield-cell: expected col,row (e.g. 5,0), got "${raw}"`);
      const bx = Number(m[1]), by = Number(m[2]);
      if (bx > 5 || by > 4) throw new Error(`--shield-cell: bad cell in "${raw}"`);
      console.log(`[TOS] SHIELD_CELL_OVERRIDE=(${bx},${by}) marked shielded (recognition can't see shield under an overlay)`);
      cells[by][bx].shield = true;
    }

    // --ignore-shield (2026-07-12, User-requested): drop the shield floor
    // constraint entirely — shielded runes become NORMAL runes of their base
    // element (may all dissolve freely). Implemented by clearing the flag
    // BEFORE any consumer runs: the board then encodes them as plain types
    // (no SHIELD_BASE), so BoardSimulator's shieldTotal stays 0, the floor
    // gate never fires, clear-all feasibility counts them as ordinary
    // dissolvable runes, and the display drops the `+` marker (the
    // SHIELD_IGNORED log records what was un-flagged).
    if (process.argv.includes('--ignore-shield')) {
      const dropped = [];
      cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.shield) { c.shield = false; dropped.push(`${gx},${gy}`); } }));
      if (dropped.length) console.log(`[TOS] SHIELD_IGNORED=${dropped.join(' ')} treated as normal runes (--ignore-shield: floor constraint OFF, all may dissolve)`);
    }

    // Work order 61: cells where a touch ENDS the move (an enemy shot row, a sticky rune) and enhanced runes that recognition cannot
    // see. --stop-rows 0,4 marks every cell of those rows, --stop-cell x,y single cells (repeatable); --enhanced-cell x,y marks an
    // enhanced rune (the reader marks enhanced Water, Fire, Light, Dark and Heart by itself, enhanced Wood never).
    const stopRowsArg = argValue('--stop-rows');
    if (stopRowsArg !== null) {
      const rowsList = String(stopRowsArg).split(',').map(s => Number(s.trim()));
      if (!rowsList.length || !rowsList.every(r => Number.isInteger(r) && r >= 0 && r <= 4)) throw new Error(`--stop-rows must be row numbers 0-4, comma separated (got "${stopRowsArg}")`);
      for (const r of rowsList) for (let gx = 0; gx < 6; gx++) cells[r][gx].flags = (cells[r][gx].flags ?? 0) | CELL_FLAGS.TOUCH_ENDS;
    }
    // A value may hold several cells joined by + (spin.sh allows each option once): --enhanced-cell=0,2+1,2+2,2
    const cellListArg = flag => process.argv.flatMap((a, i) => {
      const v = a === flag ? process.argv[i + 1] : (a.startsWith(flag + '=') ? a.slice(flag.length + 1) : null);
      return v == null ? [] : String(v).split('+').map(s => parseCellStr(flag, s));
    });
    for (const p of cellListArg('--stop-cell')) cells[p.y][p.x].flags = (cells[p.y][p.x].flags ?? 0) | CELL_FLAGS.TOUCH_ENDS;
    // Work order 105 (issue #73): --no-end-cell x,y: the route may not END on this cell (the solver's avoidEndCells, as for a briar cell; see avoidEndCells below). With --stop-cell on
    // the same cell (a shocked rune) the cell is never entered: the end is the only way to enter a stop cell, and an entry is what swaps (moves) the rune. Default off.
    const noEndCells = [];
    for (const p of cellListArg('--no-end-cell')) if (!noEndCells.some(q => q.x === p.x && q.y === p.y)) noEndCells.push(p);
    if (noEndCells.length) console.log('[TOS] NO_END_CELLS=' + noEndCells.map(p => `${p.x},${p.y}`).join(' ') + ' (the route may not END on one of these cells; with --stop-cell on the same cell it is never entered, so its rune is never touched or moved)');
    // Work order 88: --touch-route / --touch-probe (phone/touch-route.js, phone/touch-mode.js). --animated c,r+c,r: an animated cell that the route must never enter
    // (the same as --stop-cell for the solver, and the route may not even end on it, see avoidEndCells below).
    const touchSpec = process.argv.some(a => a.startsWith('--touch-')) ? require('./touch-route').parseTouchArgs(process.argv.slice(2)) : null;
    if (touchSpec) for (const p of touchSpec.animated) cells[p.y][p.x].flags = (cells[p.y][p.x].flags ?? 0) | CELL_FLAGS.TOUCH_ENDS;
    // Work order 86: --dissolve-later x,y: the rune of this cell must dissolve in batch 2 or later. The route never enters it (a touch on a
    // shocked rune ends the move), so the cell is neither picked up nor swapped; the rune dissolves normally.
    const dissolveLaterCells = [];
    for (const p of cellListArg('--dissolve-later')) {
      if (dissolveLaterCells.some(q => q.x === p.x && q.y === p.y)) continue;
      dissolveLaterCells.push(p);
      cells[p.y][p.x].flags = (cells[p.y][p.x].flags ?? 0) | CELL_FLAGS.NO_PICKUP | CELL_FLAGS.NO_SWAP;
    }
    if (dissolveLaterCells.length) console.log('[TOS] DISSOLVE_LATER_CELLS=' + dissolveLaterCells.map(p => `${p.x},${p.y}`).join(' ') + ' (the rune of each cell must dissolve in batch 2 or later; the route never enters it)');
    if (process.argv.includes('--enhanced-only')) for (const c of cells.flat()) c.enhanced = false;   // work order 179: the caller has read the enhanced runes himself (shield_counts.bright), and only the cells that he names are
    for (const p of cellListArg('--enhanced-cell')) cells[p.y][p.x].enhanced = true;
    const touchEndsCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (((c.flags ?? 0) & CELL_FLAGS.TOUCH_ENDS) !== 0) touchEndsCells.push(`${gx},${gy}`); }));
    if (touchEndsCells.length) {
      // Work order 105: a cell that is also a --no-end-cell cell is never entered at all; the text says what the code does
      const neverEntered = touchEndsCells.filter(c => noEndCells.some(p => `${p.x},${p.y}` === c));
      console.log('[TOS] TOUCH_ENDS_CELLS=' + touchEndsCells.join(' ') + (neverEntered.length === touchEndsCells.length
        ? ' (a touch ends the move there: with --no-end-cell the route never enters one: no start, no pass-through, no end, the rune is never moved)'
        : ' (a touch ends the move there: the route may END on one (the swap counts) and never passes through or starts on one' + (neverEntered.length ? `; never entered: ${neverEntered.join(' ')} (--no-end-cell)` : '') + ')'));
    }

    const unknowns = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => {
      if (cellUnknown(c)) unknowns.push(`(${gx},${gy})d=${distStr(c)}rgb=(${c.rgb})dark=${Math.round(c.darkPct * 100)}%`);
    }));
    logBoard('BOARD — DETECTED', cells.map(row => row.map(cellLabel)), 'BOARD_ROW');
    if (!turnCells) for (const line of badgeLines(cells)) console.log(line);   // work order 85: --check and the live modes name the eye-badge cells too (the frame modes printed them above)
    // Work order 75: first-batch shape and colour-count targets of the enemy mechanics (L shield, 靈罩 squares, 氣 aura colour); dry only, own module.
    if (process.argv.some(a => /^--(?:l-groups|shape-groups|squares|colour-runes)=/.test(a))) return require('./mech-mode').run(process.argv.slice(2), cells, { cellLabel, logBoard, started: STARTED });
    // Work order 88: the probe of the touch gain (one column, exactly N touches); the route planner itself works after the solve (see touchPlan below).
    if (touchSpec && touchSpec.mode === 'probe') return require('./touch-mode').probe(touchSpec, cells, { cellLabel, logBoard, CELL_FLAGS, noEndCells });

    if (afterSpinKill) {
      // Deliberately ignores every other flag/solver: this is just a probe
      // for "does the game/board come back cleanly," not a real spin — move
      // ONE cell into any free neighbor, hold, screenshot, kill, restart
      // (see executeTouchPathAndKill). Avoids electric/hurricane cells since
      // touching those can end a drag early or is hard-blocked outright.
      let from = null, to = null;
      outer:
      for (let gy = 0; gy < 5; gy++) {
        for (let gx = 0; gx < 6; gx++) {
          if (cells[gy][gx].hurricane || cells[gy][gx].electric) continue;
          const neighbors = [[gx + 1, gy], [gx, gy + 1], [gx - 1, gy], [gx, gy - 1]]
            .filter(([nx, ny]) => nx >= 0 && nx < 6 && ny >= 0 && ny < 5);
          for (const [nx, ny] of neighbors) {
            if (cells[ny][nx].hurricane || cells[ny][nx].electric) continue;
            from = { x: gx, y: gy }; to = { x: nx, y: ny };
            break outer;
          }
        }
      }
      if (!from) { console.log('[TOS] ABORT=after-spin-kill no movable cell found (no touch sent)'); return; }
      console.log(`[TOS] AFTER_SPIN_KILL_MOVE=${from.x},${from.y} -> ${to.x},${to.y}`);
      if (dry) { console.log('[TOS] DRY_RUN=1 (no touch sent)'); return; }
      const stepsPerCell = Number(argValue('--steps-per-cell') ?? STEPS_PER_CELL);
      const moveMsArg = argValue('--move-ms');
      const stepMs = moveMsArg != null ? Number(moveMsArg) / stepsPerCell : Number(argValue('--step-ms') ?? STEP_MS);
      const screenPath = gridPathToScreenPath([from, to], stepsPerCell);
      const { dragMs, taps } = await executeTouchPathAndKill(screenPath, stepMs);
      console.log(`[TOS] SPIN=held-then-killed points=${screenPath.length} moveMs=${(stepMs * stepsPerCell).toFixed(1)} holdMs=${Math.round(dragMs)} continueTaps=${taps}`);
      continue;
    }

    const elecList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.electric) elecList.push(`${gx},${gy}`); }));
    if (elecList.length) console.log('[TOS] ELECTRIC_CELLS=' + elecList.join(' ') + ' (row-major; --shock-bases maps in this order)');
    const goCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.go) goCells.push({ x: gx, y: gy }); }));
    if (goCells.length) console.log('[TOS] GO_CELLS=' + goCells.map(c => `${c.x},${c.y}`).join(' ') + ' (forced drag start unless --start/--drag-from overrides)');
    const hurricaneCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.hurricane) hurricaneCells.push(`${gx},${gy}`); }));
    if (hurricaneCells.length) console.log('[TOS] HURRICANE_CELLS=' + hurricaneCells.join(' ')
      + ' (hard blocked: cannot dissolve, pick up, enter, touch, or pass through)');
    const edgeNoClearCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.edgeNoClear) edgeNoClearCells.push(`${gx},${gy}`); }));
    // {x,y} form for the solver's hazardPositions option (fixed
    // 2026-07-10): matches form NORMALLY (not structurally excluded —
    // see the flagGrid comment below for why), and any board where a wave's
    // dissolve touches one of these positions is rejected as a candidate
    // final answer, in ALL cascade waves, not just the first.
    const hazardPositions = edgeNoClearCells.map(s => { const [x, y] = s.split(',').map(Number); return { x, y }; });
    if (edgeNoClearCells.length) console.log('[TOS] EDGE_NO_CLEAR_CELLS=' + edgeNoClearCells.join(' ') + ' (must never dissolve, any wave — enforced via solver hazardPositions)');
    // Curse cells (corrected — User live-corrected: the curse
    // effect travels WITH the dragged rune, NOT a fixed board position, so
    // it is NOT part of hazardPositions — encoded via CURSE_BASE in
    // board.fromArray below instead, same in-band-value family as shield.
    // This list is recognition-time only (where the badge was SEEN before
    // the drag) — used for the CURSE_CELLS diagnostic and the drag-execution
    // dwell heuristic, not for the solver's hazard mechanism.
    const curseCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.curse) curseCells.push(`${gx},${gy}`); }));
    if (curseCells.length) console.log('[TOS] CURSE_CELLS=' + curseCells.join(' ') + ' (must never dissolve, any wave — travels WITH the rune, enforced via solver CURSE_BASE board value, not position; User unsure if locked to one element in future battles)');
    const shieldCellsList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.shield) shieldCellsList.push(`${gx},${gy}`); }));
    // Work order 74 (user, 2026-12-12: the two pictures of a shield are ONE state, a glass shield (加護); it always dissolves when it is matched in
    // three): what the plan should do with such runes comes from the enemy skill of the wave, never from the state. --shield-rule:
    //   clear_all   every shielded rune dissolves in the FIRST batch;   keep_one / keep:N   shielded runes may dissolve, at least N remain after
    //   the whole drag;   clear_none   no shielded rune is in any group of any batch.
    // The rule is per RUNE (the shield travels with the rune): a shielded Dark and a plain Dark differ. Without --shield-rule the old floor stays
    // (every colour keeps >= 1 shielded rune); turn.py and spin_one.py never run without a decision when shields are on the board.
    const shieldRuleText = argValue('--shield-rule');
    let shieldRule = null;
    if (shieldRuleText !== null) {
      shieldRule = parseShieldRule(shieldRuleText);
      if (shieldRule === null) {
        console.log('[TOS] ABORT=shield-rule-invalid --shield-rule must be clear_all, keep_one, keep:N (1 to 9) or clear_none, got "' + shieldRuleText + '" (no touch sent)');
        return;
      }
    }
    const shieldRuleName = shieldRule === null ? 'floor' : shieldRule.mode === 'keep' ? (shieldRule.keep === 1 ? 'keep_one' : `keep:${shieldRule.keep}`) : shieldRule.mode;
    BoardSimulator.shieldRule = shieldRule;   // read by every BoardSimulator.resolve (and handed to the worker threads by parallel.js); null = the old floor
    const shieldRunes = cells.flat().filter(c => c.shield && !c.frozen && !c.hurricane && !c.curse).length;   // the runes that carry the shield value on the solver board
    if (shieldRule !== null) {
      if (shieldRule.mode === 'keep' && shieldRunes > 0 && shieldRule.keep > shieldRunes) {
        console.log(`[TOS] ABORT=shield-rule-keep-impossible keep ${shieldRule.keep} shielded runes, the board has ${shieldRunes} (no touch sent)`);
        return;
      }
      console.log(`[TOS] SHIELD_RULE=${shieldRuleName} (${{clear_all: 'every shielded rune dissolves in the first batch', clear_none: 'no shielded rune is in any group of any batch', keep: `shielded runes may dissolve, at least ${shieldRule.keep} remain after the drag`}[shieldRule.mode]}; ${shieldRunes} shielded rune(s) on the board)`);
    }
    if (shieldCellsList.length) console.log('[TOS] SHIELD_CELLS=' + shieldCellsList.join(' ') + (shieldRule === null
      ? ' (dissolves normally, travels with the rune; no --shield-rule: the old floor keeps >=1 shielded rune of each color after every wave)'
      : ' (a glass shield: dissolves normally when matched in three, travels with the rune; the rule is --shield-rule=' + shieldRuleName + ')'));
    // The rule as a check on a simulated result (one place, used by the escalation ladder and by the final gate).
    const shieldRuleOk = sim => shieldRule === null ? !sim.shieldViolated
      : shieldRule.mode === 'clear_all' ? sim.shieldFirstOk
      : shieldRule.mode === 'clear_none' ? sim.shieldCleared === 0
      : sim.shieldTotalAll === 0 || sim.shieldTotalAll - sim.shieldCleared >= shieldRule.keep;
    // Briar cells (2026-07-12, User-stated): POSITIONAL (stays with the cell,
    // unlike shield/curse) — touching/dragging through and dissolving are
    // both fine, the ONLY rule is the drag must not END on one of these
    // cells. Pure eligibility filter, threaded as DoraSolver/TargetPlanner
    // avoidEndCells (the inverse of the existing endCells/--end mechanism) —
    // does not need hazardPositions/CELL_FLAGS/board-value machinery at all.
    const avoidEndCellsDetected = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.briar) avoidEndCellsDetected.push({ x: gx, y: gy }); }));
    if (avoidEndCellsDetected.length) console.log('[TOS] BRIAR_CELLS=' + avoidEndCellsDetected.map(p => `${p.x},${p.y}`).join(' ') + ' (drag must not END here; touching/dragging through and dissolving are fine — enforced via solver avoidEndCells, unless --end overrides it below)');
    // Surface the known Dark/Heart briar+thorn sensor limit instead of
    // silently picking: distances this close mean the visual should be
    // trusted over the classifier — correct with --briar-base if wrong.
    cells.forEach((row, gy) => row.forEach((c, gx) => {
      if (c.briarAmbiguous) console.log(`[TOS] BRIAR_AMBIGUOUS=${gx},${gy} chose ${TYPE_NAMES[c.type]} (d=${c.briarAmbiguous.dist.toFixed(1)}) over ${TYPE_NAMES[c.briarAmbiguous.runnerType]} (d=${c.briarAmbiguous.runnerDist.toFixed(1)}) — verify visually; override with --briar-base ${gx},${gy}=${TYPE_LETTERS[c.briarAmbiguous.runnerType]} if wrong`);
    }));
    // {x,y} form for the drag-execution dwell logic below (User-reported live
    // 2026-07-10: a hazard cell's rune dissolved during an actual spin even
    // though the PLANNED path was verified safe — BoardSimulator never marks
    // a NO_DISSOLVE cell into any group. Touching/dragging THROUGH a hazard
    // cell is completely fine (User-clarified: unlike an electric shock cell,
    // where touching itself is forbidden); the risk is purely EXECUTION
    // FIDELITY — the held rune TRAILS the finger and can cut corners at
    // speed, so the ACTUAL swap sequence the device performs can
    // diverge from the verified-safe PLANNED sequence, landing a different
    // rune arrangement than intended near the hazard cell. Extra dwell at
    // turns near a hazard cell reduces that drift, the same way it already
    // does near an electric cell — the MECHANISM is identical (settle the
    // trailing rune before changing direction), only the REASON differs
    // (there: touching is forbidden; here: an off-plan swap risks an
    // accidental match).
    const hazardDwellCells = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.edgeNoClear || c.curse || c.noSolvable || c.hurricane) hazardDwellCells.push({ x: gx, y: gy }); }));
    const detectedNoSolvableTypes = [...new Set(cells.flat().filter(c => c.noSolvable).map(c => c.type))];
    let noSolvableTypes = [...new Set([...parseRuneTypeList('--no-solvable'), ...detectedNoSolvableTypes])];
    if (detectedNoSolvableTypes.length > 0) {
      console.log('[TOS] NO_SOLVABLE_MARKERS=' + detectedNoSolvableTypes.map(t => TYPE_NAMES[t]).join(',')
        + ' (detected from board no-symbol overlay)');
    }

    if (checkOnly) {
      const out = path.join(__dirname, 'check.html');
      writeCheckHtml(cells, sealedCols, out);
      console.log('[TOS] CHECK_HTML=' + out);
      if (unknowns.length) console.log('[TOS] UNKNOWN_CELLS=' + unknowns.join(';'));
      return;
    }

    if (unknowns.length) {
      console.log('[TOS] UNKNOWN_CELLS=' + unknowns.join(';'));
      const electricUnknown = cells.some(row => row.some(c => c.electric && c.dist > MAX_SIG_DIST));
      throw new Error(electricUnknown
        ? 'shock rune base unreadable (bright glow) — pass --shock-bases (e.g. --shock-bases l for all-Light, or w,l,d in row-major order of the ELECTRIC_CELLS above)'
        : 'unrecognized cells, refusing to spin — run --check or supply --board');
    }

    const board = new Board();
    // Frozen runes go onto the solver board as the per-rune FROZEN value: they
    // drag/swap/fall like any rune (ice travels with them) but never match.
    // Hurricane cells also use the non-element FROZEN sentinel because their
    // hidden base is unreadable and must not count toward any type totals;
    // positional flags below additionally make them completely immovable.
    // Shielded runes (User-confirmed live 2026-07-10: the shield travels WITH
    // the dragged rune, not the cell) are NOT frozen (bug found + fixed
    // 2026-07-10, — corrected from the original FROZEN modeling,
    // which the User confirmed was too strict: "the shielded rune can be
    // dissolve actually, but we can't dissolve all — if board has zero
    // shield rune, the card cannot attack"). Encoded as SHIELD_BASE + type
    // (a 7th-13th board value, same in-band-value trick as FROZEN so it
    // travels through drag swaps/gravity automatically) — matches and
    // dissolves completely normally; BoardSimulator.resolve()'s
    // shieldViolated flags the ONLY forbidden outcome: a color's shielded
    // count reaching zero. `cells[y][x].type`/label still show the real
    // element (Wood+) for display; only the SOLVER board substitutes the
    // shielded value.
    // Cursed runes (corrected — User live-corrected: "the curse
    // badge will follow the rune unlike fire-hazard mechanic") are the same
    // in-band-value family, own range CURSE_BASE + type (14th-19th board
    // value) so they're distinguishable from shielded runes. Matches and
    // dissolves completely normally; BoardSimulator.resolve()'s
    // curseViolated flags the ONLY forbidden outcome: THIS specific rune
    // actually dissolving, in any wave — unlike shield's per-color count
    // floor, curse is a hard per-instance "never".
    // Work order 61: enhanced identity. Only when --first-wave-have-enhanced is on (the plain board is encoded as before): an enhanced rune
    // is ENHANCED_BASE + type, a per-rune mark that travels with the rune. A rune that is also shielded or cursed is not modelled: refuse.
    const firstWaveHaveEnhancedTypes = parseRuneTypeList('--first-wave-have-enhanced');
    const enhancedOn = firstWaveHaveEnhancedTypes.length > 0;
    const enhancedCellList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.enhanced && !c.frozen && !c.hurricane) enhancedCellList.push({ x: gx, y: gy, c }); }));
    if (enhancedOn) {
      const mixed = enhancedCellList.filter(e => e.c.shield || e.c.curse);
      if (mixed.length > 0) {
        console.log('[TOS] ABORT=first-wave-have-enhanced-unsupported enhanced rune that is also shielded or cursed at ' + mixed.map(e => `${e.x},${e.y}`).join(' ') + ' is not modelled (no touch sent)');
        return;
      }
      console.log('[TOS] ENHANCED_CELLS=' + (enhancedCellList.map(e => `${e.x},${e.y}:${TYPE_NAMES[e.c.type]}`).join(' ') || 'none')
        + ' (enhanced runes play as their base colour; the mark travels with the rune; reader signatures cover Water, Fire, Light, Dark, Heart, other cells need --enhanced-cell)');
    }
    board.fromArray(cells.map(row => row.map(c =>
      (c.frozen || c.hurricane) ? FROZEN : (c.curse ? CURSE_BASE + c.type : (c.shield ? SHIELD_BASE + c.type : (enhancedOn && c.enhanced ? ENHANCED_BASE + c.type : c.type))))));

    // --drag-from N (1-indexed card, 1-6): the drag PHYSICALLY starts by
    // touching card N and dragging it into the board — that action drops a
    // rune of the card's element at (N-1, 0), displacing whatever was read
    // there, before any solving happens. One continuous drag (card -> board
    // -> solved path), so the solve is also forced to START at (N-1, 0).
    const dragFromArg = argValue('--drag-from');
    let dragFromCol = null;
    if (dragFromArg !== null) {
      const cardNum = Number(dragFromArg);
      if (!Number.isInteger(cardNum) || cardNum < 1 || cardNum > 6) {
        throw new Error(`--drag-from must be a card number 1-6 (got "${dragFromArg}")`);
      }
      dragFromCol = cardNum - 1;
      const cardImg = captureRaw();
      const badge = readCardBadge(cardImg, dragFromCol);
      if (badge.dist > MAX_CARD_SIG_DIST) {
        console.log(`[TOS] ABORT=drag-from-unknown card=${cardNum} rgb=(${badge.rgb}) dist=${badge.dist.toFixed(0)}`
          + ' — no calibrated CARD_SIGNATURES entry within threshold (add one for this element/brightness; no touch sent)');
        return;
      }
      const prevLabel = cellLabel(cells[0][dragFromCol]);
      console.log(`[TOS] DRAG_FROM=card${cardNum} type=${TYPE_NAMES[badge.type]} rgb=(${badge.rgb}) dist=${badge.dist.toFixed(0)}`);
      console.log(`[TOS] DRAG_FROM_OVERWRITE=(${dragFromCol},0) ${prevLabel} -> ${TYPE_NAMES[badge.type]} (existing rune displaced)`);
      board.set(dragFromCol, 0, badge.type);
    }

    // Electric runes: cannot be picked up or dragged through (interrupt
    // the spin) but DO dissolve with their base element — and clearing them is
    // top priority (they block attacking until dissolved).
    const priorityCells = [];
    const flagGrid = cells.map((row, gy) => row.map((c, gx) => {
      let f = c.flags ?? 0;
      if (c.electric) {
        f |= CELL_FLAGS.NO_PICKUP | CELL_FLAGS.NO_SWAP;
      }
      if (c.hurricane) {
        f |= CELL_FLAGS.NO_DISSOLVE | CELL_FLAGS.NO_PICKUP | CELL_FLAGS.NO_SWAP;
      }
      // Shield: NOT modeled with CELL_FLAGS here (positional —
      // stays with the grid cell, not the rune). User confirmed the shield
      // travels WITH the specific rune when dragged, so it needs the same
      // in-band per-rune board-value trick as FROZEN — but UNLIKE
      // FROZEN, a shielded rune dissolves completely normally; only the
      // whole-board "don't drop a color's shield count to zero" rule is
      // enforced (via SHIELD_BASE, see board.fromArray below).
      // NOT CELL_FLAGS.NO_DISSOLVE (bug found + fixed 2026-07-10): that
      // structurally EXCLUDES the cell from ever joining a run, which the
      // User confirmed live is the WRONG model — the real game lets a run
      // sweep the hazard cell in along with same-type neighbors (a 4-run
      // dissolves all 4, hazard cell included) exactly like normal match-3
      // rules. Enforced instead via the solver's `hazardPositions` option
      // (see below) — matches form normally, and a board where any wave's
      // dissolve touches a hazard cell is rejected outright as a candidate
      // answer, never silently "trimmed" into a smaller safe-looking match.
      if (c.electric || c.iced) {
        priorityCells.push({ x: gx, y: gy });
      }
      return f;
    }));
    const slowCells = [...priorityCells];   // for the slow turns of a live spin (`dwellCells`): what the search must not clear first (--keep, --dissolve-later) has the same mark for the finger (issue #161, L5)
    // Frozen runes are NOT flagged: they are draggable and pass-through
    // (User confirmed), and the ice travels with the rune — handled by the
    // per-rune FROZEN board value above, which positional flags can't model.
    const frozenList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.frozen) frozenList.push(`${gx},${gy}`); }));
    if (frozenList.length) console.log('[TOS] FROZEN_CELLS=' + frozenList.join(' ') + ' (draggable/pass-through, never dissolve; ice travels with the rune)');
    // Work order 73 (user, 2026-12-12): a frozen rune can be moved (start cell, route, swaps), never dissolves, and BLOCKS a line it sits in
    // (the other two do not dissolve through it). The solver board holds the non-element value FROZEN there, so no run ever contains it.
    // The optional level (`#1` to `#3` in a board file, `w#2` in --mark-cells) is the number of turns until it thaws: it changes nothing
    // within ONE drag, it is only logged for the operator and for plans.
    const frozenLevelList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.frozen && c.frozenLevel) frozenLevelList.push(`${gx},${gy}:${c.frozenLevel}`); }));
    if (frozenLevelList.length) console.log('[TOS] FROZEN_LEVELS=' + frozenLevelList.join(' ') + ' (turns until the rune thaws; no effect on this drag: a frozen rune never dissolves in it)');
    const icedList = [];
    cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.iced) icedList.push(`${gx},${gy}`); }));
    if (icedList.length) console.log('[TOS] ICED_CELLS=' + icedList.join(' ') + ' (dissolvable this round; first-wave priority before they freeze)');
    let hasFlags = flagGrid.some(row => row.some(v => v !== 0));   // work order 105: `let`: --rearrange with --no-end-cell sets flags below (review 105)
    if (hasFlags) console.log('[TOS] CELL_FLAGS_ROWS=' + flagGrid.map(r => r.join('')).join('|'));

    // --start / --end pin the drag's begin/end cell (col,row). Orthogonal to
    // every other knob (sealed columns, first-combos/-runes, priority) — they
    // just restrict the beam's seed cells and which states may be the answer.
    // --drag-from FORCES start to (dragFromCol, 0): the physical drag enters
    // the board there, so the solve must begin there too — it overrides any
    // --start value given (they'd conflict with the one continuous motion).
    let startCell = argCell('--start');
    // --end may be given multiple times (--end 3,4 --end 1,2): the held rune
    // must land on ANY ONE of them, and the solver picks whichever qualifying
    // one scores best (2026-07-10, User-requested).
    const endCells = argCells('--end');
    // An explicit --end is a deliberate User override and wins over the
    // auto-detected briar avoid-end list (User-requested 2026-07-12): if you
    // specifically ask to end on a cell, forcing it takes priority even when
    // that cell happens to be briar-marked — avoidEndCells only applies when
    // the User hasn't pinned an explicit end themselves.
    // Work order 88: with --touch-route a cell where a touch ends the move (--stop-cell, --animated) is never entered, also not as the last cell.
    // Work order 105: --no-end-cell is a safety rule, not a preference: an explicit --end does NOT override it (a --end on such a cell is refused).
    const avoidEndCells = (endCells ? [] : avoidEndCellsDetected.concat(touchSpec ? touchEndsCells.map(s => { const [x, y] = s.split(',').map(Number); return { x, y }; }) : []))
      .concat(noEndCells.filter(p => !(endCells ? [] : avoidEndCellsDetected).some(q => q.x === p.x && q.y === p.y)));
    if (endCells && noEndCells.some(p => endCells.some(e => e.x === p.x && e.y === p.y))) {
      console.log(`[TOS] ABORT=no-end-cell-end --end names a cell that --no-end-cell forbids (${endCells.filter(e => noEndCells.some(p => p.x === e.x && p.y === e.y)).map(e => `${e.x},${e.y}`).join(' ')}): give another --end or drop one of the two (no touch sent)`);
      return;
    }
    if (endCells && avoidEndCellsDetected.length > 0) {
      console.log('[TOS] BRIAR_END_OVERRIDE=--end given, so briar avoid-end is not enforced this solve (User\'s explicit --end wins)');
    }
    if (dragFromCol === null && startCell === null && goCells.length > 0) {
      startCell = goCells[0];
      if (goCells.length > 1) console.log('[TOS] GO_START=multiple detected; using first row-major ' + `${startCell.x},${startCell.y}`);
      else console.log('[TOS] GO_START=' + `${startCell.x},${startCell.y}`);
    }
    if (dragFromCol !== null) {
      if (startCell && (startCell.x !== dragFromCol || startCell.y !== 0)) {
        console.log(`[TOS] DRAG_FROM_OVERRIDE=start forced to ${dragFromCol},0 (was --start ${startCell.x},${startCell.y}` +
          ' — --drag-from\'s physical motion enters the board at its own card column, overriding --start)');
      }
      startCell = { x: dragFromCol, y: 0 };
    }
    if (startCell && (flagGrid[startCell.y][startCell.x] & (CELL_FLAGS.NO_PICKUP | CELL_FLAGS.TOUCH_ENDS))) {
      console.log(`[TOS] ABORT=start-unpickable start=${startCell.x},${startCell.y} is hurricane/electric/locked (NO_PICKUP) or a cell where a touch ends the move — the game can't lift it; pick another --start (no touch sent)`);
      return;
    }
    const startCells = startCell ? [startCell] : null;
    if (startCell || endCells) {
      console.log(`[TOS] PIN=start:${startCell ? `${startCell.x},${startCell.y}` : 'any'} end:${endCells ? endCells.map(e => `${e.x},${e.y}`).join('|') : 'any'}`);
    }
    // --fire-route [N]: the drag leaves a fire trail; the last N cells the
    // finger left stay on fire and can't be re-entered (self-avoiding within a
    // sliding window; oldest releases as you advance). Bare flag = 6; --fire-route N
    // (or --fire-route=N) sets the length.
    let fireRoute = 0;
    if (process.argv.some(a => a === '--fire-route' || a.startsWith('--fire-route='))) {
      const n = Number(argValue('--fire-route'));
      fireRoute = (Number.isInteger(n) && n > 0) ? n : 6;
      console.log(`[TOS] FIRE_ROUTE=${fireRoute} (last ${fireRoute} cells left behind stay on fire; no re-entry)`);
    }
    // Issue #170 (黏腐之軌): a touched rune is sticky at once, inside the same move, and the second touch of a rune ends the move (2026-12-27: a route of 26 moves was cut at move 10, the first one that entered a cell
    // a second time). Each touched rune goes back one step, so the touched runes lie on the cells that the finger left, the start included. A route that enters no cell two times is one with a fire trail that never
    // goes out, and every search knows the trail.
    const oneTouch = process.argv.includes('--one-touch');
    if (oneTouch) {
      fireRoute = 30;
      console.log('[TOS] ONE_TOUCH=on (the second touch of a rune ends the move: the route enters no cell two times, the start included; 29 moves at most)');
    }
    // --2-match=h,f : rune types that dissolve at a run of TWO instead of three
    // (boss mechanic). A 2-run of such a type counts as a full combo everywhere
    // (scoring, first-wave counts, clear-all). Everything else still needs 3.
    const twoMatchParsed = parseRuneTypeList('--2-match');
    const twoMatch = twoMatchParsed.length ? twoMatchParsed : null;
    // Work order 168: --2-match-when says in which batches two runes are enough. Set at EACH solve (a process can solve several times), read by every simulator and search (BoardSimulator.twosIn).
    const twoWhen = argValue('--2-match-when') ?? 'all';
    if (!['all', 'first', 'later'].includes(twoWhen) || (twoMatch === null && process.argv.some(a => a === '--2-match-when' || a.startsWith('--2-match-when=')))) {
      console.log('[TOS] ABORT=two-match-when use --2-match-when=all, =first or =later, together with --2-match (no touch sent)');
      return;
    }
    BoardSimulator.twoMatchWhen = twoWhen;
    const firstTwos = BoardSimulator.twosIn(1, twoMatch);
    const isTwoMatch = t => firstTwos !== null && firstTwos.includes(t);   // in the FIRST batch: every demand below that asks it is a demand of the first batch
    if (twoMatch) console.log(`[TOS] TWO_MATCH=${twoMatch.map(t => TYPE_NAMES[t]).join(',')} (dissolve at a run of 2${{ all: '', first: ' in the first batch, at 3 after it', later: ' after the first batch, at 3 in it' }[twoWhen]})`);
    if (twoWhen !== 'all') console.log(`[TOS] TWO_MATCH_WHEN=${twoWhen}`);
    // --no-solvable=f,g : listed rune types never dissolve at all, even if
    // aligned in a run of 3+ (and even if also named in --2-match).
    if (noSolvableTypes.length > 0) {
      const twoConflict = noSolvableTypes.filter(t => twoMatch !== null && twoMatch.includes(t));
      if (twoConflict.length > 0) {
        console.log('[TOS] ABORT=no-solvable-conflict ' + twoConflict.map(t => TYPE_NAMES[t]).join(',')
          + ' cannot be both --2-match and --no-solvable (no touch sent)');
        return;
      }
      console.log('[TOS] NO_SOLVABLE=' + noSolvableTypes.map(t => TYPE_NAMES[t]).join(',')
        + ' (never dissolves, including cascades)');
    }
    // --first-combos N = EXACTLY N; --first-combos N+ = at least N;
    // --first-combos max = highest achievable. --first-min-combos N stays
    // as a backward-compatible alias for N+.
    const rawExactFlag = argValue('--first-combos');
    const rawTarget = rawExactFlag ?? argValue('--first-min-combos');
    const maxMode = rawTarget === 'max';
    const exactMode = rawExactFlag !== null && !maxMode && !String(rawExactFlag).endsWith('+');
    const minFirstArg = maxMode ? 0 : Number(String(rawTarget ?? 0).replace(/\+$/, ''));
    // --first-attr-combos N = EXACTLY N first-wave ATTRIBUTE combos (首消N屬:
    // wave-1 combo groups of any NON-Heart type; repeats of one attribute
    // count, e.g. 3 Light groups = 3); N+ = at least N. Heart groups are not
    // counted but not forbidden. "max" is not supported for this flag.
    const rawAttr = argValue('--first-attr-combos');
    if (rawAttr === 'max') {
      console.log('[TOS] ABORT=first-attr-combos max mode is not supported (use an explicit N or N+) (no touch sent)');
      return;
    }
    const exactAttrMode = rawAttr !== null && !String(rawAttr).endsWith('+');
    const minFirstAttr = Number(String(rawAttr ?? 0).replace(/\+$/, ''));
    // Work order 70: --total-combos N+ = at least N combos in ALL waves of the drag (what a team skill such as Pandora counts),
    // --total-combos max = as many as the search finds. Not a first-batch condition. The first search is the old one; the ladder
    // (below) widens it to the floor, and `max` spends the rest of the work budget on wider rungs that rank total combos first.
    // Work order 112 (issue #7): --total-combos N (no plus) = EXACTLY N combos in all batches of the drag (the exact-count shield that counts the whole move). The plan is
    // judged on the board that the drag leaves, followed through every batch of the runes that are on it (BoardSimulator: no skyfall, cleared cells stay empty), so a plan that
    // reaches N only after a cascade of its OWN runes is counted with the cascade, and a plan whose own cascade goes past N is not exact. Skyfall adds runes that nobody knows: the
    // first batch is decided at the release, before any rune lands, the batches after it are not (see docs/game/combo-policy.md, section Exact counts).
    const rawTotal = argValue('--total-combos');
    const maxTotalMode = rawTotal === 'max';
    if (rawTotal !== null && !maxTotalMode && !/^[1-9][0-9]?\+?$/.test(String(rawTotal))) {
      console.log('[TOS] ABORT=total-combos use --total-combos N+ (at least N combos in all waves), --total-combos N (exactly N) or --total-combos max (no touch sent)');
      return;
    }
    const exactTotalMode = rawTotal !== null && !maxTotalMode && !String(rawTotal).endsWith('+');
    const minTotalArg = rawTotal === null || maxTotalMode ? 0 : Number(String(rawTotal).replace(/\+$/, ''));
    const totalMissed = c => exactTotalMode ? c !== minTotalArg : c < minTotalArg;
    if (rawTotal !== null && (rawExactFlag === 'max' || process.argv.includes('--rearrange'))) {
      console.log('[TOS] ABORT=total-combos-unsupported --total-combos works with the plain solver only (not --first-combos max, not --rearrange) (no touch sent)');
      return;
    }
    // --convert TYPE:N — card skill: the first N runes the finger TOUCHES
    // while dragging (not counting the picked-up rune, which never converts
    // and always keeps its own type wherever the drag ends) turn into TYPE
    // as they're touched. TYPE accepts full names/letters/digits, same as
    // every other rune-type flag; N is a count or "max"/"all" for the whole
    // path. --convert wood:5 / --convert w:5 / --convert water:max
    const rawConvert = argValue('--convert');
    let convertType = null, convertCount = 0;
    const turns = turnRunes.parse(rawConvert);   // work order 173: N of `start:N`, or null. The type is the one of the start rune, and the search chooses it
    const owed = (t, b) => (turns === null ? board : b).grid.reduce((n, row) => n + row.filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, 0);   // the runes of type t that a clear-all wants, B: the board that the finger leaves. With turned runes: each one that is there then
    // Types with fewer runes than one combo needs ([{t, n}], n: how many): with turned runes ONE of them can grow, the type of the start rune.
    const stillShort = short => (turns !== null && turnRunes.counting(board, flagGrid, turns, { start: startCell, baseType }).stillShort(short.map(o => ({ t: o.t, n: o.n, need: isTwoMatch(o.t) ? 2 : 3 }))).length === 0 ? [] : short);
    if (turns !== null) {
      convertType = turnRunes.START_TYPE; convertCount = turns;
      const beside = [['--rearrange', process.argv.includes('--rearrange')], ['--dissolve-later', dissolveLaterCells.length > 0], ['--first-wave-have-enhanced', enhancedOn], ['--drag-from', dragFromCol !== null]].filter(([, on]) => on).map(([f]) => f);
      if (beside.length) {
        console.log(`[TOS] ABORT=convert-combined --convert=start:N does not go with ${beside.join(', ')} (no touch sent)`);
        return;
      }
      const still = turnRunes.unturnable(cells, flagGrid, cellLabel, cellListArg('--no-turn-cell'));
      for (const c of still) { flagGrid[c.y][c.x] |= CELL_FLAGS.NO_TURN; hasFlags = true; }
      console.log(`[TOS] CONVERT_TARGET=start:${turns} (the first ${turns} move${turns === 1 ? '' : 's'} turn the rune that the finger enters into the type of the start rune; the start rune does not count, a rune that is entered again counts again; all of it before the first batch)`);
      if (still.length) console.log('[TOS] NO_TURN_CELLS=' + still.map(c => `${c.x},${c.y}`).join(' ') + ' (a mark, an enhanced rune or a rune that the caller named: no recording shows what a turning touch does there, so the turning moves keep out of it and the route does not start there)');
      if (startCell && still.some(c => c.x === startCell.x && c.y === startCell.y)) {
        console.log(`[TOS] ABORT=convert-start-marked the route must start on ${startCell.x},${startCell.y}, and the rune there has a mark: no recording shows into which type it turns the others (no touch sent)`);
        return;
      }
    } else if (rawConvert !== null) {
      const parts = String(rawConvert).split(':');
      if (parts.length !== 2) throw new Error('--convert must be "TYPE:N" or "TYPE:max" (e.g. --convert wood:5)');
      const [typeTok, countTok] = parts.map(s => s.trim().toLowerCase());
      convertType = /^[0-5]$/.test(typeTok) ? Number(typeTok)
        : TYPE_LETTERS.indexOf(typeTok) !== -1 ? TYPE_LETTERS.indexOf(typeTok)
        : TYPE_NAMES.map(n => n.toLowerCase()).indexOf(typeTok);
      if (convertType === -1) throw new Error(`--convert: unknown rune type "${typeTok}" (use ${TYPE_NAMES.join('/')}, ${TYPE_LETTERS.join('/')}, or 0-5)`);
      convertCount = (countTok === 'max' || countTok === 'all') ? Infinity : Number(countTok);
      if (!(convertCount === Infinity || (Number.isInteger(convertCount) && convertCount > 0))) {
        throw new Error(`--convert: count must be a positive integer or "max"/"all" (got "${countTok}")`);
      }
      // Rearrange mode logs its own CONVERT_TARGET line below (different
      // semantics: applies to the first drag only, not "the whole path").
      if (!process.argv.includes('--rearrange')) {
        console.log(`[TOS] CONVERT_TARGET=${TYPE_NAMES[convertType]} count=${convertCount === Infinity ? 'max' : convertCount} (first N runes touched while dragging, excluding the picked-up rune)`);
      }
    }
    // --want-group TYPE:N — BEST-EFFORT (not mandatory, never aborts): a
    // match group of EXACTLY N cells of TYPE somewhere across EVERY cascade
    // wave (not wave-1-only like --first-combos). TYPE accepts full name/
    // letter/digit, same parser convention as every other rune-type flag.
    const rawWantGroup = argValue('--want-group');
    let wantGroupType = null, wantGroupSize = 0;
    if (rawWantGroup !== null) {
      const parts = String(rawWantGroup).split(':');
      if (parts.length !== 2) throw new Error('--want-group must be "TYPE:N" (e.g. --want-group water:5)');
      const [typeTok, sizeTok] = parts.map(s => s.trim().toLowerCase());
      wantGroupType = /^[0-5]$/.test(typeTok) ? Number(typeTok)
        : TYPE_LETTERS.indexOf(typeTok) !== -1 ? TYPE_LETTERS.indexOf(typeTok)
        : TYPE_NAMES.map(n => n.toLowerCase()).indexOf(typeTok);
      if (wantGroupType === -1) throw new Error(`--want-group: unknown rune type "${typeTok}" (use ${TYPE_NAMES.join('/')}, ${TYPE_LETTERS.join('/')}, or 0-5)`);
      wantGroupSize = Number(sizeTok);
      if (!(Number.isInteger(wantGroupSize) && wantGroupSize > 0)) {
        throw new Error(`--want-group: size must be a positive integer (got "${sizeTok}")`);
      }
      console.log(`[TOS] WANT_GROUP_TARGET=${TYPE_NAMES[wantGroupType]}:${wantGroupSize} (best-effort — any cascade wave, exact size; won't abort if unreachable)`);
    }
    // --rearrange (排珠, User-requested): multiple SEPARATE drags,
    // no dissolve until the stage timer expires, unlimited drag budget, no
    // gravity between releases. Solving becomes "find the best PERMUTATION
    // of the existing runes" (RearrangeSolver), not "find the best drag
    // path" — so single-drag-path concepts (--start/--end pins, --fire-route,
    // --convert's touch-order semantics, --drag-from's single continuous
    // motion) have no meaning here and are explicitly rejected rather than
    // silently ignored.
    const rearrangeMode = process.argv.includes('--rearrange');
    // --avoid-clear=g : SOFT avoidance of locked runes (千變靈狐 lock: each locked rune cleared costs 20% team attack).
    // Every rune of the listed types cleared in ANY wave subtracts --avoid-clear-penalty (default 6) from the plan's
    // weight. The count the plan really clears is printed as AVOID_CLEAR_RESULT. Supported by the plain solver path
    // only (not --first-combos max, not --rearrange): those abort instead of ignoring it.
    const avoidClearTypes = parseRuneTypeList('--avoid-clear');
    const avoidClearPenalty = Number(argValue('--avoid-clear-penalty') ?? 6);
    if (avoidClearTypes.length > 0) {
      if (!(avoidClearPenalty >= 1 && avoidClearPenalty <= 99)) throw new Error('--avoid-clear-penalty must be 1 to 99');
      if (maxMode || rearrangeMode) {
        console.log('[TOS] ABORT=avoid-clear-unsupported --avoid-clear works with the plain solver only (not --first-combos max, not --rearrange) (no touch sent)');
        return;
      }
      console.log('[TOS] AVOID_CLEAR=' + avoidClearTypes.map(t => TYPE_NAMES[t]).join(',') + ` penalty=${avoidClearPenalty} per rune cleared in any wave (soft)`);
    }
    let rearrangeBeamWidth = 0, rearrangeMaxSteps = 0;
    if (rearrangeMode) {
      const incompatible = [];
      if (startCell) incompatible.push('--start');
      if (endCells) incompatible.push('--end');
      if (fireRoute > 0) incompatible.push('--fire-route');
      if (dragFromCol !== null) incompatible.push('--drag-from');
      if (incompatible.length > 0) {
        console.log(`[TOS] ABORT=rearrange-conflict ${incompatible.join(',')} has no meaning in --rearrange mode (multiple separate drags, no single path/start/end) (no touch sent)`);
        return;
      }
      // avoidEndCells (briar, auto-detected from the board, not a CLI flag
      // the User chose) is NOT added to the incompatible-abort list above —
      // unlike --start/--end/--fire-route/--drag-from, the User can't simply
      // "not pass" a board condition. Same reasoning: --rearrange has no
      // single final drag position (multiple independent swaps), so briar's
      // constraint has no equivalent here — silently inapplicable rather than
      // blocking the whole rearrange.
      if (avoidEndCells.some(q => !noEndCells.some(p => p.x === q.x && p.y === q.y))) console.log('[TOS] BRIAR_IGNORED=--rearrange has no single final drag position; briar avoid-end has no effect here');
      // Work order 105: a --no-end-cell cell is not touched at all in --rearrange (the stricter reading, as for a TOUCH_ENDS cell below)
      if (noEndCells.length) {
        for (const p of noEndCells) flagGrid[p.y][p.x] |= CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP;
        hasFlags = true;   // the rearrange solver gets `flags: hasFlags ? flagGrid : null`: without this a board with no other flagged cell would get none (review 105, Medium)
        console.log('[TOS] NO_END_REARRANGE=' + noEndCells.map(p => `${p.x},${p.y}`).join(' ') + ' (no single final drag position in --rearrange: these cells are not touched at all)');
      }
      // Work order 61: a rearrangement has several separate drags; a cell where a touch ends the move is then simply untouchable (the stricter reading).
      const stopped = [];
      for (let gy = 0; gy < 5; gy++) for (let gx = 0; gx < 6; gx++) {
        if ((flagGrid[gy][gx] & CELL_FLAGS.TOUCH_ENDS) !== 0) { flagGrid[gy][gx] |= CELL_FLAGS.NO_SWAP | CELL_FLAGS.NO_PICKUP; stopped.push(`${gx},${gy}`); }
      }
      if (stopped.length) console.log('[TOS] TOUCH_ENDS_REARRANGE=' + stopped.join(' ') + ' (no single route in --rearrange: these cells are not touched at all)');
      // --convert composes with --rearrange (2026-07-10, User-requested +
      // User-confirmed design): ONLY the FIRST physical drag actually
      // generated converts its touched cells — a multi-drag rearrangement
      // has no single "whole path" for the flag to apply to, and applying
      // it to every drag would mean nothing left to rearrange elsewhere.
      // convertCount may be Infinite (--convert TYPE:max), same as
      // single-drag mode. See decomposeRearrangement's doc comment for why
      // this is safe as a pure execution-time bonus (never fed back into
      // RearrangeSolver's search).
      if (convertType !== null) {
        console.log(`[TOS] CONVERT_TARGET=${TYPE_NAMES[convertType]} count=${convertCount === Infinity ? 'max' : convertCount} (applies to the FIRST drag only, in --rearrange mode)`);
      }
      rearrangeBeamWidth = Number(argValue('--rearrange-beam') ?? 60);
      rearrangeMaxSteps = Number(argValue('--rearrange-steps') ?? 40);
      console.log(`[TOS] REARRANGE_MODE=on (beam=${rearrangeBeamWidth} steps=${rearrangeMaxSteps} per component — multiple separate drags, no dissolve until stage timer expires)`);
    }
    // --first-runes N = EXACTLY N runes in the first wave (楊玉環 "NUM N");
    // --first-runes N+ = at least N.
    const rawRunes = argValue('--first-runes');
    const exactRunesMode = rawRunes !== null && !String(rawRunes).endsWith('+');
    const minFirstRunes = Number(String(rawRunes ?? 0).replace(/\+$/, ''));
    if (rawRunes !== null && (rawTarget !== null || rawAttr !== null)) {   // issue #201: as spin.sh and the service. Before, the number of combos was left out without a word
      console.log(`[TOS] ABORT=first-runes-combined --first-runes does not go with ${rawTarget !== null ? '--first-combos' : '--first-attr-combos'}: two targets of the first batch, select the required one (no touch sent)`);
      return;
    }
    // --first-wave-no TYPES: listed types may not dissolve in wave 1. They
    // may still match after gravity/cascades.
    const firstWaveNoTypes = parseRuneTypeList('--first-wave-no');
    if (firstWaveNoTypes.length > 0) {
      console.log('[TOS] FIRST_WAVE_NO=' + firstWaveNoTypes.map(t => TYPE_NAMES[t]).join(',')
        + ' (forbidden only in wave 1; cascades after gravity are allowed)');
    }
    // Work order 170 (issue #157): --keep TYPES: no rune of these types clears in ANY batch of the move. Strict, for every batch that the plan knows; the runes that fall in from above
    // are not known before the move. Set at EACH solve (a process can solve several times) and read by every search, every bound and the worker threads (BoardSimulator.keepTypes).
    const keepTypes = parseRuneTypeList('--keep');
    BoardSimulator.keepTypes = keepTypes;
    // Part 2 of it (天降): --fall-chances=w,f,g,l,d,h: six whole numbers, how often each type falls in from above (default: all equal). Only the risk of --keep reads it.
    const chancesRaw = argValue('--fall-chances');
    if (chancesRaw !== null && (!/^\d{1,3}(?:,\d{1,3}){5}$/.test(String(chancesRaw)) || !/[1-9]/.test(String(chancesRaw)))) throw new Error('--fall-chances must be six whole numbers for Water, Fire, Wood, Light, Dark, Heart, for example --fall-chances=1,3,1,1,1,1');
    BoardSimulator.fallChances = chancesRaw === null ? [1, 1, 1, 1, 1, 1] : String(chancesRaw).split(',').map(Number);
    // Work order 179 (issue #183): the demands of an enemy's shield (phone/shield-demands.js), set at each solve as the kept types.
    const demands = shieldDemands.parse(process.argv.slice(2));
    BoardSimulator.demands = demands;
    const mostLimit = fallLimit(demands), valued = mostLimit > 0 || !!demands?.runes;   // the runes that fall in can break the first; with one of the two a plan has a worth beside its combos
    const keepNames = keepTypes.map(t => TYPE_NAMES[t]).join(',');
    if (process.argv.some(a => a === '--keep' || a.startsWith('--keep=')) && keepTypes.length === 0) throw new Error('--keep: name the types that stay, for example --keep=f,w');
    /** True, with an ABORT line, when TYPES (what OPTION wants to clear) and the kept types share one. */
    const keepClash = (option, types) => {
      const both = types.filter(t => keepTypes.includes(t));
      if (both.length > 0) console.log(`[TOS] ABORT=keep-conflict ${[...new Set(both)].map(t => TYPE_NAMES[t]).join(',')} cannot be both --keep and ${option} (no touch sent)`);
      return both.length > 0;
    };
    // Work order 170 (issue #158): --prefer TYPES: a WISH: among the plans that meet every demand, one that clears many runes of these types and still makes good combos (algorithm.js: planWorth). It is never a
    // reason for "no plan": the whole search of before runs first, without the wish, and the worth rungs after it can only bring a better plan. --prefer-when=first: only the first batch counts (the green grid).
    const preferTypes = parseRuneTypeList('--prefer'), preferWhen = argValue('--prefer-when') ?? 'all';
    if ((process.argv.some(a => a === '--prefer' || a.startsWith('--prefer=')) && preferTypes.length === 0) || !['all', 'first'].includes(preferWhen)
      || (preferTypes.length === 0 && process.argv.some(a => a === '--prefer-when' || a.startsWith('--prefer-when=')))) throw new Error('--prefer: name the types, for example --prefer=w,f (and with it --prefer-when=all or =first)');
    const wish = preferTypes.length === 0 ? null : { types: preferTypes, first: preferWhen === 'first' };
    BoardSimulator.prefer = null;   // (the worth rungs set it: the search of before knows nothing of the wish)
    // The worth rungs (below, after the ladder) run beside --keep and --prefer. --worth-rungs is for the steps of the combo policy: off = without them, only = nothing but them.
    const rungsAsked = argValue('--worth-rungs') ?? 'after', ranked = wish !== null || keepTypes.length > 0 || valued, rungsOnly = ranked && rungsAsked === 'only';
    if (!['off', 'only', 'after'].includes(rungsAsked)) throw new Error('--worth-rungs must be off or only');
    if (wish !== null) {
      console.log(`[TOS] PREFER=${preferTypes.map(t => TYPE_NAMES[t]).join(',')} (a wish: many runes of these types should clear ${wish.first ? 'in the first batch' : 'in the whole move'}; one of them is worth ${BoardSimulator.preferPrice} combo${BoardSimulator.preferPrice === 1 ? '' : 's'}, and no plan is refused for it)`);
      if (rearrangeMode) {
        console.log('[TOS] ABORT=prefer-unsupported --prefer works for ONE drag only (not --rearrange) (no touch sent)');
        return;
      }
      if (keepClash('--prefer', preferTypes)) return;
    }
    if (keepTypes.length > 0) {
      console.log(`[TOS] KEEP=${keepNames} (no rune of these types clears in any batch of this move; the runes that fall in from above are not known)`);
      if (rearrangeMode) {
        console.log('[TOS] ABORT=keep-unsupported --keep works for ONE drag only (not --rearrange) (no touch sent)');
        return;
      }
      if (keepTypes.length === 6) {
        console.log('[TOS] ABORT=keep-all all six types are kept (--keep), so no rune can clear in this move (no touch sent)');
        return;
      }
      for (const t of keepTypes) for (let i = priorityCells.length - 1; i >= 0; i--) if (cells[priorityCells[i].y][priorityCells[i].x].type === t) priorityCells.splice(i, 1);   // an electric or iced rune that is kept is no first aim of the search
      if (keepClash('--want-group', wantGroupType === null ? [] : [wantGroupType])) return;
      if (keepClash('--dissolve-later (the marked rune must clear)', dissolveLaterCells.map(p => cells[p.y][p.x].type))) return;
      if (keepClash('--shield-rule=clear_all (every shielded rune must clear)', shieldRule !== null && shieldRule.mode === 'clear_all' ? cells.flat().filter(c => c.shield && !c.frozen && !c.hurricane).map(c => c.type) : [])) return;
    }
    // --clear-all TYPES: the first wave must dissolve EVERY rune of each
    // listed type. Accepts full names / letters / digits, comma-separated
    // (e.g. "heart", "h,w", "5,0"). STRICT semantics: the required count is
    // the type's total count on the board, so runes sitting in thorn/sealed
    // columns or NO_DISSOLVE cells must be dragged OUT and dissolved —
    // parking a required rune into a sealed column never satisfies the boss.
    const clearTypes = parseRuneTypeList('--clear-all');
    const impossibleBoth = clearTypes.filter(t => firstWaveNoTypes.includes(t));
    if (impossibleBoth.length > 0) {
      console.log('[TOS] ABORT=first-wave-no-conflict ' + impossibleBoth.map(t => TYPE_NAMES[t]).join(',')
        + ' cannot be both --clear-all and --first-wave-no in wave 1 (no touch sent)');
      return;
    }
    // Issue #191, L3: every shielded rune must clear in the first batch, and one of them has a type that must not: no path can hold both. Said at once, as beside --keep; before, the whole search ran for it.
    const shieldedNo = shieldRule === null || shieldRule.mode !== 'clear_all' ? [] : firstWaveNoTypes.filter(t => cells.flat().some(c => c.shield && !c.frozen && !c.hurricane && !c.curse && c.type === t)).sort();
    if (shieldedNo.length > 0) {
      console.log('[TOS] ABORT=first-wave-no-conflict ' + shieldedNo.map(t => TYPE_NAMES[t]).join(',')
        + ' cannot be both --shield-rule=clear_all (every shielded rune must clear in the first batch) and --first-wave-no (no touch sent)');
      return;
    }
    if (keepClash('--clear-all', clearTypes)) return;
    const noSolveClear = clearTypes.filter(t => noSolvableTypes.includes(t));
    if (noSolveClear.length > 0) {
      console.log('[TOS] ABORT=no-solvable-conflict ' + noSolveClear.map(t => TYPE_NAMES[t]).join(',')
        + ' cannot be both --clear-all and --no-solvable (no touch sent)');
      return;
    }
    if (clearTypes.length > 0) {
      // Work order 73 (review 73, M): a frozen rune cannot dissolve this turn, and its colour is not known (turn.py passes a placeholder; the
      // reader's `Fire#` is a placeholder too), so "every rune of the colour clears" cannot be promised. Strict refusal, no touch.
      const frozenHere = [];
      cells.forEach((row, gy) => row.forEach((c, gx) => { if (c.frozen) frozenHere.push(`${gx},${gy}`); }));
      if (frozenHere.length > 0) {
        console.log('[TOS] ABORT=clear-all-frozen --clear-all cannot be met: a frozen rune (' + frozenHere.join(' ') + ') cannot dissolve this turn and its colour is not known (no touch sent)');
        return;
      }
      // Exclude frozen/hurricane cells: their .type is a display placeholder
      // — on the solver board they are FROZEN and can never dissolve, so
      // they are not part of a clear-all demand (frozen melts in a later
      // round). Shielded cells ARE included: they dissolve normally,
      // same as any other rune of their color — see BoardSimulator.resolve's
      // shieldViolated for the SEPARATE "not all can dissolve" constraint.
      const totals = clearTypes.map(t => ({ t, n: cells.flat().filter(c => c.type === t && !c.frozen && !c.hurricane).length }));
      console.log('[TOS] CLEAR_ALL_TARGET=' + totals.map(o => `${TYPE_NAMES[o.t]}:${o.n}`).join(',')
        + ' (strict: thorn-column runes must be dragged out and dissolved)');
      const dead = stillShort(totals.filter(o => o.n > 0 && o.n < (isTwoMatch(o.t) ? 2 : 3)));
      if (dead.length > 0) {
        const deadDesc = dead.map(o => `${TYPE_NAMES[o.t]}=${o.n}`).join(',');
        console.log('[TOS] CLEAR_ALL_INFEASIBLE=' + deadDesc
          + ' — too few of a type to ever form a dissolve group (2-match types need 2, others 3)');
        const force = process.argv.includes('--force-partial-clear-all');
        const proceed = force || await askYesNo(
          `[TOS] Continue and solve normally (drop ${deadDesc}, keep every other flag: start/end/first-combos/etc)? [y/N] `);
        if (!proceed) {
          console.log('[TOS] ABORT=clear-all-infeasible ' + deadDesc + ' (no touch sent)');
          return;
        }
        const deadSet = new Set(dead.map(o => o.t));
        for (let i = clearTypes.length - 1; i >= 0; i--) if (deadSet.has(clearTypes[i])) clearTypes.splice(i, 1);
        console.log('[TOS] CLEAR_ALL_TYPES=' + (clearTypes.length ? clearTypes.map(t => TYPE_NAMES[t]).join(',') : 'none')
          + ' (infeasible type(s) dropped; continuing with remaining constraints)');
      }
    }
    // --first-wave-have TYPES (or "all"): the first wave must dissolve AT
    // LEAST ONE rune of EACH listed type (User-requested) — unlike
    // --clear-all, it doesn't need to clear every rune of the type, just
    // >=1. If a listed type has too few runes on the board to EVER form a
    // legal group this round (< 2 for a 2-match type, else < 3), the joint
    // demand is infeasible for that type this round — same
    // CLEAR_ALL_INFEASIBLE-style prompt: ask to drop it and continue with
    // the rest, or abort. The types that ARE achievable this round get a
    // RESERVE FLOOR (User-specified: "solve max-run combo minus one" — i.e.
    // never drain below its own min-run threshold): they must not be fully
    // consumed this wave, so a future spin (once skyfall replenishes the
    // deficient type) can still satisfy the demand for all of them together.
    // Only applied when a sibling type actually got dropped — a fully
    // achievable list has nothing to reserve for.
    const firstWaveHaveTypes = parseRuneTypeList('--first-wave-have', {allowAll: true});
    const haveNoConflict = firstWaveHaveTypes.filter(t => firstWaveNoTypes.includes(t));
    if (haveNoConflict.length > 0) {
      console.log('[TOS] ABORT=first-wave-have-conflict ' + haveNoConflict.map(t => TYPE_NAMES[t]).join(',')
        + ' cannot be both --first-wave-have and --first-wave-no in wave 1 (no touch sent)');
      return;
    }
    if (keepClash('--first-wave-have', firstWaveHaveTypes) || keepClash('--first-wave-have-enhanced', firstWaveHaveEnhancedTypes)) return;
    const haveNoSolveConflict = firstWaveHaveTypes.filter(t => noSolvableTypes.includes(t));
    if (haveNoSolveConflict.length > 0) {
      console.log('[TOS] ABORT=no-solvable-conflict ' + haveNoSolveConflict.map(t => TYPE_NAMES[t]).join(',')
        + ' cannot be both --first-wave-have and --no-solvable (no touch sent)');
      return;
    }
    let reserveTypes = [];
    if (firstWaveHaveTypes.length > 0) {
      // Per-type feasibility vs BOTH structural conflicts a "clear >=1 of
      // this type" demand can hit: (a) too few dissolvable runes to form a
      // min-run group at all (cursed runes can NEVER dissolve, so they don't
      // count as usable); (b) the shield floor: the group must leave
      // >=1 shielded rune of the type, so it may use at most shieldCount-1
      // shielded runes — feasible only if plain >= minRun - (shieldCount-1).
      // On a board where ALL runes of a demanded type are shielded (live
      // 2026-07-10), (b) is what fires: the demand is unsatisfiable at any
      // beam width, and without this gate the solver grinds through beam +
      // planner escalation before aborting.
      const haveTotals = firstWaveHaveTypes.map(t => {
        // Work order 74: the old floor (one shielded rune per colour stays) exists only without --shield-rule. With a rule: clear_all and keep:N leave
        // no per-colour floor (keep:N is checked on the whole drag by the final gate), clear_none makes the shielded runes unusable for a group.
        const usableCells = cells.flat().filter(c => c.type === t && !c.frozen && !c.hurricane && !c.curse && !(shieldRule !== null && shieldRule.mode === 'clear_none' && c.shield));
        const shieldN = shieldRule === null ? usableCells.filter(c => c.shield).length : 0;
        return {t, n: usableCells.length, shieldN, plainN: usableCells.length - shieldN};
      });
      // Work order 47: with three or more colours, a colour that has fewer runes than one line needs cannot be
      // fixed by any search. Say so at once (exit code 4), do not search. --force-partial-first-wave-have keeps the old drop-and-go.
      const tooFew = stillShort(haveTotals.filter(o => o.n < (isTwoMatch(o.t) ? 2 : 3)));
      if (firstWaveHaveTypes.length >= 3 && tooFew.length > 0 && (convertType === null || turns !== null) && !process.argv.includes('--force-partial-first-wave-have')) {
        console.log('[TOS] ABORT=first-wave-have-too-few ' + tooFew.map(o => `need ${isTwoMatch(o.t) ? 2 : 3} ${TYPE_NAMES[o.t]}, board has ${o.n}`).join('; ')
          + ': play a setup turn (no touch sent)');
        process.exitCode = 4;
        return;
      }
      console.log('[TOS] FIRST_WAVE_HAVE_TARGET=' + haveTotals.map(o => `${TYPE_NAMES[o.t]}:${o.n}`).join(','));
      const haveDead = haveTotals.map(o => {
        const minRun = isTwoMatch(o.t) ? 2 : 3;
        if (tooFew.includes(o)) return {...o, why: `${o.n} dissolvable (need ${minRun})`};
        if (o.shieldN > 0 && o.shieldN - Math.max(0, minRun - o.plainN) < 1)
          return {...o, why: `shield-conflict (${o.shieldN} shielded, ${o.plainN} plain — any ${minRun}-group drains the shield floor)`};
        return null;
      }).filter(Boolean);
      if (haveDead.length > 0) {
        const haveDeadDesc = haveDead.map(o => `${TYPE_NAMES[o.t]}=${o.why}`).join(',');
        console.log('[TOS] FIRST_WAVE_HAVE_INFEASIBLE=' + haveDeadDesc
          + ' — this type cannot dissolve a group this round without violating a harder constraint');
        const force = process.argv.includes('--force-partial-first-wave-have');
        const proceed = force || await askYesNo(
          `[TOS] Continue and solve for the remaining type(s) only (drop ${haveDeadDesc}, preserve the rest for a future round)? [y/N] `);
        if (!proceed) {
          console.log('[TOS] ABORT=first-wave-have-infeasible ' + haveDeadDesc + ' (no touch sent)');
          return;
        }
        // A dropped sibling means "have ALL of them this round" is already
        // unreachable — so the survivors are NOT also held to a mandatory
        // "clear >=1 this round" demand (that would fight the reserve floor
        // whenever a survivor's total equals exactly its min-run, e.g. 3
        // total Water: "clear >=1" wants >=1 gone, "reserve >=3 remaining"
        // wants 0 gone — a direct contradiction). Reserve floor REPLACES the
        // have-demand for survivors this round, it doesn't add to it.
        const haveDeadSet = new Set(haveDead.map(o => o.t));
        reserveTypes = firstWaveHaveTypes.filter(t => !haveDeadSet.has(t));
        firstWaveHaveTypes.length = 0;
        console.log('[TOS] FIRST_WAVE_HAVE_TYPES=none (infeasible type(s) dropped; no wave-1 demand this round — '
          + (reserveTypes.length ? reserveTypes.map(t => TYPE_NAMES[t]).join(',') : 'remaining type(s)')
          + ' reserved above their own min-run so a future round can still pair them)');
      }
    }
    // Work order 61: --first-wave-have-enhanced. Plain words for what is not supported, and a count check per colour before any search.
    if (enhancedOn) {
      const unsupported = [];
      if (maxMode) unsupported.push('--first-combos max');
      if (rearrangeMode) unsupported.push('--rearrange');
      if (convertType !== null) unsupported.push('--convert');
      if (unsupported.length > 0) {
        console.log(`[TOS] ABORT=first-wave-have-enhanced-unsupported not supported together with ${unsupported.join(', ')} (no touch sent)`);
        return;
      }
      const clash = firstWaveHaveEnhancedTypes.filter(t => firstWaveNoTypes.includes(t) || noSolvableTypes.includes(t));
      if (clash.length > 0) {
        console.log('[TOS] ABORT=first-wave-have-enhanced-conflict ' + clash.map(t => TYPE_NAMES[t]).join(',') + ' is also in --first-wave-no or --no-solvable (no touch sent)');
        return;
      }
      const enhInfo = firstWaveHaveEnhancedTypes.map(t => {
        const usable = cells.flat().filter(c => c.type === t && !c.frozen && !c.hurricane && !c.curse);
        return { t, n: usable.length, enh: usable.filter(c => c.enhanced).length };
      });
      console.log('[TOS] FIRST_WAVE_HAVE_ENHANCED_TARGET=' + enhInfo.map(o => `${TYPE_NAMES[o.t]}:${o.enh} enhanced of ${o.n}`).join(','));
      const enhNone = enhInfo.filter(o => o.enh === 0 || o.n < (isTwoMatch(o.t) ? 2 : 3));
      if (enhNone.length > 0) {
        console.log('[TOS] ABORT=first-wave-have-enhanced-impossible ' + enhNone.map(o => o.enh === 0
          ? `no enhanced ${TYPE_NAMES[o.t]} rune is marked on the board (the reader sees enhanced Water, Fire, Light, Dark and Heart; mark an enhanced ${TYPE_NAMES[o.t]} rune with --enhanced-cell x,y)`
          : `only ${o.n} ${TYPE_NAMES[o.t]} runes (a group needs ${isTwoMatch(o.t) ? 2 : 3})`).join('; ') + ' (no touch sent)');
        return;
      }
    }
    // Pre-solve feasibility for --first-attr-combos (same principle as the
    // FIRST_WAVE_HAVE gate,: model EVERY hard constraint, not just a
    // count floor): per attribute type, dissolvable runes exclude frozen/
    // hurricane/cursed, the shield floor keeps 1 shielded rune per color
    // undissolvable in net terms, and types banned from wave 1 contribute 0.
    if (minFirstAttr > 0) {
      let maxAttr = 0;
      for (const t of [0, 1, 2, 3, 4]) {
        if (noSolvableTypes.includes(t) || firstWaveNoTypes.includes(t) || keepTypes.includes(t)) continue;
        const usableCells = cells.flat().filter(c => c.type === t && !c.frozen && !c.hurricane && !c.curse && !(shieldRule !== null && shieldRule.mode === 'clear_none' && c.shield));   // work order 74: see the first-wave-have gate
        const shieldN = shieldRule === null ? usableCells.filter(c => c.shield).length : 0;
        const dissolvable = usableCells.length - (shieldN > 0 ? 1 : 0);
        maxAttr += Math.floor(Math.max(0, dissolvable) / (isTwoMatch(t) ? 2 : 3));
      }
      if (turns !== null) maxAttr = turnRunes.counting(board, flagGrid, turns, { start: startCell, stay: [...keepTypes, ...clearTypes], baseType }).most(t => (t === 5 || [...noSolvableTypes, ...firstWaveNoTypes, ...keepTypes].includes(t) ? Infinity : isTwoMatch(t) ? 2 : 3));   // work order 173
      console.log(`[TOS] FIRST_ATTR_COMBOS_TARGET=${exactAttrMode ? '' : '>='}${minFirstAttr} (attribute=non-Heart groups; max constructible on this board=${maxAttr})`);
      if (maxAttr < minFirstAttr) {
        console.log(`[TOS] ABORT=first-attr-combos-infeasible only ${maxAttr} attribute combo(s) constructible this round (no touch sent)`);
        return;
      }
    }
    // Work order 173 (--convert=start:N): what counting says when N touched runes turn: one type grows by N at most, and only when the route can start on it (turn-runes.js). A rune that is counted although it
    // cannot clear only makes the limit larger, so what is above it is a proof, for any search. The combo policy reads the line CONVERT_ROOM: no step asks for more.
    let turnRoom, turnWhole, turnCounts;
    if (turns !== null) {
      const counts = turnCounts = turnRunes.counting(board, flagGrid, turns, { start: startCell, stay: [...keepTypes, ...clearTypes], baseType });
      const need = (twos, more) => t => ([...noSolvableTypes, ...keepTypes, ...more].includes(t) ? Infinity : (twos ?? []).includes(t) ? 2 : 3);
      if (counts.starts.every(n => n === 0)) {
        console.log('[TOS] ABORT=convert-no-start no plain rune is there to start on: the runes that turn take the type of the start rune, and no recording shows a start on another rune (no touch sent)');
        return;
      }
      const first = counts.most(need(firstTwos, firstWaveNoTypes)), whole = counts.most(need(twoMatch, [])), by = `with ${turns} turned rune${turns === 1 ? '' : 's'} at most`;
      turnRoom = first; turnWhole = whole;
      console.log(`[TOS] CONVERT_ROOM=first:${first} all:${whole} (the most combos that the type counts allow ${by})`);
      for (const [wanted, exact, limit, where] of [[minFirstArg, exactMode, first, 'in the first batch'], [minTotalArg, exactTotalMode, whole, 'in all batches'], [first === 0 && (keepTypes.length > 0 || firstWaveNoTypes.length > 0) ? 1 : 0, false, first, 'in the first batch']]) {
        if (wanted <= limit) continue;
        console.log(`[TOS] NOT_FOUND by count: the type counts allow at most ${limit} combos ${where} ${by}: ${wanted} is out of reach on this board (a wider search cannot change this)`);
        console.log(`[TOS] ABORT=convert-count at most ${limit} combo(s) ${where} ${by}, required ${exact ? 'exactly ' : '>='}${wanted} (no touch sent)`);
        return;
      }
    }
    // Work order 170 (--keep): what counting says before any search. A drag adds no rune, and each combo takes 3 runes of ONE type that is not kept (2 with 2消), so these are proofs: a rune
    // that is counted although it cannot clear (a sealed column, a shield) only makes the limit larger. Nothing else may call "no plan" a proof beside --keep (TargetPlanner.noTarget).
    const allowed = (batch, more) => computeMaxTotalCombosBound(board, { twoMatch: batch === 1 ? firstTwos : twoMatch, noSolvableTypes: [...noSolvableTypes, ...keepTypes, ...more] });
    const free = (count, more) => TYPE_NAMES.map((name, t) => [name, t]).filter(([, t]) => ![...noSolvableTypes, ...keepTypes, ...more].includes(t)).map(([name, t]) => `${name}:${count.counts[t]}`).join(' ') || 'no type is left';
    if (keepTypes.length > 0) {
      const first = allowed(1, firstWaveNoTypes), whole = allowed(0, []);
      if (convertType === null) console.log(`[TOS] KEEP_ROOM=first:${first.bound} all:${whole.bound} (the most combos that the colour counts allow beside the kept types)`);
      if (convertType === null && first.bound === 0) {
        console.log(`[TOS] ABORT=keep-too-few beside the kept ${keepNames} no type has runes enough for a combo of the first batch: ${free(first, firstWaveNoTypes)} (a combo takes ${firstTwos ? '2 or 3' : '3'} runes of one type) (no touch sent)`);
        return;
      }
      for (const [need, exact, limit, more, where] of [[minFirstArg, exactMode, first, firstWaveNoTypes, 'in the first batch'], [minTotalArg, exactTotalMode, whole, [], 'in all batches']]) {
        if (convertType !== null || need <= limit.bound) continue;
        console.log(`[TOS] NOT_FOUND by count: beside the kept ${keepNames} the colour counts allow at most ${limit.bound} combos ${where} (${free(limit, more)}): ${need} is out of reach on this board (a wider search cannot change this)`);
        console.log(`[TOS] ABORT=keep-count at most ${limit.bound} combo(s) ${where} beside the kept ${keepNames}, required ${exact ? 'exactly ' : '>='}${need} (no touch sent)`);
        return;
      }
    } else if (firstWaveNoTypes.length > 0 && convertType === null && !policyStep) {
      // Issue #188: the same count for types that stay out of the first batch only (--first-wave-no). A number of combos that the wave asks for there and that the other types cannot make is said at once, not after
      // the whole search. Not in a step of the combo policy: it tries such numbers by itself, and with what a step did not use its next one could give another plan to a board that has a path.
      const most = allowed(1, firstWaveNoTypes), without = `with no ${firstWaveNoTypes.map(t => TYPE_NAMES[t]).join(',')} in it`;
      if (minFirstArg > most.bound) {
        console.log(`[TOS] NOT_FOUND by count: the colour counts allow at most ${most.bound} combos in the first batch ${without} (${free(most, firstWaveNoTypes)}): ${minFirstArg} is out of reach on this board (a wider search cannot change this)`);
        console.log(`[TOS] ABORT=keep-count at most ${most.bound} combo(s) in the first batch ${without}, required ${exactMode ? 'exactly ' : '>='}${minFirstArg} (no touch sent)`);
        return;
      }
    }
    // Work order 179: the demands of an enemy's shield: what cannot go together, and what counting says before any search. A rune that is counted although it cannot clear only makes the number larger, so
    // these are proofs too. (With the conversion of a card with ONE type nobody counts.)
    const haveTypes = [...new Set([...firstWaveHaveTypes, ...(demands?.equal ?? [])])];   // the types of --equal-groups must each clear in the first batch: the searches for --first-wave-have find them
    const eachType = new Set([...haveTypes, ...firstWaveHaveEnhancedTypes]).size;   // so many types must clear in the first batch, each one: from three on HaveSearch looks first
    // The planner lays no line for a number of runes. But a plan that clears EVERY rune of the type has them, so after the beams it lays the lines of a clear-all. (Not with turned runes: they are not there yet.)
    const plannerClear = demands?.runes && turns === null ? [...new Set([...clearTypes, demands.runes.type])] : clearTypes;
    if (demands !== null) {
      for (const line of shieldDemands.targetLines(demands)) console.log('[TOS] ' + line);
      const counted = turns === null ? null : turnRunes.counting(board, flagGrid, turns, { start: startCell, stay: [...keepTypes, ...clearTypes], baseType });
      const count = t => {
        if (convertType !== null && turns === null) return null;
        const usable = cells.flat().filter(c => c.type === t && !c.frozen && !c.hurricane && !c.curse && !(shieldRule !== null && shieldRule.mode === 'clear_none' && c.shield)).length;
        const floor = shieldRule === null && cells.flat().some(c => c.type === t && c.shield && !c.frozen && !c.hurricane) ? 1 : 0;   // (without a rule one shielded rune of each colour stays)
        return usable - floor + (counted !== null && counted.starts[t] > 0 ? turns : 0);
      };
      const max = [['--first-combos', maxMode], ['--total-combos', maxTotalMode]].filter(([, on]) => on).map(([option]) => option);
      const no = shieldDemands.impossible(demands, {
        keep: keepTypes, no: firstWaveNoTypes, dead: noSolvableTypes, have: [...firstWaveHaveTypes, ...firstWaveHaveEnhancedTypes, ...clearTypes.filter(t => cells.flat().some(c => c.type === t && !c.frozen && !c.hurricane))],
        floors: [['--first-combos', minFirstArg], ['--first-attr-combos', minFirstAttr], ['--total-combos', minTotalArg]], max,
        unsupported: [['--rearrange', rearrangeMode], ['--dissolve-later', dissolveLaterCells.length > 0]].filter(([, on]) => on).map(([option]) => option),
      }, count, (t, first) => ((first ? firstTwos : twoMatch) ?? []).includes(t) ? 2 : 3, turns === null ? '' : ` with ${turns} turned rune${turns === 1 ? '' : 's'} at most`);
      if (no !== null) {
        if (no.proof) console.log(`[TOS] NOT_FOUND by count: ${no.proof} (a wider search cannot change this)`);
        console.log(`[TOS] ABORT=${no.abort} (no touch sent)`);
        return;
      }
    }
    // Work order 170: how many of the wished runes can clear at all, and the most that a plan can be worth, by count: no worth rung runs when there is hardly anything left to gain.
    let wishRoom = 0, worthMost = keepTypes.length > 0 && convertType === null ? computeMaxTotalCombosBound(board, { twoMatch, noSolvableTypes: [...noSolvableTypes, ...keepTypes] }).bound : Infinity;
    if (wish !== null) {
      const counts = computeMaxTotalCombosBound(board, { twoMatch: wish.first ? firstTwos : twoMatch, noSolvableTypes: [...noSolvableTypes, ...keepTypes, ...(wish.first ? firstWaveNoTypes : [])] });
      wishRoom = preferTypes.reduce((n, t) => n + (counts.perColour[t] > 0 ? counts.counts[t] : 0), 0);
      let most = counts.bound;
      if (turns !== null) {   // work order 173: the type of the start rune grows by the turned runes, so a wished one counts with them when the route can start on it. (Without this line the policy never looked for the wish)
        const wished = preferTypes.filter(t => ![...noSolvableTypes, ...keepTypes, ...(wish.first ? firstWaveNoTypes : [])].includes(t));
        wishRoom = Math.min(30, wished.reduce((n, t) => n + turnCounts.all[t], 0) + (wished.some(t => turnCounts.starts[t] > 0) ? turns : 0));
        most = wish.first ? turnRoom : turnWhole;
      }
      if (convertType === null || turns !== null) {
        worthMost = planWorth(most, 0, wishRoom);
        console.log(`[TOS] PREFER_ROOM=${wishRoom} of the wished runes and ${most} combos (so many can clear at all, by the colour counts)`);
      } else wishRoom = 30;   // (the conversion of a card with ONE type changes the colours: no count)
    }
    if (mostLimit > 0 && wish === null) worthMost = Math.min(worthMost, mostLimit);   // work order 179: so many combos, and all of it sure
    // Work order 112: a total-combo demand that the colour counts rule out is reported at once (no search can change it): every combo takes 3 runes of one colour
    // (2 with --2-match), a drag adds no rune, so the colour counts give a hard upper bound (algorithm.js computeMaxTotalCombosBound). Not with --convert (it changes colours).
    if (minTotalArg > 0 && convertType === null) {
      const cb = computeMaxTotalCombosBound(board, { twoMatch, noSolvableTypes });
      const perColour = cb.counts.map((c, t) => `${TYPE_NAMES[t]}:${c}`).join(' ');
      if (exactTotalMode) console.log(`[TOS] TOTAL_COMBOS_TARGET=${minTotalArg} (exactly; the colour counts allow at most ${cb.bound} combos in all batches: ${perColour})`);
      if (cb.bound < minTotalArg) {
        console.log(`[TOS] NOT_FOUND by count: the colour counts allow at most ${cb.bound} combos in all batches (${perColour}; a combo takes ${twoMatch ? '2 or 3' : '3'} runes of one colour and a drag adds no rune): ${minTotalArg} is out of reach on this board (a wider search cannot change this)`);
        console.log(`[TOS] ABORT=total-combos-infeasible at most ${cb.bound} combo(s) on this board, required ${exactTotalMode ? 'exactly ' : '>='}${minTotalArg} (no touch sent)`);
        return;
      }
    }
    // --workers N: shard the beam search across worker_threads (phone/
    // parallel.js). Work order 134: N is the logical split (default 15 on every machine: the plan must not depend on the CPU count);
    // --threads N says how many shards run at once (default cores - 1, speed only). 1 = exact sequential solve. The beam
    // is PARTITIONED per worker (beamWidth/N each), so results can differ
    // slightly from --workers 1 in either direction — wall time ~1/N.
    // RearrangeSolver itself (plain --rearrange, no --convert) is still
    // sequential-only — the single-component beam search has no
    // natural item-list to shard the way DoraSolver/TargetPlanner do.
    // --rearrange + --convert DOES shard now: solveRearrangeConvertAware's
    // conversionCandidates loop distributes across a persistent worker pool.
    const workers = Math.max(1, Number(argValue('--workers') ?? 0) || defaultWorkers());
    const threadsArg = argValue('--threads');
    if (threadsArg !== null) {
      if (!/^[1-9][0-9]{0,3}$/.test(String(threadsArg))) throw new Error('--threads must be a whole number from 1 to 9999 (how many shards run at once; speed only).');
      setThreads(Number(threadsArg));
    }
    if (!rearrangeMode || convertType !== null) {
      console.log(`[TOS] WORKERS=${workers}` + (workers > 1 ? ` (${rearrangeMode ? 'conversion candidates sharded across a persistent pool' : `beam sharded ~${Math.ceil(Number(argValue('--beam') ?? 200) / workers)}/worker`}; --workers 1 for exact sequential)` : ''));
    }
    // Work order 59: --max-moves N is the route limit in cells (the caller derives it from the move time and the touch
    // profile: turn.py / spin.sh). The solver never returns a longer route: every maxPath below is cut to it.
    // --beam / --max-path given on the command line PIN the search (no escalation ladder). Without them a missed floor is
    // retried by itself up a ladder of beam and maxPath inside one work budget (--search-states N states, --search-ms N
    // milliseconds, 0 = no time cap).
    const maxMovesRaw = argValue('--max-moves');
    if (maxMovesRaw !== null && !/^[1-9][0-9]{0,2}$/.test(String(maxMovesRaw))) throw new Error('--max-moves must be a whole number of cells, 1 to 999');
    const maxMoves = maxMovesRaw === null ? Infinity : Number(maxMovesRaw);
    // Work order 61 (review 59, M2): --route-room N is what the move time and the touch profile would allow, when a stage plan's max-path made
    // --max-moves smaller. Only the NOT_FOUND text reads it (it must name the plan's max-path, not the move time, as the cause).
    const routeRoomRaw = argValue('--route-room');
    if (routeRoomRaw !== null && !/^[1-9][0-9]{0,2}$/.test(String(routeRoomRaw))) throw new Error('--route-room must be a whole number of cells, 1 to 999');
    const routeRoom = routeRoomRaw === null ? null : Number(routeRoomRaw);
    const capPath = p => Math.min(p, maxMoves);
    const ladder = turns !== null ? TURN_LADDER : oneTouch ? ONE_TOUCH_LADDER : SEARCH_LADDER;   // work order 173, issue #170
    const searchStatesRaw = argValue('--search-states'), searchMsRaw = argValue('--search-ms');
    if ((searchStatesRaw !== null && !/^[1-9][0-9]{0,9}$/.test(String(searchStatesRaw))) || (searchMsRaw !== null && !/^[0-9]{1,6}$/.test(String(searchMsRaw)))) {
      throw new Error('--search-states must be a positive whole number of states, --search-ms a whole number of milliseconds (0 = no time cap)');
    }
    const searchStates = searchStatesRaw === null ? DEFAULT_SEARCH_STATES : Number(searchStatesRaw);
    const searchMs = searchMsRaw === null ? DEFAULT_SEARCH_MS : Number(searchMsRaw);
    // --ladder (turn.py with a stage plan): beam and max-path are then the FIRST search only; the ladder still runs (rungs that are not
    // wider than the first search are skipped). Without it they pin the search.
    const ladderFlag = process.argv.includes('--ladder');
    const pinned = (argValue('--beam') !== null || argValue('--max-path') !== null) && !ladderFlag;
    const first0 = {beam: Number(argValue('--beam') ?? 200), maxPath: capPath(Number(argValue('--max-path') ?? 30))};
    // Hint for the abort lines further down: without a pin the ladder has already run (see the NOT_FOUND line).
    // Work order 61: a first-runes target that colour counts rule out (no search can change that), said in plain words.
    const countProof = minFirstRunes > 0 && !rearrangeMode
      ? ExactRunesSearch.impossible(board, { minFirstRunes, exactFirstRunes: exactRunesMode, sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, firstWaveNoTypes, convertType, hazardPositions })
      : null;
    const retryHint = countProof ? `cannot be met: ${countProof}` : pinned ? 'try a wider --beam and/or --max-path' : 'the escalation ladder already ran: see NOT_FOUND above';
    if (ladderFlag) console.log(`[TOS] LADDER=on first search beam=${first0.beam} maxPath=${first0.maxPath} (given by the stage plan; the ladder widens it by itself)`);
    else if (pinned) console.log(`[TOS] LADDER=off (--beam/--max-path pin the search)`);
    if (maxMovesRaw !== null) console.log(`[TOS] MAX_MOVES=${maxMoves} (route limit in cells from the caller; the solver never returns a longer route)`);
    // Work order 112: an EXACT total-combo demand steers and qualifies in every solver call (a floor `N+` does not: it keeps the first search and the ladder of work order 70 unchanged and
    // is helped only by the wide rungs after them).
    // Work order 173: with turned runes each search is steered toward as many combos of the first batch as the type counts allow, without a demand (30 boards, one beam: 7.9 combos become 8.2, and 3.7 in the first
    // batch 5.5). Not when the wave asks for an exact number there, or for a number of runes.
    const totalDemand = { ...(exactTotalMode ? { minTotalCombos: minTotalArg, exactTotalCombos: true } : {}), ...(turns !== null && !exactMode && minFirstRunes === 0 && !demands?.most ? { steerFirstCombos: turnRoom } : {}) };   // (work order 179: nor when it asks for few combos)
    const t0 = Date.now();
    let sol, engine, rearrangeDrags = null;
    let step0Work = 0;                                   // states the first (unescalated) search used
    let reached = {beam: Number(argValue('--beam') ?? 200), maxPath: capPath(Number(argValue('--max-path') ?? 30))};
    let plannerImpossible = false;                        // the planner proved the demand impossible by counting (no search limit involved)
    let step0Planner = null;                              // beam and maxPath of the planner run of the first search
    const makePlannerOpts = (beamWidth, maxPath, extra = {}) => ({
        sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null,
        // Attr-only requests reuse the combo-count construction with Heart
        // excluded from color assignment (TargetPlanner.attrTarget), so the
        // planner needs a combo target of at least the attr demand.
        minFirstCombos: minFirstArg || minFirstAttr, exact: exactMode,
        minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        convertType, convertCount, wantGroupType, wantGroupSize,
        beamWidth, maxPath,
        startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, reserveTypes, noSolvableTypes, hazardPositions,
        ...extra,
    });

    // Work order 86: --dissolve-later has its own search (phone/dissolve-later.js); these modes build the plan another way and are refused.
    if (dissolveLaterCells.length > 0) {
      const unsupported = [['--rearrange', rearrangeMode], ['--convert', convertType !== null], ['--fire-route', fireRoute > 0], ['--first-combos max', maxMode],
        ['--first-runes', minFirstRunes > 0], ['--want-group', wantGroupType !== null], ['--first-wave-have-enhanced', enhancedOn]].filter(([, on]) => on).map(([n]) => n);
      if (unsupported.length) {
        console.log(`[TOS] ABORT=dissolve-later-unsupported ${unsupported.join(', ')} cannot be combined with --dissolve-later (no touch sent)`);
        return;
      }
    }

    if (rearrangeMode) {
      // No path/moves/startX/startY (there is no single drag) — sol carries
      // only the fields the SHARED post-solve gates below actually read
      // (board/score/comboCount/firstCombos/firstAttrCombos/firstRunes/
      // firstClearedByType/chains), plus a synthetic moves/path pair sized
      // to whether ANY drag was planned, so the existing empty-solution
      // guard (`sol.moves.length === 0`) and start/end-pin check (skipped
      // entirely here since rearrangeMode already rejected --start/--end at
      // parse time) keep working completely unmodified.
      const rearrangeOptions = {
        sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null,
        minFirstCombos: minFirstArg, exactFirstCombos: exactMode,
        minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        minFirstRunes, exactFirstRunes: exactRunesMode,
        wantGroupType, wantGroupSize,
        twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes, reserveTypes, noSolvableTypes, hazardPositions,
        rearrangeBeamWidth, rearrangeMaxSteps,
      };
      if (convertType !== null) {
        // (2026-07-11, User-requested: guarantee perfection — teach the
        // solver to build a target that ALREADY accounts for the forced
        // first-drag conversion, rather than choosing a target first and
        // patching around conversion afterward (proven by
        // exhaustive testing to have a real ceiling — the target itself may
        // structurally have no compatible first drag, so no amount of
        // first-drag cleverness recovers it). solveRearrangeConvertAware
        // tries several candidate first-drag corridors and, for EACH,
        // solves the demand completely FRESH starting from "the board as it
        // would look right after that forced conversion" — so conversion
        // becomes part of target selection, not a disruption to route
        // around. GUARANTEED exactly realizable once found (see its doc
        // comment) — but correctness-first, not yet speed-tuned (User-
        // confirmed: optimize speed once it's confirmed working); each of
        // up to `conversionCandidates` (default 24) tried candidates costs
        // a full solve, so this can take several seconds to tens of
        // seconds depending on the board/demand.
        // --workers (2026-07-11, User-requested): distributes the
        // conversionCandidates loop across worker_threads via a persistent
        // pool (phone/parallel.js) — a small sequential prefix runs
        // in-process first (cheap insurance for the common case where an
        // early candidate already satisfies the demand), only fanning out
        // to K workers once that prefix is exhausted without success.
        // Work order 134: the pool commits the candidates in LIST order (phone/parallel.js commitInOrder; before: the first worker that
        // answered with a satisfying candidate won, a race). The answer is the one of the sequential function on every machine; a
        // satisfying candidate waits for the candidates before it, so the numbers below (measured with the old rule) are an upper mark.
        // Measured live: no regression on easy/early-success boards, real
        // ~2-2.8x speedup at workers=4/8 on genuinely hard boards where
        // every candidate must be tried (171.6s -> 85.2s -> 61.6s). See
        // for the two earlier designs that DIDN'T work
        // and why, before assuming a bigger workers count is automatically
        // better.
        const conversionCandidates = Number(argValue('--rearrange-conversion-candidates') ?? 0) || undefined;
        const convertOptions = {
          ...rearrangeOptions, convertType, convertCount,
          conversionCandidates,
          coverageMaxAttempts: Number(argValue('--rearrange-coverage-attempts') ?? 0) || undefined,
        };
        const convertResult = workers > 1
          ? await solveRearrangeConvertAwareParallel(board, convertOptions, workers)
          : solveRearrangeConvertAware(board, convertOptions);
        rearrangeDrags = convertResult.drags;
        const finalSim = BoardSimulator.resolve(convertResult.board.clone(), { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
        sol = {
          board: convertResult.board, score: finalSim.totalCombos * 4, comboCount: finalSim.totalCombos,
          firstCombos: finalSim.firstCombos, firstAttrCombos: finalSim.firstAttrCombos,
          firstRunes: finalSim.firstRunes, firstClearedByType: finalSim.firstClearedByType,
          chains: finalSim.chains,
          moves: rearrangeDrags.length > 0 ? ['rearranged'] : [],
          path: [{x: rearrangeDrags[0]?.startX ?? 0, y: rearrangeDrags[0]?.startY ?? 0}],
          startX: rearrangeDrags[0]?.startX ?? 0, startY: rearrangeDrags[0]?.startY ?? 0,
        };
        engine = convertResult.engine;
      } else {
        const rs = new RearrangeSolver(board, rearrangeOptions);
        const result = rs.solve();
        // Missed-demand check, mirroring the single-drag DoraSolver
        // escalation trigger: must run against the REAL final board
        // (post-decompose), not an aspirational target.
        const rsClearTotals = t => board.grid.reduce((n, row) => n + row.filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, 0);
        const demandMissed = sim =>
          (minFirstArg > 0 && (exactMode ? sim.firstCombos !== minFirstArg : sim.firstCombos < minFirstArg)) ||
          (minFirstAttr > 0 && (exactAttrMode ? sim.firstAttrCombos !== minFirstAttr : sim.firstAttrCombos < minFirstAttr)) ||
          (minFirstRunes > 0 && (exactRunesMode ? sim.firstRunes !== minFirstRunes : sim.firstRunes < minFirstRunes)) ||
          clearTypes.some(t => sim.firstClearedByType[t] < rsClearTotals(t)) ||
          firstWaveHaveTypes.some(t => sim.firstClearedByType[t] === 0);
        const realize = candidateResult => {
          const decomposed = decomposeRearrangement(board, candidateResult.board, candidateResult.movableCells);
          const sim = BoardSimulator.resolve(decomposed.board.clone(), { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
          return {decomposed, sim, missed: demandMissed(sim)};
        };
        let real = realize(result);
        let plannerEngine = null;
        if (real.missed) {
          const planner = new RearrangeCoveragePlanner(board, {
            sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes,
            clearTypes, firstWaveNoTypes, firstWaveHaveTypes, wantGroupType, wantGroupSize,
            minFirstRunes, exactFirstRunes: exactRunesMode,
            coverageMaxAttempts: Number(argValue('--rearrange-coverage-attempts') ?? 0) || undefined,
          });
          const planned = planner.solve();
          if (planned.solution) {
            const plannerReal = realize(planned.solution);
            if (!plannerReal.missed || plannerReal.sim.firstRunes > real.sim.firstRunes) {
              real = plannerReal;
              plannerEngine = `RearrangeCoveragePlanner(attempts=${planned.attempts})`;
            }
            if (plannerReal.missed) {
              console.log(`[TOS] PLANNER=${plannerEngine ? 'improved-but-still-short' : 'no-improvement'} constructed tiling still misses the demand (firstRunes=${plannerReal.sim.firstRunes})`);
            }
          } else {
            console.log(`[TOS] PLANNER=failed reason=${planned.reason} (constructed 1 candidate tiling, ${planned.attempts} backtracking attempts total; NOT a proof of infeasibility — try --rearrange-coverage-attempts for a wider search)`);
          }
        }
        rearrangeDrags = real.decomposed.drags;
        sol = {
          board: real.decomposed.board, score: real.sim.totalCombos * 4, comboCount: real.sim.totalCombos,
          firstCombos: real.sim.firstCombos, firstAttrCombos: real.sim.firstAttrCombos,
          firstRunes: real.sim.firstRunes, firstClearedByType: real.sim.firstClearedByType,
          chains: real.sim.chains,
          moves: rearrangeDrags.length > 0 ? ['rearranged'] : [],
          path: [{x: rearrangeDrags[0]?.startX ?? 0, y: rearrangeDrags[0]?.startY ?? 0}],
          startX: rearrangeDrags[0]?.startX ?? 0, startY: rearrangeDrags[0]?.startY ?? 0,
        };
        engine = plannerEngine ?? `RearrangeSolver(drags=${rearrangeDrags.length},movable=${result.movableCells.length})`;
      }
    } else if (dissolveLaterCells.length > 0) {
      // Work order 86: the plan comes from the search of phone/dissolve-later.js (below, after planMissed). The first search is empty here: no route yet.
      for (const p of dissolveLaterCells) {
        const at = priorityCells.findIndex(q => q.x === p.x && q.y === p.y);
        if (at >= 0) { priorityCells.splice(at, 1); console.log(`[TOS] DISSOLVE_LATER_PRIORITY=${p.x},${p.y} had a first-batch priority (electric or iced mark): dropped, this rune must dissolve LATER`); }
      }
      const stalls = [];
      for (const p of dissolveLaterCells) {
        const info = stallInfo(board, p, { twoMatch: BoardSimulator.twosIn(2, twoMatch), noSolvableTypes, FROZEN, baseType });   // (the marked rune dissolves in batch 2 or later)
        if (info.why) stalls.push({ p, info });
      }
      if (stalls.length) {
        for (const { p, info } of stalls) {
          const name = info.type >= 0 ? TYPE_NAMES[info.type] : '?';
          const reason = info.why === 'few' ? `the board has ${info.count} ${name} runes and a group needs ${info.need}`
            : info.why === 'frozen' ? 'the rune is frozen (a frozen rune never dissolves in one drag)' : `${name} is a blocked colour this turn (--no-solvable)`;
          console.log(`[TOS] DISSOLVE_LATER_STALL=${p.x},${p.y} ${name}:${info.count}/${info.need} (${reason}: the marked rune cannot dissolve this turn)`);
        }
        console.log('[TOS] DISSOLVE_LATER_RESULT=' + stalls.map(({ p }) => `${p.x},${p.y}:stall`).join(' ') + ' MISS');
        console.log('[TOS] ABORT=dissolve-later-stall no damage is possible this turn: play a STALL move instead (run again without --dissolve-later, keep --first-wave-no, add --stop-cell ' + dissolveLaterCells.map(p => `${p.x},${p.y}`).join('+') + ' --no-end-cell ' + dissolveLaterCells.map(p => `${p.x},${p.y}`).join('+') + ' so that the route does not cross or end on the shocked rune; no damage this turn) (no touch sent)');
        return;
      }
      // Review 86 round 2 (Medium): the colour of the shocked rune is the colour of the defender's skill (a first-batch group of it sets the team attack to 0). The ban must be
      // named: without --first-wave-no of that colour the plan could dissolve it in batch 1 and still say ok. A strict refusal, no flag to allow it.
      const unbanned = dissolveLaterCells.filter(p => !firstWaveNoTypes.includes(baseType(board.get(p.x, p.y))));
      if (unbanned.length) {
        console.log('[TOS] ABORT=dissolve-later-colour ' + unbanned.map(p => `the marked rune at ${p.x},${p.y} is ${TYPE_NAMES[baseType(board.get(p.x, p.y))]}`).join('; ')
          + ` and its colour is not in --first-wave-no: a first-batch group of it sets the team attack to 0. Add --first-wave-no=${[...new Set(unbanned.map(p => TYPE_LETTERS[baseType(board.get(p.x, p.y))]))].join(',')} (no touch sent)`);
        return;
      }
      sol = {startX: 0, startY: 0, path: [{x: 0, y: 0}], moves: [], score: 0, comboCount: 0, firstCombos: 0, firstAttrCombos: 0, firstRunes: 0, firstClearedByType: Array(6).fill(0), chains: 0, board: board.clone()};
      engine = 'DissolveLaterSearch';
    } else if (rungsOnly) {
      sol = {startX: 0, startY: 0, path: [{x: 0, y: 0}], moves: [], score: 0, comboCount: 0, firstCombos: 0, firstAttrCombos: 0, firstRunes: 0, firstClearedByType: Array(6).fill(0), chains: 0, board: board.clone()};
      engine = 'none';   // (work order 170: the worth rungs below bring the plan of this step)
    } else if (minFirstRunes > 0) {
      sol = await solveDoraParallel(board, {
        beamWidth: Number(argValue('--beam') ?? 200),
        maxPath: capPath(Number(argValue('--max-path') ?? 30)),
        sealedColumns: sealedCols,
        flags: hasFlags ? flagGrid : null, priorityCells,
        minFirstRunes, exactFirstRunes: exactRunesMode,
        minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        convertType, convertCount, wantGroupType, wantGroupSize,
        startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
      }, workers);
      step0Work += sol.workStates || 0;
      engine = `DoraSolver(firstRunes${exactRunesMode ? '==' : '>='}${minFirstRunes})`;
    } else if (maxMode) {
      // Find the highest achievable first-wave count (bound -> planner -> baseline).
      // plannerBeamWidth is a CEILING, not a fixed width: solveClearAllParallel
      // escalates internally (300 -> 2000 -> 8000 -> ... up to this ceiling),
      // so passing the full --beam here is safe and correct — a hard dual
      // start+end pin can genuinely need beam 8000+ to route at all (a fixed
      // cap of 2000 silently MISSed a solvable 5/5 case).
      const res = await solveMaxFirstCombosParallel(board, {
        sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells,
        beamWidth: Number(argValue('--beam') ?? 200),
        maxPath: capPath(Number(argValue('--max-path') ?? 30)),
        plannerBeamWidth: Math.max(300, Number(argValue('--beam') ?? 0)),
        plannerMaxPath: capPath(Math.max(60, Number(argValue('--max-path') ?? 0))), ...(turns === null ? {} : { turnRoom }),
        minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        convertType, convertCount, wantGroupType, wantGroupSize,
        startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, reserveTypes, noSolvableTypes, hazardPositions,
      }, workers);
      sol = res.solution;
      engine = `MaxFirstCombos(achieved=${res.achieved}/bound=${res.bound})`;
    } else {
      // Work order 47 (backlog A2b): three or more --first-wave-have colours use the targeted search first.
      // It replays every plan with the full simulator; when it finds none, the ordinary solver below runs as before.
      // Strict: the search knows no combo, attribute-combo or want-group target; with one of those the old solver runs.
      if (eachType >= 3 && minFirstArg === 0 && minFirstAttr === 0 && wantGroupType === null) {
        // Work order 179: beside a demand of a shield a narrower beam and a longer route, inside the budget of the call (32 boards with five enhanced types: 2000/60 finds 29 of the 31 paths that
        // are known, 2000/30 finds 22). The search for --first-wave-have alone stays as it was.
        const shielded = demands !== null || enhancedOn;
        const hs = new HaveSearch(board, {
          haveBeamWidth: Math.max(shielded ? 2000 : 4000, Number(argValue('--beam') ?? 0)),
          maxPath: capPath(Number(argValue('--max-path') ?? (shielded ? 60 : 30))),
          ...(shielded ? { maxStates: searchStates, deadline: searchMs > 0 ? t0 + searchMs : Infinity } : {}),
          sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null,
          convertType, convertCount, startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes,
          firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
        });
        sol = hs.solve();
        step0Work += hs.stats.states;
        console.log(`[TOS] HAVE_SEARCH_STATES=${hs.stats.states} (work done; ${hs.stats.ms} ms is information only)`);
        if (sol) engine = `HaveSearch(colours=${eachType},evaluated=${hs.stats.evaluated})`;
        else console.log('[TOS] HAVE_SEARCH=none found; trying the ordinary solver');
      }
      if (!sol) {
      sol = await solveDoraParallel(board, {
        beamWidth: Number(argValue('--beam') ?? 200),
        maxPath: capPath(Number(argValue('--max-path') ?? 30)),
        sealedColumns: sealedCols,
        flags: hasFlags ? flagGrid : null, priorityCells,
        minFirstCombos: minFirstArg, exactFirstCombos: exactMode, ...totalDemand,
        minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        convertType, convertCount, wantGroupType, wantGroupSize,
        startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
      }, workers);
      step0Work += sol.workStates || 0;
      engine = 'DoraSolver';
      }
    }

    // Work order 59: every miss check takes the plan to judge (default: the current plan), so the ladder can judge candidates.
    const missesTarget = (s = sol) => exactMode ? s.firstCombos !== minFirstArg : s.firstCombos < minFirstArg;
    const attrMissesTarget = (s = sol) => minFirstAttr > 0
      && (exactAttrMode ? s.firstAttrCombos !== minFirstAttr : s.firstAttrCombos < minFirstAttr);
    // DoraSolver's beam often can't gather a scattered scarce type into its
    // dissolving group(s), so clear-all MISSes; detect it to trigger the
    // constructive coverage planner (which CAN, unlike a wider beam).
    const clearAllMissed = (s = sol) => {
      if (clearTypes.length === 0) return false;
      const sim = BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      // Count shielded/cursed cells of type t too (both dissolve
      // normally — shield forbids the per-color count reaching zero, curse
      // forbids the specific rune ever dissolving, but either way they're
      // still "owed" runes of that color for clear-all counting purposes).
      return clearTypes.some(t => sim.firstClearedByType[t] < owed(t, s.board));
    };
    const firstWaveNoMissed = (s = sol) => {
      if (firstWaveNoTypes.length === 0) return false;
      const sim = BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      return firstWaveNoTypes.some(t => sim.firstClearedByType[t] > 0);
    };
    const firstWaveHaveMissed = (s = sol) => {
      if (firstWaveHaveTypes.length === 0) return false;
      const sim = BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      return firstWaveHaveTypes.some(t => sim.firstClearedByType[t] === 0) || sim.reserveViolated;
    };

    // Work order 86: every --dissolve-later rune must dissolve in batch 2 or later (the plan's own drag board, no skyfall).
    const dissolveLaterSimOptions = { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes };
    const dissolveLaterMissed = (s = sol) => dissolveLaterCells.length > 0 && !trackMarks(s.board, dissolveLaterCells, dissolveLaterSimOptions).batchOf.every(b => b >= 2);

    // Work order 170 (--keep): judged on the board that the plan leaves, through every batch, by the simulator and not by the claim of the search. A plan that clears nothing is no plan either.
    const keepMissed = (s = sol) => keepTypes.length > 0 && !keepOk(BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes }), keepTypes);

    // Part 2 (天降): in how many of FALLS played falls every kept rune of now stays, and what a plan is worth (algorithm.js: planWorth). The ladder and the total rungs compare plans by it; without --keep by the
    // combos, as before. (Work order 179: and in how many of them --most-combos holds.)
    const keepFalls = (s, falls, seed = FALL_SEED) => playFalls(s.board, keepTypes, { falls, seed, sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, most: mostLimit });
    const simOf = s => BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes });
    const wishedBy = s => wishedOf(simOf(s), wish), lockedBy = s => { const all = avoidClearTypes.length === 0 ? null : simOf(s).totalClearedByType; return avoidClearTypes.reduce((n, t) => n + all[t], 0); };   // (issue #96: the locked runes that a plan clears)
    const worthOf = s => {
      if ((keepTypes.length === 0 && wish === null && avoidClearTypes.length === 0 && !valued) || s.moves.length === 0) return s.comboCount;
      if (s.value === undefined) {
        const played = keepTypes.length === 0 && mostLimit === 0 ? null : keepFalls(s, 200), lost = n => (played === null ? 0 : 1 - n / played.falls);
        s.value = planWorth(wish !== null && wish.first ? s.firstCombos : s.comboCount, lost(played?.stay), wishedBy(s), lockedBy(s), mostLimit > 0 ? lost(played.holds) : 0, laterRunes(s));
      }
      return s.value;
    };
    /** Work order 179: the demands of the shield that a plan misses, by their names, judged as the kept types above; and does it have the runes of --type-runes only together with a later batch? */
    const demandsMissed = s => (demands === null ? [] : shieldDemands.missed(simOf(s), demands, demandsOk));
    const laterRunes = s => !!demands?.runes && needsLater(simOf(s), demands);

    /** Of two plans that are worth the same: the shorter route. With turned runes (work order 173) first the one with more combos in the first batch, as the combo policy ranks its steps. */
    const sooner = (a, b) => (turns !== null && a.firstCombos !== b.firstCombos ? a.firstCombos > b.firstCombos : a.moves.length < b.moves.length);

    const shieldRuleMissed = (s = sol) => {
      if (shieldRule === null) return false;
      return !shieldRuleOk(BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null }));
    };

    const firstWaveHaveEnhancedMissed = (s = sol) => {
      if (firstWaveHaveEnhancedTypes.length === 0) return false;
      const sim = BoardSimulator.resolve(s.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null, trackEnhanced: true });
      return firstWaveHaveEnhancedTypes.some(t => sim.firstEnhancedByType[t] === 0);
    };

    // Guarantee escalation: if beam search misses the first-combo target OR a
    // clear-all demand, the planner constructs it (or proves it impossible).
    // Not applicable to --rearrange: RearrangeSolver already searches
    // permutations directly, and TargetPlanner's drag-PATH routing doesn't
    // apply to a multi-drag rearrangement — RearrangeSolver's own best-effort
    // result stands as-is (same "no dedicated planner yet" scope decision
    // documented on wantGroupType).
    // Work order 61: the planner builds target boards from plain colours and knows no enhanced identity: it never runs with the enhanced demand.
    // Work order 170: beside --keep a number of combos goes to the ladder at once: its beams come first there and the planner after them. (30 boards, 400,000 states, one to three kept types: with the planner
    // here 5.7, 4.7 and 3.5 combos, without it 6.0, 5.0 and 3.8, for 70 percent of the work.) A clear-all or a must-clear needs the lines of the planner, so there it stays.
    // Work order 173: so does every wave with turned runes: the lines of the planner are laid with the runes of now, and the turned ones are not there yet.
    // Work order 179: and so does a wave with a demand of a shield. Its lines of three for equal groups come after the beams too: on boards with five such types they used up the work that the wide beams need.
    // Issue #170: and so does one with routes that enter no cell two times: hardly a target of the planner can be reached by such a route.
    const beamsFirst = turns !== null || oneTouch || (keepTypes.length > 0 || demands !== null) && clearTypes.length === 0 && firstWaveHaveTypes.length === 0;
    if (!beamsFirst && !rungsOnly && !rearrangeMode && !maxMode && dissolveLaterCells.length === 0 && minFirstRunes === 0 && firstWaveHaveEnhancedTypes.length === 0 && ((minFirstArg > 0 && missesTarget()) || attrMissesTarget() || clearAllMissed() || firstWaveNoMissed() || firstWaveHaveMissed() || demandsMissed(sol).includes('equal-groups'))) {
      // plannerBeam is a CEILING: solveClearAllParallel escalates internally
      // (300 -> 2000 -> 8000 -> ... up to this value), so it stays fast on
      // easy/no-pin cases (routes at 300) while still succeeding on a
      // hard dual start+end pin that needs far more width to route at all
      // (measured live: 2000/4000 routing-failed, 8000 succeeded on a
      // solvable 5/5 case — a flat 2000 cap silently MISSed it).
      const plannerBeam = Math.max(300, Number(argValue('--beam') ?? 0));
      const plannerMaxPath = capPath(Math.max(60, Number(argValue('--max-path') ?? 0)));
      const plannerOpts = makePlannerOpts(plannerBeam, plannerMaxPath);
      step0Planner = {beam: plannerBeam, maxPath: plannerMaxPath};
      reached = {beam: Math.max(reached.beam, plannerBeam), maxPath: Math.max(reached.maxPath, plannerMaxPath)};
      // Clear-all and first-wave-have coverage targets are independent
      // routing problems — shard them across the same worker pool; the
      // combo-target planner path stays sequential (it early-returns on the
      // first routed target).
      const planned = clearTypes.length
        ? await solveClearAllParallel(board, plannerOpts, workers)
        : haveTypes.length
          ? await solveHaveParallel(board, plannerOpts, workers)
          : new TargetPlanner(board, plannerOpts).solve();
      step0Work += planned.workStates || 0;
      if (!planned.solution && planned.reason === 'no-feasible-target') plannerImpossible = true;
      if (planned.solution) {
        sol = planned.solution;
        engine = clearTypes.length ? `TargetPlanner(clear-all,combos=${planned.solution.comboCount})`
          : haveTypes.length ? `TargetPlanner(first-wave-have,combos=${planned.solution.comboCount})`
          : `TargetPlanner(target#${planned.targetsTried})`;
      } else {
        console.log('[TOS] PLANNER=failed reason=' + planned.reason + (planned.reason === 'routing-failed'
          ? ` (targets exist; escalated routing up to beam=${plannerBeam} maxPath=${plannerMaxPath} (${planned.targetsTried} target-attempts total); ${pinned ? '--beam/--max-path pin the search, so no ladder follows' : 'the escalation ladder follows by itself'})`
          : planned.reason === 'no-target-of-threes' ? ` (the planner lays lines of three, and a colour clears in twos here: this proves nothing; ${pinned ? '--beam/--max-path pin the search, so no ladder follows' : 'the escalation ladder follows by itself'})`
          : planned.reason === 'no-target-in-part' ? ` (the planner laid no target, and it looked at a part of the possibilities only: this proves nothing; ${pinned ? '--beam/--max-path pin the search, so no ladder follows' : 'the escalation ladder follows by itself'})`
          : planned.reason === 'no-target-beside-kept' ? ` (the planner laid no target beside the kept runes; it looks at a part of the places only: this proves nothing; ${pinned ? '--beam/--max-path pin the search, so no ladder follows' : 'the escalation ladder follows by itself'})`
          : ' (demand provably impossible on this board)'));
      }
    }

    // ---- Work order 59: automatic escalation ladder ----
    // A plan "meets the floor" when every demand below holds and the route is not longer than --max-moves. Judged by the
    // same checks as the aborts further down, on the plan itself (not on the solver's own claim).
    const planMissed = (s) => {
      const why = [];
      const pins = startCell || endCells || avoidEndCells.length > 0;
      if (s.moves.length === 0 && (pins || hazardPositions.length > 0 || shieldCellsList.length > 0 || curseCells.length > 0)) why.push('no-route');
      if (s.moves.length > maxMoves) why.push('route-too-long');
      if (!maxMode && minFirstRunes === 0 && minFirstArg > 0 && missesTarget(s)) why.push('first-combos');
      if (attrMissesTarget(s)) why.push('first-attr-combos');
      if (minTotalArg > 0 && totalMissed(s.comboCount)) why.push('total-combos');
      if (minFirstRunes > 0 && (exactRunesMode ? s.firstRunes !== minFirstRunes : s.firstRunes < minFirstRunes)) why.push('first-runes');
      if (clearAllMissed(s)) why.push('clear-all');
      if (firstWaveNoMissed(s)) why.push('first-wave-no');
      if (keepMissed(s)) why.push('keep');
      why.push(...demandsMissed(s));
      if (dissolveLaterMissed(s)) why.push('dissolve-later');
      if (firstWaveHaveMissed(s)) why.push('first-wave-have');
      if (firstWaveHaveEnhancedMissed(s)) why.push('first-wave-have-enhanced');
      if (shieldRuleMissed(s)) why.push('shield-rule');
      if (pins && s.moves.length > 0) {
        const first = s.path[0], last = s.path[s.path.length - 1];
        if (startCell && !(first.x === startCell.x && first.y === startCell.y)) why.push('start');
        if (endCells && !endCells.some(e => last.x === e.x && last.y === e.y)) why.push('end');
        if (avoidEndCells.some(q => last.x === q.x && last.y === q.y)) why.push('end-avoid');
      }
      return why.length ? why.join(',') : null;
    };
    // ---- Work order 86: --dissolve-later (phone/dissolve-later.js) ----
    // A depth-first search over the routes (rungs of 6 to 14 moves, cut to --max-moves), inside the same work budget (--search-states, --search-ms).
    // Each rung returns its best plans (total combos, then fewer moves); a plan counts when planMissed says null (every other demand and floor).
    // The first rung with such a plan is followed by TWO more rungs (a longer route may have more combos: on the arena board b2w2 the rung of 6 moves gives 3 combos, the rung of
    // 10 moves 5); the best plan of all of them is played. The work budget and the time cap end the search first.
    if (dissolveLaterCells.length > 0) {
      const deadline = searchMs > 0 ? t0 + searchMs : Infinity;
      const dlOptions = {
        sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells,
        minFirstCombos: minFirstArg, exactFirstCombos: exactMode, minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
        startCells, endCells, avoidEndCells, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
        marks: dissolveLaterCells,
      };
      const depths = [...new Set([6, 8, 10, 12, 14].map(capPath))];
      // total combos, then the EARLIER batch of the marked rune (skyfall lands between batches: a later batch has more ways to go wrong), then fewer moves
      const lastBatch = c => Math.max(...(c.markBatches || [0]));
      const byCombosThenMoves = (a, b) => (b.comboCount - a.comboCount) || (lastBatch(a) - lastBatch(b)) || (a.moves.length - b.moves.length);
      let used = 0, stopped = null, best = null, bestDepth = 0, firstMetAt = -1, shortest = null;
      console.log(`[TOS] DISSOLVE_LATER_SEARCH rungs=${depths.join('/')} moves, work budget ${searchStates} states${searchMs > 0 ? ` and ${searchMs} ms` : ''}, route limit ${Number.isFinite(maxMoves) ? maxMoves + ' moves' : 'none'}`);
      for (let i = 0; i < depths.length; i++) {
        if (firstMetAt >= 0 && i > firstMetAt + 2) break;
        if (used >= searchStates) { stopped = 'states'; break; }
        if (Date.now() > deadline) { stopped = 'time'; break; }
        const dls = new DissolveLaterSearch(board, {...dlOptions, maxStates: searchStates - used, deadline});
        const cands = dls.run(depths[i]);
        used += dls.stats.states;
        const good = cands.filter(c => planMissed(c) === null).sort(byCombosThenMoves)[0] ?? null;
        if (!shortest) shortest = cands.slice().sort(byCombosThenMoves)[0] ?? null;
        console.log(`[TOS] DISSOLVE_LATER_RUNG moves<=${depths[i]} result=${good ? 'met' : cands.length ? 'short' : 'none'} candidates=${cands.length}${good ? ` combos=${good.comboCount} first=${good.firstCombos} moves=${good.moves.length}` : ''} states=${dls.stats.states}${dls.stats.stopped ? ' stopped_by=' + dls.stats.stopped : ''}`);
        if (dls.stats.stopped) stopped = dls.stats.stopped;
        if (good) {
          if (firstMetAt < 0) firstMetAt = i;
          if (best === null || byCombosThenMoves(good, best) < 0) { best = good; bestDepth = depths[i]; }
        }
        if (dls.stats.stopped) break;
      }
      step0Work += used;
      console.log(`[TOS] DISSOLVE_LATER_WORK states=${used} of ${searchStates} ms=${Date.now() - t0}${stopped ? ' stopped_by=' + stopped : ''}${best ? ' result=found' : ' result=not-found'}`);
      if (best) { sol = best; engine = `DissolveLaterSearch(moves<=${bestDepth})`; }
      else if (shortest) {
        // Plans exist that dissolve the marked rune later and meet the colour demands, but not a floor of the call (planMissed says which): played as it is.
        sol = shortest; engine = 'DissolveLaterSearch(floor short)';
        console.log(`[TOS] NOT_FOUND a plan that also meets: ${planMissed(shortest)} (the best plan that dissolves the marked rune later is kept for the checks below, which judge the floor; ${stopped ? 'the ' + stopped + ' limit of the search was reached' : 'every rung ran'})`);
      } else {
        console.log(`[TOS] NOT_FOUND no route of at most ${depths[depths.length - 1]} moves dissolves ${dissolveLaterCells.map(p => `${p.x},${p.y}`).join(' ')} in batch 2 or later with no ${firstWaveNoTypes.length ? firstWaveNoTypes.map(t => TYPE_NAMES[t]).join('/') : 'banned colour'} in batch 1 (${stopped ? 'the ' + stopped + ' limit of the search was reached: not a proof' : 'every rung ran: none exists inside this route length'})`);
        console.log('[TOS] DISSOLVE_LATER_RESULT=' + dissolveLaterCells.map(p => `${p.x},${p.y}:none`).join(' ') + ' MISS');
        console.log('[TOS] ABORT=dissolve-later no route found (no touch sent; play a STALL move without --dissolve-later but with --stop-cell ' + dissolveLaterCells.map(p => `${p.x},${p.y}`).join('+') + ' --no-end-cell ' + dissolveLaterCells.map(p => `${p.x},${p.y}`).join('+') + ', or raise --max-moves / --search-states)');
        return;
      }
    }
    let workUsed = step0Work;   // states of the first search and of the ladder (the --total-combos max rungs start from here)
    if (!rungsOnly && !rearrangeMode && !maxMode && dissolveLaterCells.length === 0) {
      const miss0 = planMissed(sol);
      if (miss0 !== null) {
        const planNote = s => `first=${s.firstCombos} combos=${s.comboCount} moves=${s.moves.length}`;
        if (pinned) {
          console.log(`[TOS] NOT_FOUND with pinned beam=${reached.beam} maxPath=${reached.maxPath} (--beam/--max-path pin the search: no ladder ran, so this is not a proof; leave both out to let the solver escalate by itself)`);
        } else if (countProof) {
          console.log('[TOS] NOT_FOUND by count: ' + countProof + ' (a wider search cannot change this)');
        } else if (plannerImpossible) {   // (issue #149: only a real proof; an empty list of the planner on a board with a shielded rune or a TOUCH_ENDS cell is none, and the ladder runs)
          console.log('[TOS] NOT_FOUND by count: the planner shows that no board arrangement can meet the demand (reason=no-feasible-target; a wider search cannot change this)');
        } else {
          const plannerApplies = turns === null && minFirstRunes === 0 && firstWaveHaveEnhancedTypes.length === 0 && (minFirstArg > 0 || minFirstAttr > 0 || plannerClear.length > 0 || firstWaveNoTypes.length > 0 || haveTypes.length > 0);
          const haveSearchApplies = (eachType >= 3 || enhancedOn) && minFirstArg === 0 && minFirstAttr === 0 && wantGroupType === null;   // (work order 179: for one or two enhanced types too, when the first search missed them)
          const deadline = searchMs > 0 ? t0 + searchMs : Infinity;
          const doraOptions = (beamWidth, maxPath, budget) => ({
            beamWidth, maxPath,
            sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells,
            ...(minFirstRunes > 0 ? {minFirstRunes, exactFirstRunes: exactRunesMode} : {minFirstCombos: minFirstArg, exactFirstCombos: exactMode}),
            ...totalDemand,
            minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
            convertType, convertCount, wantGroupType, wantGroupSize,
            startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
            ...budget,
          });
          console.log(`[TOS] LADDER first search did not reach the floor (${miss0}); escalating by itself (beam/maxPath ${ladder.map(([b, m]) => `${b}/${capPath(m)}`).join(' -> ')}, beam searches first, then the coverage planner), work budget ${searchStates} states${searchMs > 0 ? ` and ${searchMs} ms` : ''}, route limit ${Number.isFinite(maxMoves) ? maxMoves + ' moves' : 'none'}`);
          let used = step0Work, stopped = null, found = false;
          // The best of several plans that meet the floor: more total combos, then a shorter route.
          const byCombosThenMoves = (a, b) => (worthOf(b.s) - worthOf(a.s)) || (sooner(a.s, b.s) ? -1 : sooner(b.s, a.s) ? 1 : 0);   // (work order 170: the worth is the number of combos without --keep)
          // Two phases, cheapest first. The beam searches (DoraSolver, HaveSearch) cost a few hundred thousand states for the whole ladder; the
          // constructive coverage planner routes up to 30 targets per rung (about a million states at beam 600) and is the fallback when no
          // beam finds the target (it gathers a scattered scarce colour that no beam does). The planner of the first search ran at 300/60: not repeated.
          const rungs = ladder.map(([beam, mp]) => ({kind: 'beam', beam, eff: capPath(mp)})).filter(r => !(r.beam <= first0.beam && r.eff <= first0.maxPath));
          if (plannerApplies) {
            for (const [beam, mp] of SEARCH_LADDER) {
              const eff = capPath(mp);
              if (step0Planner !== null && beam <= step0Planner.beam && eff <= step0Planner.maxPath) continue;
              rungs.push({kind: 'planner', beam, eff});
            }
          }
          // Work order 61 (round 2: AFTER the beam rungs): a first-runes target that every beam rung missed is searched by ExactRunesSearch:
          // one beam per start cell, scored by the distance of the first-batch rune count to N. The beam rungs are cheap and keep the master rule
          // (more combos, then a shorter route), so a plain --first-runes plan that a beam finds is the plan master played. A route may END on a
          // TOUCH_ENDS cell: that last step is how a count above the plain maximum is reached.
          // With TOUCH_ENDS cells (a new case: no earlier plan to keep) the cheap exact rung goes FIRST, so that the 8 s cap is not spent on the
          // wide beam rungs before it (bar 2: 8.0 s with the order beam-first, 3.4 s with exact first).
          if (minFirstRunes > 0) {
            const exactRungs = EXACT_BEAMS.map((beam, i) => ({kind: 'exact', beam, eff: capPath(EXACT_PATHS[i])}));
            if (touchEndsCells.length > 0) { rungs.unshift(exactRungs[0]); rungs.push(exactRungs[1]); }
            else rungs.push(...exactRungs);
          }
          // Issue #205, M2: `at least K combos` beside --most-combos: the beams look for few combos there, and nothing led them to K. With K the highest number that may come, or one less, no path came with the work of
          // the app (0 of 78 calls with 300,000 states). So the ladder asks for exactly K, the number that holds best when new runes fall in. The rungs after it (wide, worth) take K and more, as before.
          const fewest = demands?.most && minTotalArg > 0 && !exactTotalMode ? { minTotalCombos: minTotalArg, exactTotalCombos: true } : {};
          let ranRungs = 0;
          for (const {kind, beam, eff} of rungs) {
            if (used >= searchStates) { stopped = 'states'; break; }
            if (Date.now() > deadline) { stopped = 'time'; break; }
            const usedBefore = used;
            ranRungs++;
            const budget = () => ({maxStates: searchStates - used, deadline, rankCombosFirst: true});
            const cands = [];
            if (kind === 'exact') {
              const er = await solveExactRunesParallel(board, {...doraOptions(beam, eff, budget()), exactBeamWidth: beam}, workers);
              used += er.workStates || 0;
              if (er.solution) cands.push({s: er.solution, engine: `ExactRunesSearch(beam=${beam},maxPath=${eff})`});
            } else if (kind === 'beam') {
              if (haveSearchApplies) {
                const hs = new HaveSearch(board, {
                  haveBeamWidth: Math.max(4000, beam * 4), maxPath: eff, maxStates: searchStates - used, deadline,
                  sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null,
                  convertType, convertCount, startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes,
                  firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
                });
                const hsol = hs.solve();
                used += hs.stats.states;
                if (hsol) cands.push({s: hsol, engine: `HaveSearch(beam=${Math.max(4000, beam * 4)},maxPath=${eff})`});
              }
              if (used < searchStates) {
                const dsol = await solveDoraParallel(board, doraOptions(beam, eff, {...budget(), ...fewest}), workers);
                used += dsol.workStates || 0;
                cands.push({s: dsol, engine: `DoraSolver(beam=${beam},maxPath=${eff})`});
              }
            } else {
              const popts = makePlannerOpts(beam, eff, {...budget(), minBeam: beam, clearTypes: plannerClear});
              const planned = plannerClear.length
                ? await solveClearAllParallel(board, popts, workers)
                : haveTypes.length
                  ? await solveHaveParallel(board, popts, workers)
                  : new TargetPlanner(board, popts).solve();
              used += planned.workStates || 0;
              if (planned.solution) cands.push({s: planned.solution, engine: `TargetPlanner(beam=${beam},maxPath=${eff})`});
            }
            reached = {beam: Math.max(reached.beam, beam), maxPath: Math.max(reached.maxPath, eff)};
            const good = cands.filter(c => planMissed(c.s) === null).sort(byCombosThenMoves)[0];
            const shown = good ?? cands.slice().sort(byCombosThenMoves)[0];
            console.log(`[TOS] ESCALATE beam=${beam} maxPath=${eff} result=${good ? 'met' : 'short'} ${shown ? planNote(shown.s) + ' engine=' + shown.engine : 'no-plan engine=' + (kind === 'planner' ? 'TargetPlanner' : kind === 'exact' ? 'ExactRunesSearch' : 'DoraSolver')} states=${used - usedBefore}`);
            if (good) { sol = good.s; engine = good.engine + ' after ladder'; found = true; break; }
          }
          if (!found && !stopped && used >= searchStates) stopped = 'states';
          if (!found && !stopped && Date.now() > deadline) stopped = 'time';   // the cap ended the last rung inside its step
          workUsed = used;
          console.log(`[TOS] LADDER_WORK states=${used} of ${searchStates} ms=${Date.now() - t0}${stopped ? ' stopped_by=' + stopped : ''}${found ? ' result=found' : ' result=not-found'}`);
          // Work order 112 (issue #7): WIDE rungs after the whole ladder, only for the three demands that the ladder missed on the recorded 巴風特 and 固定6連擊盾 boards:
          // a total floor (--total-combos N+), an exact total (--total-combos N) and an exact first batch (--first-combos N). A plan that the ladder finds is never replaced (the wide
          // rungs run only after a miss), so every plan of work order 59 and 70 stays. The beam is 6000, then 20000 (the beam of the ladder stops at 2000: on the recorded boards 8 combos
          // appear at 6000 to 20000). A total floor also steers the beam toward N combos in the FIRST batch (steerFirstCombos: many groups at once is the way to a high total; the total
          // target alone steers worse). The time cap of the ladder (8 s) is not enough for the wide rungs: without an explicit --search-ms they get WIDE_EXTRA_MS more (an explicit
          // --search-ms N is the whole wall time and is kept). The work budget (--search-states) is shared with the ladder.
          // Issue #205, L2: also when HaveSearch looked for one or two enhanced types: of 24 boards 2 lost their 7+ or 8+ combos without these rungs.
          // Issue #151: also for "at least N" in the first batch when a type clears in twos there: ten combos and more are asked then, and "exactly 10" was found where "at least 10" ended without a path.
          const wideApplies = !found && minFirstRunes === 0 && !(haveSearchApplies && eachType >= 3) && (minTotalArg > 0 || ((exactMode || firstTwos !== null) && minFirstArg > 0));
          let wideRan = 0;
          if (wideApplies) {
            const wideDeadline = searchMs > 0 ? (searchMsRaw === null ? t0 + searchMs + WIDE_EXTRA_MS : deadline) : Infinity;
            if (stopped === 'time' && Date.now() <= wideDeadline) stopped = null;
            const wideDemand = exactTotalMode ? {} : minTotalArg > 0 ? { minTotalCombos: minTotalArg, steerFirstCombos: minTotalArg } : {};
            const wideStart = Date.now(), usedBeforeWide = used;
            for (const beam of WIDE_BEAMS) {
              const eff = capPath(WIDE_MAX_PATH);
              if (used >= searchStates) { stopped = 'states'; break; }
              if (Date.now() > wideDeadline) { stopped = 'time'; break; }
              wideRan++;
              const usedBefore = used;
              const dsol = await solveDoraParallel(board, {...doraOptions(beam, eff, {maxStates: searchStates - used, deadline: wideDeadline, rankCombosFirst: true}), ...wideDemand}, workers);
              used += dsol.workStates || 0;
              const ok = planMissed(dsol) === null;
              reached = {beam: Math.max(reached.beam, beam), maxPath: Math.max(reached.maxPath, eff)};
              console.log(`[TOS] WIDE_RUNG beam=${beam} maxPath=${eff} result=${ok ? 'met' : 'short'} ${planNote(dsol)} states=${used - usedBefore}`);
              if (ok) { sol = dsol; engine = `DoraSolver(beam=${beam},maxPath=${eff},wide) after ladder`; found = true; break; }
            }
            if (!found && !stopped && used >= searchStates) stopped = 'states';
            if (!stopped && Date.now() > wideDeadline) stopped = 'time';   // also when that rung still met the demand (issue #78): the cap cut it, so another run can give another plan
            workUsed = used;
            console.log(`[TOS] WIDE_WORK states=${used - usedBeforeWide} of ${searchStates} ms=${Date.now() - wideStart}${stopped ? ' stopped_by=' + stopped : ''}${found ? ' result=found' : ' result=not-found'}`);
          }
          if (!found) {
            // Work order 59 round 2: say which limit stopped the search, so that "not found" is not read as "impossible".
            const limited = Number.isFinite(maxMoves) && maxMoves < ladder[ladder.length - 1][1];
            console.log(`[TOS] NOT_FOUND after ladder${wideRan > 0 ? ' and wide rungs' : ''} to beam=${reached.beam} maxPath=${reached.maxPath} (${stopped === 'time' && ranRungs < rungs.length && wideRan === 0 ? `time cap used, ${ranRungs} of ${rungs.length} rungs ran` : stopped === 'time' && wideRan > 0 ? `time cap used, ${wideRan} of ${WIDE_BEAMS.length} wide rungs ran` : stopped ? 'work budget used' : wideRan > 0 ? 'all rungs and wide rungs ran, budget left' : 'all rungs ran, budget left'})`
              + (limited && routeRoom !== null && routeRoom > maxMoves
                ? `; route limit ${maxMoves} moves = the max-path of the stage plan (the move time and the touch profile would allow ${routeRoom}): a plan with more moves may exist, raise max-path in a plan copy`
                : limited ? `; route limit ${maxMoves} moves from --max-moves (move time and touch profile): a plan with more moves may exist, a faster profile or a longer move time can allow it` : ''));
          }
        }
      }
    }

    // Work order 70: --total-combos max. The first search (and the ladder, when a floor needed it) gave a plan; the rest of the work budget
    // goes to wider rungs that rank TOTAL combos first (then fewer moves, then weight). A rung's plan replaces the plan only when it
    // meets every other demand (planMissed) and has more total combos, or as many with fewer moves. The beam steers as before; the
    // only change is the order among finished states, so a plan that exists is never lost.
    if (maxTotalMode && !rearrangeMode && !maxMode && dissolveLaterCells.length === 0) {
      const deadline = searchMs > 0 ? t0 + searchMs : Infinity;
      let used = workUsed, stopped = null, rungsRun = 0;
      const startCombos = sol.comboCount;
      for (const [beam, mp] of ladder) {
        const eff = capPath(mp);
        if (beam <= first0.beam && eff <= first0.maxPath) continue;
        if (turns !== null && planMissed(sol) === null && worthOf(sol) >= turnWhole && sol.firstCombos >= turnRoom) break;   // (work order 173: as many as the type counts allow, all of them in the first batch)
        if (used >= searchStates) { stopped = 'states'; break; }
        if (Date.now() > deadline) { stopped = 'time'; break; }
        rungsRun++;
        const dsol = await solveDoraParallel(board, {
          beamWidth: beam, maxPath: eff,
          sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells,
          ...(minFirstRunes > 0 ? {minFirstRunes, exactFirstRunes: exactRunesMode} : {minFirstCombos: minFirstArg, exactFirstCombos: exactMode}), ...totalDemand,
          minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
          convertType, convertCount, wantGroupType, wantGroupSize,
          startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
          maxStates: searchStates - used, deadline, rankCombosFirst: true,
        }, workers);
        used += dsol.workStates || 0;
        const ok = planMissed(dsol) === null;
        const better = ok && (worthOf(dsol) > worthOf(sol) || (worthOf(dsol) === worthOf(sol) && sooner(dsol, sol)));
        console.log(`[TOS] TOTAL_RUNG beam=${beam} maxPath=${eff} combos=${dsol.comboCount} moves=${dsol.moves.length} first=${dsol.firstCombos} result=${better ? 'better' : ok ? 'no-gain' : 'short'} states=${dsol.workStates || 0}`);
        if (better) { sol = dsol; engine = `DoraSolver(beam=${beam},maxPath=${eff},total-combos-first)`; }
      }
      if (!stopped && used >= searchStates) stopped = 'states';
      workUsed = used;
      console.log(`[TOS] TOTAL_WORK states=${used} of ${searchStates} ms=${Date.now() - t0}${stopped ? ' stopped_by=' + stopped : ''} combos=${sol.comboCount} start_combos=${startCombos}`);
    }

    // Work order 173 (review 173): "as many as possible" in the first batch (--first-combos max) with turned runes. The one short search of that mode found 3 to 5 combos where 8 and 9 are possible, and its planner
    // lays the lines with the runes of now, so it does not run there. Now the rungs of the ladder look for one combo more than the plan has, as long as one of them finds it, up to what the type counts allow.
    if (maxMode && turns !== null && !pinned && !rearrangeMode) {
      const deadline = searchMs > 0 ? t0 + searchMs : Infinity, began = sol.firstCombos;
      let used = workUsed, stopped = null;
      for (const [rung, [beam, mp]] of ladder.entries()) {
        for (let found = true; found && !stopped;) {
          const aim = planMissed(sol) === null && sol.moves.length > 0 ? sol.firstCombos + 1 : 1;
          if (aim > turnRoom) break;
          if (used >= searchStates) { stopped = 'states'; break; }
          if (Date.now() > deadline) { stopped = 'time'; break; }
          const dsol = await solveDoraParallel(board, {
            beamWidth: beam, maxPath: capPath(mp),
            sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells, minFirstCombos: aim, ...totalDemand,
            minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
            convertType, convertCount, wantGroupType, wantGroupSize,
            startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
            maxStates: searchStates - used, deadline, rankCombosFirst: true,
          }, workers);
          used += dsol.workStates || 0;
          found = dsol.moves.length > 0 && dsol.firstCombos >= aim && planMissed(dsol) === null;
          console.log(`[TOS] MOST_RUNG beam=${beam} maxPath=${capPath(mp)} aim=${aim}+ first=${dsol.firstCombos} combos=${dsol.comboCount} moves=${dsol.moves.length} result=${found ? 'better' : 'short'} states=${dsol.workStates || 0}`);
          if (found) { sol = dsol; engine = `DoraSolver(beam=${beam},maxPath=${capPath(mp)},first-batch climb)`; }
          if (rung > 0 && rung < ladder.length - 1) break;   // (the first rung is cheap, and nothing comes after the last one. Between them the next rung finds the next combo sooner than the same one again)
        }
      }
      workUsed = used;
      console.log(`[TOS] MOST_WORK states=${used} of ${searchStates} ms=${Date.now() - t0}${stopped ? ' stopped_by=' + stopped : ''} first=${sol.firstCombos} start_first=${began}`);
    }

    // Work order 170: the worth rungs, beside --keep and --prefer. The plan of the search of before stands (and without one there is nothing to improve). Now wider and wider beams, with the same demands and steered by
    // the wish, look inside what is left of the budget for a plan that is worth more: fewer kept runes at risk, more wished runes, more combos (planWorth). Two rungs without a gain end them.
    // Work order 179: beside --most-combos for a smaller risk, and beside --type-runes when the plan needs a later batch for its runes.
    if (((wish !== null && wishRoom > 0) || keepTypes.length > 0 || mostLimit > 0 || (valued && (rungsOnly || laterRunes(sol)))) && rungsAsked !== 'off' && !rearrangeMode && !maxMode && dissolveLaterCells.length === 0 && (rungsOnly || planMissed(sol) === null)) {
      BoardSimulator.prefer = wish;
      const deadline = searchMs > 0 ? t0 + searchMs : Infinity, before = rungsOnly ? 'none' : worthOf(sol), began = workUsed;
      const worthNow = () => sol.moves.length === 0 ? -Infinity : worthOf(sol);
      let used = workUsed, stopped = null, idle = 0;
      for (const [beam, mp] of turns !== null ? ladder : wish === null ? WORTH_LADDER.slice(1) : WORTH_LADDER) {   // (without a wish the first search was the first rung)
        const eff = capPath(mp);
        if (idle >= 2 || worthMost - worthNow() < WORTH_LEFT) break;
        if (used >= searchStates) { stopped = 'states'; break; }
        if (Date.now() > deadline) { stopped = 'time'; break; }
        const dsol = await solveDoraParallel(board, {
          beamWidth: beam, maxPath: eff,
          sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, priorityCells,
          ...(minFirstRunes > 0 ? {minFirstRunes, exactFirstRunes: exactRunesMode} : {minFirstCombos: minFirstArg, exactFirstCombos: exactMode}), ...totalDemand,
          ...(minTotalArg > 0 && !exactTotalMode ? {minTotalCombos: minTotalArg} : {}),
          minFirstAttrCombos: minFirstAttr, exactFirstAttrCombos: exactAttrMode,
          convertType, convertCount, wantGroupType, wantGroupSize,
          startCells, endCells, avoidEndCells, fireRoute, twoMatch, clearTypes, firstWaveNoTypes, firstWaveHaveTypes: haveTypes, firstWaveHaveEnhancedTypes, reserveTypes, noSolvableTypes, hazardPositions, avoidClearTypes, avoidClearPenalty,
          maxStates: searchStates - used, deadline, rankCombosFirst: true,
        }, workers);
        used += dsol.workStates || 0;
        const ok = planMissed(dsol) === null && dsol.moves.length > 0, better = ok && (worthOf(dsol) > worthNow() || (worthOf(dsol) === worthNow() && sooner(dsol, sol)));
        idle = better && worthOf(dsol) > worthNow() ? 0 : idle + 1;
        console.log(`[TOS] WORTH_RUNG beam=${beam} maxPath=${eff} first=${dsol.firstCombos} combos=${dsol.comboCount} worth=${worthOf(dsol)} moves=${dsol.moves.length} result=${better ? 'better' : ok ? 'no-gain' : 'short'} states=${dsol.workStates || 0}`);
        if (better) { sol = dsol; engine = `DoraSolver(beam=${beam},maxPath=${eff},worth)`; }
      }
      BoardSimulator.prefer = null;
      workUsed = used;
      console.log(`[TOS] WORTH_WORK states=${used - began} of ${searchStates} ms=${Date.now() - t0}${stopped ? ' stopped_by=' + stopped : ''} worth=${worthNow()} before=${before}`);
    }

    // Work order 88: the padding walk of --touch-route. The solver's route is the NET route; the padded route returns every swap of the padding,
    // so sol.board (the release board) and every result line below stay the solver's own. Dry only (runTouch refuses the live modes).
    let touchPlan = null;
    if (touchSpec && touchSpec.mode === 'route' && !rearrangeMode) {
      touchPlan = require('./touch-mode').pad({ spec: touchSpec, sol, board, cells, flagGrid, labelOf: cellLabel });
      if (touchPlan.abort) { console.log('[TOS] ABORT=' + touchPlan.abort + ' (no touch sent)'); return; }
    }
    if (rearrangeMode) {
      console.log(`[TOS] SOLVE ms=${Date.now() - t0} engine=${engine} drags=${rearrangeDrags.length} first=${sol.firstCombos} firstAttr=${sol.firstAttrCombos} firstRunes=${sol.firstRunes} combos=${sol.comboCount} chains=${sol.chains} weight=${sol.score}`);
      // One [TOS] line per planned drag (R3: single-line KEY=value markers)
      // instead of a single PATH= — a rearrangement is inherently several
      // separate drags, not one path.
      rearrangeDrags.forEach((d, i) => {
        console.log(`[TOS] REARRANGE_DRAG_${i + 1}=` + d.path.map(p => `${p.x},${p.y}`).join(' '));
      });
    } else {
      console.log(`[TOS] SOLVE ms=${Date.now() - t0} engine=${engine} start=${sol.startX},${sol.startY} moves=${sol.moves.length} first=${sol.firstCombos} firstAttr=${sol.firstAttrCombos} firstRunes=${sol.firstRunes} combos=${sol.comboCount} chains=${sol.chains} weight=${sol.score}`);
      console.log('[TOS] PATH=' + sol.path.map(p => `${p.x},${p.y}`).join(' '));
      // Work order 70 (--work-log, used by solver_bench.py): the scored states of the whole solve, a count of work that is the same on every machine.
      if (process.argv.includes('--work-log')) console.log(`[TOS] SEARCH_WORK states=${workUsed} of ${searchStates}`);
    }

    // Post-drag board (sol.board — the raw arrangement right after the drag
    // completes, BEFORE any dissolve/gravity). Hazard/no-solvable markers are
    // POSITIONAL (stay with the cell, not the rune), so they're
    // read from the ORIGINAL `cells` recognition, not from sol.board itself.
    // Curse (corrected) is DIFFERENT — it travels WITH the rune, so
    // its `&` marker below is decoded from the SOLVER board value (like
    // shield's `+`), not from the original cell — showing where the cursed
    // rune actually ends up POST-drag, which may differ from where the badge
    // was originally seen. Lets the User visually cross-check the plan
    // against what they observe in-game before confirming, and self-checks
    // (via the SAME mechanisms the solver itself is gated on, covering
    // EVERY cascade wave, not just the first) that the plan never dissolves
    // a hazard position or a cursed rune — a WARNING here would mean a real
    // algorithm bug, distinct from a drag-execution fidelity gap (see
    //
    const afterDragLabels = cells.map((row, gy) => row.map((c, gx) => {
        if (c.hurricane) return 'Hurricane';
        const v = sol.board.get(gx, gy);
        const cursed = v >= CURSE_BASE && v < ENHANCED_BASE;
        const shielded = !cursed && v >= SHIELD_BASE && v < CURSE_BASE;
        const baseVal = baseType(v);
        const t = v === FROZEN ? 'Frozen' : (TYPE_NAMES[baseVal] ?? '?');
        return t + (shielded ? '+' : '') + (cursed ? '&' : '')
          + (c.edgeNoClear ? '$' : '') + (c.noSolvable ? '%' : '')
          + (c.briar ? '!' : '') + (c.thorn ? '*' : '');
      }));
    // Exact pre-table BOARD_AFTER_ROW compatibility: those legacy rows did
    // not carry positional briar/thorn suffixes. Keep the richer markers in
    // the aligned human display without silently changing script input.
    const afterDragRawLabels = afterDragLabels.map(row => row.map(label => label.replace(/[!*]+$/, '')));
    logBoard('BOARD — AFTER DRAG, BEFORE DISSOLVE', afterDragLabels, 'BOARD_AFTER_ROW', afterDragRawLabels);
    const afterSim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null, trackEnhanced: enhancedOn });
    if (enhancedOn) {
      const where = [];
      for (let gy = 0; gy < 5; gy++) for (let gx = 0; gx < 6; gx++) if (sol.board.get(gx, gy) >= ENHANCED_BASE) where.push(`${gx},${gy}`);
      console.log('[TOS] ENHANCED_AFTER=' + (where.join(' ') || 'none') + ' (enhanced runes after the drag, before the dissolve)');
    }
    const firstWaveCells = afterSim.groups.slice(0, afterSim.firstCombos).flatMap(g => g.cells);
    console.log('[TOS] FIRST_WAVE_CLEARED=' + firstWaveCells.map(([x, y]) => `${x},${y}`).join(' '));
    if (turns !== null && sol.moves.length > 0) {
      // Work order 173: the route on the board of before, with the rule of the turned runes, by code that is not the search (replayRoute). The tools count the batches again after it (plan_replay.py).
      const look = turnRunes.replayed(board, sol, turns, flagGrid, [...keepTypes, ...clearTypes], baseType), at = look.model === null ? '' : look.model.convertedCells.map(i => `${i % 6},${Math.floor(i / 6)}`).join(' ');
      console.log(`[TOS] CONVERT_RESULT=start:${turns} ${TYPE_NAMES[baseType(board.get(sol.path[0].x, sol.path[0].y))]} from ${sol.path[0].x},${sol.path[0].y}: ${Math.min(turns, sol.moves.length)} of ${sol.moves.length} moves turn a rune, and the turned runes lie on ${at} when the finger lifts ${look.problem ? 'MISS' : 'ok'}`);
      if (look.problem) {
        console.log(`[TOS] ABORT=convert-replay ${look.problem} (no touch sent)`);
        return;
      }
    }
    if (touchPlan) require('./touch-mode').report(touchPlan, { afterSim, sol });   // work order 88: TOUCH_COUNT, TOUCH_POINTS, TOUCH_RESULT ...
    if (frozenList.length) {
      // Work order 73: every frozen rune of the board must still be there after ALL batches of the simulated drag (none in any group).
      // The line ends in ok or MISS (drag.py refuses a *_RESULT line that does not end in ok; special_cells.py wants this line).
      const countFrozen = b => { let n = 0; for (let gy = 0; gy < 5; gy++) for (let gx = 0; gx < 6; gx++) if (b.get(gx, gy) === FROZEN) n++; return n; };
      const frozenBefore = countFrozen(sol.board), frozenKept = countFrozen(afterSim.boardAfter);
      console.log(`[TOS] FROZEN_RESULT=frozen:${frozenKept}/${frozenBefore} ${frozenKept === frozenBefore ? 'ok' : 'MISS'}`);
    }
    if (afterSim.hazardViolated) {
      console.log('[TOS] WARNING=this plan dissolves a fire-hazard position in some wave — this should be impossible; please report with this board+path');
    }
    if (afterSim.shieldViolated) {
      console.log('[TOS] WARNING=this plan drops a color\'s shielded-rune count to zero in some wave — this should be impossible; please report with this board+path');
    }
    if (afterSim.curseViolated) {
      console.log('[TOS] WARNING=this plan dissolves a cursed rune in some wave — this should be impossible; please report with this board+path');
    }
    if (curseCells.length) {
      console.log('[TOS] CURSE_RESULT=' + (afterSim.curseViolated ? 'MISS' : 'ok'));
    }
    if (shieldCellsList.length || shieldRule !== null) {
      // Work order 74: `cleared k of n` counts the shielded runes that dissolve in ALL batches of the simulated drag, `first batch j` in the
      // first batch; the rule that was applied and ok / MISS (turn.py and the pre-touch check of special_cells.py read this line).
      const shieldTypesPresent = afterSim.shieldTotal.map((n, t) => ({ t, n })).filter(o => o.n > 0);
      console.log(`[TOS] SHIELD_RESULT=cleared ${afterSim.shieldCleared} of ${afterSim.shieldTotalAll} (first batch ${afterSim.shieldFirstCleared}); rule ${shieldRuleName} ${shieldRuleOk(afterSim) ? 'ok' : 'MISS'}`
        );
      // drag.py wants every *_RESULT line to end in ok: the per-colour detail of the old floor is a line of its own
      if (shieldRule === null && shieldTypesPresent.length) console.log('[TOS] SHIELD_FLOOR=' + shieldTypesPresent.map(o => `${TYPE_NAMES[o.t]}:${afterSim.shieldRemaining[o.t]}/${o.n}`).join(',') + ' (shielded runes left / before, per colour; the old floor wants >= 1 of each)');
    }
    if (avoidClearTypes.length) {
      const counts = avoidClearTypes.map(t => `${TYPE_NAMES[t]}:${afterSim.totalClearedByType[t]}`);
      const total = avoidClearTypes.reduce((n, t) => n + afterSim.totalClearedByType[t], 0);
      console.log('[TOS] AVOID_CLEAR_RESULT=' + counts.join(',') + ` locked_cleared=${total} attack_loss_percent=${20 * total} predicted_all_waves ok`);  // 'ok' = the count is reported (drag.py wants every *_RESULT line to end in ok); the count itself is the information
    }
    if (afterSim.reserveViolated) {
      console.log('[TOS] WARNING=this plan drains a --first-wave-have reserve type below its own min-run in some wave — this should be impossible; please report with this board+path');
    }
    if (reserveTypes.length) {
      // remaining = original board count minus everything cleared across all
      // waves; reserve floor is the type's own min-run (2 for 2-match, else 3).
      const reserveDetail = reserveTypes.map(t => {
        const orig = board.grid.reduce((n, row) => n + row.filter(v => v >= 0 && v !== FROZEN && baseType(v) === t).length, 0);
        const remaining = orig - afterSim.totalClearedByType[t];
        return `${TYPE_NAMES[t]}:${remaining}/${isTwoMatch(t) ? 2 : 3}min`;
      });
      console.log('[TOS] RESERVE_RESULT=' + reserveDetail.join(',') + ' ' + (afterSim.reserveViolated ? 'MISS' : 'ok'));
    }

    // Work order 59: defence in depth. Every maxPath above is cut to --max-moves, so this cannot fire; it stops a plan that would not fit the move time.
    if (!rearrangeMode && sol.moves.length > maxMoves) {
      console.log(`[TOS] ABORT=max-moves route has ${sol.moves.length} moves, limit ${maxMoves} (no touch sent)`);
      return;
    }

    // Work order 61: a touch on a TOUCH_ENDS cell ends the move. The route may END on one; any other visit (start or pass-through) would end
    // the move early, so the plan would not be the move that was solved. The solvers never build such a route: this is the re-check.
    if (!rearrangeMode && hasFlags && sol.path.length > 0) {
      const early = sol.path.map((p, i) => ({ p, i })).filter(({ p, i }) => i < sol.path.length - 1 && (flagGrid[p.y][p.x] & CELL_FLAGS.TOUCH_ENDS) !== 0);
      if (early.length > 0) {
        console.log(`[TOS] ABORT=touch-ends the route touches ${early.map(({ p }) => `${p.x},${p.y}`).join(' ')} before its last step, but a touch there ends the move (no touch sent)`);
        return;
      }
      const lastCell = sol.path[sol.path.length - 1];
      if (sol.path.length > 1 && (flagGrid[lastCell.y][lastCell.x] & CELL_FLAGS.TOUCH_ENDS) !== 0) {
        console.log(`[TOS] TOUCH_ENDS_LAST=${lastCell.x},${lastCell.y} (the route ends by entering a cell where a touch ends the move; the swap counts)`);
      }
    }

    // General empty-solution guard: unlike the start/end-pin abort
    // below, this fires even with NO pins set. hazardPositions is enforced
    // unconditionally now (not an opt-in demand), so it's possible — though
    // rare — for EVERY reachable arrangement within --max-path to violate it,
    // leaving no valid answer at all (DoraSolver returns the degenerate
    // moves=0 solution). Abort rather than send a no-op/undefined drag.
    if (sol.moves.length === 0 && !startCell && !endCells && avoidEndCells.length === 0) {
      if (rearrangeMode) {
        console.log('[TOS] ABORT=no-rearrangement-found — the current arrangement is already the best RearrangeSolver could reach (or nothing to move); try a wider --rearrange-beam/--rearrange-steps (no touch sent)');
      } else {
        console.log('[TOS] ABORT=no-hazard-safe-path'
          + (hazardPositions.length > 0 || shieldCellsList.length > 0 || curseCells.length > 0
            ? ` — every reachable arrangement within --max-path ${Number(argValue('--max-path') ?? 30)} violates a fire-hazard, shield, or curse constraint; ${retryHint}`
            : ' — no valid path found')
          + ' (no touch sent)');
      }
      return;
    }

    // Work order 105: with --no-end-cell the solvers search only routes that do not end on such a cell; when none exists the reason is said plainly (not the generic start-end abort).
    if (noEndCells.length && !rearrangeMode && sol.moves.length === 0) {
      console.log(`[TOS] ABORT=no-end-cell-route no route that avoids ending on ${noEndCells.map(p => `${p.x},${p.y}`).join(' ')} meets the demands within --max-path ${Number(argValue('--max-path') ?? 30)} / --max-moves (no touch sent): ${retryHint}`);
      return;
    }

    // Start/end pinning is a hard constraint: if the solver couldn't honor it
    // (end unreachable within --max-path, or nothing to seed), abort rather
    // than spin a path that ignores the pins. Checked before the first-wave
    // aborts so an impossible pin is reported as the root cause. avoidEndCells
    // (briar, 2026-07-12) is checked the same way — a defense-in-depth
    // re-verification of what the solver's own avoidEndCells gate already
    // guarantees, same pattern as every other WARNING self-check in this file.
    if (startCell || endCells || avoidEndCells.length > 0) {
      const first = sol.path[0], last = sol.path[sol.path.length - 1];
      const startOk = !startCell || (first.x === startCell.x && first.y === startCell.y);
      const endOk = !endCells || endCells.some(e => last.x === e.x && last.y === e.y);
      const avoidOk = !avoidEndCells.some(p => last.x === p.x && last.y === p.y);
      if (sol.moves.length === 0 || !startOk || !endOk || !avoidOk) {
        if (!avoidOk) {
          console.log(`[TOS] WARNING=solver returned a path ending on an avoided cell (briar or --no-end-cell) (${last.x},${last.y}) — this should be impossible; please report with this board+path`);
        }
        console.log(`[TOS] ABORT=start-end required start=${startCell ? `${startCell.x},${startCell.y}` : 'any'} end=${endCells ? endCells.map(e => `${e.x},${e.y}`).join('|') : 'any'}${avoidEndCells.length > 0 ? ` avoid:${avoidEndCells.map(p => `${p.x},${p.y}`).join('|')}` : ''} but got start=${first.x},${first.y} end=${last.x},${last.y} moves=${sol.moves.length} — unreachable within --max-path ${Number(argValue('--max-path') ?? 30)} (raise --max-path, or relax --start/--end); no touch sent`);
        return;
      }
    }

    // Clear-all gate: recompute from the post-drag board (engine-independent
    // — planner solutions and max mode pass through here too). "trapped" =
    // required runes the drag LEFT in sealed/no-dissolve cells (scanned from
    // sol.board — the final arrangement), which is why the demand failed
    // there. The DEMAND TOTAL, however, must come from the ORIGINAL
    // recognized board (same as clearTypeTotals/CLEAR_ALL_TARGET/
    // clearAllMissed), NOT sol.board: "drags conserve runes" was
    // true for every prior feature (positions move, types don't) but
    // --convert breaks it — it actively changes rune TYPES mid-drag, so
    // counting the total from sol.board would silently inflate the demand
    // by however many extra runes the conversion created. User-confirmed
    // (2026-07-10): the demand is fixed at what was on the board BEFORE the
    // drag; runes your OWN --convert skill turns into the type are a bonus,
    // not an added requirement (clearing them is fine, just not required).
    if (clearTypes.length > 0) {
      const sim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      const detail = [], unmet = [];
      for (const t of clearTypes) {
        const total = owed(t, sol.board);   // shielded/cursed/enhanced runes of type t are owed too
        let trapped = 0;
        for (let y = 0; y < 5; y++) {
          for (let x = 0; x < 6; x++) {
            const v = sol.board.get(x, y);
            if (v < 0 || v === FROZEN || baseType(v) !== t) continue;
            if (sealedCols.includes(x) || (hasFlags && (flagGrid[y][x] & CELL_FLAGS.NO_DISSOLVE) !== 0)) trapped++;
          }
        }
        const cleared = sim.firstClearedByType[t];
        detail.push(`${TYPE_NAMES[t]}:${cleared}/${total}`);
        if (cleared < total) unmet.push(`${TYPE_NAMES[t]} ${total - cleared} left` + (trapped > 0 ? ` (${trapped} stuck in sealed/no-dissolve cells)` : ''));
      }
      console.log('[TOS] CLEAR_ALL=' + detail.join(',') + (unmet.length ? ' MISS' : ' ok'));
      if (unmet.length > 0) {
        console.log(`[TOS] ABORT=clear-all ${unmet.join('; ')} (no touch sent; DoraSolver AND the coverage planner both fell short; ${retryHint}; if a required rune is stuck in a sealed/no-dissolve cell it may be impossible.)`);
        return;
      }
    }

    if (oneTouch) {   // issue #170: the finished route, looked at again without the search
      const cellsOf = sol.path.map(p => `${p.x},${p.y}`), twice = cellsOf.find((c, i) => cellsOf.indexOf(c) < i);
      console.log(`[TOS] ONE_TOUCH_RESULT=${cellsOf.length - 1} moves, ${twice === undefined ? 'no cell two times ok' : `${twice} two times MISS`}`);
      if (twice !== undefined) {
        console.log(`[TOS] ABORT=one-touch the route enters ${twice} two times, and the second touch of a rune ends the move there (no touch sent)`);
        return;
      }
    }
    if (shieldRule !== null && !shieldRuleOk(afterSim)) {
      console.log(`[TOS] ABORT=shield-rule rule ${shieldRuleName} is not met: ${afterSim.shieldCleared} of ${afterSim.shieldTotalAll} shielded runes dissolve (${afterSim.shieldFirstCleared} in the first batch) (no touch sent; ${retryHint})`);
      return;
    }

    if (firstWaveNoTypes.length > 0) {
      const sim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      const hit = firstWaveNoTypes
        .map(t => ({ t, n: sim.firstClearedByType[t] }))
        .filter(o => o.n > 0);
      console.log('[TOS] FIRST_WAVE_NO_RESULT=' + firstWaveNoTypes.map(t => `${TYPE_NAMES[t]}:${sim.firstClearedByType[t]}`).join(',')
        + (hit.length ? ' MISS' : ' ok'));
      if (hit.length > 0) {
        console.log('[TOS] ABORT=first-wave-no ' + hit.map(o => `${TYPE_NAMES[o.t]}=${o.n}`).join(',')
          + ` dissolved in wave 1 (no touch sent; ${retryHint})`);
        return;
      }
    }

    if (keepTypes.length > 0) {
      const lost = keepTypes.map(t => ({ t, n: afterSim.totalClearedByType[t] })).filter(o => o.n > 0);
      console.log(`[TOS] KEEP_RESULT=kept ${keepTypes.map(t => TYPE_LETTERS[t]).join(',')} ${keepMissed() ? 'MISS' : 'ok'}`);
      if (keepMissed()) {
        console.log(`[TOS] ABORT=keep ${lost.length ? lost.map(o => `${TYPE_NAMES[o.t]}=${o.n}`).join(',') + ' would clear in this move' : 'nothing clears in this move'} (no touch sent; ${retryHint})`);
        return;
      }
      // Issue #161, L7: other falls than those that chose the plan (they are a little too good for it: 0.8 points on 180 plans). The combo policy compares its steps by the falls of the choice, as before.
      const fell = keepFalls(sol, 400, FALL_SEED + 1), share = n => Math.floor(100 * n / fell.falls);   // rounded down: 100% only when no fall took a kept rune
      if (process.argv.includes('--work-log')) console.log(`[TOS] KEEP_CHOICE=${share(keepFalls(sol, 400).stay)}% of the falls that chose this plan`);
      console.log(`[TOS] KEEP_RISK=${keepTypes.map(t => TYPE_LETTERS[t]).join(',')} stays in ${share(fell.stay)}% of ${fell.falls} falls (combos ${sol.comboCount}); in ${share(fell.own)}% new runes of the type clear by themselves, and nothing can stop that. A chance and no promise${BoardSimulator.fallChances.every(c => c === BoardSimulator.fallChances[0]) ? ': each type falls equally often here, a team can change that' : `; the chances of the types: ${BoardSimulator.fallChances.join(',')}`}`);
    }

    if (demands !== null) {
      for (const { line, abort } of shieldDemands.results(simOf(sol), demands, demandsOk, groupsEach)) {
        console.log('[TOS] ' + line);
        if (abort !== null) { console.log(`[TOS] ABORT=${abort} (no touch sent; ${retryHint})`); return; }
      }
      if (mostLimit > 0) {   // as KEEP_RISK: other falls than those that chose the plan
        const fell = keepFalls(sol, 400, FALL_SEED + 1), share = n => Math.floor(100 * n / fell.falls);
        if (process.argv.includes('--work-log')) console.log(`[TOS] MOST_CHOICE=${share(keepFalls(sol, 400).holds)}% of the falls that chose this plan`);
        console.log(`[TOS] MOST_COMBOS_RISK=${mostLimit} holds in ${share(fell.holds)}% of ${fell.falls} falls (combos ${sol.comboCount}): so often the runes that fall in make no combo too many. A chance and no promise${BoardSimulator.fallChances.every(c => c === BoardSimulator.fallChances[0]) ? ': each type falls equally often here, a team can change that' : `; the chances of the types: ${BoardSimulator.fallChances.join(',')}`}`);
      }
    }

    if (wish !== null) {
      const cleared = (...batches) => preferTypes.reduce((n, t) => n + batches[0][t], 0), all = preferTypes.reduce((n, t) => n + owed(t, sol.board), 0);   // (work order 173: with turned runes, those that are of the type when the finger lifts)
      const firsts = cleared(afterSim.firstClearedByType);
      console.log(`[TOS] PREFER_RESULT=${preferTypes.map(t => TYPE_LETTERS[t]).join(',')} ${cleared(wish.first ? afterSim.firstClearedByType : afterSim.totalClearedByType)} of ${all} (first batch ${firsts}) ok`);   // 'ok' = the count is reported (drag.py wants every *_RESULT line to end in ok); a wish has no other end
    }

    if (dissolveLaterCells.length > 0) {
      // Work order 86: the plan's own drag board, followed through every batch (no skyfall). ok = every marked rune dissolves in batch 2 or later.
      const tracked = trackMarks(sol.board, dissolveLaterCells, dissolveLaterSimOptions);
      const first = tracked.firstTypes.map(t => TYPE_NAMES[t]).join('+') || 'none';
      const detail = dissolveLaterCells.map((p, i) => `${p.x},${p.y}:${tracked.batchOf[i] === 0 ? 'never' : 'batch' + tracked.batchOf[i]}`);
      const dlOk = tracked.batchOf.every(b => b >= 2);
      console.log(`[TOS] DISSOLVE_LATER_RESULT=${detail.join(' ')} of ${tracked.batches} batches, batch 1 colours ${first} (no skyfall assumed) ${dlOk ? 'ok' : 'MISS'}`);
      if (!dlOk) {
        console.log(`[TOS] ABORT=dissolve-later the marked rune does not dissolve in batch 2 or later: ${detail.join(' ')} (no touch sent; ${retryHint})`);
        return;
      }
    }

    if (firstWaveHaveTypes.length > 0) {
      const sim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      const missing = firstWaveHaveTypes.filter(t => sim.firstClearedByType[t] === 0);
      console.log('[TOS] FIRST_WAVE_HAVE_RESULT=' + firstWaveHaveTypes.map(t => `${TYPE_NAMES[t]}:${sim.firstClearedByType[t]}`).join(',')
        + (missing.length || sim.reserveViolated ? ' MISS' : ' ok'));
      if (missing.length > 0) {
        console.log('[TOS] ABORT=first-wave-have ' + missing.map(t => TYPE_NAMES[t]).join(',')
          + ` not dissolved in wave 1 (no touch sent; ${retryHint})`);
        return;
      }
      if (sim.reserveViolated) {
        console.log(`[TOS] ABORT=first-wave-have-reserve reserve type drained below its own min-run (no touch sent; ${retryHint})`);
        return;
      }
    }

    if (enhancedOn) {
      const missingEnh = firstWaveHaveEnhancedTypes.filter(t => afterSim.firstEnhancedByType[t] === 0);
      console.log('[TOS] FIRST_WAVE_HAVE_ENHANCED_RESULT=' + firstWaveHaveEnhancedTypes.map(t => `${TYPE_NAMES[t]}:${afterSim.firstEnhancedByType[t]}`).join(',')
        + (missingEnh.length ? ' MISS' : ' ok'));
      if (missingEnh.length > 0) {
        console.log('[TOS] ABORT=first-wave-have-enhanced ' + missingEnh.map(t => TYPE_NAMES[t]).join(',')
          + ` has no enhanced rune in the first wave (no touch sent; ${retryHint})`);
        return;
      }
    }

    if (noSolvableTypes.length > 0) {
      const sim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      const cleared = Array(6).fill(0);
      for (const g of sim.groups) cleared[g.type] += g.cells.length;
      const hit = noSolvableTypes.map(t => ({ t, n: cleared[t] })).filter(o => o.n > 0);
      console.log('[TOS] NO_SOLVABLE_RESULT=' + noSolvableTypes.map(t => `${TYPE_NAMES[t]}:${cleared[t]}`).join(',')
        + (hit.length ? ' MISS' : ' ok'));
      if (hit.length > 0) {
        console.log('[TOS] ABORT=no-solvable ' + hit.map(o => `${TYPE_NAMES[o.t]}=${o.n}`).join(',')
          + ' dissolved despite --no-solvable (no touch sent)');
        return;
      }
    }

    if (minFirstRunes > 0 && (exactRunesMode ? sol.firstRunes !== minFirstRunes : sol.firstRunes < minFirstRunes)) {
      console.log(`[TOS] ABORT=first-runes firstRunes=${sol.firstRunes} required${exactRunesMode ? '=exactly ' : '>='}${minFirstRunes} (no touch sent; ${pinned ? 'try --beam 1600 --max-path 60' : retryHint})`);
      return;
    }
    if (!maxMode && minFirstRunes === 0 && minFirstArg > 0 && missesTarget()) {
      console.log(`[TOS] ABORT=first-combos first=${sol.firstCombos} required=${exactMode ? 'exactly ' : '>='}${minFirstArg} (no touch sent)`);
      return;
    }
    if (minTotalArg > 0 && totalMissed(sol.comboCount)) {
      console.log(`[TOS] ABORT=total-combos combos=${sol.comboCount} required${exactTotalMode ? '=exactly ' : '>='}${minTotalArg} (no touch sent; ${retryHint})`);
      return;
    }
    if (minTotalArg > 0 && (convertType === null || turns !== null) && !rearrangeMode) {
      // Work order 112: the count is re-derived from the ORIGINAL board and the route alone (not from the solver's board): the swaps of the path are replayed one by one and the result is
      // followed through every batch by the simulator (no skyfall). An exact count is only said ok when this replay gives the same board, the same total and N.
      const replay = replayPlan(board, sol.path, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null }, convertType, convertCount);
      const sameBoard = replay.board.grid.every((row, y) => row.every((v, x) => v === sol.board.get(x, y)));
      const replayOk = sameBoard && replay.sim.totalCombos === sol.comboCount && !totalMissed(replay.sim.totalCombos);
      if (exactTotalMode || !replayOk) {
        console.log(`[TOS] TOTAL_COMBOS_RESULT=${replay.sim.totalCombos}/${exactTotalMode ? '' : '>='}${minTotalArg} replay first=${replay.sim.firstCombos} later=${replay.sim.totalCombos - replay.sim.firstCombos} in ${replay.sim.chains} batch(es) (runes on the board only; skyfall not counted: the first batch is decided at the release, the later batches depend on what falls)` + (replayOk ? ' ok' : ' MISS'));
      }
      if (!replayOk) {
        console.log(`[TOS] ABORT=total-combos-replay the replay of the route gives ${replay.sim.totalCombos} combos${sameBoard ? '' : ' and another board than the solver'} (no touch sent)`);
        return;
      }
    }
    if (minFirstAttr > 0) {
      console.log(`[TOS] FIRST_ATTR_COMBOS_RESULT=${sol.firstAttrCombos}/${exactAttrMode ? '' : '>='}${minFirstAttr}` + (attrMissesTarget() ? ' MISS' : ' ok'));
      if (attrMissesTarget()) {
        console.log(`[TOS] ABORT=first-attr-combos firstAttr=${sol.firstAttrCombos} required=${exactAttrMode ? 'exactly ' : '>='}${minFirstAttr} (no touch sent; ${retryHint})`);
        return;
      }
    }
    if (wantGroupType !== null) {
      // Best-effort — checked across EVERY cascade wave (not just wave 1),
      // never aborts (User-requested: "best-effort, spin anyway").
      const wgSim = BoardSimulator.resolve(sol.board, { sealedColumns: sealedCols, flags: hasFlags ? flagGrid : null, twoMatch, noSolvableTypes, hazardPositions, reserveTypes: reserveTypes.length ? reserveTypes : null });
      const wgMet = wgSim.groups.some(g => g.type === wantGroupType && g.cells.length === wantGroupSize);
      console.log(`[TOS] WANT_GROUP_RESULT=${TYPE_NAMES[wantGroupType]}:${wantGroupSize}` + (wgMet ? ' ok' : ' MISS (best-effort, spinning anyway — try a wider --beam and/or --max-path)'));
    }

    if (dry) { console.log('[TOS] DRY_RUN=1 (no touch sent)'); return; }
    if (process.argv.includes('--confirm')) {
      await askEnter(rearrangeMode
        ? `[TOS] CONFIRM ${rearrangeDrags.length} drag(s) above, press Enter to spin (Ctrl+C aborts)... `
        : '[TOS] CONFIRM board+path above, press Enter to spin (Ctrl+C aborts)... ');
      // Staleness guard: the game may have moved on (attack animations, wave
      // transition) while waiting at the prompt — spinning a stale plan drags
      // on a board that no longer exists. Re-capture and re-solve on mismatch.
      // --no-stale-check (User-requested 2026-07-12) skips this: useful when
      // the User is confirming manually and knows the board hasn't actually
      // moved, but a false BOARD_CHANGED keeps kicking them back into a
      // fresh solve+confirm loop anyway (e.g. read jitter on a busy/animated
      // board, not a real change).
      if (!boardFile && !process.argv.includes('--no-stale-check')) {
        // quick=true: skip the 18-frame electric-burst confirmation —
        // this check only needs to notice a GROSS change, not classify
        // electric cells precisely. Because of that, an electric cell on
        // either side is compared by electric-ness only (not exact type):
        // the quick single-frame read can't reliably confirm a shock's base
        // element (that needs the burst this mode deliberately skips), so
        // comparing exact labels there would false-positive BOARD_CHANGED
        // on every confirm whenever an electric rune is present.
        const fresh = readBoardFromScreen(true);
        const same = fresh.every((row, gy) => row.every((c, gx) => {
          const orig = cells[gy][gx];
          if (c.electric || orig.electric) return c.electric === orig.electric;
          return cellLabel(c) === cellLabel(orig);
        }));
        if (!same) {
          console.log('[TOS] BOARD_CHANGED=true (board moved while waiting at confirm) — re-solving');
          round--;
          continue;
        }
      }
    }

    const stepsPerCell = Number(argValue('--steps-per-cell') ?? STEPS_PER_CELL);
    // Speed: --move-ms sets ms per CELL move directly (fine, decimal ok — the
    // game's drop threshold sits at a sharp cell-traversal time, ~205ms on the
    // shock stage, that whole-number --step-ms can't straddle). --step-ms sets
    // per touch-point time (× steps-per-cell = per move). --move-ms wins.
    const moveMsArg = argValue('--move-ms');
    const stepMs = moveMsArg != null ? Number(moveMsArg) / stepsPerCell : Number(argValue('--step-ms') ?? STEP_MS);
    const dwellCells = [...slowCells, ...hazardDwellCells];

    if (rearrangeMode) {
      // Several separate drags, one MaaTouch session (executeMultiDragPath
      // avoids paying the ~1.5s boot cost per drag). No --drag-from/dwell
      // considerations apply here (both already rejected at parse time for
      // --drag-from; hazardDwellCells still meaningfully applies per-drag).
      // Default raised 150 -> 350ms (2026-07-11, live-confirmed the old
      // 150ms let fast drags (--move-ms 60, 22-drag run) bleed into each
      // other: the game read consecutive drags as one continuation, so the
      // REAL board diverged from BOARD_AFTER_ROW* starting partway through
      // and every later drag compounded the error. This gap is independent
      // of --move-ms — raising it does not slow down movement WITHIN a
      // drag, only the recognition gap BETWEEN drags. Override with
      // --rearrange-pause-ms if 350 is still not enough (or provably more
      // than needed) on your device.
      const pauseMs = Number(argValue('--rearrange-pause-ms') ?? 350);
      const screenPaths = rearrangeDrags.map(d => gridPathToScreenPath(d.path, stepsPerCell, dwellCells));
      const dragMs = await executeMultiDragPath(screenPaths, stepMs, screenshotAfterSpin, pauseMs);
      console.log(`[TOS] SPIN=done drags=${rearrangeDrags.length} points=${screenPaths.reduce((n, p) => n + p.length, 0)} moveMs=${(stepMs * stepsPerCell).toFixed(1)} dragMs=${Math.round(dragMs)} pauseMs=${pauseMs} (moveMs excludes corner dwells; dragMs sums all drags, excludes inter-drag pauses)`);
    } else {
      // --drag-from: prepend the card-to-board segment so the WHOLE motion
      // (card -> board -> solved path) is one continuous drag, no lift.
      // Extra turn-dwell applies near electric cells (touching is forbidden)
      // AND hazard cells (touching is fine; dwell here is purely to keep the
      // ACTUAL swap sequence matching the verified-safe planned one, per the
      // hazardDwellCells comment above).
      const screenPath = dragFromCol !== null
        ? [...cardDragPrefix(dragFromCol, stepsPerCell), ...gridPathToScreenPath(sol.path, stepsPerCell, dwellCells)]
        : gridPathToScreenPath(sol.path, stepsPerCell, dwellCells);

      const dragMs = await executeTouchPath(screenPath, stepMs, screenshotAfterSpin);
      console.log(`[TOS] SPIN=done points=${screenPath.length} moveMs=${(stepMs * stepsPerCell).toFixed(1)} dragMs=${Math.round(dragMs)} (moveMs excludes corner dwells)`);
    }

    // Effect check: a spin should change the board (matches or at least the
    // drag's swaps). Identical board = input was ignored (dialog, enemy
    // phase, defeat screen) — say so instead of silently moving on. Grouped
    // under --no-final (User-requested 2026-07-10): both this and the settle
    // wait below are POST-spin verification reads, not the spin itself, so
    // one flag skips all of it for a fast exit.
    if (!boardFile && !process.argv.includes('--no-final')) {
      await sleep(1200);
      const after = readBoardFromScreen();
      const unchanged = after.every((row, gy) => row.every((c, gx) => cellLabel(c) === cellLabel(cells[gy][gx])));
      if (unchanged) console.log('[TOS] NO_EFFECT=true (board identical after spin — input blocked? dialog/enemy phase/defeat screen)');
    }
  }

  if (!dry && !checkOnly && !afterSpinKill && !process.argv.includes('--no-final')) {
    console.log('[TOS] WAIT=post-spin settle (cascades/skyfall/attack animations); pass --no-final to skip this report');
    const fin = await waitForStableBoard(30000, !!argValue('--shock-bases'));
    logBoard('BOARD — FINAL', fin.map(row => row.map(cellLabel)), 'FINAL_ROW');
  }
}

main().catch(e => { console.error('[TOS] ERROR=' + e.message); process.exit(1); });
