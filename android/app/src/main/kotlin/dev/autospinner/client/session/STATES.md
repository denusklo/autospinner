# The states of the phone client

`Turns.kt` is the machine, `Ports.kt` has its phases, taps and the four interfaces. The service is in `../net/Bridge.kt` (the protocol: `bridge/PROTOCOL.md`). Tests: `TurnsTest` (T), `BridgeTest` (B).

A tap that is not in the second column is dropped. It is never kept for later (T `the taps that count in each phase`, `a tap at the wrong time is dropped and changes nothing`).

| Phase | Taps | What happens |
|---|---|---|
| OFF | Start, End | no session |
| STARTING | Stop, End | `session/start`, always in preview |
| IDLE | Start, Plan, Auto, Wave, End | a session, no plan. `look`: the user must look at the game first |
| CHANGED | Start, Wave (next only), End | the service said that the wave has changed |
| PLANNING | Stop, End | `session/wave` (into or out of auto), capture, `plan` |
| READY | Go, Re-plan, Auto, Wave, Stop, End | preview only: the path is on the screen |
| CHECKING | Stop, End | the path is hidden; `ticket`, capture, `confirm` |
| MOVING | Stop, End | the finger; a Stop waits for the UP |
| WATCHING | Stop, End | capture and `result` until the service has judged |
| ASKING | Yes, No, Stop, End | the question before a wave step |
| STEPPING | Stop, End | `session/wave` |
| CLOSED | none | the end of `run` |

## Transitions

| From | Event | To | Test (T, or B) |
|---|---|---|---|
| OFF | Start, a good answer | STARTING, IDLE | `preview - Re-plan, one Go, ...` |
| STARTING | any fault, Stop | OFF | `whatever breaks at whatever call of ...`, `a time-out at each call` |
| IDLE, CHANGED | Start | STARTING; the old session is forgotten | `a new start forgets everything of the old session` |
| IDLE | Plan | PLANNING, READY | `preview - ...` |
| IDLE | Plan, the service is still in auto | PLANNING with `session/wave same preview` first | `auto stops - the service refuses the next plan, and Plan goes back to preview` |
| IDLE, READY | Auto | PLANNING with `session/wave same auto-wave` first, then the turns | `auto - turn after turn without a Go ...` |
| IDLE | Plan or Auto after a lost result | WATCHING first (a new picture, no new touch), then PLANNING | `a lost result - the user looks, ...`, `a lost result - what the late judgement closes stays closed` |
| IDLE | Plan after a lost `not_sent` | says it, then PLANNING | `a lost not_sent is said before the next plan` |
| PLANNING | the service asks for 5 pictures | PLANNING, one time | `GO and END marks need five new pictures`, `five pictures are asked for one time only, ...` |
| PLANNING | `frame_gone` in preview after a move | PLANNING with a new picture, one time | `preview takes one new picture when the service did not keep the frame` |
| PLANNING | a plan of another wave or mode | OFF | `a plan of another wave or another mode is no plan` |
| PLANNING | auto: a plan without `may_continue: true` | IDLE, auto off | `auto needs the word of the service in every answer` |
| PLANNING | a refusal | IDLE; `wave_step`: CHANGED | `auto stops - the service refuses the first plan`, `a plan that the service refuses because the wave changed ...` |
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
| PLANNING, CHECKING, WATCHING | a picture with a wrong stamp, or a phone that does not show the game | IDLE; the picture is not sent | `a picture with a stamp from outside its capture ...`, `a phone that does not show the game sends no picture` |
| CHECKING, MOVING | the overlay cannot show the phase | IDLE, no capture or no touch | `an overlay that cannot hide its path stops the turn` |
| MOVING | Stop before the DOWN | `not_sent`, IDLE | `Stop in each busy phase` |
| MOVING | the player says that no event was injected | `not_sent`, IDLE | `not_sent - no event was injected` |
| MOVING | the UP | WATCHING | `preview - ...` |
| MOVING | not sure, a fault of the player, a DOWN after the limit | WATCHING with `uncertain`, then IDLE | `uncertain - also after a fault of the player, ...`, `the finger is told the limit, ...` |
| WATCHING | preview: judged, the same wave | PLANNING, READY (waits for Go) | `preview - ...`, `a bar that was full before and after - ...` |
| WATCHING | auto: `may_continue: true`, the same wave and HP bars | PLANNING | `auto - turn after turn ...`, `auto needs the word ...` |
| WATCHING | auto: anything else | IDLE, auto off | `auto stops - an HP bar that ended, ...` |
| WATCHING | the wave has changed | CHANGED | `auto - turn after turn ...` |
| WATCHING | the wave is unknown, the board never settled, the battle is over, an enemy must be read | IDLE with `look` | `the end of a battle, an enemy that must be read ...`, `auto needs the word ...` |
| WATCHING | Stop | IDLE after the judgement | `Stop while the finger moves ...`, `Stop in each busy phase` |
| WATCHING | any fault, or no judgement in 45 s | IDLE with `look`; the result is still owed | `a lost result - ...`, `a board that is never judged ends the watch` |
| IDLE, CHANGED, READY | Wave | ASKING | `auto - ...`, `the arena - ...` |
| ASKING | Yes | STEPPING, IDLE in preview | `auto - ...`, `the arena - ...` |
| ASKING | No | READY with the open plan, or IDLE | `No goes back, and nothing is sent` |
| ASKING | Yes after a lost result | WATCHING first; "still this wave" is refused when the wave has changed | `a lost result - no wave step before the judgement` |
| STEPPING | no answer to the step to the next wave | OFF: the number of the wave is not known | `a wave step without an answer` |
| STEPPING | refused or not valid | IDLE or CHANGED, as before | `a wave step without an answer`, `a session that the service does not know any more` |
| any | the service does not know the session | OFF | `a session that the service does not know any more` |
| any but CLOSED | End | CLOSED after `session/stop` | `End in every phase closes the session and touches nothing more` |
