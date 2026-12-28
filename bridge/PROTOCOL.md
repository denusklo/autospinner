# The protocol of the bridge (version 1)

HTTP/1.1, one connection that stays open. Each call is `POST /v1/NAME` with the header `X-Bridge-Token` (two calls have no body and are `GET`: `health` and `options`). The code is `server.py` (transport) and `core.py` (meaning).

## The body

The first line is one JSON object (UTF-8, at most 16 KB). It ends with a line feed. The bytes of the frames follow directly, one after the other. The field `frames` has one entry for each frame:

```
{"session":"...","device":{...},"frames":[{"bytes":142310,"format":"recorder","stamp":81234567890123,"packed":true,"base":"f7","sha256":"..."}]}\n<142310 bytes>
```

| Entry | Content |
|---|---|
| `bytes` | the size of this frame in the body |
| `format` | `recorder`, `screencap`, `reduced` or `png`: see "Formats" |
| `stamp` | the time stamp of the capture: see "Time stamps" |
| `packed`, `sha256` | true: the bytes are a zlib stream (`java.util.zip.Deflater`, level 1 is enough). `sha256` is then the hash of the whole frame |
| `base` | the packed bytes are the difference to this earlier frame: see "Differences" |

**The app sends the full entry for every frame.** A bare number in the place of an entry is the size of a whole frame, as before work order 122. Such a frame has no format and no stamp, and no call takes it: `plan`, `confirm` and `session/wave` refuse it (`format_refused`, or `no_stamp` after a frame with a stamp). A `result` follows a plan, and a plan needs a frame with a stamp, so there it is always `no_stamp`.

- `Content-Length` is necessary. A chunked body is refused.
- A field that is not in this document is refused. No field is a path, and the service opens no path from a request.
- Hide the overlay above the board, the enemy and the team before each capture.
- **Each frame is a new capture.** The service refuses a capture that comes a second time, in any call: `old_frame`, `again: fresh_frame`. Its time stamp tells it ("Time stamps"), and a frame of a refused request counts too. To plan again on the same picture, name its ID (`frame`).
- **Equal pixels with a newer time stamp are a new capture (work order 176).** On a screen on which nothing moves two captures are equal pixel for pixel. `plan`, `confirm`, `session/wave` and `result` go on with the second one, and every other rule judges it. Until this order the service refused equal pixels with each time stamp, so a still battle screen could not be played: on 2026-12-27 six calls in a row were `old_frame`, until the owner began a new session. Without a time stamp on both captures nobody can tell the two apart: `old_frame`, as before.

### Formats

| `format` | Bytes of the whole frame | `plan`, `confirm`, `session/wave` (a read) | `result` |
|---|---|---|---|
| `recorder` | 1,895,400: 540x1170 RGB, as `screenrecord --size 540x1170 --output-format=raw-frames` gives it | yes | yes |
| `png` | a PNG of 540x1170 or of 1080x2340 | **`format_refused`** | yes |
| `screencap` | 10,108,816: a raw `screencap` file with its head of 16 bytes | **`format_refused`** | yes |
| `reduced` | 1,895,400: made by the app, the average of 2x2 pixels | **`format_refused`** | **`format_refused`** |
| none (a bare size) | a whole frame in one of these forms | **`format_refused`**, or `no_stamp` after a frame with a stamp | **`no_stamp`** |

The ID of an earlier frame (`frame`) does not help: a result frame that is not `recorder` gets no plan.

**Why a read needs it too (issue #107).** Auto-wave compares the next picture with the frame of the read, and the answer has the enemy icon of that frame. Nobody has shown that the two are the same for a picture in another scaling. Until 2026-12-27 a read took each format but `reduced`. A `result` takes `png` and `screencap`: it only judges what is on the screen after the move.

**The label is a claim.** The label `recorder` is a claim of the root helper, and the service cannot check it. A frame that was made smaller with the average of 2x2 pixels has the same size and looks the same. If it comes with the label `recorder`, it gets a plan and `go: true`. Thus this is a requirement for the helper:

- **The helper must capture with the scaling of the recorder** (`screenrecord --size 540x1170 --output-format=raw-frames`, the first frame) **and with nothing else.** It must not make a native picture smaller itself.
- The helper gives the label together with the picture, from the command that it ran. The app never sets or guesses a label. If a picture has no label, the app does not send it.
- The reason: a check goes blind. Three recorded boards showed it: `arena-t1/g3` (cell 5,0), `yizhuan-2/b/d12` (cell 0,0) and `preset-run/s1/t2` (cell 1,4). With the frame of the recorder, the service refused each of them (`unknown_rune`). The same frame with the 2x2 scaling and the label `recorder` got `go: true` on all three. (These three runes are plain, and since work order 175 the check takes them. A rune with a faint line or a crack is still a stop with the frame of the recorder only.)

**Why a plan needs the frame of the recorder.** The phone does not make a picture smaller with the plain average of 2x2 pixels: most boards differ from it by 1 or 2 levels on some pixels. The cell check of the tools compares each cell with examples in the scaling of the phone. With the average, more cells are not identical to an example. From 21 such cells on, the check no longer looks for an outline or a crack on a cell. The look with the pictures of today (issue #95) does not come either, because with the average no rune equals its picture. On the recorded pairs the check never looked with the average, and 3 boards that the tools refused then got `go: true` (1,166 pairs of the same board). A native frame does not help: the service makes it smaller with the same average, byte for byte. `reduced_table.py` makes these tables again.

### Time stamps

`stamp` is the time of the **start of the capture**, in nanoseconds, on the steady clock of the phone (`elapsedRealtimeNanos`). The helper that captures the picture takes it and gives it together with the picture. The app never makes it.

- Each stamp must be larger than every stamp before it in this session, also of refused frames. If not: `old_frame`.
- After the first stamp, a frame without one is refused (`no_stamp`).
- Equal pixels with a newer stamp are a new capture of a screen on which nothing moves (work order 176; before it: `old_frame`). A game that hangs looks the same, so ONE move can go into it. The board is the same after that move: auto-wave stops (`board_same`), a tap on Plan with the switch "no Go" waits for Go, and a plan for the same route is `same_move` (issue #186).
- `confirm`: between the captures of the planning frame and of the live frame, the clock of the phone must count at least the time that the service counted from the arrival of the `plan` request to the ticket. If not, the picture is older than its ticket: `capture_too_old`, whatever `captured_ms_ago` says. The two clocks are never compared, only two durations.
- `result`: two frames settle the screen only when their captures are 1 s apart, not only their arrivals.
- **Send the planning frame immediately after its capture.** The rule for `confirm` is weaker by the time between that capture and the arrival of the `plan` request. If this time is 2.5 s, a picture from 2.5 s before the ticket passes, and `age_ms` is too small by that time.
- **After a restart of the phone, start a new session.** The steady clock then begins again at zero, and each frame of the old session is refused (`old_frame`).

The service cannot find a helper that gives an old picture a new stamp. (Before work order 176 it found such a picture when the session had seen its pixels before.) So the helper must make each picture new: it takes the stamp, starts a new recorder, takes its first frame and ends it (`root/Recorder.kt`). It keeps no picture, and the app refuses a stamp or a counter of the helper that is not new. What still stands behind it: the board of a live frame must be the one of the plan, a move after which the board is the same is `board_same`, and the same route on the same board is `same_move`.

### Differences

The packed bytes hold `frame XOR base`, byte for byte, in the bytes of the format (for `screencap` with the head). `base` is an ID from `frame_ids`. Only the last 4 frames that the service could read are bases, and a new session has none. Without `base`, `packed` means the frame itself.

The service unpacks at most one frame, applies the base and compares the SHA-256. Then it treats the frame as if it came whole. A refusal is `base_gone` (the base is not there) or `bad_frame` (another base, another hash, broken bytes): capture again and send the whole frame. Do not send the same capture again: its stamp counts as used.

| Recorded pairs | Whole | Packed alone, median | Difference, median (90 %) |
|---|---|---|---|
| planning frame to live frame, `recorder` | 1,895 KB | 1,167 KB | 138 KB (759) |
| live frame to the frame after the move, `recorder` | 1,895 KB | 1,099 KB | 896 KB (1,132) |
| two native pictures of one board, `screencap` | 10,109 KB | 2,261 KB | 210 KB (1,071) |

After a move the board is new, so a difference saves little. `packed` without a base is almost as good there.

### What the app sends (work order 147)

Until work order 147 the app sent every frame whole: 1,895,400 bytes for each plan, each confirm and each result frame. Now `net/Packing.kt` packs each frame of the recorder (zlib, level 1), as a difference when the service surely has a base. The protocol did not change: the service of work order 122 reads these frames, and the service of today reads the whole frames of an older app.

**The rule of the app for a base.** The service gives one ID to each frame that it tries to read, and `frame_ids` names them. The app takes a frame as a **sure** base only from an answer with the status 200 and without a refusal that names its ID (a refusal can come before or after the service read the frame). It uses the newest such frame, and only while fewer than 4 IDs came after it. A difference that is larger than 800 KB is compared with the frame packed alone, and the smaller one goes. A frame that is not `recorder` with 1,895,400 bytes goes as it is.

**A request without an answer (round 2 of work order 147).** On a weak line this is the usual end of a Go: the request leaves the phone, and no answer comes in time (a timeout, a dead connection, Stop). The service read each frame of that request, or some, or none. The app does this:

- The sure bases stay. Each frame of the request counts as one ID, which can only end a base early. So the plan after a Go without an answer is a difference to the planning frame of that Go, not 1.1 MB again.
- The frames of the request are bases that are **not sure**, with the IDs that they have when the service read them. Only when the app knew the last ID of the service before that request: after a second request without an answer in a row it does not, and a base with a wrong ID is always refused.
- A frame that is not sure is named only when no sure frame is left (the first plan of a session got no answer, or 4 IDs were counted). When the guess is wrong, the service answers `base_gone` (it never had the frame) or `bad_frame` (it gave that ID to another frame: the SHA-256 of the whole frame does not fit). No frame is read then. After these two codes nothing is a base, sure or not, and the next capture goes packed alone. The app sends no request again by itself, and never the same capture: the next frame is the next capture of `Turns`, at the next tap or at the next wish of the service.
- **No guess where the answer says what happened.** A refused request gives no base, sure or not (also when the service kept the frame: the protocol does not say so). After an answer that is not usable (another status, also the 400 of a session that is gone; a text that is no answer) nothing is a base. A request that got no connection never left the phone: nothing changes.

| After a request without an answer (`wire_table.py --lost`, `--lost-session`) | Next plan, round 1 | Next plan, now |
|---|---|---|
| a Go without an answer on the 27 moves of the app (2026-12-25), the confirm lost in four ways, through the real service: 27 of 27 next plans say the same with both rules | 1,085 KB median, 1,130 KB largest (packed alone) | 75 KB median, 142 KB largest (difference to the planning frame) |
| the same on the 370 recorded sends of the PC tools (the bytes only, `--lost-sizes`) | 1,143 KB median, 1,293 KB largest | 151 KB median, 490 KB at 90 %, 779 KB largest |
| the session of 18:26 (hotspot, relay) played again: 3 plans after a Go without an answer | 1,129, 1,124 and 1,130 KB | 107, 89 and 86 KB |
| the hotspot part of the session of 16:58 played again: 3 plans after a plan or a Go without an answer | 1,130, 1,126 and 1,130 KB | 123, 67 and 121 KB |

In these two sessions 8 requests got no answer at the app (7 confirms and 1 plan). The service had read the frame of 6 of them. One request never came whole, and one came behind the `not_sent` of the app in auto-wave and was refused before the service read its frame. A rule that names the newest frame first, sure or not, had 2 wrong guesses in 6 plans, each with a refusal and 1.1 MB after it; the rule above made no guess there, because a sure frame was left each time.

The frames of several requests are never the base of each other inside one request: the service unpacks all frames of a request before it reads the first one.

| Bytes of the body, order 147 (`wire_table.py --sends`; before: 1,895 KB for each frame) | Sends | Median | 90 % | Largest |
|---|---|---|---|---|
| planning frame, the first of a session (packed alone): the 27 moves of the app itself, 2026-12-25 | 27 | 1,085 KB | 1,128 KB | 1,130 KB |
| live frame of a confirm (difference to the planning frame): the same 27 moves | 27 | 75 KB | 120 KB | 142 KB |
| live frame of a confirm: the 370 recorded sends of the PC tools (other stages, 4 to 185 s between the two frames; the bytes only, `--sizes`) | 370 | 151 KB | 490 KB | 779 KB |
| first frame after the move (difference to the live frame; the board is new) | 16 | 509 KB | 554 KB | 566 KB |
| planning frame in preview after a judged move (difference to the last result frame; measured on the files, 5 moves) | 5 | 73 KB | - | 92 KB |
| planning frame of the same board again (Plan tapped again; measured on the files) | 19 | 30 KB | 82 KB | 83 KB |

The report of work order 147 has the other rows of the 370 recorded sends of the PC tools. All 27 moves of the app got the same answers with whole frames and with these frames (plan, confirm and result, field by field without IDs and times).

**What packing costs.** On the JVM of the PC (busy at that time): 54 ms for a frame packed alone, 29 ms for a difference of 500 KB (the hash and the difference included). Level 6 makes a frame 6 % smaller and takes 94 ms. The phone is taken as two to three times slower (an assumption: not measured on the phone). So level 1 stays.

`device` is what `drag.py` asks the phone before a capture. Read it on the phone each time: `{"awake": true, "game_foreground": true, "display": "1080x2340"}`.

## Answers

| Status | Meaning |
|---|---|
| 200 | a judgement: read the fields |
| 400 | the request is not valid (`error`) |
| 401, 404, 405, 411, 413 | token, name, method, length, size. The connection closes |
| 500 | a fault of the service |

**Only `"go": true` permits a touch.** Every other answer, a timeout and a broken connection mean: no touch.

A refusal is `{"refused": {"code", "phone", "text", "cells", "again"}}`. Show `phone` and mark `cells`. (For `shape_outline`, a board with a shape, these are the runes inside its border: issue #132.) `text` is for the log: it comes from the tools and can name commands of the PC. `again` says what can help: `fresh_frame` (the same plan, a new ticket and a new live frame), `new_plan` (a new planning frame) or `look` (the user reads the text first).

Three refusals carry more fields (work order 138). A client that does not know them reads the five fields as before.

| Refusal | More fields |
|---|---|
| `enemy_rule` | `icon`: see "The enemy icon" |
| `read_defender` | `icon`, and `choices`: the entries of the defender list that fit the icon |
| `shield_decision` | `choices`: the shield rules that the flags permit |
| `rules_refused` (work order 154) | `option`: the flag at fault. See "The options" |

A code that an app does not know is a stop: show `phone`, start nothing. The codes are an open list (each reason of a tool is a code).

`auto` is `null` in preview. In auto-wave it is `{"may_continue", "reason"}`, and after a stop also `code` and `phone`. The service decides it, never the app. After a stop, only a wave step starts auto-wave again (one exception: "Another capture", `confirm`). A 400 for a plan, a ticket, a confirm or a result stops it too.

**The short texts.** Every refusal, every stop and every wish for another capture comes with `phone`: at most 90 characters, no command of the PC. (Work order 158) `no_plan` names the rule and the reason when the solver has proven it by counting, for example "Clear ALL Dark is not possible: the board has 1 Dark rune. Tap Rules."; when the search only found nothing, it says "No path meets the rules of this wave.", and when its time ended the search, "No path found in the time. Tap Plan again." (issue #151; for L shapes: "The PC found no path with so many L shapes. Try Move time 2.5 s, or play by hand."). Some texts say "Tap Rules": that is the key of the panel by its first name. A client whose key has another name puts it in that place (the app calls it Strategy since work order 157). Show this text and keep no table of your own. The tables are `core.PHONE`, `phone_texts.py` and `wave_look.AGAIN`; a test fails when a code has no text. `core.PHONE` is the table that the app of work order 132 copied: it does not grow. A refusal that came later has its text in `phone_texts.LATER` (`hp_bar_ended`, `last_hit`, the three of work order 154: `rules_refused`, `options_changed`, `rules_check`, and `another_enemy` of work order 162; `grid_go` and `grid_doubt_go`, in auto-wave `grid_go_auto` and `grid_doubt_auto`, are texts of a refused live frame, no codes). `battle_over` (work order 157) is a refusal and a stop with one text there. `capture_too_old` says "Capturing again." only while the service asks for another capture in auto-wave (`again` beside the refusal) and the app takes it by itself. In every other case `refused.phone` (and `auto.phone`) says what to tap: Go again in preview while the plan is open, Plan after the last live frame of a plan, Auto after a stop of auto-wave. `auto.phone` after a refusal is the text of that refusal.

**A first live kind stops auto-wave (work order 127 round 2).** A plan with `first_live_kind` comes in auto-wave with `may_continue: false` and the reason `first_live_kind: NAME: ...`, and its confirm is refused (`auto_stopped`). The tools play such a board in replay only. The user changes to preview with a wave step (`step: same`, `mode: preview`), looks at the path and taps Go. Each such turn is held again in auto-wave. `auto.phone` names 2消 or 轉化 when the kind comes from that rule of the user (review 173P, L5). The list of the kinds is `first_live.py`; a kind leaves it only after a supervised live wave. Four kinds have left it (work order 174): `no_entry_sign`, `glass_under_go_end`, `l_shield` and `grid`, each with its proof in `first_live.PROVEN`. A plan that rests on them alone has no `first_live_kind`, and auto-wave plays it. A client knows no list: it reads the names as they come, and an answer without the field is an ordinary plan.

A refusal `text` that the tools wrote for the PC can name an option that the app cannot set (`--sticky`, `--shocked-series`). The service cuts such a sentence and ends the text with `In the app: ` and the `phone` text. The whole text is in `actions.log`.

`line` (work order 147, in each answer to a request with frames) is what the service saw of the way of the request: `bytes` (the frames as they came), `upload_ms` (from the head of the request to the last byte of its body) and, for a `confirm` that came to the check, `to_request_ms` (from the ticket to the head of the request: the ticket answer on its way, the capture and the packing on the phone, the request on its way). No rule reads these numbers. A busy PC shows in `ms`, a slow line in `line`. The GO line of `actions.log` has the same three parts in words.

`frame_ids` gives the ID of each frame of the request (`f1`, `f2`, ...). `ms` gives the time of each stage: `decode`, `read` (every reading before the search), `solve`, `check` (every cell of the plan against the frame), `gate` (the check before the touch, on the planning frame or on the live frame), `gate_ahead` (in a plan: the check of a live frame, done on the planning frame for `same_pixels`), `text` (the wait for the text reading), `reading` (in a plan: the field `reading`, see "The board pane").

## Another capture (work order 130)

A spark, a heart or a hit effect hides an enemy HP bar for 0.1 to 0.4 s, and some enemy pictures move. Then the service cannot say `same` from this one picture, although nothing has changed. Or the checks of a live frame took too long. In such a case the service asks for another capture of the same screen, with a fixed number of tries. **Each capture is judged from zero, by the same rule.** The first picture that shows a new wave, a bar that ended or a bar that rose ends it.

```
"again": {"code": "bar_hidden", "phone": "...", "after_ms": 400, "try": 1, "of": 3}
```

| Code | What the service saw |
|---|---|
| `bar_hidden` | an enemy HP bar cannot be read, or only a piece of it, and it was readable before. For a `plan` of auto-wave also (issue #130): something stands in front of ONE END of a bar, so its place on this picture is not sure |
| `picture_moves` | every bar is readable and none is higher, but the enemy picture changed too much for one look |
| `board_moves` | (`result` only) the board is not still. It has no `try` and no `of`: 30 s after the move the service decides. While the screen shows no board and no enemy HP bar (work order 157: dark, or one flat colour) `again.phone` is "No board is on the screen. Is the battle over? Looking again." |
| `too_old` | (`confirm` only) the checks ended more than 3.0 s after the ticket: a busy PC or a slow network. This says nothing about the game |
| `grid_hidden` | (work order 166) the rules of the wave have `--overlay=grid`, and the picture does not show the green grid: an effect over the board, a grid that fades in |
| `grid_doubt` | (work order 166) under the green grid the cell reader flags a rune that is a saved plain one: a number at the edge of its limit at this moment of the pulse. The flag stops the board as always |
| `lock_sparkle` | (issue #185) the PC does not know a rune that stands beside a locked rune: the light of a locked rune sparkles, now and then over the rune beside it |

| Call | How the service asks | What the app does |
|---|---|---|
| `result` | `settled: false` with `again_ms` and `again`; at most 3 tries for one move | wait `again_ms`, capture, send `result` again. This is the loop that the app has for a board that moves |
| `plan`, auto-wave | `need` with `code` and `phone`: 3 captures, 400 ms apart, once for each plan | send the captures in one request, as for GO and END marks. The first one that shows every bar is the planning frame. After a bar with a hidden end it is the first one that shows the SAME enemy with the whole bar (issue #130). When there is none, the service plans the first picture, as before, and a live picture with the bar at another place stops auto-wave |
| `plan` with `nobody_looks` (preview) | the same `need` as in auto-wave, for the same reasons, once for each plan. A request with one frame is a new tap on Plan: it has its own `need` | the same. When no capture surely shows the enemy of this wave, the answer is a plan with a line in `unread`: the path waits for Go |
| `plan`, preview (`bar_hidden`, issue #152) | the same `need` with 3 captures, but only for a wave with a rule about the enemy, and only when one END of an enemy HP bar is hidden: the bar has another place then than on the picture before or after it, and the rules were to check for nothing | the same. When no capture shows the whole bar, the rules can be to check, as before |
| `plan`, preview too (`lock_sparkle`, issue #185) | the same `need`: 2 captures, 400 ms apart, when each rune that the PC does not know stands beside a locked rune: a spark of its light can lie over it. Not with `cells`, and not with `exclude` | the same. The first capture is planned as it stands. A mark that stays is refused as before (`unknown_rune`) |
| `plan`, preview too (`grid_hidden`, `grid_doubt`) | the same `need`: 2 captures, 400 ms apart. A plan has one `need` at most, and a plan with `exclude` has none | the same. In preview the first one without the fault is the planning frame. When none is, the service judges the first one as it is: a plan with the line `The PC sees no green grid on this board.`, or a refusal |
| `confirm`, auto-wave | a refusal `wave_not_same` or `capture_too_old` with `refused.again: fresh_frame`, and `again` beside `refused`; at most 5 live frames for one plan | wait `after_ms`, ask for a new ticket, capture, confirm again. **An app that does not do this stops, as before** |
| `confirm` with `nobody_looks` (preview) | the same refusals, the same `again`, the same 5 live frames | the same. After the fifth one, or without `again`, the path waits for Go |

**Preview (work order 147).** A `confirm` that was refused only because its checks ended more than 3.0 s after the ticket has `again` with the code `too_old` in preview too. It changes nothing at the service: the plan stays open for the next live frame as before (at most 5 for one plan), and each one needs its own ticket and is judged from zero. An app can use it to capture again inside the same Go; the app of today shows the refusal and waits for another Go. A live frame from before its ticket gets no `again`.

**A live frame without the grid (work order 166).** The plan was made on a board under the green grid, the rules have `--overlay=grid`, and the live frame does not show the grid. The refusal keeps its code (`board_changed`), but `refused.again` is `fresh_frame`, one time for each plan: the plan stays open for ONE more live frame. `refused.phone` says "The picture did not show the green grid. Tap Go again.", and `again` has the code `grid_hidden`. The same one time, also without the rule, when every cell that the refusal names is a plain rune that the reader flags: `again` has the code `grid_doubt`, and `refused.phone` says "A rune was not clear under the green grid. Tap Go again." The second such frame closes the plan. In auto-wave the two texts end with "Auto has stopped: tap Auto to go on." (work order 174): an app that does not take the other picture by itself ends auto there. A wave step and a plan then go on, and the rules of the wave are not to check. An app that takes it shows `again.phone`, as for each other wish.

After such a `confirm`, `auto.may_continue` is false: auto-wave is stopped. Only the next live frame of the SAME plan can open it again, when it passes every check. Another call, another fault of that frame or an old ticket leaves it stopped. For a `confirm` with `nobody_looks` the rule is the same: without this wish of the service, the next one is refused with `look_first`.

There is no wish when another capture cannot help: nothing is known of the bar before the move, a bar was full before and after the move, the board did not change, or the count of the coins stepped. A live frame from before its ticket gives no wish either: the capture is at fault.

## Calls

### `session/start`

`{mode, team?, stage?, flags?, arena?, defender?, use_team_ignores?, hp_floor?, speed?, enemy_read?, twos_stay?, turned_runes?, long_list?}` gives `{session, wave, mode, speed, auto, limits, rules, rules_now}`. A new session ends the old one. `rules` and `rules_now`: see "The options".

- `mode`: `preview` or `auto-wave`.
- `flags`: an object with the options of `spin.sh`, for example `{"--first-combos": "5+"}`. They are the rules of this wave. Options that name files are not accepted. In auto-wave, options that name cells are not accepted.
- `stage`: free text for the log. `team`: the ID of a team profile.
- `speed`: the search of the solver for this session. `full` (the default) is the search of `spin.sh`: 8 s, and more for a combo floor. `fast` is 2 s, and the full search again when it finds no plan. A fast plan can have fewer combos. No check depends on the speed.
- `arena`: the service sees the arena on the frame. `true` says it also when the mark cannot be seen. `defender` here is only a name, not a read (see "The arena").
- `hp_floor`: auto-wave stops below this percentage of the team HP (35 or more).
- `enemy_read` (work order 159): the switch Enemy read, `true` or `false`. `true` is ON, the default: the service asks about the enemy icon. `false` is OFF: see "Enemy read OFF". The answer says `enemy_read: false` back for OFF, and nothing for ON.
- `twos_stay` (work order 171): `true` or `false` (the default). `true`: the app takes the set of the rules from each answer, so 2消 can count for the battle or for one turn. See "2消 for the battle or for one turn". A service from before this order refuses the field (status 400): send it only when `features` has `twos_stay`.
- `turned_runes` (work order 173): `true` or `false` (the default). `true`: the app has the row 轉化 with its number. It needs `twos_stay: true` too (else status 400). See "轉化 in the panel". Send it only when `features` has the word.
- `long_list` (work order 177): `true` or `false` (the default). `true`: the panel of the app scrolls and knows rows of the kind `picks`. It needs `turned_runes: true` too (else status 400). See "The long list". Send it only when `features` has the word.

### `plan`

`{session, device, frames | frame, flags?, wave_step?, exclude?, cells?, nobody_looks?}`

- `frames`: 1 frame. For GO and END marks the answer can be `{"need": {"frames": 5, "gap_ms": 150}}`: send 5 captures of the same board in one request. `need` can have a `code`: see "Another capture".
- `frame`: the ID of a frame that the service has, in place of a frame: the last settled result frame, or the last planning frame, for 180 s. No second upload is necessary.
- `flags`: for this turn only (preview). `wave_step`: `step`, `mode`, `flags` and `icon_read` of `session/wave`, done before the plan. A `defender` is not permitted here.
- `cells`: the runes that the owner set on the picture `frame` (preview): see "The board pane".

The answer:

| Field | Content |
|---|---|
| `plan` | the ID of the plan. A newer plan replaces it |
| `board` | five rows of six letters (`w f g l d h`) as the solver got them (with `cells`: the colours of the owner) |
| `reading` | what the PC reads on this picture by itself, and the runes that the owner set. A refusal has it too: see "The board pane" |
| `rules` | each option of the solver with its value and its source (a list; the name is older than work order 154). Of the search whose path is shown: under the green grid the PC makes several searches |
| `rules_now` | the rules of the wave that count, for the status line: `{line, open}`. See "The options". A refused plan has it too |
| `path` | the cells `column,row` |
| `touch` | `profile` (`fast-hold`), `ms`, `events` in screen pixels: `[0, "d", x, y]`, then `[ms after DOWN, "m", x, y]` for each move, and last `[ms after DOWN, "u", null, null]`. The UP always has four entries, and its x and y are `null` |
| `first_batch`, `combos`, `moves`, `results` | what the solver expects |
| `clears` | what the path clears, for a line on the screen of the phone (work order 172): `{"first": [{"base": "g", "groups": [4]}, {"base": "f", "groups": [3]}], "later": [{"base": "d", "groups": [3]}, {"base": "h", "groups": [2, 5]}]}`. `first`: the first batch; `later`: all batches after it. `groups` has the number of runes of each group of this type. The batches stand in their order; in one batch the largest group comes first, then the order of the panel. The numbers are those of the count that checks a plan and that is no code of the solver (`plan_replay.py`), so there are as many groups as `combos` says. New runes are not counted. Under the green grid only the first batch clears: `later` is empty, also when `combos` is larger than `first_batch.combos`. The field is not there when the two counts differ (a line in `actions.log` says why): the plan is a plan all the same |
| `preferred` | only when the wave wishes for rune types (`--clear-all=w,f,most`, work order 170): `{"types": "wf", "cleared": 14, "of": 16, "first_batch": 9}`: the types as letters, how many of their runes the path clears, how many are on the board that the finger leaves, and how many clear in the first batch. New runes are not counted. With turned runes (`--convert`) `of` is another number than on the picture: the runes that turned into these types are in it, and those that turned away are not |
| `kept` | only when the wave keeps rune types in the whole move (`--keep`, work order 170): `{"types": "f", "stays": 93, "falls": 400}`. The types as letters, and in how many percent of the falls that the PC played every rune of them that is on the board now stays. New runes are random, so it is a chance and no promise |
| `at_most` | only when the wave has `--most-combos` (work order 179), and not under the green grid: `{"combos": 4, "holds": 97, "falls": 400}`: in how many percent of the falls that the PC played no more than so many combos came, those of the path and of the runes that fall in together. A chance and no promise, as `kept`. A short line of `warnings` says it too: `<= 4 holds 97%` |
| `enemy_icon`, `enemy_hp`, `warnings` | what the user must see. The order of `warnings`: FIRST, when the rules of the wave are to check (`rules_now.open`), the sentence that says so (preview; auto-wave refuses the plan: `rules_check`; a client can read this one by its place: it is `warnings[0]` exactly when `rules_now.open` is true); then the short lines about the path, the chances first (`\u706b stays 93%`, the numbers of `kept`; `<= 4 holds 97%`, those of `at_most`; `\u6c34\u706b 14/16`, those of `preferred`): the bar cuts the end of a long line, and he must always see a chance (work order 179; before 2026-12-28 they stood behind the text of the screen); then the line about 2消 or 轉化 for one turn (work orders 171 and 173, one line for both: it is over, the one of the battle counts again, or nobody saw if the last move was played); then the question about pairs that did not clear (issue #151: runes of a type that clears in twos in the later batches too lie side by side on the board that the last move left); then a first live kind; the lines about the green grid (`Grid: only the first batch clears.`, and `The PC sees no green grid on this board.` when the user set `--overlay=grid` and the picture shows none); the line about the runes that the owner set ("The board pane"); what a planning frame said that was judged as the frame after a move; the open question about the enemy icon; the text of the screen after the last move; and LAST, one time, the line about an HP bar that is still full (see "A bar that is full before and after the move") |
| `infos`, `unread` | preview only (work order 172): which lines of `warnings` only inform, and what an earlier plan said that nobody has read. See 'The switch "no Go" of the app' |
| `icon` | how the service reads the skill icon beside the enemy, and what it must still hear about it: see "The enemy icon". `enemy_icon` is its label, as before |
| `first_live_kind` | only when the plan rests on a kind of board that no live wave has proven: `lock_glow`, `sticky`, `shocked_series`, `shocked_cell`, `two_match`, `two_match_first`, `two_match_later` (the rule `--2-match`, 2消, in its three kinds), `turned_runes` (the rule `--convert`, 轉化), `turned_number` (another number than 10), `turned_start` (a start on Water, Fire or Heart), `owner_cells` (runes that the owner set), and the seven of the rows in "The long list": `t_shape`, `plus_shape`, `rune_count`, `enhanced_runes`, `type_runes`, `equal_groups`, `most_combos` (several: joined with `+`, eight at most). A line of `warnings` says it in words: the first one, or one behind the lines that stand in front of it (see `warnings`). Show it before Go |
| `search` | `speed` of the session; `ran`: `full`, `fast` or `full after fast` (no second search when the first one for L shapes ended by itself: it is the same search, issue #155); `ms`; `limit_ms`; `cut_by_time`. A refusal after a search has it too. Under the green grid the PC climbs to the most combos of the first batch (the rules alone, then one combo more each time): `searches` is then the number of its searches, and `ms` is the time of all of them. The last one has ended 28 s after the request came, in both passes together |

`cut_by_time` is true when the solver log says that a search was ended by its time, or when the search took all of its time. The combo policy does not write this for each of its steps, so `false` is not a proof.

A plan is open for 180 s, as in `spin.sh`.

**Another plan (preview only).** The user does not like the path: send `plan` with `frame` (the ID of the planning frame) and `exclude`, the list of the IDs of all plans that the user refused on this board. The service searches again and does not let the route end on the end cell of an earlier plan (`--no-end-cell`). Every rule and every check is the same, but the new plan can have fewer combos. It replaces the earlier plan.

- `no_alternative`: no other plan meets the rules, or the rules fix the end cell (`--end`, GO and END marks, a mechanic target). The earlier plan stays open.
- `plan_gone`: an ID in `exclude` is not from this board.

#### The switch "no Go" of the app (work order 172)

With this switch a tap on Plan plays the path at once, and nobody looks at the path before (issue #166). The service does not know the switch: ticket, live frame, `confirm` and `result` are the same. But a preview plan could count on the look of the user until now ("the user sees the path and taps Go himself"). So its answer has:

- `infos`: a list, always there in preview. Each entry is a line of `warnings`, to the letter, that ONLY INFORMS. **Each line of `warnings` that is not in `infos` needs the eye of the user before the move.** The list is closed (`plan_result.infos`): a new line of a later order is not in it by itself. An answer without the field is one of an older service: then the app knows nothing about its lines.
- `unread`: only when it is not empty. What needs the eye of the user and is in no line of `warnings`. (1) The lines about the last move come in `warnings` one time, with the first plan after that move. The app can lose that answer, and the user can cut it with Stop. So each later preview plan has these lines in `unread`, until the app asks for a ticket of a plan that had them: that is the Go of the user. Another path for the same board (`exclude`) is no answer. The next GO, the step `next`, a read and a new session end them too. The line `The enemy HP bar is still full: ...` also ends when each bar on the planning frame is surely below full (`The HP bar was full after the last move: ...` says that itself, and it waits for the Go). (2) `Another enemy? New battle or wave: tap Next wave. The same enemy: tap Go.`: Enemy read is OFF, the wave has no rule about the enemy, and the planning frame shows another enemy than this wave had. Auto-wave asks `another_enemy` there ("Enemy read OFF"); in preview nothing was said, because the user sees the path and taps Go. It comes one time for each other enemy, and as (1) until the Go for a plan that had it.

**`nobody_looks: true` in `plan` and in `confirm`: a move that nobody looked at is as strict as a move of auto-wave.** The app says it for ONE kind of move: a tap on Plan at rest, which plans and plays. (A tap on Go, or on Plan in front of a path that is on the screen, does not say it: there he looked. So nothing changes for each other app.) `features` of `health` has the word; without it an app plays no path without Go. The field is for preview only, with new pictures, without `cells` and without `exclude`; else status 400.

- **At the plan** the service asks what it asks auto-wave: each enemy HP bar can be read, the enemy is surely the one of this wave, no bar is empty while he still stands. When one picture does not surely show him, it asks for three more as there (`need`: `bar_hidden`, `picture_moves`). A picture that surely shows another enemy asks for nothing. What auto-wave refuses is a line of `unread` here, so the path waits for Go: "No enemy HP bar can be read. ...", "Another enemy? ...", "The HP bar is empty ...". So is the reason for which auto-wave would have stopped after the last move ("after the last move: ..."), until his next Go or a wave step.
- **At the confirm** the enemy on the live picture must surely be the one of the planning picture: else `wave_not_same` or `last_hit`, and no GO. When the picture is only unclear, or its checks took too long, the service asks for another live picture as in auto-wave (`again`, "Another capture"), 5 live pictures at most. Each one has its own ticket and its own 3.0 s, and it is compared with the planning picture from zero: one of them must surely show the enemy. After the last one the plan stays open for his Go (`refused.again: fresh_frame` without `again`). The looks count as ONE of the 5 live frames of the plan, so his Go has four. A picture that surely shows another enemy closes the plan at once. While the service asks for another picture nothing is said about the enemy. When one of them was unclear and no sure one comes after it, the rules of the wave are to check and `icon_read` is gone, as after each other sign. `look_first`: the plan has something for his eye, it was made without the field, or the service did not ask for this live picture.

An app with the switch plays without Go only when `infos` is there, each line of `warnings` is in it, `unread` is not there, the answer has no `first_live_kind`, and `rules_now.open` is false. In auto-wave the two fields are not there: each of these lines is a stop or a hold of its own.

| The line of `warnings` | Verdict | Why |
|---|---|---|
| `rules to check (LINE): ...` | needs his eye | another enemy or another battle can stand there. Auto-wave refuses the plan (`rules_check`) |
| 2消 or 轉化 (1 turn) still counts, and nobody saw if the last move was played (`phone_texts.TURN`, each word with `kept`) | needs his eye | the path counts on a rule of which nobody knows if it still counts |
| 2消 or 轉化 (1 turn) is over, also with the one of the battle that counts again (`phone_texts.TURN`, `over` and `back`, for one of the two or for both) | informs | the PC saw the move that used it up, and the path is made with the rules of now |
| `The board fits pairs of 木心, not of 水. Tap Strategy.`, or `The board does not fit pairs of 水. Tap Strategy.` (issue #179; `twos_fit.py`) | needs his eye | the boards after two or more of the last moves do not fit the 2消 of this plan (or a plan without one), and another set of types explains them. The line names only what the boards show, and it changes no rule. In its place the next line does not come |
| `Pairs of 心 did not clear. Does 2消 count in the 1st batch only? Tap Strategy.` | needs his eye | the path counts combos that the game perhaps does not give. A question and no judgement: an enemy or a card can turn runes after a move |
| `first live use (NAME): ...` | needs his eye | no live wave has proven it. Auto-wave holds |
| `Grid: only the first batch clears.` | informs | it says how the path was made. While the grid itself is not proven live, the line of the first live use beside it holds the plan |
| `Grid: no batch after the first one clears, so 2消 "not 1st" never counts here.` | needs his eye | his rule does nothing on this board. Unsure: it stops |
| `The PC sees no green grid on this board.` | needs his eye | the user said that it is there |
| `Your runes: ...` | needs his eye | his word about one picture. Auto-wave refuses it |
| `wave ANSWER: ...; HP bar ANSWER: ...` (a planning frame that was judged as the frame after a move) | needs his eye | the HP bar is not surely the same |
| `the enemy icon reads LABEL and the flags of this wave do not cover it: ...` | needs his eye | the question about the enemy. Auto-wave refuses (`enemy_rule`) |
| `after the last move: ...` | needs his eye | the text of the screen: low HP, a hard hit, no battle screen. Auto-wave stops |
| `水火 14/16` | informs | the count of his own wish. Auto-wave plays |
| `火 stays 93%` | informs | the chance of his own rule. Auto-wave plays |
| `<= 4 holds 97%` | informs | the chance of his own rule (work order 179). The line of the first live use beside it holds the plan until a live move has proven the rule |
| `The enemy HP bar is still full: ...`, and `The HP bar was full after the last move: ...` when it is lower on the planning picture (issue #137) | needs his eye | maybe a NEW enemy. Auto-wave stops (`no_damage`) |
| `The battle before is over. Its rules still count: LINE.` (one time, after the read of the next defender in the arena) | needs his eye | a rule that he set for the battle before makes this path |
| each other line | needs his eye | nobody has judged it |

### `ticket`, then `confirm`

1. `ticket {session, plan}` gives `{ticket}`. The answer waits until 0.8 s have passed since the planning frame.
2. Capture the live frame **after** this answer.
3. `confirm {session, plan, ticket, device, captured_ms_ago, nobody_looks?, frames}`. `captured_ms_ago` is the age of the picture at the send. Calculate it from the **time stamp of the picture itself** (the start of its capture, on the steady clock of the phone), not from the time of the call that reads the picture: a capture queue can give an old picture to a new call.
   The app of work order 147 calculates it BEFORE it packs the picture (`Turns.permit`, then `Bridge.post`), so its number is smaller than the age at the send by the time of the packing (30 to 60 ms on a PC; not measured on the phone). The number can only refuse, so this never makes a GO: the 3.0 s of the service run from the ticket on its own clock and hold the packing, and the stopwatch of the app holds it too.

With `go: true` the answer has `path`, `touch` (the finished event list) and `touch_within_ms`. The app plays exactly this list, once. `golden/touch-events.json` has 24 recorded plans with their event lists and the packets that `drag.py` writes for them (the format is in `golden_events.py`).

`same_pixels: true` says that the live frame has the pixels of the planning frame in rows 615 to 1071 (of 1170), and that the service used its answer for these pixels again. These are all rows that this part of the check reads (`gate_area.py`; a test proves it on the code). It needs a planning frame that passed the same check, and no new answer of the user since then. In every other case the whole check runs. The comparison of the boards, the selection prompt, the portrait mark, the age and all wave rules always run on the live frame.

**The age of the frame.** The limit is the one of `drag.py`: 3.0 s from the start of the capture to the touch-down. The service does not trust the clock of the phone:

- The capture starts after the ticket. Thus the frame is never older than the time since the ticket, on the clock of the service. This time includes the capture, the upload, the wait and every check. `drag.send_once` measures it and refuses above 3.0 s.
- `captured_ms_ago` can only refuse: a value larger than the time since the ticket means a capture before the ticket. The time stamps can refuse too (see "Time stamps").
- The service cannot see the way back. Thus the app starts a stopwatch when it sends the ticket request, and it does not touch when this stopwatch is above 3,000 ms at the touch-down. It also does not touch later than `touch_within_ms` after the answer came. Both are durations on one clock, so a wrong time of day on the phone changes nothing.
- An old picture with a wrong `captured_ms_ago` is found by its time stamp (`old_frame`, `capture_too_old`). The board comparison refuses another board. What stays open: an old picture of the same board with a new time stamp.

**The limit is the same on every line (work order 147).** The 3.0 s guard the time in which nobody looks at the screen: from the start of the last capture to the touch-down. A slow line makes this time longer, so a slow line gets a refusal, not a longer limit. The service counts from the ticket because it is the last moment on its own clock that is surely before the capture. No field of a request and no measurement of the line (`line`) moves the limit; `limits.capture_age_ms` of `session/start` is 3000 for every session. The report of work order 147 has what else guards the same time, and what a phone session must record before the limit can be another number.

One GO for each plan. If the answer does not arrive, do not touch and do not repeat the confirm: send `result` with `not_sent`, then plan again. A plan takes at most 5 live frames, and only after `again: fresh_frame`. (All looks with `nobody_looks` together count as one of them.)

### `result`

`{session, plan, touch, down_to_up_ms?, frames?}` with `touch`: `sent`, `not_sent` (no frame) or `uncertain`. Never send a move again. Each answer has `rules` and `rules_now` ("The options"): after a result that is a sign, `open` is true.

- `down_to_up_ms`: the time from DOWN to UP that the phone measured. Auto-wave goes on only when it is not shorter than the event list and not longer than the move time less 150 ms (the limit of `drag.py`). Without it, auto-wave stops.
- Send a frame when the board stands still. The first answer is `settled: false` with `again_ms`: send another frame after that time. `settled: false` with `again_ms` always means: not judged yet. `again` names the reason ("Another capture"). The screen is settled when two frames at least 1 s apart show the same board. After 30 s without that, the service decides with what it has.
- `board_changed` (preview and auto-wave): `true` when the board is not the one of the plan any more, `false` when it is the same or nothing was played, `null` while the screen moves or when the board cannot be read. After a `sent` move, `false` means: no proof that the game took the move. Look at the game.
- `wave`: `same`, `changed` or `unknown`. `sub_wave` (the HP bars): `same`, `ended` or `unknown`. Both come from ONE function of the tools (`wave_change.judge`, work order 126): it reads every HP bar of every enemy (one bar or two; the upper one is the active one). `changed` needs every bar full and readable. `ended`: one enemy less, the upper bar of a two-bar enemy gone, a bar empty, or a bar full again. `unknown`: a bar that cannot be read on one of the two frames (never `same`; but see "A lower bar is the same enemy"), bars at other places, a bar that rose, a bar that is full before and after the move.
- **After an ended bar the wave is never `same` (work order 138).** When the HP-bar answer is `ended` and the rule says `the same wave`, `wave` is `unknown`: see "An HP bar that ended".
- **In preview, `wave` is `same` exactly when the next plan needs no wave step (work order 138 round 2).** `changed` and `unknown` both hold the next plan, in preview and in auto-wave, until the user has made a wave step: see "A frame after a move that does not show the same enemy". In auto-wave EVERY stop needs a wave step, also a stop with `wave: same` (an HP bar that is full before and after the move, a board that did not change, a move time that is wrong): the plan is then refused with `auto_stopped` (review 138 round 2, R2-L1). With an HP bar that the service cannot read before or after the move (`?`, or no bar), `wave` is `unknown` also where the rule of a stage reads the same bar places and the same picture: the service cannot see a bar end there.
- `auto.may_continue` is true only when the wave is `same`, the HP bars are `same`, the board changed, the touch was `sent`, its time was right and nothing was refused since the last wave step.
- **A frame without a board is judged here, not refused (work order 157).** After the last move of a battle the screen is black or in one colour for a moment. Such a frame never says `wave: same`: at the decision it is the end of the battle, or `unknown`. In each other call a frame of the recorder whose board area is one flat colour is `bad_frame`, as before.
- `battle_over: true`: the battle has ended. See "The end of a battle".
- The text on the screen (team HP, a dialog, the end of the battle) takes seconds to read. When the pictures say `same`, this reading runs beside the next plan, and that plan is refused when the reading says stop. Otherwise the answer has it: `screen`, `battle_over`, `team_hp`. In the arena the answer always has it.
- `signal` is the wave signal of `status.py` for this frame (`wave_changed=no wave_seen=1`; with `bar_changed=yes` and `sub_wave=ended` or `sub_wave=unknown` when the HP bars say so). In the arena, `read_defender` is true when the next move needs a read.

**A lower bar is the same enemy (work order 167, issue #146).** A new enemy and a new bar stand at 100 percent. So a bar that stands at its place after the move, is surely lower and surely below full, and is not empty, is the bar of the same enemy with less HP. Then `wave` and `sub_wave` are `same`, also when the picture moved by a share between the two limits of the rule (a sign that turns in front of the enemy) or when something moved behind the counts. `why` says it: "a bar is lower at its place (91% to 80%): the same enemy, a new one has a full bar (the picture moved by 0.21)". This is the bar itself, the first witness of the rule, and no second reading.

| What | How |
|---|---|
| "surely" | each bar has two limits: its fill goes at least to one column and at most to another (`bar_ends.py`). They come from the part of the bar that is free, when a sign or a ring hides the edge of the fill. On 2,695 recorded pairs of captures of one untouched screen the edge stood on the same column. A bar is lower when it lost 2 columns or more: 0.6 percent of a wide bar, 2.4 percent of a narrow one |
| "full before and after" | only when the bar is full on both pictures. 100 to 99 percent is a lower bar, and 97 percent before and after is the same bar without damage |
| 99 percent, then 100 | `sub_wave: ended` ("an enemy HP bar is full again"): a kill in one move of an enemy that had lost a little looks so. The user is asked |
| when it counts | in a stage, for the first settled frame within 30 s after the GO: a later one can show what the user played by hand. Never in the arena |
| what takes the proof away | a picture share of 0.25 or more, another place (more than 2 columns), one bar more or less, a bar that is or can be higher, a digit of the counts that is another one (an enemy died), something in front of the counts that hides their digits. Then the answer is the one of the rule, as before: `wave_unsure` for a picture between the limits or a step of a count |
| another capture | `picture_moves` also when only the hidden digits take the proof away. `board_moves` also when an enemy HP bar still falls: it must stand on the same column on the two frames that settle the screen. `again.phone` is then "An enemy HP bar still moves. Looking again." When something hid the bar on the first of the two frames, nobody knows if it moved, and `again.phone` is the text of `bar_hidden` |
| the live frame hides a bar | the bar of the planning frame counts: it shows the same untouched screen |
| auto-wave | the live frame of a `confirm`, and the next planning frame: a bar surely below full that stands where it stood proves the same enemy in the same way. A bar whose edge is hidden (`57-66%`) does not stop the plan of auto-wave any more |

What this cannot see: a new enemy that an effect hits before its first picture, with a picture share below 0.25, on a stage without counts (the free stage). None is recorded: 334 of 334 new enemies stood at 100 percent on the first picture that shows their bar. On a stage with counts the digits hold it: they had stepped on each of the 409 recorded captures of a next wave on which they can be read. They do not hold the first enemy of the next BATTLE: a battle begins with 0 and 0, so after a battle of one wave the digits are the same. There only the full bar and the limit of 30 s hold him.

An HP bar that was full before and after the move is `unknown`: a move without damage and a bar that ended with the next full bar behind it look the same. This is not only a thought: an enemy with THREE bars is recorded (`gods-night/b`, m43), and the tools read the two lower ones only.

**A bar that is full before and after the move, and `wave: same` (review 138 round 2, R2-M1): a TEXT, no question.** A kill in ONE move from a full bar reads so too when the next enemy has its bar at the same place and a small picture (review 138 round 2 showed it with the recorded frames of the free stage of 2026-12-25: a picture share of 0.079, below the limit 0.15 of the rule). The service sets no `need_step` there (the owner decides if it must: 53 of 238 recorded stage moves with no change read so, and each of them would get a question). It says the two readings in three places, and it changes nothing that is played or asked:

- `why` of that `result`: `HP bar unknown: an enemy HP bar was full before and after the move: no damage, or the next bar, or a NEW enemy with a full bar (a kill in one move looks the same)`. In auto-wave `auto.reason` has the same words.
- **Preview: the first plan after that move has one more line, the LAST of `warnings`:** "The enemy HP bar is still full: no damage, or a NEW enemy. A new enemy: tap Next wave." It is never `warnings[0]` when the answer has another line. It comes one time: a second plan does not repeat it (but see `unread` in 'The switch "no Go" of the app'), a plan that is refused does not use it up, the wave step `same` keeps it for the path that follows, and the step `next`, a read and the next judged move end it. A planning frame that is judged as the frame after a move (no `result` was sent) has the line too, behind the words of the tools. A plan of auto-wave never has it.
- **Auto-wave: the stop `no_damage`** has `auto.phone`: "The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave." (it comes with the answer; the table `PHONE` has no text for it).
- **Auto-wave: the stop `shield_held` (issue #173).** A shield for L, T or + shapes that holds makes the damage 1, and a bar below full does not show it: `wave` and `sub_wave` are `same`, and auto-wave played on. With a rule for shapes (`--l-groups`, `--shape-groups`), or for a shield that counts (the five of work order 179: such a shield makes the damage 1 too), a move after which no enemy HP bar is lower stops auto-wave: "The HP bar did not fall. Does the shield still hold? Check Strategy, then tap Auto." The rules are to check, as after each stop. Every other wave goes on, as before.

**One better reading (work order 130).** The rule is the one of the tools (`wave_change.judge`). In a stage the service gives it the HP bars as the service reads them (`bar_ends.py`). A shield ring or a glow in front of a bar hides it from the reader of the tools for the whole wave, and an effect at one end makes them read a piece of the bar as a bar at another place. The service then reads the bar from its two gold ends. An edge of the fill that something hides, an end without its partner, or a third bar gives no number. `enemy_hp` of a plan and of a result is this reading. A bar whose edge is hidden shows its two limits (`57-66%`), or their middle when they are 2 percent apart or less; `?` is a bar of which nobody knows anything; a bar that is surely below full never shows `100%` (work order 167). With these bars the rule still needs the same enemy picture for `same`.

The bars of the service never make `unknown` out of a `changed` of the tools. An enemy with three HP bars has no readable active bar (`?`): auto-wave does not play it.

**No second reading decides about the enemy (review 130).** `wave: same` is the answer of the rule, from its two witnesses: the HP bars and the enemy picture. Nothing makes `same` out of another picture: not the digits of the chest and coin counts, and not the skill icon beside the enemy. (Work order 167: the digits can take the proof of a lower bar away. The same digits prove nothing alone.) The first version of this order let the digits decide, and a new enemy with a full bar passed as the old one between two captures without a move when the counts showed the old digits. Now such a frame stops auto-wave, or the service asks for another capture, which is judged from zero.

**The digits say if a count stepped (issue #90).** The rule of the tools has a third question: did the chest or the coin count step? It compares the scene behind the numbers, and there clouds, rays and books move. The service reads the digits (`counter.py`). The same digits: no count stepped, and the bars and the picture decide. Another digit: an enemy died, also where the scene did not move. Nobody can read them: the scene counts, as before. The free stage has no counts, and the sign on its key glows at that place: with the lit key on both frames no count can step.

- The same digits beside another picture are a note only. When the rule does not say `same` because of the enemy picture, every HP bar is at its place and not higher, and the digits are the same, `actions.log` gets a line `a reading that decides nothing` with `coins`. The same line with `coins_yes` (issue #113) comes when the rule says `changed`, another enemy, beside the same digits: another battle that begins with 0 coins too, or a rule that was wrong. After a session, look at the two frames of each line.
- A stop after a move has the code `count_stepped` ("The coin count went up: an enemy died.") only when a digit is another one. When something moved there and nobody can read the digits (a covered count, a stage without counts), the code is `count_scene`: the text for the phone does not say that an enemy died.

In the arena the service has the bars of the tools, so its wave answer is theirs, because the run state of the tools opens the next move there. The `signal` of an answer with the text of the screen (a stop, the arena) is the line of `status.py`.

### `session/wave` and `session/stop`

`session/wave {session, step, mode?, flags?, icon_read?, defender?, device?, frames?}`: the step that the user makes. `next` is another wave: its flags replace the old ones. `same` means that the user looked and it is still this wave: the flags stay unless new ones are given. `flags` of a step replace the flags of the wave, also at `same`: to add a rule, send it together with the flags that the wave has. `icon_read` is the word of the user about an enemy icon that the PC cannot name: see "The enemy icon". It is the word of THIS step: a step that leaves the field out has no word, whatever an earlier step said.

The answer (work order 138: one table; a test compares it with the answers). An answer to a step with a frame has `frame_ids` and `line` too, as each answer to a request with frames:

| Field | Content |
|---|---|
| `wave` | the number of the wave after the step (`next` adds 1) |
| `mode` | `preview` or `auto-wave`, as the session has it now |
| `flags` | the rules of this wave, as the service has them after the step. Compare them with what was sent |
| `rules`, `rules_now` | the same rules for the status line, and if they are to check: `{line, open}`. See "The options". A step `same` without `flags` leaves `open` as it is |
| `auto` | as in every answer: `null` in preview; in auto-wave `may_continue` is true after a step, because a step ends every stop |
| `read` | only when the step recorded a read (see "The arena"): `defender` (the name that was sent), `signal`, `icon` (the LABEL of the icon on the frame, a text, as before work order 138), `lines` (the lines of the defender list for the log) |
| `icon` | only with `read`: the field of "The enemy icon" for the frame of the read, judged with the rules that count after the step |
| `choices` | only with `read`: the entries of the defender list that fit that icon (see "The enemy icon", "Choices") |

A step without a read answers at once. **A read step takes 4.0 to 5.7 s** (measured on 18 recorded arena screens by work order 132; on the 415 recorded arena planning pictures, on a PC at 100 percent load, work order 138 measured a median of 5.2 s, 4.1 to 7.3 s for 8 of 10, and 13.8 s as the longest): the service reads the text of the whole screen to know that it is a settled battle screen. Give this call a time limit of 15 s.

`session/stop {session}` ends the session.

### The enemy icon (work order 138)

This section tells what the service does while Enemy read is ON (the default). For the other position of the switch see "Enemy read OFF".

The service reads the skill icon beside the enemy on each planning frame and on the frame of a read (`defender.py` of the tools). Each plan answer, the refusals `enemy_rule` and `read_defender`, and the answer of a read have the field `icon`:

```
"icon": {"label": "combo_floor:5", "flags": {"--total-combos": "5+"}, "stop": false, "code": "icon_uncovered", "phone": "The enemy icon has a rule that the settings do not have. Read it and set the rule."}
```

| Entry | Content |
|---|---|
| `label` | how the PC names the icon (`none`, `unknown`, `clear_all:f`, `time_cut+combo_floor:6@side` ...) |
| `flags` | the solver flags that this icon asks for, in the form of every `flags` of this protocol. Empty: the icon gives no rule |
| `stop` | true: a kind for which the tools always stop (`unknown`, a shape, a time cut, sticky, shock ...) |
| `code`, `phone` | what the service must still hear about this icon with the rules of the wave, and its short text. Both `null`: nothing is open |

| `code` | The open question | What answers it |
|---|---|---|
| `icon_unnamed` | the PC cannot name the icon | the word of the user: a wave step with `icon_read` and this `label`. In the arena the recorded read answers it |
| `icon_uncovered` | the icon has a rule, and the flags of the wave do not hold it | the flags: a wave step with the flags of the wave and `icon.flags` |
| `icon_stops` | the PC names an icon for which the tools always stop | no flag and no word. Auto-wave does not play this wave. Preview plans it, with the warning |

- **Preview** gives the plan and says the open question in `warnings` (the English sentence of before, `the enemy icon reads ...`) and in `icon.code`.
- **Auto-wave** refuses the plan with the code `enemy_rule`, as before, so that the app of work order 132 reads it. `refused.phone` is the text of the open question, `refused.text` begins with the sentence of before, and `refused.icon` has the fields.
- **The icon is judged before the search.** In auto-wave the refusal comes when the tools start their first search, without that search: 0.4 s in the place of 8.8 s (medians of the 13 recorded pictures of the free stage, with the search of the running service). What the tools refuse before a search comes first, as before: `read_defender`, `shield_decision`, a glow that nobody named, a wish for more frames, and a board whose cells the reader refuses (then the search is left alone and the icon is judged after it). A fault that only the search or the check after it finds (no path, a rune that the check of the plan refuses) comes after the answer about the icon now: 25 of 934 recorded planning pictures.
- **`icon_read` is the word about ONE enemy in ONE phase** (each HP bar is a phase): "I read the enemy text, and it has no rule beside the flags of this wave". It answers only `icon_unnamed`, and only for the label that it names. It opens no icon that the PC can name (before work order 138 it opened every label).
- **The word is the word of ONE wave step (review 138, H1; as before work order 138).** A step that names `icon_read` sets the word. A step that leaves the field out has NO word, also a step `same` that changes nothing; `"icon_read": ""` is the same as no field. So leaving the field out is how a client takes its word away: the app of work order 137 drops its own word at signs that the service never sees (a Stop of the user, who can play by hand after it; an answer that was lost; a fault of the app) and then sends its next step without the field. The service NEVER keeps a word over a step that does not say it. A client says the word again at each step while its own rules say that the word still counts. (The first version of work order 138 kept the word over such a step: auto-wave then played on without a question after a Stop.)
- **Between two steps the service only takes the word away, by its own signs:** every refusal and every stop of auto-wave, except the refusals that say nothing about the enemy or the game (`capture_too_old`, `old_frame`, `no_stamp`, `bad_frame`, `base_gone`, `format_refused`, `ticket`, `busy`, `plan_expired`, `plan_gone` except for a `result`, `frame_gone`, `solver_timeout`, `no_alternative`, `read_not_recorded`). So it drops the word after an HP-bar answer that is not `same`, after `wave_not_same`, after a bar that it cannot read, after each stop after a move (also in preview), after a request that is not valid, and when it asks about another label. In auto-wave each of these is also a stop, and the step that ends the stop must say the word. In preview the next plan has the question again in `warnings` and in `icon.code`.
- **Three cases in which the word is NOT dropped at once** (review 138, L1). In each of them nothing was played. In cases 1 and 3 auto-wave has stopped, so no plan comes before a wave step (which must say the word). Case 2 is NO stop (review 138 round 2, R2-L1):
  1. A refused `confirm` for which the service asks for another live frame (`again`: a hidden bar, a picture that moves). The word waits: the GO of that frame shows the enemy of the planning frame and keeps the word; every other answer to it, and a `plan` in its place (`auto_stopped`), drops the word. The same holds for a `confirm` with `nobody_looks`: there a Go of the user in its place drops the word too.
  2. A `plan` that answers `need` (more captures of a hidden enemy, `bar_hidden`): no refusal and no stop (`auto.may_continue` stays true). When one of the captures shows the bar, the plan and its GO come with the word; when none does, the refusal `enemy_bar_unreadable` drops it.
  3. The stop `not_played` (a `result` with `not_sent`): the board is the one of the plan. The next `plan` without a step is refused (`auto_stopped`), and that drops the word.
- An app that says the word again at each step, only while its own list says that the word counts (the app of work order 132), gets the answers of before: the list above is its list.

**After a read with `unlisted` the service keeps its own reading.** `unlisted` says that the user read the text and that the list has no entry for it. It answers `icon_unnamed`, and nothing else: an icon with a rule still needs the flags, and an icon for which the tools stop stays closed in auto-wave. Before work order 138 every name opened every icon.

**A named entry of the defender list** (a read with its key or one of its names) opens the question only with its rule: the flags of the wave must hold each demand of the entry (a demand with a placeholder, `--clear-all=X`: the option with any value. For `--first-wave-no=X` that is the key `1st only` of `Never clear` or the row `Not in 1st batch`, but not a colour that the wave keeps in the whole move: that is a word about the team, issue #161) and each demand of the icon that the entry does not contradict (a combo floor of a side mark is an added demand). It opens an `icon_stops` only when the entry is about that kind of icon. A name without a recorded read is only a name.

An entry speaks against a demand of the icon only when it is about the icon in the SLOT: one of its icon patterns fits the label, and the first part of that pattern fits the first part of the label (review 138, L2). The entry `tsukuyomi` (`first_no:*`, `--first-wave-no=d`) is about the icon `first_no:l`: its Dark stands in the place of the Light that the icon reads, as in the tools. It is not about the icon `five_colour`: after that read the five colours are still asked (`icon_uncovered`), as after `unlisted`. The entry `combo-side-mark` fits `clear_all:w+combo_floor:6@side` only by the mark beside the slot: Water is still asked. `choices` never offers an entry that speaks against the icon.

#### Choices

`choices` is a list of what a client can send with `session/wave`. A choice is never a new way in: the service checks the name, the frame and the flags as before.

| Where | A choice | How to send it |
|---|---|---|
| `read_defender`, the answer of a read | `{"defender": KEY, "names": [...], "flags": {...}, "needs": [...], "route": "tool"}`: an entry of the defender list that fits the icon. `flags`: its rule as flags that the app can send (a placeholder of the list has the value that the icon gives). `needs`: the options that the user must still set (a placeholder without a value, cells of one board, an option that the app cannot set). `route`: `stop` and `hand` mean that the tools refuse a plan under this name | the read step with `defender: KEY`, a frame of the settled battle screen, and the flags of the wave with `flags` of the choice. `unlisted` is always possible and is not in the list |
| `shield_decision` | `{"flags": {"--shield-rule": "keep_one"}, "phone": "Keep at least one shielded rune on the board."}`: a shield rule that the flags permit. `keep:N` is offered only below the number of shielded runes that the refusal marks | a wave step `same` with the flags of the wave and `flags` of the choice |

#### Enemy read OFF (work order 159)

The owner reads the enemy himself and sets the rules of the wave (issue #141). A session that starts with `enemy_read: false` has Enemy read OFF until it ends. No other call has the field, and a wave step does not change it. The next session is ON again if its start does not say `false`.

| Where | With OFF |
|---|---|
| auto-wave | the icon is never a reason to refuse a plan: no `enemy_rule`. The service plays the wave with the rules that the wave has. A new wave starts with no rule, as with ON |
| preview | no line about the icon in `warnings` |
| `icon` and `enemy_icon`, in each answer that has them | what the PC read, as with ON: `label`, `flags`, `stop`. `code` and `phone` are `null`, because nothing is open |
| `icon_read` in a wave step | not necessary. The service takes it as before, and it changes nothing |

OFF is for each of the three questions: `icon_unnamed`, `icon_uncovered` (an icon with a rule that the wave does not have) and `icon_stops` (an icon for which the tools always stop: a shape, a time cut, sticky, shock and others). The service puts no rule of the icon into the wave. What the icon asks for is only in `icon.flags`.

**OFF changes nothing else.** These answers are the same with ON and with OFF:

- A plan waits for the wave step after a wave that changed, after an HP bar that ended, after a frame that shows nothing sure and after the end of a battle (`wave_step`, `hp_bar_ended`, `wave_unsure`, `battle_over`).
- `rules_check` after a sign that the enemy can be another one. (A wave without a rule about the enemy has a question of its own there: below.)
- `shield_decision`, every other refusal of the tools and of the gate, and every stop of auto-wave after a move.
- The hold of auto-wave for a first live kind.
- **The read of the defender in the arena.** It is a rule of the tools, not a question about the icon: `read_defender` and `read_not_recorded` come as with ON, with the same `choices`. After a read with `unlisted` the icon is no question.
- A read that NAMES an entry of the defender list. The name is the word of the user about a rule, so the flags of the wave must hold the rule of that entry (`enemy_rule`, as with ON). The app names no entry.

**One question of auto-wave that only OFF has (work order 162; review 159, M1).** The service does not always see the end of a battle: the user played the last move by hand, he opened another stage, or the frame after the last move was not clear and he said "still this wave". With ON the question about the icon holds auto-wave at the first enemy of the next battle, and a rule about the enemy has `rules_check` in both positions. With OFF nothing held a wave without such a rule (`plain`, `total most`, a rule about the path or the team): one tap on Auto played there. Now auto-wave refuses that plan, before the search:

- `another_enemy`: "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again."
- **When.** Only in auto-wave, only with OFF, only for a wave without a rule about the enemy, only on a stage, and only when the planning frame shows another enemy than the newest frame that surely shows the enemy of this wave. Preview asks nothing. But a frame of another enemy never takes the place of that frame in preview, also not after a Go there: the first plan of auto-wave after it still asks.
- **The answer is a wave step.** `next`: another battle or wave. **`same` that names `flags`** (the flags of the wave): the user says that they are for the enemy on that frame. From then on this is the enemy of the wave, so the question comes one time. `session/rules` is an answer too: the user set the strategy for the enemy that stands there now.
- **A step `same` without `flags` is no answer, and the question comes again.** The answer of the service that carried the question can be lost: then nobody has read it, and the next tap on Auto must not count as "the same enemy". So a client names the flags only after it has shown the question.
- **What says "another enemy"** (`wave_look.another_enemy`). The digits of the chest or of the coin count are other ones: an enemy died since, or another battle has begun (not for a frame with one bar less: one of several enemies died). Or the enemy picture is another one: the rule of the tools says `yes` with a share of 0.25 or more (every bar is full), or the share is 0.5 or more (the user has hit the new enemy already). Or every bar is full and NONE stands at an old place: one has both ends elsewhere, or two have a new place (small enemies in the next stage of the same chapter; a sign moves one end of one bar, and a hidden bar comes back beside the old ones). Not when both counts have the same digits, the coins are above 0 and each bar stands at its old place: then nobody died, and it is the next bar of the same boss. A battle begins with 0 coins, so the first enemy of another battle never has that.
- **How often** (525 recorded pairs of planning frames in 221 waves of stages): the question comes on 198 of 206 changes, and on 0 of 319 pairs of one wave. The other 8: the same boss at the start of the same stage again (2), a frame without a readable HP bar, which auto-wave does not play (3), a practice stage without counts whose next enemy looks the same (2), one of two enemies that died (1).
- **Not seen:** the same stage again (its first enemy is the same one), and a wave of which the service never had a frame.

**Versions.** A client that does not send the field gets ON. A service from before work order 159 refuses a start with the field (status 400, `unknown field: enemy_read`). So the app sends the field only for OFF.

### The options (work order 154)

The service owns the list of what an app can offer as a choice. An app has no table of options: it draws what `GET /v1/options` gives, and it sends back values that the list gave. The one table is `options.py`: each option of `spin.sh` and each field of a session start has a class there (A: a choice of the app; B: later; C: never), and a test fails for an option without a class.

`GET /v1/health` answers `{"service": "bridge", "protocol": 1, "features": ["options", "board", "twos_stay", "turned_runes", "nobody_looks", "long_list", "use_count"]}`. The word `options` in `features` says that the service has the two calls of this section. A service without `features` (before work order 154) answers 404 for both: the app then shows no rules. Both `GET` calls need the token.

#### `GET /v1/options`

```
{"service": "bridge", "protocol": 1,
 "options": {
  "version": "7ba9441e5ec8",
  "session": [
    {"id": "team", "title": "Team", "choices": [{"value": null, "label": "No profile"}, {"value": "1-28", "label": "1-28"}], "default": null},
    {"id": "speed", "title": "Search", "choices": [{"value": "fast", "label": "Fast"}, {"value": "full", "label": "Full"}], "default": "full"},
    {"id": "hp_floor", "title": "Auto stops below", "choices": [{"value": 35, "label": "35 %"}, {"value": 40, "label": "40 %"}], "default": 35}],
  "wave": [
    {"id": "--first-combos", "title": "Combos, first batch", "group": "enemy", "kind": "one",
     "choices": [{"value": "5+", "label": "5", "part": "at least", "short": "first 5+"}, {"value": "5", "label": "5", "part": "exactly", "short": "first =5"}]},
    {"id": "--keep", "title": "Never clear", "group": "enemy", "kind": "set", "join": ",", "short": "keep",
     "choices": [{"value": "w", "label": "\u6c34"}, {"value": "f", "label": "\u706b"}, {"value": "first", "label": "1st only"}]},
    {"id": "--2-match", "title": "Clears in twos (2\u6d88)", "group": "team", "kind": "set", "join": ",", "short": "2\u6d88", "choices": [{"value": "w", "label": "\u6c34"}, {"value": "h", "label": "\u5fc3"}]},
    {"id": "--move-time-ms", "title": "Move time, at most", "group": "path", "kind": "one", "choices": [{"value": "1500", "label": "1.5 s", "short": "time 1.5 s"}]}],
  "not_together": [
    {"ids": ["--first-wave-have", "--keep"], "rule": "same_value", "phone": "One colour cannot be 'must clear' and 'never' in the first batch."},
    {"ids": ["--clear-all", "--keep"], "rule": "same_value", "phone": "One colour cannot be in 'Clear a colour' and in 'Never clear'."}],
  "presets": []}}
```

(The example is cut: the whole answer has about 7 KB. The page for the owner with every option, in the list or not, is [OPTIONS-TABLE.md](OPTIONS-TABLE.md).)

- `version`: a hash of the list. It changes when a title, a choice, a rule of `not_together`, the default search or the team list changes. `session/rules` wants it back.
- `session`: the choices of a session start, each with the `id` of its field (`team`, `speed`, `hp_floor`), its `choices` (`value` is what the field takes) and the `default` of the service. The team list has only the IDs that a session start accepts, and the label is the ID. It is read at each call.
- `wave`: the rules of a wave, in the order of the panel. `id` is the flag. `kind`: `one` (one value of the choices, or not set), `set` (one or more values, joined with `join` **in the order of the list**, each one time), `number` (only in the list for an app that says `turned_runes`: "轉化 in the panel"), or `picks` (only for one that says `long_list`: "The long list"). `group`: `enemy` (the rule is the word of the user about ONE enemy), `path` (it is about the path only: it can only make the path shorter) or `team` (work order 168: it says what the team can do). An app needs no `group`.
- The short texts: each choice of a row `one` has its `short`; a row `set` has one `short` for the row. `part` groups the choices of a row (`at least`, `exactly`); a choice can have none. The choices of one `part` stand in one line of keys.
- **The room of the app (work orders 158 and 173).** The panel of the app has at most 14 lines of keys and 8 keys in a line, a title of 60 and a label of 40 characters (`Options.kt`). An app from before work order 173 has 12 lines and does not know the kind `number`. A list above that, another `kind`, or another rule in `not_together` takes the key Strategy away from an app (issue #134; an app from before that ends each start). So the service gives a row that needs a newer app only to an app that says that it has the room. The list for an app of before has 12 lines. The one for an app that says `turned_runes` has 14: 轉化, and `Not in 1st batch` (work order 177). An app that says `long_list` (work order 178) has a panel that scrolls: 40 lines, and the kind `picks`.
- `not_together`: `same_value` (the two sets cannot share a value) or `both` (the two options cannot both be set: `--l-groups` beside each rule but `--overlay` and `--move-time-ms`). `spin.sh` and the calls of before take these pairs, and the solver then refuses each board; `session/rules` refuses them at once. An app makes the keys that would break a pair grey.
- What the list cannot say: `--first-combos` `max` beside `--total-combos`, in the rows `--2-match`, `--keep` and `--clear-all` a choice that is no colour (`first`, `later`, `most`) without a colour, and `first` beside `later` (work orders 168 and 170). An app lets the user mark it, and `session/rules` refuses it with its own words.
- `presets`: empty. An app stores its own.

| Rule of a wave | Choices |
|---|---|
| `--first-combos` | `4+` to `10+` and `max` (at least), `3` to `10` (exactly) |
| `--first-attr-combos` | `4+` to `7+`, `4` to `7`: combos that are not Heart (all five colours together, not one colour) |
| `--total-combos` | `5+` to `10+`, `max` |
| `--first-wave-have` | `w f g l d h` (Water, Fire, Wood, Light, Dark, Heart) |
| `--clear-all` | `w f g l d h`, and then `most` (work order 170, the row `Clear a colour`). `w,f`: the first batch clears EVERY rune of these colours, a strict rule. `w,f,most`: a wish and no rule: the path clears as many runes of them as it can in the whole move and still makes good combos (`--prefer` of `spin.sh`). It is never a reason for a refusal, and no sign puts it in doubt. `most` without a colour is refused with its own words. A plan with the wish has the field `preferred`, and its numbers are counted again by code that is not the solver (a difference: `prefer_count`) |
| `--keep` | `w f g l d h`, and then `first` (work order 170, the row `Never clear`). `f,w`: NO batch of the move clears a rune of these colours, so they stay on the board (new runes that fall in from above are not known). `f,w,first`: the first batch clears none of them, and a later one can: that is `--first-wave-no` of `spin.sh`. (An app that says `turned_runes` has a row of its own for it, and no key `first` here: the next line.) `first` without a colour is refused with its own words. All six colours can be set: each plan is then the refusal `no_plan`, at once, with the reason in `phone`. The service counts a plan with kept colours again with code of its own; a kept rune that clears there is the refusal `keep_count`. Under the green grid only the first batch clears |
| `--first-wave-no` | only for an app that says `turned_runes`: `w f g l d h`, the row `Not in 1st batch` directly below `Never clear` (work order 177). `w,h`: the first batch clears no rune of these colours, and a later one can. It goes together with `--keep` for another colour. See "Not in 1st batch" |
| `--2-match` | `w f g l d h`, and then `first` or `later` (group `team`): 2消, the colours that the team clears in twos: a line of two runes is a combo (work order 168). `w,h`: in every batch; `w,h,first`: in the first batch only; `w,h,later`: in every batch but the first. The two words are two keys of the same row; both of them, or one without a colour, is refused with its own words. A call of before can also send `--2-match-when` (`all`, `first`, `later`) beside the colours: the service keeps the one form of the row. Not beside `--l-groups`. A plan with it has the `first_live_kind` `two_match`, `two_match_first` or `two_match_later`, so auto-wave holds. The service counts such a plan again with code of its own; a difference is the refusal `two_match_count`. An app that knows how long 2消 counts has `turn` in the place of `later`: see "2消 for the battle or for one turn" |
| `--convert` | only for an app that says `turned_runes`: one number, `start:1` to `start:30`, and then `turn` (group `team`): 轉化, the first N runes that the finger touches turn into the type of the start rune (work order 173). See "轉化 in the panel". Not beside `--l-groups` |
| `--shield-rule` | `clear_all`, `keep_one`, `keep:2` to `keep:6`, `clear_none` |
| `--l-groups` | `1`, `2`, `3`: L shapes in the first batch. It goes alone; only `--move-time-ms` and `--overlay` can stand beside it (and `--max-moves` of a call of before). Auto-wave plays such a plan (work order 174). An app that says `long_list` has the next row in its place |
| `--shape-groups` | only for an app that says `long_list`: a shape, a number and perhaps a rune type, `T,2` or `T,2,w` (work order 177, the row `Shape alone, 1st batch`). The first batch makes at least so many groups that are each exactly this shape of five runes: `L`, `T` or `+`, in any direction. It goes alone, as `--l-groups`. See "The long list" |
| `--first-runes` | only for an app that says `long_list`, as the four below it (work order 179): one number, `3` to `30`, and then perhaps `more`: the first batch clears exactly `13` runes, or `13,more`: at least 13 (首消 N 粒數盾). See "The shields that count" |
| `--first-wave-have-enhanced` | `w f g l d h`: the first batch clears an enhanced rune of each of these colours (光暗, 三原屬, 五屬強化盾) |
| `--type-runes` | a rune type and a number, `w,6`: at least so many runes of it clear in the whole move (≥N 粒 X 符石盾) |
| `--equal-groups` | two or more of `w f g l d h`: the first batch has the same number of groups of each (連擊相等盾) |
| `--most-combos` | one number, `1` to `20`: at most so many combos in the whole move (≤N 連擊盾) |
| `--overlay` | `grid`: the enemy text names 結界地型, so only the first batch clears (work order 164). The PC sees the grid on the picture by itself; it goes with every other rule |
| `--move-time-ms` | `1000` to `4500` in steps of 500 (group `path`). The solver gets it as a path cap (1500: 32 cells), and the service judges the time of the move against it |

`hp_floor`: 35, 40, 50, 60, 70.

`--max-moves` (a shorter path) had a row until work order 168. The list has no line for it now; `session/start`, `session/wave` and `plan` take it as before.

`--first-wave-no` had a row until work order 170. For an app without the word `turned_runes` the key `1st only` of `Never clear` says it. `session/start`, `session/wave` and `plan` take each form from each app, and `flags` of the answer gives it back as it was sent. What the service itself offers as `flags` (`icon.flags`, `choices`, and the rule in the words `the enemy icon reads ... (its rule: ...)`) has the form of the list of THIS app: `--keep=d,first` for an app with the key, `--first-wave-no=d` for one with the row. When the wave has another value under that name (`--keep=f`, or `--first-wave-no=f`), the rule has the other name, so that a client can add it beside the value of the wave (issue #161). When the wave has a value under BOTH names, no name is free: a client cannot add the rule, and the user marks the colour in the panel (issue #191). A wave that keeps a colour in the whole move holds the demand of an icon that bans it in the first batch. `--prefer` never had a row: a call can send it, and the list says it as `most` of `Clear a colour`.

#### `session/rules`

```
{"session": "...", "options": "7ba9441e5ec8", "flags": {"--keep": "f", "--shield-rule": "keep_one"}}
```

- `flags` is the WHOLE set of the rules of this wave, not a change. An empty object is the plain wave. A lost request cannot leave half a change.
- Without `flags` the call changes nothing, is never refused and answers with the rules that count (`options` is not read then). An app uses it after a lost answer.
- The answer: `{wave, mode, flags, rules, rules_now, auto}`.
- It is the look of the user at the rules, and **never the word "it is still this wave"**. That word is a wave step `same`.
- **`"wave": 2, "use": 7` beside `flags` (issue #138): which Use this is.** `wave`: the wave that the app shows. `use`: a count of the session that grows with each tap on Use, from 1. A request that the app gave up can come later on its old connection. Without the two numbers the service takes it as the newest word. Send both, or none, and only when `features` has the word `use_count`: a service of before answers an unknown field with status 400. The question without `flags` does not read them.

| An accepted set changes | It does not change |
|---|---|
| the rules of this wave (every flag of before is replaced, also one that the list does not offer) | the wave number, the mode |
| the open plan: void, also when the set is the one of before. A ticket for it gets `plan_gone` | `need_step`, an open move, the last judged frame: after a wave change the step is still necessary |
| `icon_read`: dropped. The word was "no rule beside THESE rules" | a stop of auto-wave that is there |
| `open`: false | the frames that the next plan can name (`frame`) |
| in auto-wave: a stop with the code `rules_changed`. Only a wave step starts auto-wave again, as after each stop | |

| Refusal (in this order; nothing of the table above changes) | When | `phone` |
|---|---|---|
| `rules_refused`, without `option` | `use` is not higher than the highest one that came in this session (also with a set that was refused), or `wave` is not the wave of the session | "That Use came late or was for another wave: it changed no rule. Check the rules." |
| `options_changed` | `options` is not the version that the service has now, or it is missing | "The list of rules on the PC is new. Tap Rules again." |
| `result_missing` | a move is open and no frame after it was judged | as in `plan` |
| `wave_step` | the service waits for a wave step: the wave changed, or (work order 138) an HP bar ended, or the frame after the last move did not show surely the same enemy. The code is the same for each such state, so it does NOT say that the wave changed; `phone` is the text of the state. A `plan` request keeps its own codes (`wave_step` only for a wave that changed, `hp_bar_ended`, `wave_unsure`) | the text of the state |
| `rules_refused` | a flag that is no class A rule of a wave, a value that is no choice of its row, a set in another order or with a repeat, a pair of `not_together`, or a set that the rules of `spin.sh` refuse. `option` names the flag (for a pair: its first `id`) | "The PC does not take this rule: TITLE. The rules did not change." (without a title: "The PC does not take this rule. The rules did not change."). For two rules that cannot go together the words of the pair, for example "L shapes go alone: clear the other rules first." (Work order 166: a wave step with such a pair in its `flags` gets the same refusal, and nothing of the step is done.) |

A refused `session/rules` stops auto-wave and takes the word about the icon away, as every refusal does that an app does not keep its word after. It changes no rule and no plan, and `rules_refused` and `options_changed` are no sign for the rules. A request that is not valid (`flags` that is no object of texts, a name above 40 or a text above 80 characters, an unknown field) gets status 400, as in every call. It changes no rule, but it is not "nothing changed": as each 400 it is a sign for the rules, and when the content of a field is wrong (not only its name) the open plan is void and auto-wave stops (`fault`).

#### `rules` and `rules_now`: the rules that count

```
"rules_now": {"line": "keep: \u706b \u00b7 shield: keep 1+", "open": false}
```

| Answer | Field |
|---|---|
| `session/start`, `session/wave`, `session/rules`, `result` (also a refusal) | `rules` and `rules_now`: the same object |
| `plan` (a plan, a `need`, a refusal) | `rules_now`. `rules` stays the long list of a plan |
| `confirm`, only a refusal | `rules_now` (a refused confirm can be the sign that opens the rules) |

- `line`: the rules as the service has them, made from the short texts, in the order of the list, at most 40 characters (a Chinese sign counts as two); `plain` for no rule. The sign between two rules is a middle dot (U+00B7) with a space on each side. More rules than fit: the first ones and `+N`. The shield rule is never folded into `+N`: when it is set, the line names it (`first 8+ \u00b7 shield: keep 1+ \u00b7 +2`). For an app with `twos_stay` ("2消 for the battle or for one turn") 2消 is never folded either, and each other rule gives way first. Only when these two alone do not fit, that line is longer than 40: 54 at most, with ` +N` behind them (issue #151). For an app with `turned_runes` 轉化 is the third one that is never folded: 73 at most with all three. Such an app cuts the END of its own text behind the line then. A colour set: the sign of each colour, without a space (`never: \u706b\u6728`), or `5 colours` (the five without Heart), or `all 6`. A flag that the list does not offer (another client set it with a call of before) is counted in a last part `other: N`: it is never left out. One exception: `--combo-policy=auto` is no rule (the service adds it by itself, as `spin.sh` did).
- `open`: the rules are to check.

**The rules are to check after a sign.** A rule of the group `enemy` is the word of the user about ONE enemy in ONE phase, as `icon_read` is. The service has ONE function for both words (`core._doubt`): each sign that takes the word about the icon away opens the rules too. The signs: each refusal that does not keep the word (see "The enemy icon"), each stop after a move (also in preview), the text reading after the last move when it says stop, a planning frame that is judged as the frame after a move, a result for a move that is not open, a fault, a request that is not valid, (work order 157) a planning frame that surely shows another enemy than the newest frame of this wave, (issue #138) a planning frame on which an HP bar of that frame ended, and a plan or a wave step in the place of the live frame that the service asked for after `wave_not_same`. So: an HP-bar answer that is not `same`, a wave that is not `same`, `wave_not_same`, a bar that cannot be read.

Six refusals take the word away and are NO sign for the rules: `enemy_rule` (a question about the icon: the user answers it with a word or with flags), `read_defender` (the same question in the arena, also on the first wave of each battle: no plan comes before a read is recorded), `auto_stopped` and `rules_check` (the echo of a stop), and `rules_refused` and `options_changed` (they are about the request). The question about the icon in a preview plan is none either, and the hold of auto-wave for a first live kind is none (it is about the board of a frame whose enemy was just judged). A wave step and `session/rules` are acts of the user, not signs.

- `open` is true only while the wave has a rule about the enemy (one exception: another battle, in "2消 for the battle or for one turn"). A plain wave is never open, and neither is a wave with only `--2-match` or `--convert` (work orders 168 and 173: they say what the team can do), `--max-moves`, `--move-time-ms`, `--clear-all` with `most` (work order 170: a wish), or the value `max` of the two rows of combos (work order 158: "as many as possible" is no demand that a new enemy could break). Beside any other rule they change nothing. A flag that the list does not offer counts as a rule about the enemy (not `--combo-policy=auto`).
- **The rules are never dropped.** After a sign they are not valid for auto-wave, and they are still the rules of the wave.
- **Auto-wave refuses** each plan with `rules_check` ("The enemy may have changed. Check the rules of this wave, then tap Auto."), before the search, and a `confirm` too.
- **Preview** plans, and the first line of `warnings` says it. The user sees the path and taps Go himself.
- **What closes them:** an accepted `session/rules` (the same set, or another), or a wave step that names `flags` (`Use rule` of the app of work order 132). A step `next` starts a plain wave. A wave step `same` without `flags`, the question without `flags` and a refused set do NOT close them.
- No rule goes to the next wave, and no call sets a rule by itself. (2消 and 轉化 of an app that knows how long they count do: below.)

**A battle that ended where the service did not see it (work order 157).** The last move was played by hand, or a skill ended the battle, and the client stands in another battle with the rules of the one before. So the service compares each planning frame with the newest frame of this wave (a planning frame, a judged frame that said `same`, the frame of a read), in both modes, by the ONE rule of the tools. A clear `yes` (other bar places or another picture, and every bar full) is a sign: `open` is true, auto-wave refuses with `rules_check`, preview warns. So is an HP bar that ended (issue #138: a rule is the word about ONE phase, and the user can play by hand after a Stop). The rules are not dropped: it can be the next wave of the same battle. An accepted `session/rules` and a step with `flags` begin the comparison anew (the user said the rules for the enemy that stands there now). A frame that is not clear (`unsure`: a sign hides the bar or a part of it) does not take the place of the enemy: the next one is compared with both (issue #152). The frame that auto-wave plans is compared also when it is not the first one of its request. **The same stage again is not seen,** because its first enemy is the same one. Only for a wave with a rule about the enemy. On 667 recorded pairs of planning frames this is a sign on 288 of 339 real changes, on 26 of 27 ended bars and on 5 of 301 pairs of one enemy. (The last bar only reads empty, and its enemy still stands there: no other phase.)

After an ended HP bar on a wave with a rule, the taps of the app are: Auto (the wave step `same`; the plan is refused with `rules_check`), Strategy (the key of its panel), Use, Auto.

#### Versions

- The protocol number stays 1. No call of before changed its request. Each answer of before has its fields of before; `rules` and `rules_now` are new fields, and `rules` of a plan answer is the list of before.
- **An app of before with this service** does not call `options` or `session/rules` and does not read the new fields. It can meet `rules_check`: it sets rules with `Use rule` (a wave step with `flags`), and after a sign auto-wave waits. It shows `phone` and stops. Its ways on: preview (Plan and Go, with the warning), the next wave, or a new session. `Use rule` does not come again for the same icon, because the flags hold its rule.
- **A new app with a service of before:** `health` has no `features`, and `GET /v1/options` gets 404.
- **The list changed** (the service was started again with another table, or a team profile changed): `options_changed`. Ask for the list again. What the app of today does: a service that was started again has no session of before, so the app starts a new one, and each start asks for the list. When only the list changed (a team profile), Use gets `options_changed`, no rule changes, and the next tap on Rules asks for the list first.
- **A lost answer of `session/rules`:** do not send it again. Ask with the call without `flags`: the answer is the truth. The lost request can still come after that: `wave` and `use` keep it out when the user tapped Use again.
- `bridge.jsonl` has each `session/rules` call, as every call. `actions.log` gets a line `bridge | rules | wave=N mode=... flags={...}` for each accepted set, and none for the question.

#### 2消 for the battle or for one turn (work order 171)

2消 (`--2-match`) is a team skill, which counts for the whole battle, or the skill of a card, which counts for one turn (一回合). The service then changes the rules by itself, so an app must take the SET of the rules from each answer. An app that does this says it. For each other app nothing here is true: its 2消 is a rule of one wave, and its answers are those of before.

- `features` of `GET /v1/health` has the word `twos_stay`. An app that knows this section then asks `GET /v1/options?twos_stay` in the place of `GET /v1/options`: the same list, but the last key of the row `--2-match` is `turn` ("1 turn") and not `later`. It says `"twos_stay": true` in `session/start`. The version of THAT list goes with `session/rules`.
- **Without `turn`: the battle.** After the wave step `next` 2消 is still there, and each other rule is gone. It goes away when the battle ends (the step `next` after `battle_over`), in a new session, and with each set that does not have it.
- **With `turn`** (`w,f,turn`; also `w,f,first,turn`): ONE played move. It is used up when a battle screen shows another board after the touch (`touch: sent` or `uncertain`). The answer of `result` has the set without it. The 2消 of the battle that the user had set before comes back there. The step `next` ends `turn` too, because a wave ends with a move. When the user only adds `turn` to the 2消 of the battle (the same colours, the same batches), he corrects it: nothing comes back.
- **Not used up** by a refused plan, a plan without Go, another plan (`exclude`), a refused `confirm`, and `touch: not_sent`. When the service does not know if the move was played, 2消 stays: the board is the same, no battle screen is there (a dialog covers runes, so they look like other ones), or a wave step came in the place of the result. One limit: on a board that moves by itself (snow over it, runes that glow) each other pixel is another board, so a touch that the game ignored uses the turn up there. The next plan then says that it is over.
- **Nothing goes away and nothing comes back without a word.** One line of `warnings` of each plan says it, until the next judged move or the next set (behind the sentence about rules that are to check, when it is there): "2消 (1 turn) is over.", "2消 (1 turn) is over: the 2消 of the battle counts again.", or "Was the last move played? 2消 (1 turn) still counts." An app shows this line directly behind the combos, because the end of a long line is cut.
- `turn` in `flags` of a session without `twos_stay` gets status 400. `later` is no choice of the new list; `session/start`, `session/wave` and `plan` take it as before.

```
"rules_now": {"line": "2消: 水火 (1 turn) · shield: keep 1+", "open": false,
              "flags": {"--2-match": "w,f,turn", "--shield-rule": "keep_one"}, "stays": {"--2-match": "w"}, "ends": "2消: 水火 (1 turn) · shield: keep 1+"}
```

- `flags`: the whole set that counts now, in the form of the list. It is in each answer that has `rules_now`, also in a refusal. The marks of a panel come from the last one.
- `stays`: the rules that the step `next` leaves there (here the 2消 of the battle below the one for a turn; empty after the end of a battle). `ends`: the line of the rules that go with that step, or null. So an app can say before the step what goes and what stays. A step `next` that names `flags` gets exactly those.

**Another battle that the service did not see begin.** The last move was played by hand, or the bar was folded, and 2消 of the battle before would count in silence. The one clean sign is the coin count of the stage: it starts at zero in each battle, and it never falls inside one. So when a frame of this battle showed coins and the planning frame shows none, the rules are to check, as after each other sign: `open` is true, auto-wave refuses with `rules_check`, and the first warning of a preview plan is `rules to check (LINE): another battle has begun: check 2消` (or `轉化`, or `2消 and 轉化`: what was set for the battle before; an app shows this end of the line). `session/rules` (the same set, or another) or a step with `flags` closes it. The phone text of the refusal is "Another battle has begun. Check 2消 (tap Strategy, then Use), then tap Auto.", and an app shows it as it is (not its text for an enemy that changed). A set that the user says after the step `next`, before a picture came, is for what stands there now: its first picture brings no question. The next step `next` ends that. After the sign the step `next` takes 2消 away, and a 2消 of the battle before never comes back below one for a turn. In the 19 recorded sessions of the app the count fell two times, each time in another battle. In 24,911 recorded pictures the count falls to zero at 21 places, each one in another battle. **Not seen:** a battle in which the service never saw a coin (one boss: none until it dies), the arena, a stage without a count, and a new battle whose first waves were played by hand too (its count is above zero again). Another enemy while the count is still at zero is no sign: the next HP bar of a boss can have another picture.

#### 轉化 in the panel (work order 173)

轉化 (`--convert`): the first N runes that the finger touches turn into the type of the start rune, before the first batch. The start rune does not count, and a rune that is touched two times counts two times. The row has a NUMBER, and the panel of an app from before this order has no line for it. So an app says that it has the room.

- `features` of `GET /v1/health` has the word `turned_runes`. An app that knows this section asks `GET /v1/options?twos_stay&turned_runes`, and says `"twos_stay": true, "turned_runes": true` in `session/start`. The version of THAT list goes with `session/rules`. These are the three lists: `options`, `options?twos_stay`, and this one. The first two are the ones of before, with their versions. Another query gets status 404.
- The row has the `kind` `number`:

```
{"id": "--convert", "title": "First runes turn (轉化)", "group": "team", "kind": "number", "before": "start:", "least": 1, "most": 30, "begin": 5, "join": ",", "short": "轉化", "choices": [{"value": "turn", "label": "1 turn"}]}
```

- The value is `before` and one number from `least` to `most`, and then the marked `choices`, each one behind `join`, in the order of the list: `start:5`, `start:5,turn`. A number without a mark is not in the set at all. `begin` is the number that the row shows before the user has set one. The row needs one line: the keys for less and for more, the number, and the choices (8 keys at most, so 5 choices).
- **How long it counts is the same as for 2消** (the section above): without `turn` for the battle, with `turn` for one played move. Each of the two has its own `turn`, and its own older rule below it. `flags`, `stays` and `ends` of `rules_now` have both. The sign for another battle opens both, and the phone text names what is to check: "Another battle has begun. Check 2消 and 轉化 (tap Strategy, then Use), then tap Auto."
- The line of `warnings` after the move names 轉化 in the place of 2消. When one move used both up, it is ONE line: "2消 and 轉化 (1 turn) are over.", "2消 and 轉化 (1 turn) are over: the 轉化 of the battle counts again."
- `rules_now.line` has `轉化 5` or `轉化 5 (1 turn)`, never behind `+N`.
- In a session without `turned_runes`: `session/rules` refuses the row (`rules_refused`), and `turn` behind the number in `flags` gets status 400. `--convert=start:N` without `turn` is a rule of ONE wave there, as each option that the list does not offer. `spin.sh` takes each number from 1 to 99.
- **Each plan with it is a first live use** (`turned_runes`, `turned_number`, `turned_start`), so auto-wave holds. After the move the service writes one line into `actions.log`: which number of turned runes the board fits (N, one less or one more), and how the board looks with each of them. One such line is no proof (`bridge/first_live.py`). It changes no answer.
- The board after such a move is an ordinary board. The next plan reads its picture, and nothing takes the turned runes of a plan for what a picture shows.

#### Not in 1st batch (work order 177)

One colour that never clears in the whole move, and at the same time another one that only does not clear in the first batch (issue #181). The key `1st only` of `Never clear` counts for all marked colours of that row, so it could not say this.

- The row `--first-wave-no` (`set`, the six colours) stands directly below `--keep` in the list for an app that says `turned_runes`. No other word is necessary: such an app has room for 14 lines, and it knows the kind. In that list `--keep` has no key `first`. The two lists of before stay as they are, with their versions.
- `not_together` has four more pairs there: a colour cannot be in this row and in `Never clear`, `Must clear, 1st batch` or `Clear a colour` (`same_value`), and L shapes go alone (`both`).
- **`rules_now.flags` has the form of the list of this app**, for each set that an app of today sends. Two sets of a call by hand keep a part of their own form (issue #191): one colour in `--keep` and another one in `--first-wave-no`, for an app without the row (its list has no other way to say it), and colours as words (`dark,water`). `{"--keep": "w,first"}` of a call of before is `{"--first-wave-no": "w"}` there, and for an app without the row `{"--first-wave-no": "w"}` is `{"--keep": "w,first"}`. A colour that a call named in both ways stands in `--keep` alone. `flags` of the answer stays as it was sent, because an app compares the two. So the panel marks what counts, and Use sends it back.
- `line`: `keep: 火 · never 1st: 水`.
- **No path.** When the two rows together hold all six colours, nothing can clear: the refusal `no_plan` comes at once with the reason in `phone`. A board on which the other colours have too few runes for one combo has the same words: at once with `--keep`, and after the search with `--first-wave-no` alone (2 to 3.4 s on five boards). A path whose first batch clears such a colour by a second count, with code that is not the solver, is the refusal `not_first_count` (issue #191). A path that clears nothing is no plan for a wave with `--first-wave-no`, in both modes (until this order it was one, and auto-wave played it).

#### The long list (work orders 177 and 178)

A list for an app whose panel scrolls. It has room for more rows, and for a row with groups of keys.

- `features` of `GET /v1/health` has the word `long_list`. An app that knows this section asks `GET /v1/options?twos_stay&turned_runes&long_list`, and says `"twos_stay": true, "turned_runes": true, "long_list": true` in `session/start`. The version of THAT list goes with `session/rules`. There are four lists now. The three of before stay as they are, with their versions. Another query gets status 404.
- The list has 40 lines of keys at most, and 8 keys in a line, as before.
- **The kind `picks`: groups of keys, one marked choice of each.**

```
{"id": "--shape-groups", "title": "Shape alone, 1st batch", "group": "enemy", "kind": "picks", "join": ",",
 "picks": [{"id": "shape"}, {"id": "number", "begin": "1"}, {"id": "type", "free": true}],
 "choices": [{"value": "L", "label": "L", "pick": "shape"}, {"value": "T", "label": "T", "pick": "shape"}, {"value": "+", "label": "+", "pick": "shape"},
             {"value": "1", "label": "1", "pick": "number"}, {"value": "2", "label": "2", "pick": "number"}, {"value": "3", "label": "3", "pick": "number"},
             {"value": "w", "label": "水", "pick": "type", "part": "rune type"}, {"value": "f", "label": "火", "pick": "type", "part": "rune type"}]}
```

- The value is one choice of each group, in the order of `picks`, joined with `join`: `T,2` or `T,2,w`.
- **The FIRST group is the head of the row.** Without a mark there the row counts nothing, and the keys of the other groups are grey. It has no `begin` and no `free`. Each other group has exactly ONE of the two. `begin`: this value gets the mark together with the first mark of the head, and one value of the group is always marked then. `free`: the group can stay without a mark.
- The choices stand in the order of the groups, all of one group together. A new line of keys begins where `part` changes. All values of a row are distinct. An app takes a row that breaks one of these rules for an unknown list (no key Strategy), so `test_shape_row.py` holds each row of the kind to them.
- The service judges each value again: a value that is not of this form is refused (`rules_refused`), with the title of the row.

**The row `Shape alone, 1st batch`** stands in the place of `L shapes alone, 1st batch`, which this list does not have. (L字限盾, T字限盾, 十字限盾, each also for one type.)

- L is the rule of before: `L,2,w` goes to the solver as `--l-groups=2,w`, and the plan is the one of that option. T and + are `--shape-groups` of `spin.sh`. A call of before with `--l-groups` is taken from each app. `rules_now.flags` has the form of the list of THIS app: `{"--shape-groups": "L,2"}` for one with `long_list`, `{"--l-groups": "2"}` for each other one. `line`: `T x2`, `T x2 水`.
- **Without a type each group can have another one, and Heart comes last** (issue #155): when the plan needs a Heart group, the solver looks a second time, inside the same time limit, for as many groups with fewer Heart ones. With the type Heart it has Heart groups.
- **Auto-wave plays L and holds at T and +** (`first_live_kind`: `t_shape`, `plus_shape`): "Auto does not play with T shapes yet. Tap Plan, look at the path, then tap Go." Each of the two needs its own live proof (`first_live.py`).
- The shapes of each finished plan are counted again by code that is not the solver. A difference is the refusal `shape_count`.
- After a move with T or + the service writes ONE line into `actions.log`: the shapes of the first batch with their types and the direction of each T, if the runes that stay are where the plan has them, and the HP bars before and after. Not for L: a kind with its live proof needs no line, and the look at the board comes before the next search (issue #195). It changes no answer.
- It goes alone (`both`): only `--overlay` and `--move-time-ms` can stand beside it. "A shape goes alone: clear the other rules first."
- No path: "The PC found no path with so many T shapes. ..." is no proof. "This board has Water runes for 1 T shape at most." is one: the PC counted the runes.

**The shields that count (work order 179, issue #183).** Five rows below those of before, only in this list. Each one is a word about ONE enemy (`group` `enemy`), and they go together with each other and with nearly every other row.

| Row | The flag | `rules_now.line` |
|---|---|---|
| `Runes, 1st batch` (`number`, with the key `or more`) | `--first-runes`: `13` or `13,more`. In the tools it is `13+`: a call of before can send that form, and `rules_now.flags` has the form of the list of this app | `first =13 runes`, `first 13+ runes` |
| `Enhanced runes, 1st batch` (`set`) | `--first-wave-have-enhanced`: `l,d`. The PC reads the enhanced runes on the picture | `enhanced: 光暗` |
| `Many runes of one colour` (`picks`: the type is the head, the number begins with 6) | `--type-runes`: `w,6`. All groups and all batches count together. A path that has the runes in the first batch comes first | `水 >= 6` |
| `Equal groups, 1st batch` (`set`) | `--equal-groups`: `w,f`. With one colour it is refused with its own words | `水=火` |
| `Combos, at most` (`number`, no key behind it) | `--most-combos`: `4`. The runes that fall in count too: see `at_most` | `combos <= 4` |

- What the list says in `not_together`: `Runes, 1st batch` not beside a number of combos in the first batch; `Enhanced runes` not beside `First runes turn`; one colour not in `Enhanced runes`, `Equal groups` or `Many runes` and in `Never clear`; not in the first two and in `Not in 1st batch`; `Shape alone` beside none of the five. What the list cannot say (`rules_refused`, with the words): `Combos, at most` below a number that another row of combos asks for, or beside `try most` and `most`.
- **Auto-wave holds at each of the five** until one live move has proven it (`first_live_kind`: `rune_count`, `enhanced_runes`, `type_runes`, `equal_groups`, `most_combos`). At most eight names come in `first_live_kind`: an app takes no more.
- Each finished plan is counted again by code that is not the solver. A difference is the refusal `shield_count`. After a move ONE line `shield` in `actions.log` has the numbers of the plan, if the runes that stay are where the plan has them, and the HP bars: as long as one of the kinds has no live proof.
- Under the green grid the runes and the combos of the first batch count, and `at_most` is not there: nothing falls in.
- A `no_plan` that counting proves says why: `Water >= 6 is not possible: only 3 Water runes can clear. Tap Rules.`

### The board pane (work order 161)

The owner sees what the PC reads on the board. He sets a rune that the PC does not know, and the plan uses it. The word `board` in `features` of `GET /v1/health` says that the service has this section. An app that does not find the word has no key Board and sends no `cells`.

- **The word of the owner in the pane is a part of ONE plan request for ONE picture.** It counts for that plan and its Go, in preview only. It is no answer in the store and no rule of the wave.
- `reading` opens nothing at the check before the touch. The records and the memory change no plan.

#### `reading` (in each answer of `plan`: a plan, and each refusal after the PC could read the 30 cells of the picture)

```
"reading": {"frame": "f7",
            "rows": ["wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgfw"],
            "marks": {"3,1": "?", "0,4": "frozen"},
            "cells": [{"cell": "3,1", "base": "h", "touch": true}],
            "known": [{"cell": "5,2", "base": "d"}]}
```

| Entry | Content |
|---|---|
| `frame` | the ID of the planning frame. A `plan` with `cells` names it |
| `rows` | five rows of six letters: what the PC reads by itself (`w f g l d h`), or `?` for a cell for which it gives no colour. `cells` never changes it |
| `marks` | the cells with something that is not a plain rune, each with one short word for the screen (12 characters at most), or `?` when the PC cannot name it. A cell can have a letter in `rows` and a mark |
| `cells` | the cells that the owner set, as this answer counted them, in the order of the board. `[]`: none. Show the rings from this list, and no path when it is not the list that was sent |
| `known` | what the PC remembers for cells without a colour of its own, from earlier words of the owner: a PROPOSAL. It changes no plan. `[]`: none |

- **No `reading`:** a `need`; a picture that was refused before the reading (a read of the defender, a selection prompt, a wave step, the square of the pane, a green grid that the PC cannot take out or a rune under it that it cannot read); the outline of a shape; a board that is darkened by a dialog or a fade.
- A letter is the colour of a plain rune, or the colour that the tools read under a mark that they know (a shield, ice, GO, END, a sign, a lock, brackets, an enhanced rune). The reader of the board gives every other rune a name too, for example `Water^` for a glowing rune of ANY colour: such a name is no colour, so the cell is `?`. A frozen rune has no colour.
- The words are one table, `board_pane.WORDS`, each with the label of the tools that it stands for. The marks have the names of `owner_cells.MARKS`: `GO`, `END`, `frozen`, `iced`, `ice`, `shield`, `sticky`, `shot`, `shocked`, `glow`, `no-entry`, `lock`, `thorn`, `curse`, `fire`, `briar`, `hurricane`, `dimmed` (a Light rune under the orange no-entry sign), `unclear` (the picture of the rune is none of the looks that are known as harmless: plain, enhanced, weathered. A frozen Heart under the pink crystal is one: no reader names it), `skull`, `brackets`. With the same name the tools decide about a set cell, so a rune with one of these words is refused with `owner_cell_mark` when it is set with `touch: true` (`dimmed`: when it is set as Light). With `touch: false` only `skull` and `brackets` are taken. **An answer with the stop `owner_cell_mark` has the name of the stop on each refused cell**, also on a rune that had `?` before: `dimmed` is seen only when somebody says that the rune is Light. The next answer has the words of the PC alone again. Two words are about a cell that shows no rune: `fog`, `purify`. Two are about the whole board and stand on each cell: `black-white`, and `dragon` (each rune has the dragon badge, and the PC cannot read one of them). The tools take no set cell on such a board, and none on a board with the outline of a shape that the team ignores or under the green grid (`outline`, `grid`: only in the answer with such a stop). Two are no mark: `badge` (an eye badge whose colour the PC is not sure of) and `enhanced`. A client shows a word that it does not know as it is.
- After `unknown_rune` the refused cell has a mark in each case, also when the PC reads a plain colour there: then the check of the cells sees something on the rune that it cannot name. `?` is a rune with a harmless look that the PC does not know (a weathered rune, for example): the owner can set it. This check stops at the first such cell.
- **A rune that the owner cannot set (issue #153).** `phone` of `unknown_rune` is "The PC cannot play this rune. Tap Plan again. Still so? Play this turn by hand." when one of the refused cells has a word that no set cell opens (each word but `skull`, `brackets`, `badge`, `enhanced` and `?`), when it stands beside a locked rune, or when the tools take no set cell on the board (the green grid, `black-white`, `dragon`). An app that sends the owner to the pane after a refusal does not do it behind a text with "Play this turn by hand."
- The reading costs no run of a reader: the service keeps what the tools read for this plan.

#### `cells` of `plan`

```
{"session": "...", "device": {...}, "frame": "f7", "cells": [{"cell": "3,1", "base": "h", "touch": true}]}
```

- The WHOLE set each time, not a change. A request without `cells`, or with `[]`, has no set cell. The service keeps no set cell for the next request: another plan (`exclude`) sends `cells` again.
- Only together with `frame`. With `frames` (a new picture): status 400. 0 to 30 entries, each with exactly `cell` (`column,row`), `base` (one of `w f g l d h`) and `touch` (true or false), each cell one time. Anything else: status 400.
- The owner can set ANY cell, also one that the PC reads. The set replaces what the PC reads there.
- `touch: false` = the box "Don't touch": the route never starts on this cell, never passes it and never ends on it. The rune can still clear in a group.
- The set is the word of the owner about the COLOUR of a rune on this picture. It changes no rule of the wave and no check of another cell.

| Refusal | When | `phone` | `again` |
|---|---|---|---|
| `preview_only` | the session is in auto-wave | "Another path is possible in preview only." | `look` |
| `frame_gone` | the service does not have this picture any more (180 s, another plan, a result) | "The PC does not have this picture any more. Plan again." | `new_plan` |
| `owner_cell_mark` | each refused cell has `touch: true` and ONE mark that `touch: false` opens: `skull` or `brackets`. `cells`: these cells | "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand." | `look` |
| `owner_cell_mark` | a set cell carries another mark that a reader of the tools names, or two marks, with and without `touch` (also when the whole board is closed: `black-white`, `dragon`, the outline of a shape) | "The PC cannot play a rune with this mark. Play this turn by hand." | `look` |
| `owner_cell_lock` | (issue #194) a set cell beside a locked rune, at a side or at a corner, with and without `touch`. The light of a locked rune moves over it, and before the touch a set cell must show the pixels of its picture: before, a path came, and each Go was refused with `board_changed`. `cells`: these cells. No search | "A rune beside a locked one cannot be set. Clear it, then tap Plan." | `look` |
| `grid_with_mark` | set cells on a board under the green grid 結界地型, with and without `touch`. `cells`: the set cells | "Under the green grid the PC takes no rune that you set. Clear them, then tap Plan." | `look` |
| `overlay_on_frame` | the square of the pane is on a picture of `plan`, `confirm`, `result` or `session/wave`; or the square of the line at the top of the screen (work order 172, at 68,24) | "The board pane is on the picture. Close it, then tap Plan."; for the line "The line at the top of the screen is on the picture. Tap Plan again." | `fresh_frame` |
| every other stop of the tools | as without `cells` | as before | as before |

A plan with `cells` that meets another unknown rune is refused with `unknown_rune`, and the set stays in `reading.cells`.

**A board under the green grid (work order 164) takes no set cell.** The word of the owner is about the pixels of one picture, and the grid pulses: no two pictures of such a board are equal, and no board with both was recorded. The tools say it before they read a rune, so a set cell never gets a path there and then no Go. `reading` of such a board is what the PC reads with the grid taken out of the picture (the marks and the letters as on any board), and `known` is empty. No call takes the set there, so no record comes from such a board. A wave with the rule `--overlay=grid` and a picture WITHOUT the grid is an ordinary board: it takes set cells.

**The plan answer with set cells** has `first_live_kind` with the name `owner_cells` and one line in `warnings`: `Your runes: 3,1 Heart; 0,4 Water (not touched).` Go is as for every plan: a ticket, a live picture after it, the board of the live picture is the board of the planning frame, each other cell passes its own check, 3.0 s. The check of the live picture knows the set cells, also when an answer file changed since the plan. **Auto-wave never plays such a plan:** it refuses the request, a wave step makes an open plan void, and the last check refuses it too.

#### The square of the pane

The pane has no veil, so a picture of it would read as a board. The app looks for its square on each picture, and the service looks for it too: four points of the square at 8,1204 (24 x 24 pixels of the screen, colour FF00FF), each inside 60 levels in each channel (`python bridge/board_pane.py --square` makes the table of the recorded frames). The panel of the rules has the same square.

#### What the PC remembers

- **When:** a plan with set cells got `go: true`. Then the board on the phone was the board of the picture, pixel for pixel, after the owner looked at it. A set that was never played leaves no record. The record is written after the answer has left.
- **What:** one provisional record of the source `app` (`normal`, the normal handling) for each set cell where the PC had no colour, a mark that it cannot name, or another colour, with the picture of the planning frame in the review data. A rune with a mark that the tools name gets none: it is not `normal`. It trains nothing and opens nothing (the entry `app` of `judge-policy.json` is closed) until the owner confirms it on the PC: in the pane, on the review page or in the terminal ([judge.md](../docs/game/judge.md), "The source `app`").
- A record that the store refuses (the owner has answered this rune on the PC, or called this answer wrong) is a line in `actions.log`, never a stop. It leaves no row in `labels.csv`: an empty row there is an open question for the owner.
- While a tool of the PC writes its answers (`labels.lock` is there), the record waits for the end of the next answers, 40 times at most. Then it is lost, with a line in `actions.log`.
- **`known`:** for each cell without a colour of the PC the service compares the pixels with the saved crops of the records of the app that are not `wrong`, and of the owner's own answers with the normal handling. The comparison is the one that the check of the cells uses for an answer of the owner (`turn.answer_pixels`). When every crop that looks like the cell has the same colour, that is the proposal. A saved crop whose own pixels read as another colour than its answer is left out. On a board that takes no set cell (the green grid, `black-white`, `dragon`) there is no proposal. The app shows the proposal, and it counts only when the owner sends it in `cells`.

`golden/board-answers.json` has a real answer of the service for each case of this section.

### An HP bar that ended (work order 138)

The first live session of the app (2026-12-25): a move killed the enemy of a stage with several battles, and the next enemy stood there with a full bar. The rule read `the same bars and the same picture` (a small enemy changes a small share of the picture), the answer was `wave: same`, `sub_wave: ended`, and preview offered the next plan with Go.

- **`wave` is `unknown` when `sub_wave` is `ended` and the rule says `the same wave`.** After an ended bar the picture never decides alone: the same enemy with its next bar and a new enemy with a small picture look the same. `signal` stays the line of the tools. A clear change (`changed`) is as before. No stage screen shows a battle counter on a settled frame, so no second witness is used.
- **No plan before the user has said which enemy stands there.** After a result with `sub_wave: ended` (and after a planning frame that is judged as the frame after a move), `plan` is refused in preview and in auto-wave with `hp_bar_ended` ("The HP bar ended. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave."). Only a wave step opens it: `same` (the same enemy), `next` (a new one). `why` of the result says "the same enemy with its next bar, or a new enemy. The pictures cannot tell the two apart"; it does not repeat the reading of the rule.
- **In the arena the question of the tools comes first.** When the tools ask for the read of the defender after such a frame (a bar that is full again, an upper bar that is gone), `plan` is refused with `read_defender` in preview and with `auto_stopped` in auto-wave (the stop after the move), not with `hp_bar_ended`. The read step is the wave step that opens both.
- **The last hit.** An HP bar that stands at its place and reads 0 is a living enemy with a rest of HP below one percent. Auto-wave does not play it: `plan` is refused with `last_hit` ("The HP bar is empty and the enemy still stands: give the last hit with Go."), before the search, and a live frame that shows it is refused with the same code. The stop after the move that emptied the bar has `auto.code: last_hit` too. Preview plans it: the user gives the last hit with Go. Before work order 138 this was `wave_not_same` at each start of auto-wave.

### A frame after a move that does not show the same enemy (work order 138 round 2)

The fence of "An HP bar that ended" had a hole (review 138, M1). The screen after a kill is often no battle screen: the banner of the next battle, a dialog, the result screen. On such a frame the service does not believe the pictures (`wave: unknown`, `sub_wave: unknown`), and before this round it then asked for no wave step: preview gave the next plan and its GO, also when a bar had ended behind that screen.

- **After a move, `plan` is refused in preview and in auto-wave until a wave step, whenever the answer of `result` was not `wave: same`.** `changed`: `wave_step`, as before. `sub_wave: ended`: `hp_bar_ended`. Every other `unknown`: **`wave_unsure`** ("The enemy is not clear. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave."). The cases: a frame that is no battle screen (`screen` is `dialog`, `other` or `?`: a dialog, the banner of a wave, a team HP that cannot be read; the end of a battle has its own answer, below), an enemy HP bar that the service cannot read before or after the move, no bar at all, bars at other places, an enemy picture between the two limits of the rule, a step of the chest or coin count.
- The refusal opens nothing, and nothing counts down: every `plan` gets it again (with new frames, with more frames, by a frame ID: `frame_gone`). Only a wave step opens it: `same` (the user looked: the same enemy) or `next`.
- **A frame that reads `wave: same` needs no step, as before.** That is the same bar places and the same picture with HP bars that the service can read. A bar that is full before and after the move is `sub_wave: unknown` and stops auto-wave (`no_damage`); preview plans on, and the plan says both readings in its last warning (`result`, "A bar that is full before and after the move").
- A planning frame that is judged as the frame after a move (preview, no `result` was sent) follows the same rule: `wave_unsure` when the rule of the tools says `unsure` or a bar cannot be read. Before: a plan with a warning.
- The text of the screen that is read BESIDE the next plan (the pictures said `same`, `same`) is as before: auto-wave refuses that plan (`auto_stopped`), preview gets the plan with the warning `after the last move: ...`. One reason is stronger since work order 157: the battle is over (`battle_over`, both modes).
- In the arena the question of the tools comes first, as after an ended bar: `read_defender`, and the read step opens both.
- The app of work order 137 does not meet `wave_unsure` on its normal way: at every `wave` that is not `same` it asks "Still wave N?" before its next plan, and Yes sends the step.

### The end of a battle (work order 157)

The first battle that the app won (2026-12-26): the frame after VICTORY was black, `result` refused it (`bad_frame`), and the reading of VICTORY came three minutes later, with the first frame of the next stage. Now `battle_over: true` in the answer of `result` is the ONE word for it.

| What says it | From |
|---|---|
| the VICTORY banner, the loading screen after the last kill, the result page | the text reading of a frame after the move |
| no board on the screen (dark, or one flat colour) and no enemy HP bar, and the text reading knows no battle screen, no dialog and no banner of a wave on it | the frame at the decision, 30 s after the move. On the free stage a dim screen says it only with a team HP of 0 (GAME OVER). The page of a card alone never says it (work order 162): the game shows one after some wins, and the owner can open one, so the question stays (`wave_unsure`) |
| such a screen earlier after the same move, and no battle screen and no enemy HP bar at the decision (issue #152: living enemies are no end) | a menu or a reward window that came after it |
| the banner or the loading screen on the last picture before a BRIGHT page that stands still (issue #152) | the text reading of that picture at the decision. On a stage only, and only when neither of the two pictures has an enemy HP bar |

- A frame with a board whose team HP cannot be read is NOT the end (`wave_unsure`). Of 969 recorded frames after a move 50 have a dark board: 46 after the last kill, 3 with GAME OVER, and the window of a revival, which is a dialog.
- **Which frame is read.** One text reading runs at a time beside the answers of `result`, and it takes longer than the time between two frames. The newest frame with a board waits, and it is read first when the screen goes dark: on a stage the banner is the last frame with a board. The FIRST dark frame without an enemy HP bar waits too (issue #152): after a win with a new card it is the loading screen with the word for the end, and the page of the card that comes after it has no word.
- The answer has `battle_over: true`, whatever its `wave` says: the frame can already show the board of the next battle (`wave: changed`). In auto-wave the stop is `battle_over`.
- **Every `plan` is refused with `battle_over` until the wave step `next`, in preview and in auto-wave** ("The battle is over. On the board of the next battle: tap Next wave."). So is the plan beside which the text of the last move was read (before: a warning in preview). In the arena the read of the next defender comes first, as after each other frame that is no battle screen.
- **The next battle starts with no rule.** The step `next` has only the flags that it names. The rules of the battle that ended are "to check" from the end on, as after each sign; a client shows them no more, and says what was cleared when the next wave begins.
- **A step `same` is refused with `battle_over` too (review 157, M1).** Before, it made the service forget the end, and auto-wave went on in the next battle: a client whose answer with the end was lost, or an app that does not know `battle_over`. When the service was wrong and the battle goes on, the way is `next` as well: the user sets his rules again. One exception: in the arena the read of the next defender (`same` with a frame and `defender`). It keeps the rules, so the first plan after it says it in `warnings` (issue #152): "The battle before is over. Its rules still count: total most." Rules that are to check have the line `rules to check (LINE): ...` in its place.
- **The team HP of the battle before.** The first judged move of a battle is compared with the team HP at the end of the battle before, perhaps of another team. The stop `hard_hit` stays there, with its own words: "The team HP is much lower than in the battle before. Look at it, then tap Auto."
- `session/rules` before that step is refused with `wave_step`, as in each state that needs a step.

### The arena

The rules are those of `spin.sh`. The next move needs a read of the defender (`read_defender`):

- on the first wave of each battle, also after a result screen in the same session;
- after a wave change, and after a frame that cannot decide it. In the arena, an HP bar that is full again, an upper bar that is gone and an HP bar that cannot be read are such frames;
- when the planning frame does not show the enemy of the last judged frame of the session (work order 126: the HP bars, the enemy picture, the counter and the skill icon are compared; a wave that ended outside the app, for example by a hand move, is seen here). When no HP bar is found on either frame (an enemy behind a shield effect), only the same picture passes (a share of 0.15 or less): such an enemy can be refused more than once while its effect moves. The same enemy behind an effect: send a new planning frame, or make the read;
- after a move without a judged frame.

The read is a step of its own. The user reads the text of the enemy and closes the dialog. Then the app captures a new frame and sends `session/wave` with `defender` (a name of the defender list, or `unlisted`), `device` and this one frame. The service records the read with the code of `status.py`, on a settled battle screen only. The answer has `read`: the name, the signal and the lines of the defender list. In every other case the answer is `read_not_recorded` and nothing changes.

A name without a frame, a name at `session/start` and a wave step inside `plan` record nothing. Never send the read without the user: the name says that a person read the text.

`GET /v1/health` answers `{"service": "bridge", "protocol": 1, "features": ["options", "board", "twos_stay", "turned_runes", "nobody_looks", "long_list", "use_count"]}`. It needs the token too. `features`: see "The options", "The board pane", "2消 for the battle or for one turn", "轉化 in the panel" and "The long list".
