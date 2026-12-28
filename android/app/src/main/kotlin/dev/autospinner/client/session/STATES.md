# The states of the phone client

`Turns.kt` is the machine, `Ports.kt` has its phases, taps and the four interfaces. The service is in `../net/Bridge.kt` (the protocol: `bridge/PROTOCOL.md`). Tests: `TurnsTest` (T), `BridgeTest` (B), `LiveServiceTest` (L: by hand, against the real service), for the rules of a wave `RulesTurnsTest` (R) and `OptionsTest` (O), for the bar at an enemy icon beside the marks of the panel `EnemyIconTest` (I), and for the end of a battle and the key Strategy `BattleOverTest` (E) and `StrategyBarTest` (S). For the pane "Board": `BoardTurnsTest` (W) and `ReadingTest` (D). `Board.kt` has the taps, the draft and the memory of that pane. For the switch Enemy read OFF: `EnemyReadOffTest` (F). For the switch "no Go": `NoGoTest` (N). For the line at the top of the screen: `OutcomeTest` (P).

**The word of the user.** `session/wave` has one call, in `Turns.step`. Only a tap of the user reaches it:

- Yes on a question, or
- the tap on Auto (and on Plan, or on Use of the pane "Board", which goes the way of Plan: when the service is still in auto, or when the service can still have a word about the enemy that the app dropped) while the app knows the wave and the mode of the service. The step `same` then follows at once, or
- the tap on Use in a panel for the NEXT wave (work order 157: a panel that was opened after a wave change or after the end of a battle). The bar and the head of that panel say that it is for the next wave. The step `next` goes first, and the set of the panel follows it.

These taps are the word of the user for the WAVE, never for the enemy: `Tap.Auto` and `Tap.Plan` carry nothing.

**The word about the enemy (work order 132).** (Enemy read ON, the default. For OFF see "Enemy read OFF" below.) When the service does not know what the enemy wants, it asks: with the refusal `enemy_rule` (auto), with the refusal `read_defender` (the arena, also preview), or with a warning in a preview plan. `View.read` is the ONE answer that the app can give, or null. Only the tap Enemy read and then Yes send it. The step starts nothing: Plan or Auto needs its own tap.

| The service says | `View.read`, and what Yes sends (`session/wave`, `same`, `preview`) |
|---|---|
| the icon reads `unknown` | `icon_read: unknown`, "no rule" |
| the icon reads LABEL, with a rule | `flags`: the rules of the wave and this rule |
| the same, but the wave has another value for an option of the rule, or it has the rule already | null: no answer fits |
| the icon reads LABEL, without a rule | null |
| `read_defender` | `defender: unlisted`, with a new picture |

**What the bar says at an icon that stops auto (issue #187).** The refusal `enemy_rule` has the object `icon` (bridge/PROTOCOL.md, "The enemy icon"), and the app reads two fields of it: `code`, the question that is open, and `stop`, a kind for which the PC always stops (`Enemy.asks`, `Enemy.stop`). `Turns.iconWay` makes `View.icon` from them. The app never guesses from the rule alone where the refusal leads on:

| `icon` | `View.icon` | The bar | Test |
|---|---|---|---|
| `icon_stops` | STOP | the words of the service alone, also while the key Enemy read can add a rule (two icons, and one of them is a stop): no mark, no word and no key opens such an icon | I `the real service - an icon that marking a type does not open - ...` |
| `icon_uncovered` with `stop: false`, the rule is one of rune types, and the panel takes a tap on each type that is missing | MARK | "Tap Strategy and mark the type.", when `View.read` is null (the wave has another value for each name of that rule). The short text stands alone, because the words of the service in front of it leave no room | I `the real service - the crest of Wood beside two rows with a mark - ...`; `PresenterTest`, `an enemy with a rule that the app cannot answer - ...` |
| the same, but a type is grey beside another mark, the rule is a number of combos, or the row has a mark that is no type (`most`) | WORDS | the words of the service | I `the real service - an icon that marking a type does not open - ...` |
| no such object (an older service), another code, no `stop`, another form | WORDS | the words of the service | I `only the word of the service leads to mark the type - ...`, B `what the service does not know about the enemy - ...` |

**"No rule" is the word about ONE enemy in ONE phase (work order 132 round 2; review 132, the Medium).** Each HP bar of an enemy is a phase. The app keeps the word (`icon` in `Turns`) only while nothing says that the enemy may be another one or in another phase. At each such sign it drops the word (`doubt`):

- No wave step says it again.
- The view at rest in which it happened has `dropped` set, and the bar says "Enemy read is gone: read the enemy again." (one time).
- The service can still have the word. So no plan on a new picture is asked before a wave step: Auto always makes one, and Plan makes one then too (`same`, preview, without `icon_read`). In preview no next plan comes by itself while this is so: not after the move that took the word away, and not after the move of a path that stayed on the screen when the word went (the PC named another icon; issue #108). Re-plan is for the same picture, whose icon the app has seen: it keeps the question.
- The service then judges the icon again, as in a new wave, and asks if it must (`enemy_rule`, or the warning of a preview plan). Only Enemy read and the key with the answer say a word again.

**Why a step says the word AGAIN at all.** The service of today takes `icon_read` from each wave step alone, also from a step `same` (`core.wave`: `s.icon = body.get('icon_read')`). Without the word in the step of Auto, auto can never start on an icon that the PC cannot name. So the step of Auto, and the step of Plan when it makes one, say the word again while it counts. This is the same word, not a new one: no tap makes a word. `Tap.Auto` and `Tap.Plan` carry nothing, and a `Tap.Wave` that names an icon is dropped. The test rig checks in each test of T: a wave step names an icon only after the key with the answer, or as the same word again in the same wave with no step between that left it out; and a step with `flags` or `defender` comes only from a question.

A rule that the user took ("Use rule") stays until the next wave. It is a rule of the wave at the service: one more demand, and the service compares it with its own reading of the icon at each plan (in preview a path without it would be free). The read of the arena stays at the service too: the tools ask for the next one by themselves (`read_defender` after a new HP bar or a new enemy). After a read in the arena the service does not look at the icon any more (`core.py`, `_icon`), so the app does it for each plan.

What takes "no rule" away, and the one result that does not:

| Sign | The word | Test (T) |
|---|---|---|
| the step to the next wave is done | gone | `Next wave from rest - ...`, `auto - turn after turn ...` |
| a new session | gone (nothing is said: `dropped` is not set) | `a new session has no word about the enemy - ...` |
| a result of a move: the touch is `sent`, `settled`, `wave: same`, `sub_wave: same`, no `battle_over`, no `read_defender`, and in auto `may_continue: true` | **stays: the one result that keeps it** | `each result of a move in auto - ...`, `preview - after a move that ends the HP bar ...` |
| the same result in auto, but the service stops with a code of the list `AFTER` | stays (work order 137: the code decides, never the text). **The list is empty today (review 137, L3), so each stop of auto after a move takes the word away**, also `team_hp_low` | `each result of a move in auto - ...` |
| a result with `wave: same` and `sub_wave: ended` or `unknown`: the next HP bar, or a bar that was full before and after (review 132, case a) | gone | `the next HP bar of the same enemy - ...` (answers of the real service), `each result of a move in auto - ...` |
| a result with `wave: changed` or `unknown`, not settled, `battle_over`, `read_defender` | gone | `each result of a move in auto - ...` |
| auto: the service does not say `may_continue: true` after the move, and its stop has no code, a code that is not in `AFTER`, or a code that the app does not know. The reason (`auto.reason`) is a free text: the app does not read it, also when it has the words of a kept stop | gone | `each result of a move in auto - ...`, `auto stops - an HP bar that ended, ...` |
| a Stop of the user, in each phase that takes it (work order 137, decision 7): he can play by hand after it, and the app does not see that | gone | `Stop takes the word about the enemy away - ...`, `Stop in each busy phase`, `the reasons of the app itself - ...` |
| a Stop at rest (IDLE) while the app has the word (review 137, M1). Without the word the tap does not count there | gone. Nothing else happens: no picture, no call, nothing for the helper. A view that names a reason keeps it (work order 150) | `Stop at rest - one tap takes a stored word ...`; `ClientTest`, `Stop at rest - alive on the bar only while ...` |
| a Fold of the bar (work order 150): the user goes to the keys of the game below the bar, and the app does not see what he does there | gone, as after a Stop. The folded bar cannot say it: the view of the unfold has `dropped` | `the fold is a Stop too - ...` |
| a Stop that the machine took in a busy phase and that no call saw before the next rest: the call was not cut (the step to the next wave), or its answer came first (review 137, L1) | gone at that rest. The view keeps its text and its code, with `dropped` | `a Stop that no call of the worker saw is a Stop all the same - ...` |
| auto: a plan or a wave step without `may_continue: true` (review 137, L2) | gone, whatever the code of the stop is (`auto.code`), also a code of `KEPT` | `auto - a plan or a wave step that stops auto takes the word ...`, `a kind of board that no live wave has proven - ...` |
| auto: the service refused a live picture with a code that is not kept (`wave_not_same`), asked for another one, and gave the GO for a later picture of the same plan | **stays**: the service judged that picture from zero against the planning frame | `auto - the service refuses a live picture and asks for another one - ...`, `the second live frame with the real service - a hidden HP bar ...` |
| the same, and no GO came (the tries ended, a refusal without a wish, a lost answer, too slow) | gone, also when the last reason alone is a kept one | `auto - the enemy stays hidden - ...`, `auto - while the app waits for another live picture, ...` |
| a touch that is not sure; a result that did not come | gone | `each result of a move in auto - ...`, `an unknown result - the step after Yes ...` |
| UNSURE and CHANGED, by each way | gone | the same tests |
| a plan that asks about the icon while the word counts: the PC reads another icon now. In auto such a plan is not played (`icon_rule`) | gone | `the PC names the icon now - ...` |
| a refusal or a fault before a touch | by its code: the next table | `each refusal code of the service - ...`, `the reasons of the app itself - ...` |

The codes. The first part is the table `PHONE` of `bridge/core.py` (all 40 codes; the test compares its list with `Words.TABLE`). "stays" is the list `KEPT` in `Turns.kt`; each code that is not in it takes the word away, also a code that the app does not know. The table counts before a touch only: after a touch without a judgement (UNSURE) no code keeps the word.

| Code | The word | Why |
|---|---|---|
| `capture_too_old`, `old_frame`, `no_stamp`, `bad_frame`, `base_gone`, `format_refused` | stays | the picture, its age or its way to the PC: nothing about what is on it. Case with the real service: `a picture that was too old says nothing about the enemy - ...` |
| `ticket`, `busy` | stays | the order of the calls |
| `plan_expired`, `plan_gone`, `frame_gone` | stays | the plan or its frame is not open any more at the service; nothing was played |
| `solver_timeout` | stays | the search ran out of time |
| `no_alternative` | stays | there is no other path; the earlier one stays open |
| `read_not_recorded` | stays | the read step itself was refused: nothing was recorded, and the question stays |
| `wave_step` | gone | the wave changed (CHANGED) |
| `wave_not_same` | gone | review 132, case (b): the enemy may be another one. With the real service: `the enemy may be another one - ...` |
| `enemy_bar_unreadable` | gone | a HP bar that the PC cannot read: the phase of the enemy is not known |
| `enemy_rule` | gone | the service asks about the icon: it does not have the word any more, or it reads another icon |
| `read_defender`, `defender_list` | gone | a new enemy or a new HP bar in the arena; an enemy that the PC does not play from the app |
| `result_missing` | gone | a move without a judgement |
| `board_changed` | gone | the board changed without a touch of the app: a hand played, or the game still moved when the PC judged the last move |
| `same_move` | gone | the board of before the last move: nobody knows if that move was played |
| `phone_state` | gone | the app did not see the game |
| `selection_prompt`, `selection_prompt_maybe` | gone | a skill of the team is open: it can end the enemy or its HP bar |
| `no_plan` | gone | no path meets the rules: the turn is for the hand, and the app does not see a move of the hand. A mark of an enemy skill can be the reason (frozen runes, a shield rule) |
| `unknown_rune`, `answer_missing`, `shield_decision`, `shape_outline`, `sticky_look_unnamed`, `sticky_colour_unreadable`, `sticky_looks_shocked`, `sticky_too_many`, `locked_runes_cleared` | gone | a mark on the board that an enemy skill makes: "no rule" is in doubt, and the turn is for the hand |
| `auto_stopped` | gone | its reason is a free text (also "after the last move: the banner of a wave is on the screen"). The refusal of the next plan after the text reading has this code whatever the reason is (also "the team HP is below 35 percent"): the service sends the short text of the reason (`refused.phone`), but not its code |
| `gate_refused` | gone | the code of each text of the tools that has no code of its own |
| `auto_flags`, `preview_only` | gone | requests that this app does not make: the app and the service do not agree |
| `another_enemy` (Enemy read OFF only, where the app has no such word) | gone | another enemy can stand there |
| each other code (the service makes codes from the texts of the tools: `named`) | gone | not known |
| of the app: `too_late`, `not_sent`, `no_capture`, `old_picture`, `no_format`, `no_alternative` | stays | too slow, no event was injected (also NO TOUCH), no picture: nothing was played, and nothing is said about the game |
| of the app: `stopped` | gone | the Stop of the user (work order 137, decision 7): after it he can play by hand |
| of the app: `touched` ("no Go", work order 172), at rest | gone | his finger was on the game between the tap on Plan and its move: he can have done anything there |
| of the app, about the runes of the owner (work order 162): `other_runes`, `touches_rune`, `new_pictures`; of the service: `owner_cell_mark`, `overlay_on_frame` | gone | the app and the service do not agree, or a mark of an enemy skill is on the board: the stricter side |
| of the app: `phone_state`, `icon_rule`, `auto_stopped`, `first_live_kind`, `broken_answer`, `other_session`, `not_judged`, `timeout`, `no_connection`, `status_NNN`, `token`, `too_long`, a fault in the app | gone | the app did not see the game, or nobody knows what the service did. `first_live_kind`: a mark of an enemy skill is on the board |
| a plan or a wave step in auto without `may_continue: true`: the code of its stop (`auto.code`), or `auto_stopped` when it has none | gone, whatever the code is (review 137, L2). The list `KEPT` is for a refusal. The service can put each refusal code into `auto.code` (`_refused` in `bridge/core.py`), and a stop of auto is not that refusal. The service of today sends `first_live_kind` there | `auto - a plan or a wave step that stops auto takes the word ...` |

The stops of auto AFTER a move (`auto.code` of a result; the table `STOPS` of `bridge/phone_texts.py`). The list `AFTER` in `Turns.kt` counts only when the service judged the move whole: the touch is `sent`, `settled`, `wave: same`, `sub_wave: same`, no `battle_over`, no `read_defender`. **The list is empty today (review 137, L3): no stop of auto after a move keeps the word.** Test: `each result of a move in auto - ...`.

| Code | The word | Why |
|---|---|---|
| `team_hp_low` | gone | the HP of the team is below the floor. That alone says nothing about the enemy, and the code was in `AFTER` (work order 137). But `auto.code` names only the FIRST reason of the service (`_text` in `bridge/core.py`), and `team_hp_low` stands before `hard_hit` in its list: a turn with low HP and a hard hit comes as `team_hp_low`. The code can go back into the list when the service sends all reasons of a stop. The service of today sends this code in a result in the arena only (where the app has no "no rule"); on a stage the next plan is refused with `auto_stopped` (gone) |
| `hard_hit` | gone | the enemy hit hard: it can have used a skill |
| `team_hp_unread` | gone | something is in front of the HUD: the screen is not what the PC thinks |
| `board_same` | gone | the touch was sent and the board did not change: nobody knows what the game showed |
| `time_wrong`, `time_unknown` | gone | the move was too short or too long: the game can have ended it before the UP |
| `wave_banner`, `battle_over`, `no_battle_screen`, `wave_changed`, `wave_unknown` | gone | the wave or the screen |
| `bar_ended`, `bar_unreadable`, `bar_unclear`, `no_damage`, `picture_moved`, `count_stepped`, `count_scene` | gone | the enemy or its HP bar (the result is not "the same HP bars" then, or the picture is in doubt) |
| `touch_unsure`, `board_unsettled`, `not_played`, `fault`, `first_live_kind`, each refusal code, each other code, no code | gone | not judged whole, or not known |

The app does not see a move of the hand, and it does not see time. A Stop takes the word away (work order 137, decision 7): the user taps Stop before he plays by hand. **At rest (IDLE) the key Stop is alive while the app has the word (`View.word`), and one tap takes it away (review 137, M1).** That tap does nothing else: `Turns.handle` calls `doubt` and shows the view of the rest again with `dropped`; it starts no capture and no call, and nothing goes to the helper. Without a word Stop is dead at rest, as before: a second tap does nothing. `View.takes` says which taps count with a view; the bar (`Presenter`) and `Turns.tap` use the same rule. A word that the user leaves there stays: the tap on Auto is then his word that it is still this wave.

**What the bar says after a Stop at rest (work order 150, point 6; review 137, N1).** A view at rest that names a reason (`View.reasoned`: it has a code, a short text of the service, or `look`; T `a view names a reason by its code, by the short text of the service, or by look alone`. No view of today has the word of the user with `look` alone: that part keeps a brown bar brown if one ever does) stays on the bar: the same text, code, cells and colour, with `dropped` ("Enemy read is gone: read the enemy again." in front) and without `word`. Before, "Stopped" came in the place of the stop text of auto ("The picture was too old. ...", "Too slow ... [too_late]"), and a brown bar became a normal one. A view without a reason ("Wave 1. Enemy read: no rule", "Wave 1") becomes "Stopped", as before. `Turns.again` shows a view one more time; it has no capture, no call and nothing for the helper.

**The half second and Stop.** A key takes no tap in the first half second after it came alive or changed its name (`KeyRest`). Stop is free of this rule in each phase: a Stop that waits would be a Stop that the user cannot trust. One Stop waits: the one that comes in the place of Back (issue #134). Nothing is under way then, and the second tap of a double tap on Back would drop the path that Back gave back (`MovesTest`, `a Stop in the place of Back waits its half second - ...`). At rest this means: a tap on Stop that was aimed at a running auto, and that lands in the first half second after auto has stopped by itself with a kept reason, counts. It takes the "no rule" away, and nothing else happens; the reason of the stop stays on the bar (the paragraph above). The next Auto then asks about the enemy again: three taps more, and no risk.

## The fold of the bar (work order 150)

The bar covers keys of the game on almost each screen outside a battle (`PanesTest` has the list). The key **Fold** at the right end of the status line folds the bar to its handle: 240 x 40 pixels at the top edge of the screen (`Handle` in `ui/HiddenFrames.kt`), a window of exactly this size. A tap on the handle is `Tap.Unfold`.

`Turns` has the state (`folded`), under its lock:

- `Tap.Fold` counts only while the app rests without a path and without a question: OFF, IDLE, UNSURE, CHANGED, OVER (`Phase.buttons`). In a busy phase the key is dead: **auto and a move are never folded. Tap Stop first.** (One exception, work order 172: from a tap on Plan with the switch "no Go" on until its move the key is alive, and the tap is a Stop. It does not fold the bar: the next tap does.) (The stricter of the two ways of the work order: "fold stops auto" would fold the bar while a move still ends and its pictures are still taken.) With a path (READY) or a question (ASKING) the key is dead too: Stop or No first.
- The worker sets `folded` in `next`, at the top of its loop, in the same step under the lock in which it takes the tap: no call, no picture and no touch of a turn is under way then. A tap that waits for the worker, a Stop and an End win against a Fold that the worker has not taken.
- From there until the worker has shown the view of `Tap.Unfold`, `Turns.tap` refuses every tap but Unfold and End (`View.takes` says the same to the bar). So no plan, no picture, no call to the PC and nothing for the helper can start. End (Close overlay) ends the session as always, with its one call `session/stop`.
- A fold is a Stop too: the "no rule" of the user is gone (`doubt`), because he does something in the game that the app does not see.
- The view of the fold and the view of the unfold are the view that the bar had (`View.again`): the same phase, text, code, cells and colour. `View.folded` says which of the two it is. Two things can differ after the unfold: `dropped` is set when the fold took a word away, and a view without a reason that had the word has the text "Wave N" (its own text can be "Enemy read: no rule").
- Unfold starts nothing. Each key of the bar begins its half second again (`KeyRest.forget`, called by `Panes`), also a key with the same name as before the fold; the handle takes no tap in its first half second on the screen. The Start that "Start overlay" owes belongs to the first view of the overlay and to no later one (`Client.show`; review 150, L4): when the display followed neither that first view nor the view of a fold, the view of the unfold in OFF starts no session, and the key Start does it.
- A view of `Turns.show` gets the fold of the moment. The handlers of Fold and Unfold show their views with `again`, which lets nothing out, so the one way to such a view while the bar is folded is a fault outside of a handler: an interrupt of the worker while it waits for a tap. The view of that fault is folded too: the handle stays, and only Unfold and End count (review 150, L2).

The second lock is in the windows (`ui/Panes.kt`, the rules; `ui/Overlay.kt`, the views): folded, the handle and the watcher are on the screen (and for half a second the shield of the bar, below), a picture is refused (`Windows.hide` throws, the handle stays), and a move is refused after every window but the watcher has left (`Windows.away` throws; the line at the top, which stays for a move, is never there while the bar is folded). The third lock is in the picture: the handle has its own square of the lamp colour, and a picture that shows it is thrown away (`Lamp.HANDLE`, `HiddenFrames`).

**The place of a key that left (review 150, M1).** The half second of `KeyRest` protects a key that CAME. The tap on Fold sends the window of the bar away, and under the place of Fold the game has 召喚, the row of a slot, a corner of 確定 and a card of 選擇戰友 (`PanesTest`, `the place of the key Fold has keys of the game under it ...`). A second tap on that place must not go to the game. So `Panes` does not remove the window at the fold:

- The window of the bar stays for `KeyRest.DEAD_MS` (0.5 s) as a SHIELD of its place: the same window with its whole frame, so there is no moment without it. It draws nothing (alpha 0, as for a picture), and none of its keys takes a tap, also not Stop (`KeyRest.none`). `Turns.tap` refuses each such tap too (folded). Then the window leaves (`Glass.later`: a delayed post of the main looper, never sooner). When Android does not remove it then, nothing is thrown on the main thread (that would end the app, perhaps in the middle of a move): it stays as the shield that it is, and the next picture and the next move ask again and end their turn when it cannot leave (`PanesTest`, `a shield that Android does not remove at its end ...`).
- The handle does the same after the tap on it: its window stays for half a second beside the bar that is back, takes no tap, and leaves. It keeps its picture, because its square is what the check of a picture looks for.
- Never two windows that take a tap for the app: of the bar and the handle one is a shield, or is not there.
- **A shield is never on an accepted picture.** The shield of the bar exists only while the bar is folded, and then no picture is taken (`Panes.picture` says no, and the state machine asks for none). The shield of the handle exists only while the bar is not folded: `Panes.picture` removes it before it says yes, whatever its time says, and until then it shows its square.
- **A shield never stays during a move.** `Panes.away` removes every window but the watcher and the line at the top of the screen in each state, shields too, and a shield that was removed does not come back.
- An unfold in the half second of the shield of the bar makes that window the bar again (it never left the screen), with keys that begin their half second; a fold in the half second of the shield of the handle makes that window the handle again, with its half second. The timer of an older shield removes nothing.
- The other keys whose tap sends the window of the bar away are those that start a move (Go, Auto, Yes, and Plan with the switch "no Go" on): there the rule of `Moves.ready` (master) keeps the bar on the screen until half a second after the last touch that the app saw, and a second tap on the same place lands on the bar and begins that half second again. No other key removes the window: for a picture the bar only draws nothing. Close overlay is a key of the settings screen.

**A real finger and the windows (review 150, H1).** A finger that is down on the bar or on the handle is known to `Fingers` until its UP, in each view and through each change of the view. `Fingers.gone` ends it before the UP, and it has ONE caller: `Panes.take`, behind the check that the window was on the screen and after its removal. So the finger is forgotten at four moments only: the move (`away`), the end of a shield, a picture that removes the shield of the handle, and Close overlay. (A finger on the panel Strategy or on the pane "Board" is not forgotten there since work order 178: `Fingers.rests`, below.) A view of the bar removes no window, and a shield that becomes its window again did not leave: the finger stays known, `Fingers.quiet` gives null, and the move is `not_sent` with "A finger is on the bar ...". The bar and the handle are counted apart (`Fingers.down(pane)`), because both can be on the screen for half a second. Before this fix each view of the bar called the old `barGone` for a handle that was not there, and the next move was played under the finger.

| Call into `Fingers` or about the watcher | On master (`Overlay`) | In review 150 round 1 (`Panes`) | Now | Test |
|---|---|---|---|---|
| `down`, `up` | the bar, for each touch on its window | the bar and the handle, one flag for both | the bar and the handle, each by its own name | `PanesTest`, `each window has exactly its frame - ...` (source); `MovesTest`, `the fingers - the bar and the handle are counted apart, ...` |
| `outside` | the bar and the watcher | the bar, the handle and the watcher | the same as round 1 (a shield reports too) | `PanesTest`, `each window has exactly its frame - ...` (`watch` of each window) |
| `barGone`, now `gone(pane)` | `removeBar`: in `away` and `close` only (never in `show`, `hide`, `unhide`) | `take` of the bar or the handle, also when that window was not on the screen: in `close`, `away`, `fold`, and in `bar`, which each view calls | `take`, only after a window that was on the screen was removed: `close`, `away`, the end of a shield, `picture` for the shield of the handle | `FingerOnBarTest` (4 tests through the whole app); `PanesTest`, `a finger that is down on the bar stays known through each view ...`, `a finger is forgotten only when its window has really left ...`, `a shield that becomes its window again ...`, `whatever the order of the calls is - ...` (7,380 orders: the finger is known exactly until `-BAR`) |
| the watcher comes and leaves | `open`, `close` | the same | the same: no other call removes it | `PanesTest`, `whatever the order of the calls is - ...` |
| `quiet`, `seen`, `moving`, `own` | `Moves` only | the same | the same; `quiet` waits for each window with a finger | `MovesTest` (the tests of master), `ShieldTest` |

| Rule | Test |
|---|---|
| Fold counts in OFF, IDLE, UNSURE, CHANGED, OVER and in no other phase; Unfold counts only on a folded bar; folded, only Unfold and End count | T `the taps that count in each phase`, `a tap at the wrong time is dropped and changes nothing`; `PresenterTest`, `the key Fold - ...`, `a folded bar - ...` |
| from the Fold to the view of the Unfold: no call, no picture, no touch, and each other tap is refused | T `the fold - from the Fold to the view of the Unfold ...`; `ClientTest`, `the fold through the whole app - ...` |
| the unfold shows the view that the bar had, in each phase of rest, and starts nothing | T `the fold - from the Fold to the view of the Unfold ...`, `the fold in each phase of rest - ...` |
| a fold takes "no rule" away, and the next Auto does not say it again | T `the fold is a Stop too - ...` |
| a tap that waits, a Stop and an End win against a Fold; nothing but End wins against a Fold that waits | T `the fold and another tap - ...` |
| the windows of a folded bar; no picture and no move from it; during a move only the watcher, and the line at the top when there is one | `PanesTest`, `folded - the handle and the watcher are on the screen, the bar only as a shield ...`, `a picture and a move are refused while the bar is folded - ...`, `whatever the order of the calls is - ...` |
| the shield of the bar after Fold: half a second, no key, nothing drawn; a second tap is for nobody | `PanesTest`, `after the tap on Fold the window of the bar stays for half a second as the shield of its place - ...`, `the time of a shield is its own - ...`; `ShieldTest`, `a second tap on the place of Fold is for nobody - ...` |
| the shield of the handle after the tap on it | `PanesTest`, `after the tap on the handle the window of the handle stays for half a second ...`; `ShieldTest`, the same test |
| a shield is never on a picture and never there during a move | `PanesTest`, `a shield is never on a picture and never there during a move`, `whatever the order of the calls is - ...` |
| the bar leaves for a move half a second after the last tap at the soonest (Go, Auto) | `ShieldTest`, `the bar leaves for a move half a second after the last tap at the soonest - ...`; `MovesTest`, `a tap or a touch of the game a moment before delays the move - ...` |
| a finger that stays on the bar stops the move, from each view before MOVING, in preview and in auto | `FingerOnBarTest`, `preview - a finger that stays on the bar ...`, `auto - a finger that stays on the bar ...`, `auto, the look again loop - ...`, `the control - ...` |
| the view of an unfold starts no session; a fault while folded keeps the handle | `ClientTest`, `a display that did not follow the first views - ...`; T `a fault of the app while the bar is folded - ...` |
| the frame of each window; the handle covers no key of the game on the recorded screens | `PanesTest`, `each window has exactly its frame - ...`, `the handle covers no key of the game ...` |
| the half second of the handle and of the keys after an unfold | `PanesTest`, `the handle takes no tap in its first half second ...`, `after an unfold no key of the bar takes a tap for half a second, ...` |
| a picture with the handle on it is thrown away; no recorded frame of the game looks like it | `HiddenFramesTest`, `a picture with the handle of a folded bar on it is refused too - ...`, `the recorded frames of the game - ...` |

**The texts of the bar (work order 137).** `View.said` is the short text that the answer of the service had: `refused.phone` of a refusal, `auto.phone` of a stop of auto (after a move, in a plan, in a wave step), `again.phone` while the service waits for another capture (CHECKING, WATCHING) and `need.phone` while it wants more pictures for a plan (PLANNING). The bar shows it (`Presenter`); the table of the app (`Words.kt`) is only for an answer without it. `View.code` is the code of the refusal or of the stop (`auto.code`), for the log. `View.text` of a refusal is the text of the tools: for the log of a test, not for the bar. Two answers keep the text of the app although the service sent one, because the bar must name the key of the app: `enemy_rule` for an icon that the PC cannot name ("The PC cannot name the enemy icon ... Then tap Enemy read."), and a result with `read_defender` ("Read the text of the enemy, then tap Enemy read."). Tests: T `the bar gets the short text of each answer - ...`, `each refusal code of the service - ...`; `PresenterTest`, `the bar shows the short text that the answer had - ...` (it names each code that the bar shows with the older text of the app).

Work order 157: in a session with the list of options two refusals more have a text of the app, because the bar must name the key Strategy: `rules_check` ("The enemy may have changed. Tap Strategy, then Use, then Auto.") and `shield_decision` ("Shielded runes: tap Strategy and choose the shield rule."). Test: S `a refusal that sends the owner to the strategy names the key ...`. Other texts of the service say "Tap Rules" (`options_changed`, and each `no_plan` that names a rule which the board cannot meet): only the app knows the name of its key, so the bar puts "Tap Strategy" in that place. Test: S `the service names the key by its name of before - ...`.

A line that is too long for the bar (`Presenter.STATUS_MOST`) loses the end of its text, and the end names the key to tap. So the words in front of it go first (issue #134): "Look at the game." (the bar is brown), then the second half of "Enemy read is gone: read the enemy again." (`Presenter.fronted`; `PresenterTest`, `a status line that is too long first loses the words ...`).

**A chance of the path is never cut** (work order 179, 2026-12-28: he must always see it). The chances are the lines of `warnings` with the form `火 stays 79%` and `<= 4 holds 97%` (`Plan.chances`). They stand directly behind the combos, in each view of READY, wherever the PC has them and whatever Go is necessary for. The word that a rule is to check ("Check it: tap Strategy") stands directly behind them. When the bar has no room for these two, this gives way, in this order: the rest of the text; the names of the kinds of a first live use; ": tap Strategy" behind "Check it"; with the longest lines of the rules the end of that line, with a mark. `strategy?` in front of that line always stays. (`Turns.ready`, `Presenter.fitted`; `PresenterTest`, `a chance of the path is never cut - ...`, `his battle of 2026-12-27 - ...`; `NoGoTest`, `a path that needs his eye ...`, `a refused Go and a chance - ...`; `BoardPresenterTest`, `a path with runes of the owner - ...`)

Two texts are changed on their way to the bar, because they name something that the screen does not do or have (work order 150, point 4). (1) A short text that ends with "Capturing again." (the codes `capture_too_old`, `old_frame`, `bad_frame`, `base_gone`, `ticket`) in a view at rest: nothing captures by itself there, so the bar says "Tap Go again." in the place of these words in READY, "Tap Plan or Auto again." in IDLE, and only the first sentence in the other phases of rest. A busy phase is not changed (`Presenter.atRest`; `PresenterTest`, `Capturing again - ...`). (2) The text of a root helper that has gone ends with "Tap Start" (`root/RootHelper.kt`). No screen has a key Start at that moment: the text that the app shows ends with "Tap again: the app starts a new helper" (`Helpers.said`; `HiddenFramesTest`, `a helper that has gone - ...`).

Two rules more (review 137). A short text is one line of visible signs: each row of white space, separators, control and format characters is one blank, and a text of such characters only is no text (L4; B `a refusal brings the short text of the service, ...`). In CHANGED the bar puts "The wave has changed." in front of each text whose code is not `wave_changed`, `wave_step` or `wave_banner` (L5): the service names only the first reason of its stop, and a touch that is not sure stands before the wave there (`PresenterTest`, `the wave has changed - the bar says it in each view of that phase, ...`).

The question "Still wave N?" comes only in UNSURE (after Plan, Auto and Strategy) and when the mode of the service is not known after a lost step. It has `look` set, so it does not look like the usual question. The test rig checks in each test of T that each wave step has its own tap.

A tap that is not in the second column is dropped. It is never kept for later (T `the taps that count in each phase`, `a tap at the wrong time is dropped and changes nothing`). `Phase.buttons` has the taps of a phase; the one tap that counts by the view (Stop in IDLE with `word`) is in `View.takes`. While the bar is folded (`View.folded`) the second column does not count: only Unfold and End do, in each phase.

| Phase | Taps | What happens |
|---|---|---|
| OFF | Start, Fold, End | no session |
| STARTING | Stop, End | `session/start`, always in preview |
| IDLE | Start, Plan, Auto, Wave, Fold, End; Enemy read when `read` has an answer; Stop while `word` is set (the app has a "no rule" that counts); Rules when the service gave its list (`listed`); Board when the app has a reading of this wave | a session, no plan. `look`: the user must look at the game first. `dropped`: "no rule" does not count any more |
| UNSURE | Start, Plan, Auto, Wave, Fold, End; Rules when the service gave its list | a move was played and its result is not known, so nobody can say if the wave has changed. Auto is off, and `look` is set. Plan, Auto and Rules only ask "Still wave N?" (E `Strategy while nobody knows the wave - ...`) |
| CHANGED | Start, Wave (next only), Fold, End; Rules when the service gave its list | the service said that the wave has changed. Rules opens the panel for the next wave (E `Strategy after the end of a battle and after a wave change - ...`) |
| OVER | Start, Wave (next only), Fold, End; Rules when the service gave its list | the battle is over (work order 157, below). No tap that plans or plays counts. Rules opens the panel for the next wave (E `the battle is over - one clear state ...`) |
| PLANNING | Stop, End | capture, `plan` |
| READY | Go, Re-plan, Auto, Wave, Stop, End; Enemy read when `read` has an answer; Rules when the service gave its list; Board (the plan has its reading) | preview only: the path is on the screen |
| CHECKING | Stop, End | the path is hidden; `ticket`, capture, `confirm`. Auto, and the move of a tap on Plan at rest with "no Go" on: again with a new ticket and a new picture while the service asks for another live frame (`said` says why) |
| MOVING | Stop, End | the finger; a Stop waits for the UP |
| WATCHING | Stop, End | capture and `result` until the service has judged |
| ASKING | Yes, No, Stop, End | the question "Wave N+1?" before each step to the next wave, "Still wave N?" when nobody knows it, and the question about the enemy (`read` is what Yes sends) |
| STEPPING | Stop, End | `session/wave`; after Plan or Auto the turns follow |
| RULES | Mark (a value that the panel offers and that can go with the marked ones), Count (the number beside the one that a row shows), Use (for the set that the bar shows), Clear, Back, End; Board when the app has a reading of this wave (never in a panel for the next wave) | the panel of the rules is on the screen, for this wave or for the next one (`View.ahead`; E `Strategy after the end of a battle and after a wave change - ...`). The worker waits: no picture, no call, no touch. No Stop, no Fold, no Auto |
| SENDING | Stop, End | `session/rules` (after Use, or the question after a lost answer), or the list of the service again. A Stop does not cut the call |
| BOARD | a cell, a rune type (for the selected cell), Don't touch (for a selected cell with a colour), Remove (for a selected cell with a mark), Use (for the set that the pane shows), Clear, Back, End | the pane "Board" is on the screen. The worker waits: no picture, no call, no touch. No Stop, no Fold, no Auto, no Plan |
| CLOSED | none | the end of `run` |

## The end of a battle, and the way to the strategy (work order 157, issue #142)

The first real battle with the panel (2026-12-26): the last move won it, and the service refused the picture after VICTORY (`bad_frame`: the board area was one flat colour). The bar said "The picture could not be read" with Plan, Auto and Next wave alive. The owner then stood in another stage, the bar still had the rules of the battle before, and the key of the panel was dead in the two phases in which he looked for it (UNSURE and CHANGED).

**OVER: the battle is over.** The service sees it (bridge/PROTOCOL.md, "The end of a battle"): `battle_over: true` in the judgement of a move, or the refusal `battle_over` of a plan. The app does not judge a picture itself. From there:

- No tap that plans or plays counts: no Plan, no Go, no Re-plan, no Auto, no Enemy read. Alive: Next wave, Strategy, Fold, and the end of the overlay.
- It comes before the wave (`Turns.closed`): the picture that ended the watch can already show the board of the next battle, and its answer then says `wave: changed` too.
- **No rule of that battle counts any more.** `View.rules` is null in OVER and in each view up to the answer of the step to the next wave, so no line of the old rules is on the bar. The word about the enemy and the question about him are gone; the bar says nothing about them, because that enemy is gone.
- The bar is a normal one and not brown: the state is clear. It says "The battle is over. New battle: tap Strategy or Next wave."
- The way on is the step to the next wave. **A new battle is a new wave with no rule** (each step `next` of the app has no flags), and the wave number goes on. If the service was wrong and the battle goes on, the way is the same: Next wave, and the strategy again. That costs taps and plays nothing.

**Nothing is cleared in silence.** The first view of each wave without a rule (and of one in which only 2消 stays: then without the last sentence) has one line more, one time (`View.news`): "New battle. Cleared: LINE. Tap Strategy to set your spin strategy" (LINE: the rules that ended), "New wave. Cleared: LINE. ..." after Next wave inside a battle, and only the last sentence when there was nothing to clear and at the start of a session. A wave that begins with Use in the panel for the next wave has a strategy already, so its bar has no such line: there the panel itself says it before the tap, in its note "Cleared: LINE." INSIDE a battle no rule goes away without the step of the user: after a sign the rules are "to check" (`rules_check`, below).

**The key Strategy** (`Tap.Rules`; its label was "Rules") counts in each phase of a session at rest. It never starts a plan or a move:

| Phase | What the tap does | Taps to a new strategy with one value | Test |
|---|---|---|---|
| IDLE, READY | opens the panel with the rules of this wave | 3: Strategy, the value, Use | R `Use sends the whole set one time, ...` |
| CHANGED, OVER | opens the panel for the NEXT wave, with no mark. Nothing is sent. Use makes the step `next` and then sends the set | 3 (before: Next wave, Yes, Rules, the value, Use) | E `Strategy after the end of a battle and after a wave change - ...` |
| UNSURE | nobody knows the wave: the tap only asks "Still wave N? Yes opens the strategy", as Plan and Auto ask there. Yes makes the step `same` and opens the panel. A new enemy: No, then Next wave | 4 | E `Strategy while nobody knows the wave - ...` |

Two readings were possible in UNSURE (Use makes the step, or the question comes first). The question first is the stricter one: the panel is always the panel of ONE known wave, and Use never says a word about a wave that nobody named.

| Rule | Test |
|---|---|
| the end of a battle is one state in both modes; each tap that plans or plays is dropped; a fold keeps it; nothing is sent | E `the battle is over - one clear state ...`; T `the taps that count in each phase` |
| the end comes before the wave, before a Stop and before a touch that is not sure | E `the end of the battle comes before the wave - ...` |
| a plan that is refused with `battle_over` | E `a plan that the service refuses because the battle is over - ...` |
| the end stays also when its answer was lost: "still this wave" does not open the way | E `still this wave after the end of a battle - ...` |
| a new battle: the step has no flags, the line says `plain`, and the bar says one time what was cleared | E `a new battle starts with no rule - ...`, `the end of a battle with the real service - ...` (the recorded conversation `battle_over`) |
| the next wave says what it cleared; a wave without a rule says one time where the strategy is; without a list nothing is said | E `no rule goes away in silence - ...` |
| the panel for the next wave: no mark, Back sends nothing, Use sends one step and then one set | E `Strategy after the end of a battle and after a wave change - ...`; S `from the end of a battle to the strategy of the next one through the whole app - ...` |
| the step of Use is refused, lost or stopped: no set is sent. The set is refused or lost: the next wave is plain, or its rules are not known | E `Use in the panel for the next wave - ...` |
| UNSURE: the question first; No sends nothing; the panel has the rules of the wave; with a result that is still owed the judgement decides first | E `Strategy while nobody knows the wave - ...`, `Strategy while a result is still owed - ...` |
| what the bar says in these phases, with and without the list | S `the battle is over - the bar says it ...`, `the views of the session of 2026-12-26 - ...`, `after a wave change and after a move that nobody judged - ...`; E `after a wave change the bar names the two keys that lead on - ...` |
| the head of the panel for the next wave, and its note about what is cleared | S `the panel for the next wave - ...`; E `Strategy after the end of a battle and after a wave change - ...` |
| the label fits its key, and no text of the app has the old name | S `the name Strategy fits its key ...`, `one name for one key - ...` |

## The rules of a wave (work order 153)

The design is `DESIGN-OPTIONS-20261225.md` (sections 3.2, 3.4, 4 and 5), with the readings of `PROTOCOL-NOTES-154.md` for what its section 4 leaves open. The tests play recorded conversations of the service with its real list (`rules`, `rules_open`: R `the real service - ...`), answers that are written by hand in the same form (`ByHand` in the tests; O `the answers that are written by hand have the form of the recorded ones - ...`), and recorded conversations of a service from before the list.

**The list.** `Turns.start` asks the service for its list before each `session/start` (`Bridge.options`: `GET /v1/health`, and `GET /v1/options` only when `features` has `options`). The list lives in `Turns.options` for this session and nowhere else. No name of an option, no value and no title is in the code of the app: the panel draws the list in its order, and the app sends back only values that the list holds.

- A service without the feature: `options` is null, `View.listed` is false, no tap of the rules counts in any phase, the bar has no key Strategy, and no answer is asked for a line of the rules. This is the app of before this order.
- An answer that is not one of the bridge (no answer, another service or protocol, no JSON): the start ends with the fault, and no session is asked for.
- A list that this app cannot read or show whole (a kind of row that it does not know, more than 40 lines of keys, more than 8 keys in a line, a title of more than 60 or a label of more than 40 characters; issue #134): the session starts, and for this app the service is one without a list (`options` is null, no key Strategy, no line of the rules). The first view has the code `list_unshown` (`Bridge.unshown`) and `look`: one brown line says why. The same view comes when the service gets such a list in a session (`options_changed`, then the tap on Strategy). A newer service never closes an older app.
- The part `session` of the list (team, search, HP floor) is for the settings screen of a later order, and nothing uses it yet. A fault in it never ends a start (review 153, M3): the part is then null, and the rules of a wave are read as always. A team label of 48 characters is such a fault (the service takes an ID of that length). R `a team label that the settings screen could not show does not end the start - ...`; O `a list that is not as the protocol says is no list - ...`.
- With a list, the answers of `session/start`, `session/wave`, `session/rules`, a plan and the judgement of a move that was played must have the object `rules_now` (`line`, `open`). An answer without it is not valid (`broken_answer`). A judgement that is not ready, the answer to `not_sent` and a refusal can leave it out; where it is there, it is read.

**The rules on the bar.** `View.rules` is what the LAST answer of the service said (`Turns.rules`): after the wave number the bar shows `line`, and `strategy?` in front of it on a brown bar while `open` is set. The marks of the panel are `View.panel`: they are no rules, and the bar never shows them as rules. After the end of a battle `View.rules` is null (work order 157).

**Rules that the service changes by itself (work order 171).** With the word `twos_stay` in `features` the client asks for the list with `options?twos_stay`, says `twos_stay: true` at the session start, and each `rules_now` must have the whole set (`Rules.flags`; without it: `broken_answer`). 2消 for one turn is gone after its move, and 2消 of the battle stays after Next wave. So `Turns.flags` comes from EACH answer that says the rules (`Turns.counts`): a plan, a judgement, a refusal, a step. Before, it came only from `session/rules` and `session/wave`: after a move the panel would mark a rule that does not count any more, and Use or "Use rule" would bring it back. `Rules.stays` are the marks with which the panel for the next wave begins, and `Rules.ends` is the line that "Cleared: ..." names there and after the step. Test: W (`TwosStayTest`), with the recorded conversations `twos_battle`, `twos_off`, `twos_turn`, `twos_rule`, `twos_end`, `twos_lost` and `twos_unseen`. What became of 2消 for one turn the service says in `warnings` of the next plans ("2消 (1 turn) is over."): the app shows that line as each other warning. From another service the fields are not there, and nothing of this is true.

**A row with a number (work order 173, issue #167).** 轉化: the first N touched runes turn into the type of the start rune. The panel of an app from before has no line for one more row, so the client says that it has: with the words `twos_stay` and `turned_runes` in `features` it asks for `options?twos_stay&turned_runes` and says both at the session start (`Bridge.turned`). The row has the `kind` `number` (`Entry.count`): the keys for less and more, the number between them, and the choices ("1 turn"). How long the rule counts, and what the bar says about it, is the way of 2消 above. Tests: N (`TurnedRunesTest`), with the recorded conversations `turned_battle`, `turned_turn` and `turned_both`; `NumberRowTest`; O `a row with a number - ...`, `the marks of a number - ...`, `the number of the panel begins as the rule of the service, ...`.

- The number is the key of its row. It is a mark like each other value: without a mark it counts nothing and is not in the set of Use. A second tap takes the mark of the whole row away, and the number stays.
- `Tap.Count` is a tap on less or on more. It names the NUMBER that the row then shows, not the step, and it counts only for the number beside the one of now. So a tap that comes late, behind the view that it was made for, changes nothing: it never takes a mark away and never jumps. It marks the row too, because a number that he sets and forgets to mark is a path for the wrong board. So does a choice behind the number.
- `Draft.numbers` has the number of each such row, also without a mark. `Turns.numbers` keeps them from one panel to the next, over waves and sessions of this overlay: a card that he uses again has its number there. The rule of the service wins (`Draft.of`), and a number that the list does not have is not marked and is counted as a rule that the panel cannot show.
- The names of the two keys do not change (`Panel.rests`), so each of them takes the next tap at once. The number and the choices wait their half second after each change.

**The rows of the panel scroll (work order 178, issue #180).** The owner: "if overlay is full, we can make it scrollable? so can have more option?" The rules of the finger are in `ui/PanelHand.kt`, and where each part is in `ui/PanelPlace.kt`: plain numbers, so the tests do what the phone does. `ui/RulesView.kt` gives them each touch and draws.

- **Only the rows move.** The head, the note, the switch "no Go", the square of the lamp, the bar and the frame of the window stay. Each line of keys has 81 pixels, for each number of lines and also below a note: this is what the 13 lines of 2026-12-27 had. The panel opens at the top each time.
- **Two signs** in the column of the lamp: there is more above, there is more below, with the number of the lines that are not whole there. Each one is there exactly while something is hidden on its side.
- **A tap** is one finger that stays within 24 pixels of the place where it came down. It means the key of that place, and the list does not move. **A drag** is each other touch: it never marks a key, also when the finger comes back. A finger that leaves in a drag lets the list run on, but not when the list cannot go that way; a touch that stops it marks nothing, and neither does one in the first 250 ms after it has stopped by itself (that finger was on its way when the list still ran). With a second finger nothing counts until all are up. A key of which less than the half can be seen takes no tap. Each key waits its half second (`KeyRest`) when the panel comes and after each change of its label or its mark. A key that was only grey does not wait again (`Key.grey`): "T, 2" as two quick taps is T, 2.
- **A mark moves no row.** The next view of the same panel leaves the list where it is. When a note comes, its place covers a part of the rows; when it goes, its place stays free until the panel leaves.
- **The head names every mark** in the words of the list, below "counts now" (which stays the word of the service). No room: first the words about the search give way (`…`), then the last marks (`+2`).
- **Nothing of the game gets a touch that began on the panel.** Android gives a touch to the window on which its first finger came down, until all fingers are up: over the bar, above the panel and beyond the edge, and each further finger too (no window of the app has `FLAG_SPLIT_TOUCH`). When the window leaves under a finger, the rest of that touch is for nobody.
- **Such a finger counts as down until the next touch** (`Fingers.rests`; the panel and the pane "Board"). Its UP never comes, and it can still be on the glass above the board. So no path plays: the PC hears `not_sent`, and the bar says "A finger was on the panel when it closed: no move. Lift it, then tap again". The next touch of a real finger says that it is up, because Android tells a window of the app a DOWN only when no other finger is on the glass. The keys of the bar wait half a second after the panel has left, and its shield lasts as long: no real tap was ever so soon. This is the second lock.
- **The word `long_list`** (`Bridge.long`): a service that has it in `features` gets the question `options?twos_stay&turned_runes&long_list` and `long_list: true` at the session start. It may then send up to 40 lines and rows of the kind `picks`. A service without the word sends the list of before, and the panel draws it in the same way.
- **A row of the kind `picks`** (`Entry.picks`): groups of choices, one mark in each. The first group is the head: without a mark there the row counts nothing and its other keys are grey. A group with `begin` gets this value together with the first mark of the head, and one value of it always has the mark. A group with `free` can stay without one. The value is one choice of each group, in their order (`T,2` or `T,2,w`). Each other value is counted as a rule that the panel cannot show. A gap stands between two groups of one line; a tap in it is for no key.

| Rule | Test |
|---|---|
| the height of a line, where each key is, the gap, the signs | `PanelHandTest`, `the height of a key - ...`, `the keys of a line - ...`, `the signs - ...` |
| what is drawn: the title of each row, its parts, the label and the colours at each key (`ui/PanelDrawing.kt`) | `PanelHandTest`, `what the panel draws - ...`; the lines of the view: `ScrollPanelTest`, `the view of the app does with a touch what this test does` |
| a tap and a drag, the run, a touch that stops it, a second finger, a key that is half hidden | `PanelHandTest`, `a tap never moves the list, ...`, `a drag never marks a key - ...`, `the rows follow a drag that began on them - ...`, `a finger that leaves in a drag ...`, `a slip of the finger on a list that cannot go that way ...`, `a touch that stops a list that runs ...`, `a second finger ends the touch - ...`, `whatever a finger does - ...` |
| the next view, a note, the end of the panel, its top | `PanelHandTest`, `a mark and the switch leave each row where it is ...`, `the view of a mark comes while the finger is down - ...`, `the panel leaves - ...` |
| lists of 13, 14, 15, 21 and 40 lines and those of a service of today, each line with a real finger | `ScrollPanelTest`, `lists of 13, 14, 21 and 40 lines, ...`, `a service of today - ...` |
| a drag, a tap, the half second and a mark through the whole app | `ScrollPanelTest`, `a drag never marks a key, a tap never moves the list, ...`, `a touch that stops a list that runs ...`, `the panel opens at the top ...` |
| the shape, the number and the type as quick taps; a double tap; a key with another meaning at its place | `ScrollPanelTest`, `quick taps on the shape, the number and the type ...`; `RulesPanelTest`, `a value waits half a second after each tap that changed its mark - ...` |
| nothing of the game gets a touch; the count of the fingers; the shield; no path with a finger on the panel | `ScrollPanelTest`, `a drag that begins on the panel and ends on the bar, ...`, `a second finger on the panel, ...`, `a finger that is still down when Use, Back, Board, Stop or an answer ...`, `a tap and a drag on the shield ...`, `no path plays with a finger on the panel - ...`; `PanesTest`, `the panel of the rules is never on a picture ...` |
| the head with every mark | `PresenterTest`, `the head of the panel names every mark - ...`; `PanelHandTest`, `the head names every mark ...` |
| the row with groups: the form, the marks, the value and the way back, the pairs | O `a row of the kind picks - ...`, `the marks of a row with groups - ...`, `the value of a row with groups and the way back - ...`, `a row with groups and the pairs of the list - ...`; `ScrollPanelTest`, `the row of the shapes with a real finger - ...` |
| the word `long_list` | O `the word long_list - ...` |

**The panel.** `Tap.Rules` (the key Strategy) counts in each phase of a session at rest, with a list (work order 157: in UNSURE behind a question, in CHANGED and OVER for the next wave). It opens RULES: `View.panel` has the marks, which begin as the rules that the service has (`Turns.flags`). A rule that the list cannot show (a "Use rule" of another option, a value that is no choice) is not marked: the panel says how many they are, and that Use takes them away.

- In RULES the worker waits for a tap and does nothing else. The phase has no way to a picture, a plan, a ticket or the finger, and no call. It is never the phase before MOVING: the way is RULES, IDLE, PLANNING, READY, CHECKING, MOVING.
- `Tap.Mark` changes the marks. A row of one value moves its mark, a row of a set switches the value, and a second tap takes a mark away, half a second later at the soonest (`Panel.rests`: a value whose mark changed is a new key). A value that the list forbids beside a marked one (`not_together`) takes no tap. `Tap.Clear` takes each mark away. Nothing is sent.
- `Tap.Back` leaves the panel. Nothing was sent. From READY the same plan is back, with its path and its Go.
- `Tap.Use` names the set that the bar showed; a tap for another set than the marks of now is dropped, and so is a Use while the marks break a pair of the list (only rules that came from the service can do that). The plan is dropped BEFORE the call. Then `session/rules` with the WHOLE set (an empty one is the plain wave), one time. The next view is a rest: no plan, no ticket, no GO and no auto follows by itself.
- An accepted set: `flags` and `rules` are those of the answer (an answer for another wave, another mode or another set ends the session: `other_session`). The word about the enemy is gone (`doubt`), because it was "no rule beside THESE rules", and the open question about the enemy with it: the next plan asks again.
- **The text of the rest after an accepted set is a text of the app: "Strategy set. Tap Plan or Auto" (review 153, M2).** In auto-wave the service keeps a stop that was there before the set, and the answer of the set carries that OLDER stop (`rules_check`, `enemy_rule`, `shield_decision`, each other code of a refused plan). That stop is not the result of Use: neither its code nor its text goes into the view. Before, the bar said "Check the rules ... then tap Auto" after the user did that, "No answer of the app fits: play this wave by hand" (false: Enemy read comes back at the next Auto), or "choose the shield rule" after he chose it. Only the stop of the set itself, `rules_changed` (no stop was there before), goes to the bar with its text. The text of the app promises nothing: after it, Auto can still ask about the enemy. Only the tap on Auto goes on. R `after an accepted set in auto-wave the bar has a text of the app - ...` (the real answers of the service of order 154 after three stops), `rules_check - ...`.
- The question of "Enemy read" names the rules of the wave with the line of the service ("... no rule for this wave beside never: 火"), not with the names of the options. Without a list it prints the options, as before.

**A lost answer of Use** (no answer in time, a lost connection, an answer that is not valid; `Turns.known` is false, `View.unknown` is set), and a lost answer of the step of "Use rule" (R `Use rule - ...`): the service has the old rules or the new ones. The set is NOT sent again. The bar says "not known: tap Strategy" in the place of the line. Rules, Plan and Auto first ask the service: the same call without rules, which changes nothing. After Rules the panel opens with the rules of the answer. After Plan and Auto the app shows the rules of the answer and STOPS: a path or auto needs another tap (the stricter reading of section 4.6 of the design). A wave step makes the rules known too: its answer says them. A refusal and a request that was not taken (status 400) change nothing at the service, so the rules stay known.

**The refusals of `session/rules`.** The bar shows the text of the answer (`refused.phone`) and the line of the rules that still count; the panel is closed, and no mark stays.

| Code | What the app does | Test (R) |
|---|---|---|
| `rules_refused` | IDLE. Nothing changed | `a refusal of Use changes nothing - ...` |
| `options_changed` | IDLE. The next tap on Rules asks for the list again (SENDING), and Use then names the new version | the same test |
| `wave_step` | UNSURE, and NOT CHANGED: the service sends this code for each state that needs a wave step, also after an ended HP bar of the same wave, and only its text says which (`PROTOCOL-NOTES-154`, point 4). The app reads no text, so nobody on the phone knows the wave: Plan, Auto and Rules ask "Still wave N?", and Next wave is open. A plan request gets this code only for a real change, and goes to CHANGED as before | `the refusal wave_step of Use does not say that the wave changed - ...` |
| `result_missing`, each other code | IDLE with `look`, as each refusal | T `each refusal code of the service - ...` (the rule for a code); `a plan that is refused with a code that the app does not know - ...` |

**`rules_check`** (auto-wave, the refusal of a plan): the rules of the wave are to check, because the enemy may be another one. The app rests in IDLE, auto is off, and the key Strategy is alive; the bar has the text of the app that names it (work order 157, "The texts of the bar"). Strategy, Use (the same set says "they are still right"; the bar then says "Strategy set. Tap Plan or Auto"), then Auto. A code of a plan refusal that the app does not know is a stop of the same kind: IDLE, auto off, the word about the enemy gone, the text of the answer on the bar, and no wave is closed. **Two codes go to UNSURE (review 153, L9; work order 157): `hp_bar_ended` and `wave_unsure`.** Only a wave step opens the way after them, and nobody knows which one; their text says "The same enemy: tap Plan, then Yes", which is true only where Plan asks. Before, the app rested in IDLE and each tap on Plan got the same refusal again.

| Rule | Test |
|---|---|
| Rules counts in each phase of a session at rest and in no other phase, and only with a list; each phase was on the screen | R `Rules counts in each phase of a session at rest - ...`; T `the taps that count in each phase`; `PresenterTest`, `the key Strategy - ...` |
| a service without the list: no key, no tap of the rules in any phase, no call for a list but the one question at the start | R `a service without the list - ...`; T `a tap at the wrong time is dropped and changes nothing` |
| the list is asked at each start, before the session; an answer that is not one of the bridge ends the start | R `the list is asked at each session start, before the session - ...`; O `a list that is not as the protocol says is no list - ...`, `a service that says it has a list and gives none is a fault - ...` |
| a list that the app cannot show: a session without the key Strategy, and one brown line | R `a list that the app cannot show - ...`; O `a service that says it has a list and gives none is a fault - ...` |
| in RULES: no picture, no call, no touch; a tap that is not in the table is dropped; the marks are no rules | R `the panel - no picture, no call and no touch while it is open, ...`, and the rig in each test of R (`session/rules` only in SENDING, no other call and no picture in RULES or SENDING, a panel exactly in RULES) |
| Use: the whole set, one time, the plan dropped first, nothing follows; Back from READY gives the same plan | R `Use sends the whole set one time, drops the plan first and starts nothing - ...` |
| an accepted set takes the word about the enemy away; the question of Enemy read names the rules with the line of the service | R `an accepted set takes the word about the enemy away - ...` |
| a lost answer: a rest with "not known", no second send, Rules, Plan and Auto only ask | R `a lost answer of Use - ...` |
| a Stop does not cut the call of Use | R `a Stop does not cut the call of Use - ...` |
| `rules_check`: a rest with Rules alive; auto never starts from the panel, and Use in auto-wave starts nothing | R `rules_check - auto stops at rest with the key Rules alive, ...` |
| the line of the rules follows the last answer: a plan, a result, a wave step, a refusal | R `the line of the rules follows the last answer of the service - ...`; O `a service with the feature gives its list - ...`, `the line of the rules - ...` |
| a preview plan with rules that are to check (review 153, M1): the note, the caution of a first live use and the combos come first, then the chances of the path (work order 179), then the short text of the app "Check it: tap Strategy"; the sentence of the service about them ("... to check (LINE): ...", up to 150 characters) is not shown, and each other warning is (R `rules that are to check - only the sentence about them is not shown, ...`): the head of the bar says `strategy?` on a brown bar | R `a preview plan with rules that are to check - the caution and the combos stay on the bar, ...` (the real warning text, the longest line, a first-live plan with the icon warning, with and without NO TOUCH: inside 170 characters) |
| the marks: one value or a set, the order of the list, the pairs that cannot go together, a rule that the list cannot show | O `the marks - ...`, `two rows that cannot go together - ...`, `the marks begin as the rules of the service - ...` |
| the request of `session/rules`, and its answer | O `session rules - the request has the session, the version of the list and the whole set, ...` |
| the panel draws each entry of the list and nothing else; no name of an option in the code | `PresenterTest`, `the panel draws each entry of the list of the service and nothing else - ...`, `the panel of the list of the design - ...` |
| the keys of the bar while the panel is open; the status line with the rules, and its two lines | `PresenterTest`, `the bar while the panel is open - ...`, `the status line has the rules of the last answer of the service after the wave - ...`, `the status line with the longest texts has 2 lines at most - ...`, `the row has eight places and no key for the speed - ...` |
| the window of the panel: it comes with a view and leaves as the shield of its place; never on a picture and never there during a move; a window that cannot be removed is an exception | `PanesTest`, `the panel of the rules - it comes with a view, ...`, `the panel of the rules is never on a picture and never there during a move - ...`, `the frame of the panel - ...`, `whatever the order of the calls is - ...` |
| the lamp of the panel: a picture that shows it is thrown away; no recorded frame of the game looks like it | `HiddenFramesTest`, `a picture with the panel of the rules on it is thrown away - ...`, `the recorded frames of the game - the square of the panel is on none of them, ...` |
| the whole app with the real rules of the windows; a panel that cannot be removed stops a picture and a move | `RulesPanelTest`, `the panel through the whole app - ...`, `a panel that cannot be removed stops the turn - ...` |

**The window of the panel** (`ui/Panes.kt`, `Pane.RULES`; `ui/RulesView.kt`): rows 970 to 2144 of the screen, from above the team row down to the bar, the whole width. It takes each touch of its frame. It is on the screen exactly while the view has a panel. Use and Back are keys of the BAR: no tap on the panel closes it, and no timer removes a panel that shows something. When a view sends it away, the window stays for half a second as the shield of its place (it draws nothing, no key of it takes a tap), as the bar does after Fold. `hide` (a picture) and `away` (a move) remove the panel and its shield first, in each state; a window that cannot be removed ends the call with an exception, and there is no picture and no move. The third guard is in the picture: the panel has its own square of the lamp colour (`Lamp.RULES`), and a picture that shows it is thrown away.

## The runes that the owner sets: the pane "Board" (work order 162)

The interface is `PROTOCOL-NOTES-BOARD.md` (frozen; order 161 builds the service). The tests play answers that are written by hand from it (`HandBoard`). In this section W is `BoardTurnsTest` and D is `ReadingTest`.

**The feature.** `Bridge.options` reads `features` of `health`: with the word `board` the session has the key Board (`View.board` is there), and `plan` can carry `cells`. Without the word there is no key, no tap of the pane counts in any phase, no request has `cells`, and a field `reading` is not read. The word `options` is not necessary for it.

**The reading** (`net/Reading.kt`). Each answer of `plan` can say how the PC reads the 30 runes of the planning picture. A reading beside a plan must be of its own picture, or the answer is not valid (`broken_answer`). A plan without a reading is a plan (review 162, M1: the service leaves it out when only its reader for the pane has a fault), and the key Board is grey then; after a Use it is no path (`other_runes`), because nothing says what the PC counted. `BoardMemory` keeps the last reading:

- Each answer of `plan` replaces it. An answer without a reading (a wish for more pictures, a picture that the PC cannot read) leaves none. No answer (a lost one, a Stop, a fault of the phone) changes nothing, and neither does the refusal `busy` (review 162, L4): the PC has not looked at that request.
- It is gone after a move (from the moment when the finger can have moved), after the step to the next wave, in UNSURE, CHANGED and OVER (so the key Board is grey there, and in the panel that opens from there for the next wave), in a new session, after the refusal `board_changed`, and after the read of the arena (the service has no picture of before then).
- It decides nothing. The key Board is alive with it, and the pane draws it.

**The set.** What the owner taps in the pane is a draft (`BoardDraft`). It is his word only with Use, for ONE plan on ONE picture. The answer says which runes the plan counts (`Plan.runes`). READY draws the rings and the line "Your runes: ..." from there, and never from the draft.

**The last set is a proposal.** After Use the app keeps the set. The pane then opens with it: solid where the answer that brought the reading counted it, else dashed. So does what the PC remembers (`known`). A proposal is never sent without Use. The last set ends with a move of the app (`not_sent` is no move), the next wave, UNSURE, CHANGED and OVER, a new session, and when a new picture shows another board: one cell has another colour than on the picture on which he made it, or the PC now reads, on a rune that he set and that it could not read then, another colour than he said (review 162, L3). That is the one sign of a move by hand: the app does not see such a move.

**The key Go after a Use** (review 162, L6). Use and Go have the same place on the bar, and the path comes by itself some seconds after Use. So a second tap for Use could be a Go for a path that nobody has looked at. In front of a path that is the answer to a Use (`View.used`) the key Go takes no tap for one second and a half (`Key.restMs`, `Presenter.AFTER_USE_MS`). The same holds for the path after Yes on "Still wave N? Yes makes a plan": Yes has the place of Go too (round 2, R2-L1). Each other key, and Go in front of each other path, waits its half second as before. Stop never waits.

**Use goes the way of the tap on Plan.** The rules are not known: the app asks for them and stops. The service is in auto-wave, or it must forget a word about the enemy: the step `same` to preview first. The mode is not known: "Still wave N?" first. Then ONE `plan` with the ID of the picture and the whole set. No new picture is taken for it.

| Rule | Test |
|---|---|
| Board counts in IDLE, READY and RULES, only with a reading of this wave, and in no other phase. The key is in each view of a session with the feature | W `Board counts at rest with a known wave and in the panel of the rules, ...`, `the end of a battle, a wave change and a wave that nobody knows - ...`; `BoardPresenterTest`, `the key Board has the eighth place ...` |
| a service without the word `board`: no key, no tap, no field, and a reading that comes all the same is not read | W `a service without the word board - ...`; D `the word board in features - ...`; T `a tap at the wrong time is dropped and changes nothing` |
| the reading: each part as the notes say, or no answer; beside a plan it is of the picture of that plan | D `the reading of the notes is read as it is - ...`, `a reading that is not as the notes say is no reading - ...`, `a plan of such a service has the reading of ITS picture, or none - ...` |
| a plan without a reading: a plan in preview, in Re-plan and in auto, with a grey key Board; after a Use it is no path | W `a plan without a reading - ...` |
| the key Board after a fold; no reading after the read of the arena; the pane opens at the cell of the LAST refusal; the word `board` comes or goes with a new list | W `the key Board after a fold, after the read of the arena, ...` |
| Go after a Use, and after a Yes that makes a plan, waits one second and a half; each other key, and Go for each other path, half a second | W `the path after a Use or a Yes says so, ...`; `BoardPresenterTest`, `the key Go after a Use waits ...`; `BoardPaneTest`, `one unknown rune is three taps - ...` (a double tap, a tap after half a second and one after one second) |
| in BOARD: no picture, no call, no touch; a tap that is not in the table is dropped; nothing counts before Use | W `the pane - no picture, no call and no touch while it is open, ...`, and the rig in each test of W (no call and no capture in BOARD; the pane exactly in BOARD, never beside a path; `cells` only with `plan` and the ID of a picture, never with a new picture, only in preview) |
| the pane opens at the first cell of the refusal, else at the first `?`; a type moves the selection to the next `?` | W `where the pane opens and where the selection goes - ...` |
| one unknown rune is three taps; Use sends one time, on the picture that the PC has, and drops the plan first; Back gives the same plan | W `one unknown rune - Board, the type, Use - ...`, `Use sends the whole set one time and drops the plan first, ...`; `BoardPaneTest`, `one unknown rune is three taps - ...` |
| READY only when the plan counts exactly the runes that were sent, on the picture that was named; also when none was sent | W `an answer that counts other runes than the ones that were sent gives no path - ...` |
| a path that comes on a rune that is set to "Don't touch" is no path: the app looks at it itself | W `a path that comes on a rune that is not touched is not shown - ...` |
| Re-plan sends the set of the plan on the screen again; without another path that plan stays, with its runes and its reading | W `Re-plan says the whole set of the plan on the screen again - ...` |
| a proposal is never sent without Use; what ends it | W `a picture that is gone - ...`, `what the PC remembers is a proposal - ...`, `the end of a proposal - ...`; D `two pictures of one board - ...` |
| auto: Use steps to preview first; auto never starts from the pane and never plays a plan with a rune of the owner | W `in auto at rest Use makes the wave step to preview first - ...`, `an answer that counts other runes ...` (its last case) |
| a lost answer: nothing is sent again | W `a lost answer and a Stop - ...` |
| a double tap on a type sets one rune: the six types wait half a second after a type that moved the selection; the box waits after each tap | `BoardPresenterTest`, `a double tap - ...` |
| the hint behind a refusal that names cells; not behind a text that asks for something else (a shield rule, a shape, a skill, locked runes, no path, another board, the green grid), not when each refused rune is set to "Don't touch" already, and not when the PC says "Play this turn by hand." | `BoardPresenterTest`, `the hint after a refusal that names cells - ...` |
| READY: the line begins with the runes that the plan counts; the caution, the combos and the plan time are whole beside it; the rings are those of the plan | `BoardPresenterTest`, `a path with runes of the owner - ...`, `the rings over the path are the runes that the PLAN counts, ...` |
| the window `Pane.BOARD`: it comes with a view, waits half a second, leaves as the shield of its place; never on a picture and never there during a move; a window that cannot be removed is an exception | `BoardPanesTest` (6 tests); `BoardPaneTest`, `a pane that cannot be removed stops the turn - ...` |
| the square of the pane is the one of the panel of the rules: a picture that shows it is thrown away | `PadDrawingTest`, `the square that the check of a picture looks for ...`; `HiddenFramesTest`, `a picture with the panel of the rules on it is thrown away - ...`, `the recorded frames of the game - the square of the panel ...` |
| no veil over the board; each sign has a contrast of 4.5 to 1 or more, and each disc a black and a white edge | `PadDrawingTest`, `over the board there is no veil - ...`, `each sign stands out from its disc, ...`, `what each cell shows - ...` |
| each place of the window belongs to one part at most; the free place takes no tap | `PadDrawingTest`, `each place of the window belongs to one part at most - ...` |

| From | Event | To | Test (W) |
|---|---|---|---|
| IDLE, READY | Board, with a reading of this wave | BOARD. From READY the path leaves the screen, and the plan waits | `Board counts at rest ...`, `Use sends the whole set one time ...` |
| RULES | Board | BOARD. The marks of the panel go, as with Back | `from the panel of the rules - ...` |
| each other phase, or no reading | Board | nothing: the tap is dropped | `Board counts at rest ...` |
| BOARD | a cell, a type, Don't touch, Remove, Clear | BOARD with the new draft. Nothing is sent | `the pane - ...` |
| BOARD | each other tap but Use, Back and End; a Use for another set than the one of the pane | nothing: the tap is dropped | `the pane - ...` |
| BOARD | Back | READY with the same plan, or IDLE. Nothing was sent, and what he only tapped is not kept | `the pane - ...`, `from the panel of the rules - ...` |
| BOARD | Use, the service is in preview | PLANNING: `plan` with the picture and the set. The plan on the screen was dropped before | `one unknown rune - ...`, `Use sends the whole set one time ...` |
| BOARD | Use, the service is in auto-wave (or it must forget a word) | STEPPING (`same`, preview), then PLANNING as above | `in auto at rest ...` |
| BOARD | Use, the mode is not known | ASKING "Still wave N?"; Yes goes on with the set, No keeps it as a proposal | `nobody knows the mode or the rules - ...` |
| BOARD | Use, the rules are not known | SENDING (the question of the rules), then IDLE. No plan follows; the set is a proposal | the same test |
| PLANNING (after Use) | a plan that counts exactly this set | READY, with the rings and "Your runes: ..." | `one unknown rune - ...` |
| PLANNING (after Use) | the refusal `busy` | IDLE with its text. The reading stays, so Board is alive; the set is a proposal | `the PC is still busy - ...` |
| PLANNING (each plan) | a plan that counts another set, or (after Use) is on another picture or has no reading | IDLE `other_runes` with `look`: "The PC answered for other runes. Tap Plan again." No reading; the set is a proposal | `an answer that counts other runes ...` |
| PLANNING (after Use or Re-plan) | a plan with exactly this set, whose path comes on a cell with `touch: false` | IDLE `touches_rune` with `look`: "The path comes on a rune that you set to Don't touch. Tap Plan again." | `a path that comes on a rune that is not touched is not shown - ...` |
| PLANNING (after Use or Re-plan with runes) | `frame_gone` | IDLE: "The picture is old. Tap Plan, then Board: your runes are kept." No new picture is taken | `a picture that is gone - ...`, `Re-plan says the whole set ...` |
| PLANNING (after Use) | the service wants more pictures | the pictures, a `plan` without runes, then IDLE `new_pictures` (or its refusal). Its path is never shown; the next Use names the new picture | `the PC wants new pictures after a Use - ...` |
| PLANNING (after Use) | any other refusal | IDLE with its text; Board is alive when the refusal has a reading | `another unknown rune, or a mark on a set one - ...` |
| PLANNING (after Use) | no answer, Stop | IDLE. Nothing is sent again; the reading stays, and the set is a proposal | `a lost answer and a Stop - ...` |
| CHECKING | the refusal `board_changed` | IDLE without a reading | `a live picture that shows another board - ...` |

**The window** (`ui/Panes.kt`, `Pane.BOARD`; `ui/BoardView.kt`; what it draws and where its parts are: `ui/PadDrawing.kt`) has the frame of the panel of the rules and each of its rules, but NO veil over the board: a picture that showed it would look like a board. So the guards count here more than for the panel: no picture in the phase; the window (also as a shield) is REMOVED before each picture and each move, and one that cannot be removed ends the turn; and a picture with the square is thrown away. The service looks for the same square too.

## The line at the top of the screen: what the path clears (work order 172, issue #165)

`首消: 木4 火3 | 之後: 暗3 心2+5`: the groups of the first batch, and those of all later batches. "2+5" are two groups of one rune type. The numbers come with the plan (`clears`, bridge/PROTOCOL.md): they are those of the independent count that checks a plan. Runes that fall from above are not counted. Nothing in the app decides from this text (`Outcome.kt`: when it is there; `ui/ResultLine.kt`: what it says and where).

**The ONE window that stays on the screen while the finger moves.** The owner, 2026-12-27: "hide the line, but show the result (of drag ...) until drag finish", and he took "option B" after he knew its effect: Android marks each touch of the move as "partly covered" (0x2), as each touch of his own finger while the bar is on the screen (issue #118 has the measured flags; the game takes such a touch). So the rule "no window of the app during a move" has exactly one exception: `Panes.DURING` names the watcher and `Pane.RESULT`, and with any other window that is there after `Panes.away` no move follows. The path, the bar, the panels, the handle and each shield leave as before.

- The window takes no touch and no focus (`FLAG_NOT_TOUCHABLE`, `FLAG_NOT_FOCUSABLE`): each finger goes through it to the game. So it has no shield and no half second, and `Fingers` hears nothing of it.
- It is on no picture. From `Panes.picture` on it draws nothing, and `Overlay.hide` waits until the display has that empty frame, in the same wait as for the bar. It is back with `unhide`. Nobody waits for that, so it takes no time from the 3.0 s. It has its own magenta square (`Lamp.RESULT`): a picture that shows it is thrown away, and the PC refuses it too (`overlay_on_frame`).
- Its place, rows 16 to 163, is the ornament that the game draws at the top of each battle screen (rows 0 to 199). The first things of the game below it are the chest and the coins, from row 202. A stage of a player ("關卡編號") also has a QR sign and its number in the ornament (rows 128 to 178): a line of two rows covers the sign and a part of the number.

| Phase | The line |
|---|---|
| READY | the one of the path on the screen, also after a refused Re-plan |
| CHECKING, MOVING, WATCHING | the one of the path that is on its way or was played. In auto it comes with CHECKING, because no path is shown there |
| ASKING, RULES, BOARD | as before the question or the panel |
| IDLE, UNSURE, CHANGED | the one of the last move, when the finger moved or can have moved. Else none: a path that leaves without a move takes its line with it |
| PLANNING, STEPPING, SENDING, STARTING, OFF, CLOSED | none |
| OVER | none: the battle is over, and the game draws the header of its result page there (P `the end of the battle ends the line - ...`) |
| each phase, after a Stop or a Fold | none; the view of the unfold does not bring it back |

| Rule | Test |
|---|---|
| preview: from the path until the next plan is asked for; each path has its own line | P `preview - the line comes with the path, ...` |
| auto: from the check of each plan on; after the last move it stays until the step of the wave | P `auto - no path is on the screen, ...` |
| a refusal, a move that was not sent, a Stop: gone. No on a question: the path and its line are back | P `a plan that leaves without a move takes its line with it - ...` |
| a touch that is not sure, a lost result: it stays. A Stop while the finger moves ends it at the rest | P `after a move the line stays also when nobody is sure of it - ...` |
| a fold ends it | P `a fold ends the line, ...`; `ResultPaneTest`, `a fold takes the line away at once, ...` |
| a plan without the field, or with a wrong one: a plan without a line. The views and the calls are the same | P `an answer without the field - ...`; `ClearsTest` |
| the windows: only the watcher and the line while the finger moves; on no picture | `ResultPaneTest`, `preview with the real answers - ...`, `auto - ...`; `PanesTest`, `whatever the order of the calls is - ...` |
| the exception has one place and one name | `ResultPaneTest`, `the one exception has its name at one place - ...` |
| it takes no time between the picture and the touch | `ResultPaneTest`, `the line takes no time - ...` |
| one or two lines, inside the window with each board; readable; above each key of the battle | `ResultLineTest`; `PanesTest`, `the line at the top of the screen covers no key of the battle - ...` |
| the square: a picture that shows it is thrown away, and no recorded frame comes near it | `HiddenFramesTest`, `a picture with the line at the top on it is thrown away - ...`; `ResultLineTest`, `the square ...`; the PC: `bridge/test_plan_result.py` |

## The switch "no Go" (work order 172, issue #166)

The owner, 2026-12-27: "now is everytime planing need a 'go'? at strategy can we have option to no 'go'?" The switch stands at the right end of the head of the panel (Strategy; `ui/NoGoKey.kt`). It is OFF until he switches it on. One tap changes it at once: it is no rule of a wave, nothing goes to the PC, and Back keeps it. It is stored (`Store.noGo`) and stays until he changes it: over waves, battles and a new start of the overlay. While it is on, `no Go` stands in front of each line of the bar, and the key Plan has the word LIVE as Go and Auto have it. In a session without the list of rules there is no panel, so a stored switch does not count there.

**Nothing plays without a tap on Plan, and one tap is one move at most.** `NoGo.kt` has the switch and the word of ONE tap.

- A tap on Plan is the word for one move. `NoGo.taken` keeps it, and `NoGo.plays` spends it before the move, also when its answer is no. Each tap of the user begins anew there, so no other tap finds a word of an earlier one.
- The move is the one of a Go (`Turns.move`): ticket, live picture, `confirm`, each limit, each look at Stop. No path is on the screen before it: the line at the top says what clears.
- **The PC hears that nobody looks at the path:** `nobody_looks` in `plan` and in `confirm`, for the one move of a tap on Plan at rest and for nothing else (`NoGo.unseen`). It is as strict then as with auto (bridge/PROTOCOL.md). With a PC that does not know the word (`Bridge.strict`) each path waits (OLD_PC below).
- **The app looks again before the path waits, exactly as in auto.** When the picture of the plan does not surely show the enemy of this wave, the PC asks for three more (`need`). When a live picture does not, the app follows the wish for another one (`Turns.more`, the same bounds: `LOOKS`, 5 live pictures). Each one has its own ticket and its own 3.0 s, and only the GO for the newest one plays. After the last one the path waits, and only Go plays it (REFUSED below). This is only for the tap on Plan at rest (`NoGo.unseen`). In front of a path he looked: there a refused check waits for the next tap, as with Go.
- The next path comes by itself, as after a Go, and waits in READY. So does each path that comes without that tap: after Yes ("Still wave N?"), after Re-plan, after Use of the pane "Board", after Back and No, and after a check that refused the picture.
- In front of a path that waits, the key Plan is alive and plays THAT path (`Tap.Go` with `byPlan`: it names the path). So each move is one tap on Plan, and nothing is searched two times. Go does the same there, as before. In two cases Plan is dead there: when the path needs his eye (the table below), and after a refused check of a tap on Plan at rest. He has not seen that path yet, so only Go plays it (REFUSED).

**Go stays necessary** when the path needs the eye of the user. It waits in READY, Plan is dead (`Turns.tap` drops its tap too), and the bar says why (`WhyGo`, the first reason of this list):

| Why | From where | The words of the bar |
|---|---|---|
| RUNES | the path counts a rune that the owner set | "Your runes: 3,1 Heart. Look at the path before Go" |
| FIRST_LIVE | `first_live_kind` | "First live use (NAME): look at the path before Go" |
| STRATEGY | `rules_now.open`, also of a refused `confirm` or Re-plan | `strategy?` in the head, "Check the strategy before Go" |
| ENEMY | the PC asks about the enemy icon; in the arena an icon that has a rule | "Read the enemy before Go" |
| REFUSED | the last check refused the move of a tap on Plan at rest, and the path is still open: nobody has seen it yet | "Look, then tap Go", then the words of the refusal |
| OLD_PC | the answer has no `infos`, or the PC does not know `nobody_looks`: an older PC service | "No Go needs a newer PC service: look at the path before Go" |
| WARNING | a line of `warnings` that is not in `infos`, or a line in `unread` | "Read the warning before Go", and that line is the first one behind the combos |

`infos` names the lines that ONLY INFORM (bridge/PROTOCOL.md, 'The switch "no Go" of the app', has the verdict for each line). So a line that the PC or this app does not know waits for Go by itself.

**From the tap on Plan until its move** (`GoNow.turn`: STEPPING, PLANNING, CHECKING, MOVING before the DOWN) three things of the user end it, and nothing is played:

- Stop, as always.
- Fold: it is a Stop there.
- A finger on the game: each real touch outside of the windows of the app (`Fingers.game`) that comes after the tap. The tap itself and a second tap on the bar are none. While the path is made, the path is not lost: it waits in READY, and a new tap on Plan plays it. Later the PC hears `not_sent`; between two live pictures the app takes no other one. `Moves` has its own rule for each move, from before the last look of the state machine until the DOWN, so no touch falls between the two.

Auto does not look at the switch. With NO TOUCH the helper is not asked, and the bar has the words of a Go.

| Rule | Test |
|---|---|
| a tap on Plan is one move, at once; the next path waits; the calls and the lists of events are those of taps on Go | N `a tap on Plan is one move - ...` (recorded); `NoGoPaneTest`, `the switch in the panel, ...` |
| nothing plays after Back, No, Re-plan, Yes, Stop, or by the switch itself; Plan and Go play the path that waits | N `nothing plays without a tap on Plan - ...` |
| the PC hears that nobody looks, for that one move only, and it never plays on another enemy; a PC that does not know the word | N `the PC hears that nobody looks for the one move of a tap on Plan at rest - ...`, `the real service - he ends the wave with his own hand, ...` (recorded) |
| nothing plays after Use of the pane "Board", also with an empty set | W `the switch no Go - a tap on Use never plays, ...` |
| each further tap on Plan in the same turn is dropped; a late tap plays no other path | N `one tap is one move at most - ...`; `NoGoPaneTest`, `the switch in the panel, ...` (a double tap with its half seconds) |
| a check that refuses the picture takes the word of the tap: Plan is dead in front of that path, and only Go plays it (REFUSED, or STRATEGY when the refusal opens the rules) | N `a check that refuses takes the word of the tap too - ...` |
| a picture that is not clear: another one as in auto, inside the same bounds, and the move only after the GO for the newest one | N `a live picture that is not clear - ...`, `a wish for another live picture is followed only inside the bounds of auto - ...`, `the real service - a tap on Plan looks again ...` (recorded) |
| after the fifth live picture only Go plays the path | N `after the fifth live picture - ...` |
| between two live pictures: a finger, Stop, Fold; Next wave and Strategy are dead; a slow picture, a late GO, a lost answer, no picture | N `between two live pictures - ...`, `each live picture has its own three seconds - ...`; between the pictures of the plan: `between the pictures of the plan - ...` |
| "no rule" counts after a look that saw the enemy, and it is gone when none did | N `no rule still counts after a second look ...` |
| each reason of the table: no touch, Plan is dead, the words of the bar, Go plays; with the switch off the bar of before | N `a path that needs his eye waits for Go - ...`, `the arena - ...` |
| a line that only informs, to the letter | N `a line that only informs does not stop the move - ...` |
| maybe a new enemy; a warning that Stop cut away comes again; another enemy that nobody told the PC of | N `the real service - after a move without damage ...` (recorded) |
| a finger, Stop, Fold at each moment between the tap and the move | N `a finger on the game, a Stop and a Fold between ...`; `NoGoPaneTest`, `a real finger on the game ...`, `Fold in the same time is a Stop, ...` |
| a finger before the tap or after the move stops nothing; without the switch all is as before | N `a finger that was on the game before the tap ...` |
| Fold is alive in no other busy phase | N `Fold is alive as a Stop only ...` |
| which touches are touches of the game | `MovesTest`, `the fingers - the touches of the game have a number of their own, ...` |
| the switch: OFF first, at once, stored, over a wave, a fold and a new session, only in the panel | N `the switch - OFF from the start, ...`; `StoreTest`, `the switch no Go is OFF ...`; `OverlayServiceTest`, `the overlay plays with the stored settings, ...` |
| without the list of rules the stored switch does not count | N `a service without the list - ...` |
| auto is the same | N `auto is the same with the switch on - ...` (recorded) |
| the words and the keys of the bar, the switch in the head of the panel | `PresenterTest`, `no Go is at the front of the status line ...`, `Plan in front of a path - ...`, `the switch in the head of the panel - ...`, `LIVE is on the keys ...` |
| NO TOUCH: the words of a Go | `NoGoPaneTest`, `NO TOUCH - ...` |

## Enemy read OFF (work order 159)

The box **Enemy read** of the settings screen goes with the session (`Settings.enemyRead`; `Bridge.start` sends `enemy_read: false`, and nothing for ON). It is ON after a fresh install and for the settings of an older app. It does not change in a session: the box is grey while the overlay runs.

With OFF the service asks nothing about the enemy icon (`bridge/PROTOCOL.md`, "Enemy read OFF"), and the app does not judge the icon of a plan either (`Turns.named`). So the word "no rule" has no case: nobody asks for it, no step says it, and `View.word` and `View.dropped` are never set. The one question about the enemy that stays is the read of the arena. No other line of `Turns` looks at the switch.

**"Another enemy?" (work order 162 round 2; review 159, M1).** In auto the service has ONE question that only OFF has: `another_enemy`. The PC does not always see the end of a battle (the last move by hand, another stage). With ON the question about the icon then holds auto at the next enemy; with OFF nothing did in a wave without a rule about the enemy, and one tap on Auto played there. Now the service refuses the first plan of auto that shows another enemy while nobody tapped Next wave, and the app rests in IDLE with its text: "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again."

- **The next tap on Auto is the answer "the same enemy".** Its step `same` names the rules of the wave (`flags`): "they are for this enemy". `Turns.strange` is true from the view with the question until that step, and only then a step of Auto names them.
- **A question that the bar never had is not answered.** The answer of the service is lost, or a Stop cuts the call: the next step of Auto names nothing, and the service asks again.
- Plan, a fold and a Stop at rest are no answer. Next wave closes the question (another battle, no rule), and so does Use in the panel of the strategy (a strategy for the enemy that stands there now).
- **The key Auto waits one second and a half in front of this question** (review 159 round 2, R2-L3), as Go does after a Use (`Presenter.AFTER_USE_MS`). The question comes 0.7 to 2.6 s after a tap on the same key, so a second tap for "did it count?" is no answer.

| Rule | Test |
|---|---|
| "Another enemy?": one question for each such enemy, no picture and no touch before the answer, and the next tap on Auto plays; the two ways of review 159 with the real service | F `another enemy - two battles that end where the PC does not see it, ...`; the bar and each way on: E `another enemy - the bar has the question once, ...` |
| A double tap on Auto is no answer to "Another enemy?": the key waits one second and a half there, and half a second in front of each other text | `PresenterTest`, `the key Auto waits one second and a half in front of the question ...` |
| a question that nobody has read is asked again; the answer whose step was lost is said again behind "Still wave N?"; a new session knows none | E `another enemy - a question that nobody has read is no question - ...` |
| the start says OFF to the service, and only OFF; the service says it back. An answer that names the other mode is no session (`broken_answer`) | F `the service must say OFF back, ...`, `a new start takes the switch of its own settings - ...`; B `every recorded answer is read` |
| a service from before the switch refuses the start (status 400): no session, and the bar says "This PC service has no switch Enemy read: switch it ON on the settings screen, or start the new service" (`no_enemy_read`). Each other refusal of the start stays as it is | F `a service from before the switch refuses the start with OFF - ...` |
| the first line of the session: "Wave 1. Enemy read is OFF: you set the rules". It comes one time for each start | F `OFF on a stage - ...`; `ClientTest`, `Enemy read OFF through the whole app - ...` |
| each line of the bar has `no ER` in front, behind NO TOUCH; with ON no line has it | `PresenterTest`, `no ER is at the front of the status line ...`, `the status line with the longest texts has 2 lines at most - ...` |
| a plan with an icon that the PC names, or cannot name: no question, no key Enemy read, no word in a step. Auto plays it with the rules of the wave | F `OFF on a stage - ...` |
| the arena: the refusal `read_defender` is as with ON: the key Enemy read, its question, the step with a new picture, and again after each change of the wave | F `OFF in the arena - ...` |
| the arena, after that read: an icon that the PC names does not stop auto (with ON: `icon_rule`), and preview does not ask if the path obeys its rule | F `OFF in the arena - ...`, `a new start takes the switch of its own settings - ...` (ON again) |
| each stop that is not about the icon gives the same views as with ON | F `the stops that are not about the icon ...`, `OFF on a stage - ...` (a wave that changed, an HP bar that ended) |
| the box: stored with the settings, ON for the settings of an older app, grey while the overlay runs, and it says that the arena still asks | `StoreTest`, `each setting comes back, ...`, `the settings of an app from before the switch - ...`; `FormTest`, `Enemy read is on until the user switches it off, ...`; `ScreensTest`, `the settings screen has the box Enemy read, ...` |

## Transitions

| From | Event | To | Test (T, or B) |
|---|---|---|---|
| OFF | Start, a good answer | STARTING, IDLE | `preview - Re-plan, one Go, ...` |
| STARTING | any fault, Stop | OFF | `whatever breaks at whatever call of ...`, `a time-out at each call` |
| STARTING | a good answer, with Enemy read OFF | IDLE with "Wave 1. Enemy read is OFF: you set the rules" | F `OFF on a stage - ...` |
| STARTING | Enemy read OFF, and the service does not know the switch or does not say it back | OFF; no session | F `a service from before the switch refuses the start with OFF - ...`, `the service must say OFF back, ...` |
| IDLE, UNSURE, CHANGED, OVER | Start | STARTING; the old session is forgotten | `a new start forgets everything of the old session` |
| IDLE | Stop, and the app has a "no rule" that counts (`word`) | IDLE with `dropped`; `word` is not set any more. The view keeps its text, code and colour when it names a reason (`View.reasoned`); else its text is "Stopped". Nothing is sent: no call to the PC, no capture, nothing for the helper. No busy phase between | `Stop at rest - one tap takes a stored word ...`; `ClientTest`, `Stop at rest - alive on the bar only while ...`; `PresenterTest`, `the keys that are alive in each phase`, `Capturing again - ...` |
| OFF, IDLE, UNSURE, CHANGED, OVER | Fold | the same phase, `folded`: only the handle is on the screen. "No rule" is gone. Nothing is sent | `the fold - from the Fold to the view of the Unfold ...`, `the fold in each phase of rest - ...`, `the fold is a Stop too - ...`; E `the battle is over - one clear state ...` |
| STEPPING, PLANNING, CHECKING, MOVING after a tap on Plan with "no Go" on | Fold | as Stop: IDLE, nothing is played, the bar is not folded | N `a finger on the game, a Stop and a Fold between ...` |
| each other phase | Fold | nothing: the tap is dropped | `the taps that count in each phase`, `a tap at the wrong time is dropped and changes nothing`, `the fold - from the Fold to the view of the Unfold ...` |
| the same phase, `folded` | each tap but Unfold and End | nothing: the tap is dropped, no view | `the fold - from the Fold to the view of the Unfold ...`, `the fold in each phase of rest - ...` |
| the same phase, `folded` | Unfold | the same phase, not folded: the view that the bar had (`dropped` when the fold took a word away). Nothing is sent, and nothing starts | the same tests; `the fold is a Stop too - ...` |
| the same phase, `folded` | End | CLOSED after `session/stop`, as from each phase | `the fold and another tap - ...` |
| OFF, IDLE, UNSURE, CHANGED, OVER | Fold, while another tap waits for the worker, or with a Stop at rest beside it | the other tap is done, and the bar is not folded | `the fold and another tap - ...` |
| IDLE | Stop, and the app has no such word (none was said, or it is gone); a second tap on Stop | nothing: the tap is dropped, no view | the same tests |
| IDLE | Plan, the service is in preview | PLANNING, READY | `preview - ...` |
| IDLE | Plan, the service is still in auto | STEPPING (`same`, preview) at once, then PLANNING | `auto stops - the service refuses the next plan, and Plan goes back to preview` |
| IDLE | Plan, the service is in preview and can still have a "no rule" that the app dropped | STEPPING (`same`, preview, no `icon_read`) at once, then PLANNING. The next Plan is a plan only | `preview - after a move that ends the HP bar ...` |
| IDLE | Plan or Auto, the mode of the service is not known after a lost step | ASKING "Still wave N?" with `look` | `a wave step without an answer` |
| IDLE, READY | Auto, the mode of the service is known | STEPPING (`same`, auto) at once, then PLANNING. The step says "no rule" again only while that word counts | `auto - turn after turn without a Go ...`, `the wave is known - Auto starts at once from IDLE and from READY`, `a picture that was too old says nothing about the enemy - ...` |
| UNSURE | Plan or Auto | ASKING "Still wave N?" with `look`; nothing is sent | `an unknown result closes the wave - ...` |
| IDLE | Plan after a lost `not_sent` (nothing was played: the wave is known), the service is in preview | says it, then PLANNING | `a lost not_sent is said before the next plan - in auto ...` |
| IDLE | the same, the service is still in auto | STEPPING: says it, then the step `same` to preview, then PLANNING | the same test |
| PLANNING, after a tap on Plan with "no Go" on | a path that needs no look | CHECKING at once, without READY | N `a tap on Plan is one move - ...` |
| the same | a path that needs his eye; or a finger was on the game | READY: the bar says why. A finger alone: code `touched`, and Plan is alive | N `a path that needs his eye waits for Go - ...`, `a finger on the game, a Stop and a Fold between ...` |
| PLANNING | the service asks for 5 pictures | PLANNING, one time | `GO and END marks need five new pictures`, `five pictures are asked for one time only, ...` |
| PLANNING | `frame_gone` in preview after a move | PLANNING with a new picture, one time | `preview takes one new picture when the service did not keep the frame` |
| PLANNING | a plan of another wave or mode | OFF | `a plan of another wave or another mode is no plan` |
| PLANNING | auto: a plan without `may_continue: true` | IDLE, auto off; the code and the short text of the stop (`auto.code`, `auto.phone`). "No rule" is gone, whatever the code is | `auto needs the word of the service in every answer`, `auto - a plan or a wave step that stops auto takes the word ...` |
| PLANNING | auto: a plan with `first_live_kind` (the service of today sends it without `may_continue: true`; the app also stops when it would go on) | IDLE `first_live_kind`, auto off, no ticket, and no other plan by itself | `a kind of board that no live wave has proven - ...`, `a kind without a live proof with the real service - ...` |
| PLANNING | preview: a plan with `first_live_kind` | READY; "First live use (NAME): look at the path before Go" is the first thing of the text. Go stays free | the same two tests; `PresenterTest`, `a plan of a kind that no live wave has proven - ...` |
| PLANNING | the service wants more pictures because something hides an enemy HP bar (`need` with `phone`) | PLANNING, one time; `said` says why | `the bar gets the short text of each answer - ...` |
| PLANNING | a refusal | IDLE; `wave_step`: CHANGED. "No rule" stays or is gone by the code (the table above) | `auto stops - the service refuses the first plan`, `a plan that the service refuses because the wave changed ...`, `each refusal code of the service - ...` |
| PLANNING | the refusal `enemy_rule` or `read_defender`, and the app has an answer | IDLE with `look` and `read` | `the PC cannot name the enemy icon - ...`, `the arena - the read goes with a new picture, ...` |
| PLANNING | the refusal `enemy_rule`, and no answer fits | IDLE without `read`: a tap on Enemy read is dropped. `icon` says where the refusal leads on ("What the bar says at an icon that stops auto") | `an icon for which the PC always stops - ...`, `a rule of the icon is added ...`, I |
| PLANNING | preview: a path, and the warning that the rules do not cover the icon | READY with `read`. Go stays free. An older "no rule" is gone (`dropped`), and the answer with the rule does not say it | `the PC offers the rule of the icon - ...`, `a preview plan with a warning ...`, `the PC names the icon now - ...` |
| PLANNING | auto, after a read in the arena: the PC names the icon | IDLE `icon_rule`, auto off, no ticket | `the arena - the user said no rule, ...`, `the arena - a read whose answer is lost ...` |
| PLANNING | Enemy read OFF: a plan with an icon that the PC names (also in the arena after its read), or that it cannot name | as a plan without an icon: READY without `read`; auto: CHECKING | F `OFF on a stage - ...`, `OFF in the arena - ...` |
| PLANNING | auto with Enemy read OFF: the refusal `another_enemy` | IDLE with `look` and the question, auto off, no touch. The next tap on Auto is the answer: STEPPING with the rules of the wave, PLANNING | F `another enemy - two battles that end ...`; E `another enemy - the bar has the question once, ...`, `another enemy - a question that nobody has read ...` |
| PLANNING | auto: a plan with the warning about the icon (the service of today refuses with `enemy_rule` there) | IDLE `icon_rule` with `read`, auto off, no ticket; an older "no rule" is gone | `the PC names the icon now - ...` |
| PLANNING | any other fault, Stop | IDLE | `whatever breaks ...`, `Stop in each busy phase`, `Stop cuts a plan and a confirm that wait`, `no picture, no plan` |
| READY | Plan with "no Go" on, for a path that needs no look | CHECKING, as Go for this plan | N `nothing plays without a tap on Plan - ...` |
| READY | Go for this plan | CHECKING | `two taps on Go are one move, ...` |
| READY | Re-plan | PLANNING, READY with the new plan. When the path before it waited for Go because the last check refused it (REFUSED), so does the new one: Re-plan is no answer to the question of that check | `preview - ...`; N `a wish for another live picture ...` |
| READY | Re-plan: `no_alternative`, or 20 refused plans | READY with the earlier plan | `no other plan - the earlier one stays, with its Go`, `after 20 refused plans the last one stays` |
| READY | Re-plan: any other fault | IDLE, no plan | `a Re-plan that fails leaves no plan` |
| READY | Stop | IDLE. "No rule" is gone (`dropped`), as after each Stop | `No goes back, and nothing is sent`, `Stop takes the word about the enemy away - ...` |
| CHECKING | `go: true` for this plan, path and list, in time | MOVING | `preview - ...`, `the clock runs from the request of the ticket` |
| CHECKING | refused with `fresh_frame`, preview | READY with the same plan; it needs another Go | `a refused confirm - another picture can help, ...` |
| CHECKING | auto, or the move of a tap on Plan at rest with "no Go" on: refused with `fresh_frame`, and `again` beside `refused` inside its bounds: a reason of `LOOKS` (`bar_hidden`, `picture_moves`, `too_old`, `grid_hidden`, `grid_doubt`), `try` is the number of live pictures that the app has sent for this plan, `try` is less than `of`, and `of` is 5 or less | CHECKING again: wait `after_ms`, a NEW ticket, a NEW picture, `confirm`. The 3.0 s run from the request of the new ticket. No touch before the GO for the newest picture | `auto - the service refuses a live picture and asks for another one - ...`, `the second live frame with the real service - ...` (3 tests); N `a live picture that is not clear - ...` |
| CHECKING | that move of "no Go": refused with `fresh_frame`, without a wish inside these bounds (after the fifth live picture) | READY with the same plan. Plan is dead, and only Go plays it (REFUSED, or STRATEGY). "No rule" is gone when one of its live pictures was refused with a code that is not kept | N `after the fifth live picture - ...`, `a wish for another live picture is followed only inside the bounds of auto - ...`, `no rule still counts after a second look ...` |
| CHECKING | auto: refused with `again` outside these bounds, or without `again`; any other refusal in each mode | IDLE. "No rule" by the code, and gone when an earlier picture of this plan was refused with a code that is not kept | `auto - a wish for another live picture is followed only inside the bounds of the service - ...`, `auto - the enemy stays hidden - ...`, `auto does not try a second picture when the service does not ask for one`, `a refused confirm - the board changed`, `the enemy may be another one - ...`, `each refusal code of the service - ...` |
| CHECKING | auto, or that move of "no Go", in the wait for another live picture: Stop, a lost answer, more than 3.0 s since the new ticket ("no Go" also: Fold, a finger on the game) | IDLE; a lost answer: `not_sent` first. No touch | `auto - while the app waits for another live picture, ...`; N `between two live pictures - ...`, `each live picture has its own three seconds - ...` |
| CHECKING | auto, the second live picture: the capture fails, or the phone does not show the game any more | IDLE (`no_capture`, `phone_state`); the picture is not sent, nothing is owed, no touch | the same test (its last three cases: review 137, L6) |
| CHECKING | a GO for another plan, path or list | `not_sent`, IDLE | `a GO that is not for this plan, this path and this list is no GO` |
| CHECKING | no answer, a broken answer, Stop | `not_sent`, IDLE | `whatever breaks ...`, `a time-out at each call`, `Stop cuts ...` |
| CHECKING | the GO comes after the time-out | nothing: it has no reader | `a GO that comes after the time-out is not played, ...`, B `a late GO has no reader, ...` |
| CHECKING | more than 3.0 s since the ticket, before the send | IDLE; the picture is not sent | `the clock runs from the request of the ticket` |
| CHECKING, MOVING | too late for the DOWN | `not_sent`, IDLE | `a slow way back of the GO, and the smaller limit of the service` |
| PLANNING, CHECKING, STEPPING, WATCHING | a picture that does not say its format | IDLE (WATCHING: UNSURE); the picture is not sent, after a ticket the service hears `not_sent` | `a picture without a format never leaves the phone` |
| PLANNING, CHECKING, WATCHING | a picture with a wrong stamp, or a phone that does not show the game | IDLE (WATCHING: UNSURE); the picture is not sent | `a picture with a stamp from outside its capture ...`, `a phone that does not show the game sends no picture` |
| CHECKING, MOVING | the overlay cannot show the phase | IDLE, no capture or no touch | `an overlay that cannot hide its path stops the turn` |
| MOVING, after a tap on Plan with "no Go" on | a finger was on the game since that tap | `not_sent`, IDLE with the code `touched`. "No rule" is gone | N `a finger on the game, a Stop and a Fold between ...` |
| RULES | the switch "no Go" | RULES with the same marks; the switch is stored, nothing is sent | N `the switch - OFF from the start, ...` |
| MOVING | Stop before the DOWN | `not_sent`, IDLE | `Stop in each busy phase` |
| MOVING | the player says that no event was injected | `not_sent`, IDLE | `not_sent - no event was injected` |
| MOVING | the UP | WATCHING | `preview - ...` |
| MOVING | not sure, a fault of the player, a DOWN after the limit | WATCHING with `uncertain`; judged `same`: IDLE, no next turn | `uncertain - also after a fault of the player, ...`, `the finger is told the limit, ...` |
| WATCHING | preview: judged, the same wave | PLANNING, READY (waits for Go) | `preview - ...`, `a bar that was full before and after - ...` |
| WATCHING | auto: `may_continue: true`, the same wave and HP bars | PLANNING | `auto - turn after turn ...`, `auto needs the word ...` |
| WATCHING | the service is not ready and says why (`again` beside `again_ms`: the board still moves, something hides an HP bar) | WATCHING; `said` says why | `the bar gets the short text of each answer - ...` |
| WATCHING | auto: the service judged the move whole and stops with a code of `AFTER` | IDLE, auto off, with the code and the short text of the stop. "No rule" stays. The list is empty today, so this row has no case: `team_hp_low` goes the way of the next row | `each result of a move in auto - ...` |
| WATCHING | auto: the same wave, but anything else is not right | IDLE, auto off, `dropped`; the code and the short text of the stop when the service sent them | `auto stops - an HP bar that ended, ...`, `the next HP bar of the same enemy - ...`, `each result of a move in auto - ...` |
| WATCHING | preview: the same wave, the HP bar is `ended` or `unknown`, and the user had said "no rule" | IDLE with `look` and `dropped`: no plan by itself. Without such a word: PLANNING, as before | `preview - after a move that ends the HP bar ...` |
| WATCHING | preview: a clean move, and the word went before it, with its plan (the PC named another icon) | IDLE with "The move was played. Tap Plan for the next path": no plan by itself. Plan makes the step first | `the PC names the icon now - ...` |
| WATCHING | the wave has changed | CHANGED | `auto - turn after turn ...` |
| WATCHING | the wave is unknown, the board never settled | UNSURE | `an unknown result closes the wave - ...`, `auto stops - an HP bar that ended, ...` |
| WATCHING | the battle is over (`battle_over: true`), whatever the answer says about the wave, and also after a Stop | OVER, auto off; the rules of that battle are off the bar | E `the battle is over - one clear state ...`, `the end of the battle comes before the wave - ...`, `the end of a battle with the real service - ...`; T `each result of a move in auto - ...` |
| PLANNING | the refusal `battle_over`: the text of the last move was read beside this plan | OVER, no plan | E `a plan that the service refuses because the battle is over - ...` |
| STEPPING | the step `same` (Yes after Plan, Auto, Rules or Use of the pane "Board", or the tap on Auto) is refused with `battle_over`: the service knows the end, and its answer was lost (review 157, M1) | OVER; no plan, no panel, auto off | E `still this wave after the end of a battle - ...` |
| PLANNING | the refusal `hp_bar_ended` or `wave_unsure` | UNSURE: only a wave step opens the way, and nobody knows which one | R `a plan that is refused with a code that the app does not know - ...` |
| OVER | Wave | ASKING "New battle: wave N+1?"; Yes: STEPPING, then IDLE in preview with the line `plain` and one time what was cleared; No, Stop: OVER | E `a new battle starts with no rule - ...` |
| OVER | Plan, Go, Re-plan, Auto, Enemy read, a Wave tap for this wave | nothing: the tap is dropped | E `the battle is over - one clear state ...` |
| CHANGED, OVER | Rules, with a list | RULES for the next wave (`ahead`), with no mark. Nothing is sent | E `Strategy after the end of a battle and after a wave change - ...` |
| RULES, `ahead` | Use | STEPPING (`next`, `preview`, no flags), then SENDING (the set), then IDLE | the same test |
| RULES, `ahead` | Back | CHANGED or OVER, as before; nothing was sent | the same test |
| STEPPING after Use | refused; no answer; Stop (the step is not cut) | CHANGED or OVER as before; OFF; IDLE in the next wave, plain. In each case no set is sent | E `Use in the panel for the next wave - ...` |
| UNSURE | Rules, with a list | ASKING "Still wave N? Yes opens the strategy" with `look`; nothing is sent | E `Strategy while nobody knows the wave - ...` |
| ASKING | Yes after Rules | STEPPING (`same`, `preview`), then RULES with the rules of the wave. A result that is still owed is judged first: CHANGED, UNSURE or OVER, and no step | the same test; E `Strategy while a result is still owed - ...` |
| ASKING | No or Stop after Rules | UNSURE; nothing is sent | E `Strategy while nobody knows the wave - ...` |
| STEPPING after Rules | no answer, or Stop | UNSURE, no panel; the mode of the service is not known | the same test |
| WATCHING | the same wave, but an enemy must be read | IDLE with `look` and `read` | `the end of a battle, an enemy that must be read ...`, `the question is for this wave - ...` |
| WATCHING | Stop | after the judgement: IDLE, UNSURE or CHANGED. "No rule" is gone | `Stop while the finger moves ...`, `Stop in each busy phase`, `Stop takes the word about the enemy away - ...` |
| WATCHING | any fault, or no judgement in 45 s | UNSURE; the result is still owed | `a lost result - ...`, `a board that is never judged ends the watch`, `a time-out at each call` |
| WATCHING | `plan_gone`: the service has judged the move, and that answer was lost | UNSURE; nothing is owed any more, and only the user can say which wave it is | `an unknown result closes the wave - ...` |
| IDLE, UNSURE, CHANGED, OVER, READY | Wave | ASKING. A Wave tap that names an icon is dropped in each phase | `auto - ...`, `the arena - ...`, `a tap at the wrong time is dropped and changes nothing` |
| IDLE, READY | Enemy read | ASKING with `look`; nothing is sent | `the PC cannot name the enemy icon - ...`, `Back and Stop answer nothing - ...` |
| ASKING | Yes after Enemy read | STEPPING (`same`, `preview`; the arena: with a new picture), then IDLE. No plan and no auto follows | `the PC cannot name the enemy icon - ...`, `the PC offers the rule ...`, `the arena - the read goes with a new picture, ...`, L |
| ASKING | No or Stop after Enemy read | No: READY with the open plan, or IDLE. Stop: IDLE. `read` stays | `Back and Stop answer nothing - ...` |
| ASKING | Yes after Wave | STEPPING, IDLE in preview | `auto - ...`, `the arena - ...` |
| ASKING | Yes after Plan or Auto | STEPPING (`same` with the mode), then PLANNING | `auto - ...`, `auto stops - the service refuses the next plan, ...` |
| ASKING | the same from UNSURE | the same; the step has no flags and no icon | `an unknown result - the step after Yes does not carry the icon ...`, `each result of a move in auto - ...` |
| ASKING | No | READY with the open plan, or IDLE, UNSURE, CHANGED as before | `No goes back, and nothing is sent`, `an unknown result closes the wave - ...` |
| ASKING | Stop | no plan; IDLE, UNSURE or CHANGED as before. "No rule" is gone | the same two tests, `Stop takes the word about the enemy away - ...` |
| ASKING | Yes, a result is still owed | WATCHING first (a new picture, no new touch), then the step | `a lost result - the user looks ...`, `a lost result - no wave step before the judgement` |
| ASKING | the same, and the late judgement does not say `same` | after Plan or Auto: no step, CHANGED, UNSURE, OVER or IDLE. After Wave: "still this wave" is refused when the wave has changed | `a lost result - what the late judgement closes stays closed`, `a lost result - no wave step before the judgement` |
| ASKING | the same, and the late result gets `plan_gone` or no answer | UNSURE, no step: the user must answer again | `an unknown result closes the wave - ...`, `a lost result - no wave step before the judgement` |
| STEPPING | no answer to the step to the next wave | OFF: the number of the wave is not known | `a wave step without an answer` |
| STEPPING | no answer to the step `same`, or Stop after Plan or Auto | IDLE, UNSURE as before; the mode of the service is not known, so the next Plan asks again | `a wave step without an answer`, `a Stop cuts the wave step of Auto and of Plan - ...`, `an unknown result - the step after Yes ...` |
| STEPPING | Enemy read: refused, no answer, or Stop | IDLE, `read` stays. Without an answer the mode of the service is not known, the app takes the read of the arena as done, and after "Use rule" nobody knows which rules count (`unknown`, with a list) | `the read that gets lost or refused - ...`, `the arena - a read whose answer is lost ...` |
| STEPPING | Enemy read: the answer has other rules than those that were sent | OFF | `the read that gets lost or refused - ...` |
| STEPPING | the step to the next wave is done | IDLE; the answer about the enemy and its rules are gone | `the PC cannot name the enemy icon - ...`, `the PC offers the rule ...` |
| STEPPING | any step is done | the app has the word that this step said, and no other: the service forgets the rest | `auto stops - the service refuses the next plan, ...`, `a new session has no word about the enemy - ...` |
| STEPPING | auto without `may_continue: true` | IDLE, auto off. "No rule" is gone, whatever the code of the stop is | `auto needs the word of the service in every answer`, `auto - a plan or a wave step that stops auto takes the word ...` |
| each busy phase | a Stop that the machine took, and no call saw it before the next rest (the step to the next wave is not cut by Stop; an answer came before the look at Stop) | the rest that follows, with its own text and code. "No rule" is gone (`dropped`), as after each Stop | `a Stop that no call of the worker saw is a Stop all the same - ...` |
| STEPPING | refused or not valid | IDLE, UNSURE or CHANGED, as before | `a wave step without an answer`, `a session that the service does not know any more` |
| any | the service does not know the session | OFF | `a session that the service does not know any more` |
| any | an exception or an Error in the app | IDLE, UNSURE, CHANGED or OFF with a text; the worker lives | `an Error in a call does not end the worker, ...`, `an overlay that cannot hide its path ...` |
| any | an interrupt of the worker thread | as End | `an Error in a call does not end the worker, and an interrupt closes it` |
| any, `folded` | a fault outside of a handler (an interrupt of the worker while it waits for a tap) | the view of the fault, with `folded`: the handle stays, and only Unfold and End count. Then CLOSED, as after each interrupt | `a fault of the app while the bar is folded - ...` |
| any but CLOSED | End | CLOSED after `session/stop` | `End in every phase closes the session and touches nothing more` |
| OFF | Start, with a service that has the list of options | STARTING: `health`, `options`, then `session/start`; IDLE with `listed` and the line of the rules | R `the list is asked at each session start, before the session - ...` |
| STARTING | the answer is not one of the bridge, or the start does not say which rules count | OFF; no session | the same test |
| STARTING | the list is one that the app cannot show | IDLE `list_unshown` with `look`; not `listed` | R `a list that the app cannot show - ...` |
| IDLE, READY | Rules, with a list | RULES; the marks are the rules of the service. From READY the path leaves the screen and the plan waits | R `the panel - ...`, `Use sends the whole set one time, ...` |
| each phase | Rules, without a list; Rules in each busy phase, in ASKING, RULES and OFF | nothing: the tap is dropped | R `a service without the list - ...`, `Rules counts in each phase of a session at rest - ...` |
| IDLE | Rules, after `options_changed` | SENDING (the list again), then RULES with the new list | R `a refusal of Use changes nothing - ...` |
| IDLE | Rules, and the rules are not known | SENDING (`session/rules` without rules), then RULES with the rules of the answer; no answer: IDLE, still not known | R `a lost answer of Use - ...` |
| IDLE | Plan or Auto, and the rules are not known | SENDING (the same question), then IDLE with the rules of the answer. No plan, no step and no auto follows | the same test |
| RULES | Mark, Clear | RULES with the new marks; nothing is sent | R `the panel - ...` |
| RULES | Count (the key for less or for more of a row with a number), for the number beside the one of now | RULES with this number and a mark on its row; nothing is sent | N `a tap on less or more names its number - ...`, `for the whole battle - ...` |
| RULES | Count for another number, for a row without one, outside of the range, or beside a mark that forbids the row; Count in each other phase | nothing: the tap is dropped | N the same test; O `the marks of a number - ...` |
| RULES | each other tap but Use, Back and End; a Mark that the list does not have or forbids; a Use for another set | nothing: the tap is dropped | the same test; R `rules_check - ...` |
| RULES | Back | READY with the same plan, or IDLE; nothing was sent | R `the panel - ...`, `Use sends the whole set one time, ...` |
| RULES | Use | SENDING; the plan is dropped before the call | R `Use sends the whole set one time, ...` |
| SENDING | the set is accepted | IDLE with the text of the app "Strategy set. Tap Plan or Auto", no plan, auto off, no code. "No rule" is gone (`dropped`), and no answer about the enemy is open. Only when the stop of the answer is `rules_changed`: its code and its text | R `an accepted set takes the word about the enemy away - ...`, `rules_check - ...`, `after an accepted set in auto-wave the bar has a text of the app - ...` |
| SENDING | no usable answer to a set | IDLE with `look` and `unknown`; nothing is sent again | R `a lost answer of Use - ...` |
| SENDING | refused, or not taken (400) | IDLE; `wave_step`: UNSURE. Nothing changed, and the rules stay known | R `a refusal of Use changes nothing - ...`, `the refusal wave_step of Use does not say that the wave changed - ...` |
| SENDING | an answer for another wave, mode or set | OFF (`other_session`) | R `a refusal of Use changes nothing - ...` |
| SENDING | Stop | the call is not cut; at the rest that follows "no rule" is gone, as after each Stop | R `a Stop does not cut the call of Use - ...` |
| PLANNING | auto: the refusal `rules_check` | IDLE with `look`, auto off, the rules `open`; Rules is alive | R `rules_check - ...` |
| PLANNING | a refusal with a code that the app does not know | IDLE with the text of the answer, auto off; no wave is closed | R `a plan that is refused with a code that the app does not know - ...` |
| PLANNING | preview: a plan with rules that are `open` | READY; the caution and the combos, then the line about a rule for one turn (work order 171), then "Check it: tap Strategy", then each other warning (with a chance of the path: the combos, the chance, "Check it: tap Strategy", the line about a rule for one turn; work order 179); when the service says that another battle has begun: "Another battle" in front of the caution, and "Check 2消" (the rules that it names) in the place of "Check it: tap Strategy"; the sentence of the service about them is not shown. Go stays free | R `a preview plan with rules that are to check - ...` |
