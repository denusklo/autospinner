# The bridge: the PC service for the phone app

The app on the phone sends a frame. The bridge answers with a path or with a named refusal (issue #82, part 1). The calculation is the one of the phone tools: `spin_one.py` plans, `drag.py` decides before the touch. Only the transport is new. The bridge never starts adb, never sends a touch, and makes no network connection.

Replay-proven only. No phone has used it.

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
| `clock.py` | the ONE clock of every age and time rule, and the list of what stays on the real clock |
| `wave_look.py`, `bar_ends.py`, `counter.py` | the wave answer of the service: the rule of the tools with the HP bars as the service reads them (a bar behind a shield ring), and when another capture can help. No second reading decides: the digits of the two counts are a note in the log (review 130) |
| `phone_texts.py` | the short texts for the phone, by code (with `PHONE` in `core.py`). `PHONE` is the copy of the app and does not grow: a later refusal has its text in `LATER`, the questions about the enemy icon in `ICONS` |
| `first_live.py` | the kinds of board that no live wave has proven (work order 127 round 2): the plan answer names them, auto-wave stops for such a turn. ONE list; an entry leaves it only after its live proof |
| `answers.py` | the saved answers of the user, read again only when a file changed |
| `nodepool.py`, `warm_node.js` | `phone/autospin.js` in node processes that are ready before the request |
| `session_report.py` | what happened in one session, as one table: each GO with its `age_ms`, each refusal, look again and stop of auto-wave (`python bridge/session_report.py FOLDER`, also while the service runs) |
| `replay_client.py` | the recorded sends and arena battles against the service, the two searches, the time table; every recorded planning picture against the enemy icon (`--icons`), the moves of a run in auto-wave (`--results --auto`), and the tracked conversations of the app played again (`--conversations`). `--tree DIR` takes the service of another whole tree: the table "before" |
| `auto_stops.py`, `golden/auto-moves.json` | how often auto-wave stops on the recorded battles and why; the recorded moves with what really happened after each |
| `golden_events.py`, `golden/touch-events.json` | the event lists against the packets of `drag.py`; the file for the tests of the app |
| `reduced_table.py` | the readers and the gate on native pictures (2x2 average) against the frames of the recorder |
| [PROTOCOL.md](PROTOCOL.md) | the calls |

## The run folder

Each session writes `phone/screenshots/bridge/DATE-TIME-ID/` in the form of a `spin.sh` run: `tNNN.ref.raw`, `tNNN.log`, `drag-gate-*.raw`, `drag-gate-*.post.raw`, `tNNN.png`, `actions.log`. `bridge.jsonl` has every request and answer, without the token and with a hash in place of each frame. `replay_session.py FOLDER` and `replay_client.py --session FOLDER` replay it. Frames show the account: never publish this folder.

A plan with its confirm and its result frames needs 4 to 8 MB. Nothing deletes old run folders: a long evening can fill some GB. Delete them by hand when you do not need the evidence.

## Tests

`test_bridge.py`, `test_bridge_frames.py`, `test_gate_area.py`, `test_first_live.py`, `test_wave_look.py`, `test_clock.py`, `test_phone_texts.py`, `test_icon_rules.py` and `test_golden.py` need no recordings and no text reader (one test of `test_golden.py` skips without them; three tests of `test_first_live.py` skip without the local cell model). `test_bridge_replay.py` uses the recorded sends of the main folder and skips without them.

**The clock.** The tests and `auto_stops.py` give the service a clock that they move (`clock.Hand`). A test never waits and never moves a time inside a session. In `test_bridge.py` the real clock jumps one hour at each look: a rule that asks it fails at once. `test_clock.py` reads the source: a call of the real clock that `clock.REAL` does not name fails.

**A new refusal or stop** needs a short text for the phone. `test_phone_texts.py` reads the source of the service and of the tools and names each code without one. Put the text of a new refusal into `phone_texts.LATER`, not into `PHONE`: the text goes with the answer (`refused.phone`), and the copy of the app stays equal.

**The app of today and a changed answer.** `python bridge/replay_client.py --conversations` plays the tracked conversations of the app (`android/app/src/test/resources/bridge/*.jsonl`) against this service and prints each answer that is not the recorded one, apart from new fields. Run it after a change of an answer; it writes nothing.

**`PHONE` in `bridge/core.py` and `Words.TABLE` in the app change together: run `node docs/shared-harness/harness-check.js --android` after every change of either.**

A change in a reader or in the check before the touch (`drag.py`, `special_cells.py`, `marks.py`, `state_kinds.py`, `autospin.js` ...) can make a check read other rows. Then `test_gate_area.py` fails and names the function: widen the table in `gate_area.py`. Its fixtures have invented plans. `test_bridge_replay.py` does the same comparison on recorded frames with their real plans.
