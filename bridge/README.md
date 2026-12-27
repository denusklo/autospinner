# The bridge: the PC service for the phone app

The app on the phone sends a frame. The bridge answers with a path or with a named refusal (issue #82, part 1). The calculation is the one of the phone tools: `spin_one.py` plans, `drag.py` decides before the touch. Only the transport is new. The bridge never starts adb, never sends a touch, and makes no network connection.

Replay-proven only. No phone has used it.

**The rules of a wave (work order 154).** The owner chooses the rules in the app from a list that this service gives (`GET /v1/options`), and the app sends the whole set with `session/rules`. A rule is the word of the owner about one enemy: after each sign that the enemy can be another one (an HP bar that ended, a wave that is not surely the same, a stop after a move) auto-wave does not play before he has looked at the rules again, and preview says so in the first line of its warnings. The rules are never dropped in silence. [PROTOCOL.md](PROTOCOL.md), "The options".

**2消 for the battle or for one turn (work order 171).** 2消 of the row "Clears in twos" stays after Next wave, until the battle ends. With the key `1 turn` it counts for one played move, and a 2消 of the battle that was there before comes back. A move that you play by hand is not always seen: then mark that row as it was before the card (Strategy, only the types of the team or none, Use). `twos.py` has the memory of it. [PROTOCOL.md](PROTOCOL.md), "2消 for the battle or for one turn".

**The switch "no Go" of the app (work order 172).** With it a tap on Plan plays the path at once. The service does not know the switch, but each preview plan says which of its warnings only inform (`infos`) and what an earlier plan said that nobody has read (`unread`). A new line of `warnings` waits for Go until somebody puts it into `plan_result.infos`. [PROTOCOL.md](PROTOCOL.md), 'The switch "no Go" of the app'.

**The shapes L, T and + (work order 177).** The row "Shape alone, 1st batch" has the shape, the number (1, 2, 3) and perhaps a rune type: `T x2 水`. Only an app whose panel scrolls gets it (`long_list`); each other one keeps "L shapes alone". L is the rule of before, with its plans, and Auto plays it. T and + wait for Go until one live move of each has proven them: after a move `actions.log` has ONE line `shapes` with the shapes of the first batch, the direction of each T, the board and the HP bars. Without a type each group can have another one, and Heart comes last: only when the other types do not make the shapes. The kind of row is `picks` (PROTOCOL.md, "The long list"): a later row with groups of keys needs one entry in the table of `options.py`, and `test_shape_row.py` holds its form.

**The shields that count (work order 179).** Five rows below the ones of before, for an app whose panel scrolls: "Runes, 1st batch" (`first =13 runes`), "Enhanced runes, 1st batch" (`enhanced: 光暗`), "Many runes of one colour" (`水 >= 6`), "Equal groups, 1st batch" (`水=火`) and "Combos, at most" (`combos <= 4`). They go with each other and with nearly every other row. For "Combos, at most" the PC plays 400 falls: the path has a small risk that new runes make a combo too many, and the status line says how often the number holds (`<= 4 holds 97%`). Auto waits for Go at each of the five until one live move has proven it: after a move `actions.log` has ONE line `shield` with the numbers of the plan, the board and the HP bars. [PROTOCOL.md](PROTOCOL.md), "The shields that count".

**One type never, another one not in the first batch (work order 177).** The row "Not in 1st batch" stands below "Never clear", for an app that says `turned_runes`. The two rows go together (`keep: 火 · never 1st: 水`). Each other app keeps the key `1st only`. See "Not in 1st batch" in [PROTOCOL.md](PROTOCOL.md).

**轉化, the first runes turn (work order 173).** The row "First runes turn" has a number with the keys − and +, and `1 turn`. It is off until the owner marks it, and it counts as long as 2消 does. Only an app that says `turned_runes` gets this row: the panel of an app from before has no line for it. After such a move `actions.log` has the line `turned runes`: it says which number of turned runes the board fits (one such line is no proof, `first_live.py`). [PROTOCOL.md](PROTOCOL.md), "轉化 in the panel".

**The board pane (work order 161).** Each answer of a plan says what the PC reads on the board (`reading`), and the owner can set a rune that the PC does not know (`cells`, preview only). After a played move the service stores what he said, for the confirm on the PC. [PROTOCOL.md](PROTOCOL.md), "The board pane".

## Start

```
.venv\Scripts\python bridge\server.py --host ADDRESS --port 8765
```

- **Address.** `--host` is ONE loopback or private address of this PC. The default is `127.0.0.1` (this PC only). For the phone, give the address of this PC in the private network. `0.0.0.0`, public addresses and names are refused.
- **Token.** The first start writes a random token into `phone/screenshots/bridge/token.txt` (Git ignores this folder). Type it into the app. `--token-file FILE` names another file, and the environment variable `TOS_BRIDGE_TOKEN` wins. A request without the token gets 401.
- **HTTP is not encrypted.** Use it in a private VPN or on a network that you trust.
- **Search.** Each session names its `speed`: `full` is the search of `spin.sh`, `fast` is 2 s and then the full search when it finds no plan. `--speed fast` changes the default for sessions that name none. `python bridge/replay_client.py --speeds` compares the two on the recorded boards.
- Stop it with Ctrl+C.

It needs only the packages of `requirements.txt`. The server is `http.server` of the standard library: one phone, one request at a time, no new dependency.

## Away from home

The phone reaches the PC over a private VPN (Tailscale). You need no cable and no home Wi-Fi. This page says what to set, how to see if the route is good, and what the bar says when it is not. The numbers "now" are from a replay of recorded moves (work order 147), not from the phone: the first session away from home proves them.

**Set it one time.**

1. Tailscale runs on the PC and on the phone, with the same account. Each device has an address of the VPN. It begins with `100.` and stays the same on every network.
2. Start the service with the VPN address of the PC: `--host` and that address. The service then answers only on the VPN.
3. In the app, type the same address, the port and the token. Tap Test connection: "Connected: the PC service answers".

Use this address at home too. Then nothing changes when you take the phone away.

**Direct or through a relay.** Tailscale tries to connect the two devices directly. When that is not possible, it sends the data through a relay server of Tailscale. A relay is much slower and the delay changes from second to second.

- A relay is used when both ends are behind a router that changes the port for each target, or when the network stops UDP. Typical: mobile data, the hotspot of another phone, the Wi-Fi of a hotel, an office or a guest network.
- To see it, run `tailscale status` on the PC. The line of the phone says `direct` or `relay`. `tailscale ping` with the name of the phone shows it for each packet (`via DERP` is a relay), and the delay.
- A direct route is more likely when the router of the PC lets Tailscale open a port (UPnP or NAT-PMP on), or when it forwards UDP port 41641 to the PC. `tailscale netcheck` on the PC shows what the network of the PC permits.

**What a turn needs.** The app sends a picture for each plan, one for each Go, and two or more after each move.

| Picture | Bytes until work order 147 | Now (median, largest of the recorded moves) |
|---|---|---|
| Plan, the first of a session or of another screen | 1,895 KB | 1,085 KB (1,130 KB) |
| Plan again, or the next plan in preview, after a call that got its answer | 1,895 KB | 30 to 92 KB |
| Plan after a Go or a plan that got NO answer ("The PC does not answer") | 1,895 KB | 75 KB (142 KB) on the 27 moves of the test; 67 to 123 KB in the two hotspot sessions played again. Until round 2 of work order 147: 1,085 KB again |
| Plan after a plan that the PC REFUSED (a rune that it cannot read, a question about the enemy) | 1,895 KB | The difference to the last picture that got an answer without a refusal, when one is left (small on the same screen). When there is none (the first plan of a session was refused): 1,085 KB again. The app does not guess here |
| Go (the live picture) | 1,895 KB | 75 KB (142 KB) on the free board of the test; 151 KB (779 KB) on the recorded battles of the PC tools |
| The first picture after a move | 1,895 KB | 509 KB (566 KB) |

**The Go has 3.0 s.** From its ticket to the end of its checks the PC permits 3.0 s, on every route. In this time nobody looks at the screen, so a slow route gets a refusal, not more time. Nothing is touched then.

| Route (measured 2026-12-25, whole pictures) | Plan: the picture on its way | Go: ticket to end of checks | Now, from the bytes (not proven on the phone) |
|---|---|---|---|
| Cable | 0.1 s | 0.6 to 0.7 s | the same |
| Home Wi-Fi | 1.2 s | 1.8 s | Plan 0.7 s, Go about 0.7 s |
| Tailscale on the home Wi-Fi, direct | 1.5 to 1.8 s | 2.1 to 3.3 s (1 of 3 refused, on a busy PC) | Plan 0.9 s, Go 0.8 to 2.0 s (the upper end on a busy PC) |
| Hotspot of another phone, Tailscale through a relay | 8 to 22 s, 1 of 8 without an answer | 9 to 14 s (0 of 3 passed) | Plan 4 to 12 s, Go 1.4 to 3.8 s: it passes only in good moments |
| The same route: a lost Go ("The PC does not answer (confirm)": 3 of 3 Go at 17:17, 4 of 4 at 18:26) | the next plan sent 1,895 KB again: 8 to 22 s | no GO: the plan is closed, and the search runs again (4 to 6 s) | The next plan sends 67 to 123 KB (these two sessions played again on the PC): 0.5 to 1.0 s at 1 Mbit/s without the delay of the line, in the place of 9 s for 1,130 KB. The search still runs again |

Rules of thumb: a first plan needs about 9 s at 1 Mbit/s up and 2 s at 5 Mbit/s. A Go needs the ticket answer, the capture (0.5 s), the picture on its way and the checks (0.1 s, up to 1 s on a busy PC) inside 3.0 s. With a delay (ping) above about 0.4 s, or when packets are lost, the Go fails most times.

**What the bar says, and what to do.**

| The bar | Meaning | Do this |
|---|---|---|
| The picture was too old. Capturing again. | The checks of the Go ended later than 3.0 s. Nothing was touched. The plan is still open. | Tap Go again (5 pictures for one plan). When it comes each time: the route is too slow now. |
| Too slow: the picture is older than 3 s | The phone itself counted more than 3.0 s before the touch. Nothing was touched. | The same. |
| The PC does not answer (plan) | No answer in 40 s. | Look at the route (`tailscale status`). Tap Plan again. The next picture is a difference to the last picture that got its answer, when one is left. When there is none (the lost plan was the first one of the session), the app names the lost picture itself: small when the PC got it; when not, the row after the next one comes. |
| The PC does not answer (confirm) | No answer in time, for example a lost packet. Nothing was touched. The plan is closed. | Tap Plan again. The next picture is small (a difference to the picture of the plan before: 67 to 123 KB in the two hotspot sessions played again). The search runs again (4 to 6 s). |
| The PC needs a whole picture. Capturing again. (or: The picture could not be read. Capturing again.) | After a call without an answer the app named a picture that the PC does not have. The PC read nothing, and nothing was touched. | The app does NOT capture again by itself here, whatever the text says: tap Plan (or Go) again. That one picture goes whole in its packed form (1,085 KB). In auto, auto stops: start it again. |
| A refusal of the plan (a rune that the PC cannot read, a question about the enemy, ...) | The PC read the picture and refused the plan. | Answer what the bar asks, then Plan again. That picture is small when an earlier picture of this session got an answer without a refusal; after a refused FIRST plan of a session it is 1,085 KB again. |
| No connection to the PC | The PC, the service or the VPN is off, or the connection broke in the middle of a call. | Test connection on the settings screen. The pictures that the PC surely has stay bases, so the next picture is small again when one of them is left. |

When the Go fails again and again, play this turn by hand, or go to a network with a direct route. Do not look for a setting that gives more time: there is none.

**For the log.** Each GO line of `actions.log` says where the time went: `the request came 1.402 s after the ticket, its body took 0.551 s, the checks 0.110 s`. A long first or second part is the route, a long third part is the PC. `python bridge/wire_table.py --before LOGCAT RUN` makes the table of a session. `python bridge/wire_table.py --lost-session RUN` plays a session without a played move again and shows what each plan after a call without an answer sent.

## Files

| File | Content |
|---|---|
| `server.py` | HTTP, token, limits, the command line |
| `core.py` | sessions, plan, ticket, confirm, result, auto-wave |
| `seam.py` | the phone of the tools replaced by frames, the age of a frame |
| `frames.py` | the head of a frame (format, time stamp), packed frames, differences |
| `gate_area.py` | the rows that the check of a live frame reads: "same pixels, same verdict" |
| `memory.py` | the picture readers, asked once for the same pixels |
| `rules.py` | the flags that the app can set, the HP bars as sub-waves, the text of a refusal without options that the app cannot set; the enemy icon against the rules of a wave, the choices of an answer, and the refusals after which the word of the user about the icon still counts (work order 138) |
| `plan_result.py` | work order 172: what a plan clears, by batch and rune type (`clears`, for the line at the top of the screen; the count is the one of `plan_replay.py`), the square of that line, and which warnings only inform (`infos`) |
| `twos_fit.py`, `golden/twos-moves.json` | issue #179: which rune types clear in twos, by the boards after the last moves: the replay of each move for each set of types, and when one line says it. The JSON file has 520 recorded moves as letters |
| `twos.py` | work orders 171 and 173: how long 2消 and 轉化 count: for the battle or for one turn; what the next wave step leaves there; the sign for another battle (the coin count of the stage has started again, `counter.begins`) |
| `options.py` | work order 154: the ONE table of the options: the class of each option of `spin.sh` and of each field of a session start (A: a choice of the app, B: later, C: never), and for class A the title, the choices, the short texts, the group and the pairs that cannot go together. `GET /v1/options` gives its class A part; `session/rules` takes only that. `python bridge/options.py --recorded` counts the recorded commands by class; `--by-rules` plans the recorded commands that the panel can make on both ways (the typed options, the set of the panel); `--left-out` plans the recorded commands with and without six options that the tools set by themselves today |
| [OPTIONS-TABLE.md](OPTIONS-TABLE.md), `golden/typed-options.json` | work order 158: the page for the owner: every option, what it does, if the Rules panel has it, and why not. `python bridge/options.py --page` makes it from the table and from the kept options of the recorded commands (`--recorded --keep`) |
| `board_pane.py`, `golden/board-answers.json` | work order 161: the board pane: what the PC reads (`reading`) with the ONE table of the words for the marks, the set of the owner (`cells`), the square of the pane on a picture, the records of a played set, and the memory (`known`). `--square` makes the table of the square. The JSON file has a real answer for each case (`python bridge/test_board_service.py --record`) |
| `clock.py` | the ONE clock of every age and time rule, and the list of what stays on the real clock |
| `wave_look.py`, `counter.py` (and `bar_ends.py`, which stands beside the tools since issue #80) | the wave answer of the service: the rule of the tools with the HP bars as the service reads them (a bar behind a shield ring), and when another capture can help. No second reading decides about the enemy (review 130). The digits of the two counts say if a count stepped (issue #90). A bar that is lower after one move is the same enemy (work order 167; PROTOCOL.md, "A lower bar is the same enemy"; `golden/bars-behind-signs.png`: ten small crops of recorded bars). A picture with a heart in front of one end of a bar is not planned when a better one comes (issue #130; `golden/bar-behind-heart.png`) |
| `phone_texts.py` | the short texts for the phone, by code (with `PHONE` in `core.py`). `PHONE` is the copy of the app and does not grow: a later refusal has its text in `LATER`, the questions about the enemy icon in `ICONS` |
| `first_live.py` | the kinds of board that no live wave has proven (`HELD`, work order 127 round 2): the plan answer names them, auto-wave stops for such a turn. ONE list; an entry leaves it only after its live proof, and then the proof stands in `PROVEN` (work order 174: the day, the run folder, the moves). `golden/live-proofs.json` has the boards of these moves, and `test_first_live.py` plays them again |
| `answers.py` | the saved answers of the user, read again only when a file changed |
| `nodepool.py`, `warm_node.js` | `phone/autospin.js` in node processes that are ready before the request |
| `session_report.py` | what happened in one session, as one table: each GO with its `age_ms`, each refusal, look again and stop of auto-wave (`python bridge/session_report.py FOLDER`, also while the service runs) |
| `replay_client.py` | the recorded sends and arena battles against the service, the two searches, the time table; every recorded planning picture against the enemy icon (`--icons`), the moves of a run in auto-wave (`--results --auto`), the tracked conversations of the app played again (`--conversations`), and the recorded sends with flags that are choices of the app, planned by `session/start` and by `session/rules` (`--rules`). `--tree DIR` takes the service of another whole tree: the table "before" |
| `auto_stops.py`, `golden/auto-moves.json` | how often auto-wave stops on the recorded battles and why; the recorded moves with what really happened after each |
| `golden_events.py`, `golden/touch-events.json` | the event lists against the packets of `drag.py`; the file for the tests of the app |
| `reduced_table.py` | the readers and the gate on native pictures (2x2 average) against the frames of the recorder |
| `editor_table.py` | work order 136: what an answer from the phone would open. Every recorded planning frame through the real service, an answer for each rune that the PC does not know, and the plan again. A measuring tool: no part of the service, and it works only on a copy of the answers (`--copy`) |
| `wire_table.py`, `golden/base-rule.json` | work order 147: the bytes of each call as the app sends them (packed, differences), each recorded send through the service on both ways, and the time table of a session from its logs. Round 2: what a call without an answer costs (`--lost`, `--lost-session`). The JSON file has the rule of the app for a base as steps; the Kotlin code and its Python copy (`Phone`) both play it |
| [PROTOCOL.md](PROTOCOL.md) | the calls |

## The pictures of the runes that you set

`phone/datasets/review/app-frames/` holds the picture of each planning frame with a rune that you set in the app and played. **Do not delete it.** The confirm on the PC (`ask_user` cell `confirm`, the review page, the terminal) shows the rune from these pictures, and an answer whose picture is gone counts nowhere. It is not a run folder: nothing deletes it. One picture has about 0.7 MB. Pictures show the account: never publish this folder.

## The run folder

Each session writes `phone/screenshots/bridge/DATE-TIME-ID/` in the form of a `spin.sh` run: `tNNN.ref.raw`, `tNNN.log`, `drag-gate-*.raw`, `drag-gate-*.post.raw`, `tNNN.png`, `actions.log`. `bridge.jsonl` has every request and answer, without the token and with a hash in place of each frame. `replay_session.py FOLDER` and `replay_client.py --session FOLDER` replay it. Frames show the account: never publish this folder.

A plan with its confirm and its result frames needs 4 to 8 MB. Nothing deletes old run folders: a long evening can fill some GB. Delete them by hand when you do not need the evidence.

## Tests

`test_bridge.py`, `test_bridge_frames.py`, `test_gate_area.py`, `test_first_live.py`, `test_wave_look.py`, `test_clock.py`, `test_phone_texts.py`, `test_icon_rules.py`, `test_twos_stay.py`, `test_turned_row.py`, `test_shape_row.py`, `test_not_first.py`, `test_turned.py`, `test_plan_result.py`, `test_same_enemy.py`, `test_options.py` (it runs the solver on typed boards), `test_board_pane.py`, `test_board_service.py` and `test_golden.py` need no recordings and no text reader (one test of `test_golden.py` skips without them; three tests of `test_first_live.py` skip without the local cell model). `test_bridge_replay.py` uses the recorded sends of the main folder and skips without them.

**The clock.** The tests and `auto_stops.py` give the service a clock that they move (`clock.Hand`). A test never waits and never moves a time inside a session. In `test_bridge.py` the real clock jumps one hour at each look: a rule that asks it fails at once. `test_clock.py` reads the source: a call of the real clock that `clock.REAL` does not name fails.

**A new refusal or stop** needs a short text for the phone. `test_phone_texts.py` reads the source of the service and of the tools and names each code without one. Put the text of a new refusal into `phone_texts.LATER`, not into `PHONE`: the text goes with the answer (`refused.phone`), and the copy of the app stays equal.

**A new option** of `spin.sh`, a new flag in `rules.FLAGS` or a new field of a session start needs a class in `options.TABLE`: `test_options.py` fails until it has one. A new choice of the app is a class A row with its title, its choices and its short texts; the app needs no change for it (it draws the list). **The list must stay inside the room of the panel: 14 lines of keys, 8 keys in a line.** An app has no key Strategy with a longer list; `test_options.py` reads the numbers from `Options.kt`. An app from before work order 173 has 12 lines, and its list has 12: a row more needs `room` in the table, so that only an app that says this word gets it. Give each row its words for the page (`does`, `why`, and `comes` when the panel does not have it), and run `python bridge/options.py --page`. Class A is only what cannot open a path that the game cuts, names no cell of one board and needs no kind of board without a live proof.

**The app of today and a changed answer.** `python bridge/replay_client.py --conversations` plays the tracked conversations of the app (`android/app/src/test/resources/bridge/*.jsonl`) against this service and prints each answer that is not the recorded one, apart from new fields. Run it after a change of an answer; it writes nothing.

**`PHONE` in `bridge/core.py` and `Words.TABLE` in the app change together: run `node docs/shared-harness/harness-check.js --android` after every change of either.**

A change in a reader or in the check before the touch (`drag.py`, `special_cells.py`, `marks.py`, `state_kinds.py`, `autospin.js` ...) can make a check read other rows. Then `test_gate_area.py` fails and names the function: widen the table in `gate_area.py`. Its fixtures have invented plans. `test_bridge_replay.py` does the same comparison on recorded frames with their real plans.
