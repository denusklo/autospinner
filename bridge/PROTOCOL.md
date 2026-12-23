# The protocol of the bridge (version 1)

HTTP/1.1, one connection that stays open. Each call is `POST /v1/NAME` with the header `X-Bridge-Token`. The code is `server.py` (transport) and `core.py` (meaning).

## The body

The first line is one JSON object (UTF-8, at most 16 KB). It ends with a line feed. The bytes of the frames follow directly, one after the other. The field `frames` lists their sizes:

```
{"session":"...","device":{...},"frames":[1895400]}\n<1895400 bytes>
```

- `Content-Length` is necessary. A chunked body is refused.
- A field that is not in this document is refused. No field is a path, and the service opens no path from a request.
- Formats of a frame: 540x1170 RGB (1,895,400 bytes, as `screenrecord --output-format=raw-frames` gives it), a raw `screencap` file (10,108,816 bytes with its head of 16 bytes), or a PNG of 540x1170 or 1080x2340.
- Use one size for the planning frame and the live frame. The phone and the PC do not make a native picture smaller in the same way.
- Hide the overlay above the board, the enemy and the team before each capture.
- **Each frame is a new capture.** The service refuses a frame that this session has seen before, in any call: `old_frame`, `again: fresh_frame`. The bytes and the pixels count, and a frame of a refused request counts too. To plan again on the same picture, name its ID (`frame`).

`device` is what `drag.py` asks the phone before a capture. Read it on the phone each time: `{"awake": true, "game_foreground": true, "display": "1080x2340"}`.

## Answers

| Status | Meaning |
|---|---|
| 200 | a judgement: read the fields |
| 400 | the request is not valid (`error`) |
| 401, 404, 405, 411, 413 | token, name, method, length, size. The connection closes |
| 500 | a fault of the service |

**Only `"go": true` permits a touch.** Every other answer, a timeout and a broken connection mean: no touch.

A refusal is `{"refused": {"code", "text", "cells", "again"}}`. Show `text` and mark `cells`. `again` says what can help: `fresh_frame` (the same plan, a new ticket and a new live frame), `new_plan` (a new planning frame) or `look` (the user reads the text first).

`auto` is `null` in preview. In auto-wave it is `{"may_continue", "reason"}`. The service decides it, never the app. After a stop, only a wave step starts auto-wave again. A 400 for a plan, a ticket, a confirm or a result stops it too.

`frame_ids` gives the ID of each frame of the request (`f1`, `f2`, ...). `ms` gives the time of each stage: `decode`, `read` (every reading before the search), `solve`, `check` (every cell of the plan against the frame), `gate`, `text` (the wait for the text reading).

## Calls

### `session/start`

`{mode, team?, stage?, flags?, arena?, defender?, use_team_ignores?, hp_floor?, speed?}` gives `{session, wave, mode, speed, auto, limits}`. A new session ends the old one.

- `mode`: `preview` or `auto-wave`.
- `flags`: an object with the options of `spin.sh`, for example `{"--first-combos": "5+"}`. They are the rules of this wave. Options that name files are not accepted. In auto-wave, options that name cells are not accepted.
- `stage`: free text for the log. `team`: the ID of a team profile.
- `speed`: the search of the solver for this session. `full` (the default) is the search of `spin.sh`: 8 s, and more for a combo floor. `fast` is 2 s, and the full search again when it finds no plan. A fast plan can have fewer combos. No check depends on the speed.
- `arena`: the service sees the arena on the frame. `true` says it also when the mark cannot be seen. `defender` here is only a name, not a read (see "The arena").
- `hp_floor`: auto-wave stops below this percentage of the team HP (35 or more).

### `plan`

`{session, device, frames | frame, flags?, wave_step?, exclude?}`

- `frames`: 1 frame. For GO and END marks the answer can be `{"need": {"frames": 5, "gap_ms": 150}}`: send 5 captures of the same board in one request.
- `frame`: the ID of a frame that the service has, in place of a frame: the last settled result frame, or the last planning frame, for 180 s. No second upload is necessary.
- `flags`: for this turn only (preview). `wave_step`: `step`, `mode`, `flags` and `icon_read` of `session/wave`, done before the plan. A `defender` is not permitted here.

The answer:

| Field | Content |
|---|---|
| `plan` | the ID of the plan. A newer plan replaces it |
| `board` | five rows of six letters (`w f g l d h`) as the solver got them |
| `rules` | each option of the solver with its value and its source |
| `path` | the cells `column,row` |
| `touch` | `profile` (`fast-hold`), `ms`, `events`: `[ms after DOWN, "d" \| "m" \| "u", x, y]` in screen pixels |
| `first_batch`, `combos`, `moves`, `results` | what the solver expects |
| `enemy_icon`, `enemy_hp`, `warnings` | what the user must see |
| `search` | `speed` of the session; `ran`: `full`, `fast` or `full after fast`; `ms`; `limit_ms`; `cut_by_time`. A refusal after a search has it too |

`cut_by_time` is true when the solver log says that a search was ended by its time, or when the search took all of its time. The combo policy does not write this for each of its steps, so `false` is not a proof.

A plan is open for 180 s, as in `spin.sh`.

**Another plan (preview only).** The user does not like the path: send `plan` with `frame` (the ID of the planning frame) and `exclude`, the list of the IDs of all plans that the user refused on this board. The service searches again and does not let the route end on the end cell of an earlier plan (`--no-end-cell`). Every rule and every check is the same, but the new plan can have fewer combos. It replaces the earlier plan.

- `no_alternative`: no other plan meets the rules, or the rules fix the end cell (`--end`, GO and END marks, a mechanic target). The earlier plan stays open.
- `plan_gone`: an ID in `exclude` is not from this board.

### `ticket`, then `confirm`

1. `ticket {session, plan}` gives `{ticket}`. The answer waits until 0.8 s have passed since the planning frame.
2. Capture the live frame **after** this answer.
3. `confirm {session, plan, ticket, device, captured_ms_ago, frames}`. `captured_ms_ago` is the age of the picture at the send. Calculate it from the **time stamp of the picture itself** (the start of its capture, on the steady clock of the phone), not from the time of the call that reads the picture: a capture queue can give an old picture to a new call.

With `go: true` the answer has `path`, `touch` (the finished event list) and `touch_within_ms`. The app plays exactly this list, once.

**The age of the frame.** The limit is the one of `drag.py`: 3.0 s from the start of the capture to the touch-down. The service does not trust the clock of the phone:

- The capture starts after the ticket. Thus the frame is never older than the time since the ticket, on the clock of the service. This time includes the capture, the upload, the wait and every check. `drag.send_once` measures it and refuses above 3.0 s.
- `captured_ms_ago` can only refuse: a value larger than the time since the ticket means a capture before the ticket.
- The service cannot see the way back. Thus the app starts a stopwatch when it sends the ticket request, and it does not touch when this stopwatch is above 3,000 ms at the touch-down. It also does not touch later than `touch_within_ms` after the answer came. Both are durations on one clock, so a wrong time of day on the phone changes nothing.
- An old picture with a wrong `captured_ms_ago` is not found by a clock. The service finds it when the session has seen it before (`old_frame`), and the board comparison refuses another board. An old picture of the same board that the service never saw, with a wrong time stamp, passes: thus the time stamp must be the one of the picture.

One GO for each plan. If the answer does not arrive, do not touch and do not repeat the confirm: send `result` with `not_sent`, then plan again. A plan takes at most 5 live frames, and only after `again: fresh_frame`.

### `result`

`{session, plan, touch, down_to_up_ms?, frames?}` with `touch`: `sent`, `not_sent` (no frame) or `uncertain`. Never send a move again.

- `down_to_up_ms`: the time from DOWN to UP that the phone measured. Auto-wave goes on only when it is not shorter than the event list and not longer than the move time less 150 ms (the limit of `drag.py`). Without it, auto-wave stops.
- Send a frame when the board stands still. The first answer is `settled: false` with `again_ms`: send another frame after that time. The screen is settled when two frames at least 1 s apart show the same board. After 30 s without that, the service decides with what it has.
- `wave`: `same`, `changed` or `unknown`. `sub_wave` (the HP bars): `same`, `ended` or `unknown`.
- `auto.may_continue` is true only when the wave is `same`, the HP bars are `same`, the board changed, the touch was `sent`, its time was right and nothing was refused since the last wave step.
- The text on the screen (team HP, a dialog, the end of the battle) takes seconds to read. When the pictures say `same`, this reading runs beside the next plan, and that plan is refused when the reading says stop. Otherwise the answer has it: `screen`, `battle_over`, `team_hp`. In the arena the answer always has it.
- `signal` is the wave signal of `status.py` for this frame (`wave_changed=no wave_seen=1`). In the arena, `read_defender` is true when the next move needs a read.

An HP bar that was full before and after the move is `unknown`: a move without damage and a bar that ended with the next full bar behind it look the same.

### `session/wave` and `session/stop`

`session/wave {session, step, mode?, flags?, icon_read?, defender?, device?, frames?}`: the step that the user makes. `next` is another wave: its flags replace the old ones. `same` means that the user looked and it is still this wave: the flags stay unless new ones are given. `icon_read` is the label of an enemy icon that the user has read (auto-wave refuses an icon that the flags do not cover).

`session/stop {session}` ends the session.

### The arena

The rules are those of `spin.sh`. The next move needs a read of the defender (`read_defender`):

- on the first wave of each battle, also after a result screen in the same session;
- after a wave change, and after a frame that cannot decide it. In the arena, an HP bar that is full again is such a frame;
- after a move without a judged frame.

The read is a step of its own. The user reads the text of the enemy and closes the dialog. Then the app captures a new frame and sends `session/wave` with `defender` (a name of the defender list, or `unlisted`), `device` and this one frame. The service records the read with the code of `status.py`, on a settled battle screen only. The answer has `read`: the name, the signal and the lines of the defender list. In every other case the answer is `read_not_recorded` and nothing changes.

A name without a frame, a name at `session/start` and a wave step inside `plan` record nothing. Never send the read without the user: the name says that a person read the text.

`GET /v1/health` answers `{"service": "bridge", "protocol": 1}`. It needs the token too.
