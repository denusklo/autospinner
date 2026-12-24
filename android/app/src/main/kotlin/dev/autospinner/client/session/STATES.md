# The states of the phone client

`Turns.kt` is the machine, `Ports.kt` has its phases, taps and the four interfaces. The service is in `../net/Bridge.kt` (the protocol: `bridge/PROTOCOL.md`). Tests: `TurnsTest` (T), `BridgeTest` (B), `LiveServiceTest` (L: by hand, against the real service).

**The word of the user.** `session/wave` has one call, in `Turns.step`. Only a tap of the user reaches it:

- Yes on a question, or
- the tap on Auto (and on Plan, when the service is still in auto) while the app knows the wave and the mode of the service. The step `same` then follows at once.

**The word about the enemy (work order 132).** When the service does not know what the enemy wants, it asks: with the refusal `enemy_rule` (auto), with the refusal `read_defender` (the arena, also preview), or with a warning in a preview plan. `View.read` is the ONE answer that the app can give, or null. Only the tap Enemy read and then Yes send it. The step starts nothing: Plan or Auto needs its own tap.

| The service says | `View.read`, and what Yes sends (`session/wave`, `same`, `preview`) |
|---|---|
| the icon reads `unknown` | `icon_read: unknown`, "no rule" |
| the icon reads LABEL, with a rule | `flags`: the rules of the wave and this rule |
| the same, but the wave has another value for an option of the rule, or it has the rule already | null: no answer fits |
| the icon reads LABEL, without a rule | null |
| `read_defender` | `defender: unlisted`, with a new picture |

The answer is for this wave. A step to the next wave and a new session take it away. A move with an unknown result takes "no rule" away, so the service asks again. A rule stays then: it is one more demand, and only the user can say that this is another wave. After a read in the arena the service does not look at the icon any more (`core.py`, `_icon`), so the app does it for each plan.

The question "Still wave N?" comes only in UNSURE and when the mode of the service is not known after a lost step. It has `look` set, so it does not look like the usual question. The test rig checks in each test of T that each wave step has its own tap.

A tap that is not in the second column is dropped. It is never kept for later (T `the taps that count in each phase`, `a tap at the wrong time is dropped and changes nothing`).

| Phase | Taps | What happens |
|---|---|---|
| OFF | Start, End | no session |
| STARTING | Stop, End | `session/start`, always in preview |
| IDLE | Start, Plan, Auto, Wave, End; Enemy read when `read` has an answer | a session, no plan. `look`: the user must look at the game first |
| UNSURE | Start, Plan, Auto, Wave, End | a move was played and its result is not known, so nobody can say if the wave has changed. Auto is off, and `look` is set. Plan and Auto only ask "Still wave N?" |
| CHANGED | Start, Wave (next only), End | the service said that the wave has changed |
| PLANNING | Stop, End | capture, `plan` |
| READY | Go, Re-plan, Auto, Wave, Stop, End; Enemy read when `read` has an answer | preview only: the path is on the screen |
| CHECKING | Stop, End | the path is hidden; `ticket`, capture, `confirm` |
| MOVING | Stop, End | the finger; a Stop waits for the UP |
| WATCHING | Stop, End | capture and `result` until the service has judged |
| ASKING | Yes, No, Stop, End | the question "Wave N+1?" before each step to the next wave, "Still wave N?" when nobody knows it, and the question about the enemy (`read` is what Yes sends) |
| STEPPING | Stop, End | `session/wave`; after Plan or Auto the turns follow |
| CLOSED | none | the end of `run` |

## Transitions

| From | Event | To | Test (T, or B) |
|---|---|---|---|
| OFF | Start, a good answer | STARTING, IDLE | `preview - Re-plan, one Go, ...` |
| STARTING | any fault, Stop | OFF | `whatever breaks at whatever call of ...`, `a time-out at each call` |
| IDLE, UNSURE, CHANGED | Start | STARTING; the old session is forgotten | `a new start forgets everything of the old session` |
| IDLE | Plan, the service is in preview | PLANNING, READY | `preview - ...` |
| IDLE | Plan, the service is still in auto | STEPPING (`same`, preview) at once, then PLANNING | `auto stops - the service refuses the next plan, and Plan goes back to preview` |
| IDLE | Plan or Auto, the mode of the service is not known after a lost step | ASKING "Still wave N?" with `look` | `a wave step without an answer` |
| IDLE, READY | Auto, the mode of the service is known | STEPPING (`same`, auto) at once, then PLANNING | `auto - turn after turn without a Go ...`, `the wave is known - Auto starts at once from IDLE and from READY` |
| UNSURE | Plan or Auto | ASKING "Still wave N?" with `look`; nothing is sent | `an unknown result closes the wave - ...` |
| IDLE | Plan after a lost `not_sent` (nothing was played: the wave is known) | says it, then PLANNING | `a lost not_sent is said before the next plan` |
| PLANNING | the service asks for 5 pictures | PLANNING, one time | `GO and END marks need five new pictures`, `five pictures are asked for one time only, ...` |
| PLANNING | `frame_gone` in preview after a move | PLANNING with a new picture, one time | `preview takes one new picture when the service did not keep the frame` |
| PLANNING | a plan of another wave or mode | OFF | `a plan of another wave or another mode is no plan` |
| PLANNING | auto: a plan without `may_continue: true` | IDLE, auto off | `auto needs the word of the service in every answer` |
| PLANNING | a refusal | IDLE; `wave_step`: CHANGED | `auto stops - the service refuses the first plan`, `a plan that the service refuses because the wave changed ...` |
| PLANNING | the refusal `enemy_rule` or `read_defender`, and the app has an answer | IDLE with `look` and `read` | `the PC cannot name the enemy icon - ...`, `the arena - the read goes with a new picture, ...` |
| PLANNING | the refusal `enemy_rule`, and no answer fits | IDLE without `read`: a tap on Enemy read is dropped | `an icon for which the PC always stops - ...`, `a rule of the icon is added ...` |
| PLANNING | preview: a path, and the warning that the rules do not cover the icon | READY with `read`. Go stays free | `the PC offers the rule of the icon - ...`, `a preview plan with a warning ...` |
| PLANNING | auto, after a read in the arena: the PC names the icon | IDLE `icon_rule`, auto off, no ticket | `the arena - the user said no rule, ...`, `the arena - a read whose answer is lost ...` |
| PLANNING | any other fault, Stop | IDLE | `whatever breaks ...`, `Stop in each busy phase`, `Stop cuts a plan and a confirm that wait`, `no picture, no plan` |
| READY | Go for this plan | CHECKING | `two taps on Go are one move, ...` |
| READY | Re-plan | PLANNING, READY with the new plan | `preview - ...` |
| READY | Re-plan: `no_alternative`, or 20 refused plans | READY with the earlier plan | `no other plan - the earlier one stays, with its Go`, `after 20 refused plans the last one stays` |
| READY | Re-plan: any other fault | IDLE, no plan | `a Re-plan that fails leaves no plan` |
| READY | Stop | IDLE | `No goes back, and nothing is sent` |
| CHECKING | `go: true` for this plan, path and list, in time | MOVING | `preview - ...`, `the clock runs from the request of the ticket` |
| CHECKING | refused with `fresh_frame`, preview | READY with the same plan; it needs another Go | `a refused confirm - another picture can help, ...` |
| CHECKING | the same in auto, or any other refusal | IDLE | `auto does not try a second picture`, `a refused confirm - the board changed` |
| CHECKING | a GO for another plan, path or list | `not_sent`, IDLE | `a GO that is not for this plan, this path and this list is no GO` |
| CHECKING | no answer, a broken answer, Stop | `not_sent`, IDLE | `whatever breaks ...`, `a time-out at each call`, `Stop cuts ...` |
| CHECKING | the GO comes after the time-out | nothing: it has no reader | `a GO that comes after the time-out is not played, ...`, B `a late GO has no reader, ...` |
| CHECKING | more than 3.0 s since the ticket, before the send | IDLE; the picture is not sent | `the clock runs from the request of the ticket` |
| CHECKING, MOVING | too late for the DOWN | `not_sent`, IDLE | `a slow way back of the GO, and the smaller limit of the service` |
| PLANNING, CHECKING, STEPPING, WATCHING | a picture that does not say its format | IDLE (WATCHING: UNSURE); the picture is not sent, after a ticket the service hears `not_sent` | `a picture without a format never leaves the phone` |
| PLANNING, CHECKING, WATCHING | a picture with a wrong stamp, or a phone that does not show the game | IDLE (WATCHING: UNSURE); the picture is not sent | `a picture with a stamp from outside its capture ...`, `a phone that does not show the game sends no picture` |
| CHECKING, MOVING | the overlay cannot show the phase | IDLE, no capture or no touch | `an overlay that cannot hide its path stops the turn` |
| MOVING | Stop before the DOWN | `not_sent`, IDLE | `Stop in each busy phase` |
| MOVING | the player says that no event was injected | `not_sent`, IDLE | `not_sent - no event was injected` |
| MOVING | the UP | WATCHING | `preview - ...` |
| MOVING | not sure, a fault of the player, a DOWN after the limit | WATCHING with `uncertain`; judged `same`: IDLE, no next turn | `uncertain - also after a fault of the player, ...`, `the finger is told the limit, ...` |
| WATCHING | preview: judged, the same wave | PLANNING, READY (waits for Go) | `preview - ...`, `a bar that was full before and after - ...` |
| WATCHING | auto: `may_continue: true`, the same wave and HP bars | PLANNING | `auto - turn after turn ...`, `auto needs the word ...` |
| WATCHING | auto: the same wave, but anything else is not right | IDLE, auto off | `auto stops - an HP bar that ended, ...` |
| WATCHING | the wave has changed | CHANGED | `auto - turn after turn ...` |
| WATCHING | the wave is unknown, the board never settled, the battle is over | UNSURE | `an unknown result closes the wave - ...`, `auto stops - an HP bar that ended, ...` |
| WATCHING | the same wave, but an enemy must be read | IDLE with `look` and `read` | `the end of a battle, an enemy that must be read ...`, `the question is for this wave - ...` |
| WATCHING | Stop | after the judgement: IDLE, UNSURE or CHANGED | `Stop while the finger moves ...`, `Stop in each busy phase` |
| WATCHING | any fault, or no judgement in 45 s | UNSURE; the result is still owed | `a lost result - ...`, `a board that is never judged ends the watch`, `a time-out at each call` |
| WATCHING | `plan_gone`: the service has judged the move, and that answer was lost | UNSURE; nothing is owed any more, and only the user can say which wave it is | `an unknown result closes the wave - ...` |
| IDLE, UNSURE, CHANGED, READY | Wave | ASKING | `auto - ...`, `the arena - ...` |
| IDLE, READY | Enemy read | ASKING with `look`; nothing is sent | `the PC cannot name the enemy icon - ...`, `Back and Stop answer nothing - ...` |
| ASKING | Yes after Enemy read | STEPPING (`same`, `preview`; the arena: with a new picture), then IDLE. No plan and no auto follows | `the PC cannot name the enemy icon - ...`, `the PC offers the rule ...`, `the arena - the read goes with a new picture, ...`, L |
| ASKING | No or Stop after Enemy read | No: READY with the open plan, or IDLE. Stop: IDLE. `read` stays | `Back and Stop answer nothing - ...` |
| ASKING | Yes after Wave | STEPPING, IDLE in preview | `auto - ...`, `the arena - ...` |
| ASKING | Yes after Plan or Auto | STEPPING (`same` with the mode), then PLANNING | `auto - ...`, `auto stops - the service refuses the next plan, ...` |
| ASKING | the same from UNSURE | the same; the step has no flags, and an icon only when the user gave it with this tap | `an unknown result - the step after Yes does not carry the icon ...` |
| ASKING | No | READY with the open plan, or IDLE, UNSURE, CHANGED as before | `No goes back, and nothing is sent`, `an unknown result closes the wave - ...` |
| ASKING | Stop | no plan; IDLE, UNSURE or CHANGED as before | the same two tests |
| ASKING | Yes, a result is still owed | WATCHING first (a new picture, no new touch), then the step | `a lost result - the user looks ...`, `a lost result - no wave step before the judgement` |
| ASKING | the same, and the late judgement does not say `same` | after Plan or Auto: no step, CHANGED, UNSURE or IDLE. After Wave: "still this wave" is refused when the wave has changed | `a lost result - what the late judgement closes stays closed`, `a lost result - no wave step before the judgement` |
| ASKING | the same, and the late result gets `plan_gone` or no answer | UNSURE, no step: the user must answer again | `an unknown result closes the wave - ...`, `a lost result - no wave step before the judgement` |
| STEPPING | no answer to the step to the next wave | OFF: the number of the wave is not known | `a wave step without an answer` |
| STEPPING | no answer to the step `same`, or Stop after Plan or Auto | IDLE, UNSURE as before; the mode of the service is not known, so the next Plan asks again | `a wave step without an answer`, `an unknown result - the step after Yes ...` |
| STEPPING | Enemy read: refused, no answer, or Stop | IDLE, `read` stays. Without an answer the mode of the service is not known, and the app takes the read of the arena as done | `the read that gets lost or refused - ...`, `the arena - a read whose answer is lost ...` |
| STEPPING | Enemy read: the answer has other rules than those that were sent | OFF | `the read that gets lost or refused - ...` |
| STEPPING | the step to the next wave is done | IDLE; the answer about the enemy and its rules are gone | `the PC cannot name the enemy icon - ...`, `the PC offers the rule ...` |
| STEPPING | auto without `may_continue: true` | IDLE, auto off | `auto needs the word of the service in every answer` |
| STEPPING | refused or not valid | IDLE, UNSURE or CHANGED, as before | `a wave step without an answer`, `a session that the service does not know any more` |
| any | the service does not know the session | OFF | `a session that the service does not know any more` |
| any | an exception or an Error in the app | IDLE, UNSURE, CHANGED or OFF with a text; the worker lives | `an Error in a call does not end the worker, ...`, `an overlay that cannot hide its path ...` |
| any | an interrupt of the worker thread | as End | `an Error in a call does not end the worker, and an interrupt closes it` |
| any but CLOSED | End | CLOSED after `session/stop` | `End in every phase closes the session and touches nothing more` |
