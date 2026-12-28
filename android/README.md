# Autospinner client (Android)

The phone client of the autospinner (issue #82): one settings screen, and an overlay above the game. The PC service is in `bridge/`.

| Folder in `app/src/main/kotlin/.../client/` | Content |
|---|---|
| `MainActivity.kt`, `OverlayService.kt` | the settings screen; the foreground service |
| `ui/` | the bar and the path, their texts, hide-capture-show, the rules around a move (`Moves.kt`), the start of the root helper |
| `session/` | the state machine (`STATES.md` has each state) |
| `net/` | the client of the PC service (`bridge/PROTOCOL.md`) |
| `root/` | the root helper: capture and touch (work order 124) |
| `test/` | the test screen of the root helper: two fixed lists into our own screen, no game and no PC (work order 129) |

## Toolchain

The build files pin these versions. Do not change one without a full build.

| Part | Version | Where it comes from |
|---|---|---|
| Gradle | 8.13 | the wrapper (`gradlew`), with a checksum |
| Android Gradle plugin | 8.7.3 | `build.gradle.kts` |
| Kotlin | 2.2.10 | `build.gradle.kts` |
| Compile SDK | 35 | SDK package `platforms;android-35` |
| Build tools | 34.0.0 | SDK package `build-tools;34.0.0` |
| Minimum and target SDK | 29 (Android 10, the one phone) | `app/build.gradle.kts` |
| JDK | 17 | `JAVA_HOME` |
| JUnit | 4.13.2 | unit tests only, not in the APK |

- The APK contains no library except the Kotlin standard library. The build removes the parts that the app does not use.
- Set `JAVA_HOME` to a JDK 17 and `ANDROID_HOME` to the Android SDK. Do not write these paths into a file of the repository.
- Do not use a `gradle` or a `java` from the PATH.

## Build

```
cd android
./gradlew assembleDebug
```

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (424 KB after a clean build of work order 132; a build that changes an old APK can leave unused space in it). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

**First build on a machine:** it needs the internet. Gradle downloads the plugins, the Kotlin compiler and JUnit to `.gradle/caches` in the user folder, and Gradle itself to `.gradle/wrapper/dists`. Run `./gradlew assembleDebug test` one time. After that, `--offline` works for both commands.

No Gradle process stays after a build (`org.gradle.daemon=false`), because it would hold files of a worktree. The cost is a start time of some seconds for each command.

## Tests

```
cd android
./gradlew --offline test
```

The tests are JVM tests in `app/src/test`. They need no phone and no emulator. The report is `app/build/reports/tests/testDebugUnitTest/index.html`.

The repository check does the tests and the APK in one step. Run it from the repository root for each change in `android/`:

```
node docs/shared-harness/harness-check.js --android
```

The fast tier, the full tier and the merge check do not start Gradle. The commander runs this step at each merge that touches `android/`.

**`PHONE` in `bridge/core.py` and `Words.TABLE` in the app change together: run `node docs/shared-harness/harness-check.js --android` after every change of either.**

**No instrumented test, and why (issue #109).** A test of the Android classes themselves needs a phone or an emulator in each run. The merge check has neither, the second machine has no emulator, and a check that a person must start is one that nobody starts. So the rules that guard a touch are in classes without Android, and the JVM tests run them. What is left in the Android classes is wiring. A test reads its source as text and names the line that changed: this is a tripwire, not a proof. The proof is the phone test below.

| Android class | The rule | Where the rule is, and its test | What only the phone shows |
|---|---|---|---|
| `Store` | NO TOUCH is on after a fresh install, "no Go" is off, and each switch comes back as it was | `Store` itself with a stand-in for the storage: `StoreTest`; `Form`: `FormTest` | |
| `Overlay` | which windows are there in each state, none but the watcher and the line at the top during a move, none on a picture, the shields | `Panes`: `PanesTest`, `BoardPanesTest` (each order of the calls); the whole app with these rules: `RulesPanelTest`, `BoardPaneTest`, `ResultPaneTest`, `ShieldTest`, `FingerOnBarTest`; the calls of `Overlay` to `Panes`: by text | that three frames are sufficient (part B, the flags), and the frames of the windows (`dumpsys input`) |
| `BarView`, `RulesView`, `NoGoKey`, `BoardView`, `HandleView` | a key counts only when it is alive and its half second is over; each finger on a window is told | `Presenter`, `Runes`, `KeyRest`, `Fingers`: `PresenterTest`, `BoardPresenterTest`, `MovesTest`; the calls of the views: by text | that a tap reaches its key, and that a text fits |
| `RulesView` | a tap and a drag, where each key is, the signs for "more", nothing for the game | `PanelHand`, `PanelLines`, `PanelSigns`: `PanelHandTest`; the whole app with a real finger: `ScrollPanelTest`; the lines of the view: by text | how the list feels under a finger, that Android gives a second finger to the panel, the picture |
| `PathView`, `BoardView` | what is drawn where | `Lane`, `PadPlace`: `PresenterTest`, `PadDrawingTest` | the picture |
| `OverlayService` | one worker, one `Fingers` for the windows and the moves, the flag of the overlay | `Client`, `Moves`: `ClientTest`, `MovesTest`; the lines of the service: `OverlayServiceTest`, by text | the start and the end |
| `MainActivity` | no overlay beside the test screen, NO TOUCH goes into the overlay | `Ways`: `TrialTest`; the lines of the screen: `ScreensTest`, `RulesTest`, by text | the page |
| `TestActivity` | two lists, one question for each play, only as the whole screen in front | `Guard`, `Gate`, `Desk`, `Whole`, `Trial`: `TrialTest`, `WholeTest`, `ListsTest`; the lines of the screen: `RulesTest`, by text | part B |

`LiveServiceTest` skips in these runs. It plays four short sessions against the real service on 127.0.0.1, with made-up pictures. Its header tells how to start it.

## The root helper

`app/src/main/kotlin/.../root/`. The helper captures the screen and plays the touch. It is a class in our APK, and it runs as its own process with root:

```
su -c "CLASSPATH='<our APK>' exec app_process / dev.autospinner.client.root.Helper"
```

`RootHelper.start(applicationInfo.sourceDir)` does this one time, at Start, and blocks until the user has answered the question for root (30 s). `RootHelper` is the `FrameSource` and the `TouchPlayer` of the session. `close()` stops the helper.

- **Never call `start`, `capture`, `device`, `play` or `close` on the main thread.** Each one waits for the helper. `close` waits behind a touch (6 s at most) or a capture (8 s at most) that is under way.
- **One helper at a time.** `start` refuses while another helper of this process is in use. Call `close` first. A helper that is gone does not block the next start.

| No root, or a problem | What happens |
|---|---|
| `su` is missing, root is denied, no answer, the helper is not user 0 | `start` throws `NoHelper` with a text for the user. Nothing runs |
| The helper is a child of the app, or in a control group of the app (`where`) | `start` throws `NoHelper` ("No safe root helper: ..."), and the helper is ended. A force stop of the app would end such a helper in the middle of a touch |
| The helper ends, is silent, or gives a broken answer | each later capture fails and each later play is "not sent", with the text "The root helper is gone (...). Tap Start" of `RootHelper`. That class starts nothing again by itself. The app does (`ui/Helpers.kt`): before the next picture it starts a new helper. No screen has a key Start at that moment, so the bar and the test screen show the text with "Tap again: the app starts a new helper" at its end (work order 150): tap Plan or Auto again, or the list again |
| The app ends, and the helper is not ended with it | the input of the helper ends. A touch that has started runs to its UP (the list is 4.85 s at most, the helper cuts at 5 s), then the helper ends |
| The helper is ended by force in the middle of a touch | **no UP: see "Named risk"** |

It talks only over its input and its output: no port, no file. One line for each command:

| Command | Answer |
|---|---|
| (the start) | `autospinner-helper 2 uid 0` |
| `where` | `where PARENT GROUPS`: the parent process ID of the helper and the lines of its `/proc/self/cgroup`, with `;` between them |
| `check` | `state AWAKE GAME DISPLAY`, for example `state true true 1080x2340`: the three questions of `drag.py` before a capture |
| `capture LIMIT_MS` | `frame recorder AWAKE GAME DISPLAY`, then a head of 16 bytes (time stamp in ns: 8, counter: 4, size: 4, big-endian), then the picture. Or `none WHY` |
| `play DOWN_BEFORE_MS LEFT TOP RIGHT BOTTOM EVENTS` | `sent TIMES`, `late TIMES` (the whole list went in, with its UP, but not on time), `not WHY` (nothing was injected) or `fault WHY` |
| `quit` | the helper ends |

`EVENTS` is `0 d X Y,8 m X Y,...,MS u`. A line without its line feed did not arrive and is not done. Each number is a whole number in the digits 0 to 9: a sign, or a number that is too large, makes the command wrong.

`TIMES` is `DOWN_MS UP_MS PLANNED_MS REAL_US LATEST_US SHORTEST_US LONGEST_US MOVE_GAP_US`, measured by the helper on its steady clock: the time of the DOWN and the UP, the time of the UP in the list, the real time from before the DOWN to after the UP, the largest time that one event went in after its planned time, the shortest and the longest time between two events, and the shortest time before a MOVE. The shortest time between two events is in practice the time before the UP (each list has its UP at the time of its last MOVE), so the time before a MOVE has its own number (work order 137). `RootHelper.lastTiming` has them after each touch. The app writes them to its log for each move in the game: `move: helper: planned ... ms, real ... ms, largest lateness ... ms, smallest gap before a MOVE ... ms, gaps ... to ... ms, DOWN to UP ... ms` (see "Log for measurements").

**Capture.** The helper runs the program of `drag.py` with the same options (`screenrecord --size 540x1170 --output-format=raw-frames --time-limit 1 -`), takes the first 1,895,400 bytes and ends the recorder. A test compares the command with the text of `drag.py`. This is the only way to a picture, and only it gives the label `recorder`.

- The shell line of `drag.py` ends only when the recorder writes its next frame. On a still screen this can take seconds or forever, although the picture is already there. The helper does not wait for this end.
- The raw output has no time stamp. The stamp is the time directly before the start of the recorder, on `elapsedRealtimeNanos`. The recorder makes its virtual display after that, so the picture is never older than the stamp says.
- Each capture starts a new recorder and gets a new number. The app refuses a number or a stamp that is not new.
- No complete frame in 1.5 s: "no frame", no picture, no touch.

**Touch.** The helper gets the complete list first. The helper process is the last check before Android, and it checks by itself:

| Rule | Number | Where it comes from |
|---|---|---|
| The area in the command must be the board of this APK | 90 1330 990 2050 (`RootHelper.BOARD`) | Each other area is refused. The points are compared with the constant, not with the command |
| The screen, read by the helper from the display service at each play | 1080x2340 (`RootHelper.SCREEN`) | On another size, or turned, or when the size cannot be read: nothing is injected |
| One DOWN first, then moves, one UP last; the time does not go back | | the design |
| The longest list | 4,850 ms | What the service allows for a move of 5 s (`route_limit.limit_ms`: the move time less 150 ms; `bridge/core.py`, `result`: `took <= limit_ms`) |
| The shortest pause before a MOVE | 8 ms | The profile fast-hold. A shorter pause is not proven on the game. With the longest list this gives 608 events at most |
| The longest pause | 500 ms | The longest pause of a profile is a rest of 400 ms |

**The timing.** Each event has a deadline: the time of the DOWN plus its time in the list, on the steady clock (`elapsedRealtimeNanos`). The helper sleeps to 3 ms before the deadline and then waits busy. A late wake does not move the later deadlines, so the delays do not add up. After a late event the next events are never closer than half of their pause in the list: no burst.

| Result | When |
|---|---|
| `sent` | The whole list went in. No event was more than 8 ms late, the real time is not more than 8 ms above the list, and not above 4,850 ms |
| `late` (in the app: `Played.Uncertain` with a text that starts with `late:`) | The whole list went in, with its UP, but one of the three limits was passed. The state machine reports `uncertain`: the service stops auto, and the user must look at the game |
| `fault` (`Played.Uncertain`) | UP at the last point, in the middle of the list: a gap of more than 1 s, a touch that is not complete after 5,000 ms (the game has ended the move), or an event that Android does not take |

The UP is in a `finally` block.

### Named risk: the helper is ended by force in the middle of a touch

**No code in the helper can send the UP when the helper process is ended by force.** Android then keeps the finger down. `drag.py` knows this state (`StuckPointer`): all input can be blocked, and one emulator needed a new start.

- **How it can happen.** `am force-stop`, "clear all" of MIUI and `adb install -r` end every process in the control group of the app, with a signal that no process can catch (SIGKILL). A helper that is a child of the app is in this group. Also: a SIGKILL for the helper alone, the low-memory daemon of Android, and a crash of the Android runtime in the helper.
- **What is proven.** When only the pipe closes (the app process ends, the helper is outside its group), the list runs to its UP and the helper ends: JVM test, and `e3.py app` on the emulator. On the Android 10 emulator, a child of an app is in the group of the app (`cpuacct:/uid_N/pid_M`), `RootHelper.start` refuses such a helper, and a force stop ends a child of the app in less than 0.5 s (`e3.py group`).
- **What is not proven.** That the `su` of the phone (Magisk) starts the helper outside the group of the app. That a force stop on the phone leaves the helper alive until its UP. No test here ended a helper by force in the middle of an injected touch.
- **What the code does.** At the start the helper says its parent and its control groups (`where`). `RootHelper.start` refuses a helper that is a child of the app, that is in a group with the user ID of the app, or that cannot say where it is. This check does not make the phone steps 1.5 and 3.5 unnecessary.
- **What the code does not do, and why.** A signal handler: SIGKILL cannot be caught, and Android gives Java code no signal handlers. A second process that watches the helper and sends the UP: it helps only when it is outside the group, and then the helper is outside too; it would cover the end of the helper alone. It is not built: this needs a decision. To leave the group by itself, a root process can write its process ID into `cgroup.procs` of the root group (the Magisk daemon does this for itself, from the builder's memory of its source). This is not built: the Android 10 image here has no root, so it cannot be tested.

### The first phone test of the helper

The owner is present. The commander does these steps, not a builder. Captures first; then injected touches into a HARMLESS screen (our own app in front: one screen, nothing that a touch can change); the game is not in front in steps 0 to 3. Every adb line names the serial of the phone. **Stop at the first line that is not as written. A game move is permitted only after steps 1.5 and 3.5 have passed.** `recorder/` and `e3.py` are never used on the phone.

**0. Before**
1. Install `app-debug.apk` only. `pm list packages | grep autospinner` shows `dev.autospinner.client` and nothing else.
2. `sha256sum /data/local/tmp/maatouch` (read-only): it starts with `4ea8590cd0349ce9`. If not, test E3 compared another tool: stop.
3. The owner switches on "Pointer location" in the developer options (it shows the trail and `P: 0 / 1`).

**1. Start, no capture, no touch**
1. Start the helper one time. One question of Magisk. First line `autospinner-helper 2 uid 0`. Write down the time to this line.
2. Deny one time: the text "No root: denied ...", no `app_process` of ours in `ps -A`.
3. `check` 5 times with the game in front (`state true true 1080x2340`) and 1 time on the home screen (`state true false ...`). Write down each time.
4. End the input while idle: after 1 s `ps -A -o PID,PPID,USER,ARGS | grep -E 'autospinner|screenrecord'` shows nothing.
5. **Step 1.5 (read-only): where the helper runs.** With the helper alive: `ps -A -o PID,PPID,USER,ARGS | grep autospinner`, then `cat /proc/HELPER_PID/cgroup` and `cat /proc/APP_PID/cgroup`. The parent of the helper must not be the app (with Magisk: the Magisk daemon). No line of the helper may have the `uid_N` of the app. The app must log the same (`RootHelper.place`). If the helper is a child of the app or in its group: STOP, no `play` at all. The app must have refused this helper by itself ("No safe root helper"): if it did not, report it.

**2. Captures only**
1. A still screen (home), `capture 1500`, 10 times: each answer is a frame of 1,895,400 bytes or `none ...` inside 1.5 s plus the questions. After each: no `screenrecord` in `ps -A`.
2. The owner opens a battle board at rest (free stage, no input from a tool). 10 captures: the time with the questions and the time of `check` alone; counters 1 to 10; stamps that rise. After each, one frame with `drag.py --capture-ref`: the board rows must be equal pixel for pixel.
3. 10 pairs of captures 0.3 s apart on the battle board: count the pairs with equal bytes (a screen on which nothing moved: the service takes the second one by its newer time stamp, work order 176).
4. Screen off, and another app in front: the state in the answer says so.
5. 30 captures in a row: no `screenrecord` left, no display with the name `ScreenRecorder` in `dumpsys SurfaceFlinger`, the game still runs.

**3. Injected touches into the harmless screen (the game is NOT in front). Hands off the screen, except in 3.6 and 3.7**
On the phone, the tool for these steps is the test screen of the app. Do them as part B of "The first phone test of the app" says: its text replaces the text of 3.2 to 3.7 here (two fixed lists in place of the golden lists; in step 3.5 the trail is not the proof).
1. `dumpsys input`: no touched display, no touching pointer.
2. The shortest golden list (`gods-night/b/m41`, 12 events, 80 ms), DOWN limit now plus 1,000 ms: `sent`; the trail is on the planned line; `P: 0 / 1`; `dumpsys input` as in 3.1. Write down the time from the write of `play` to `DOWN_MS`.
3. The same list with a DOWN limit in the past: `not too late for the DOWN`, no trail.
4. **Timing.** 5 golden lists, with the longest (`gods-night/b/m132`, 524 events, 4,176 ms). For each list write down `TIMES`: the planned time, the real time, the latest event, the shortest and the longest gap. Add the real times and the planned times of the 5 lists. **Stop rule: one answer that is not `sent`, or a sum of the real times that is more than 5 x 8 ms above the sum of the planned times: no game move before a builder has seen the numbers.** On the emulator the helper needed about 2 ms more than the list for a whole touch, not for each event (median of 24 lists; 21 lists were inside 2.7 ms, the largest was 9.7 ms on a PC that was 33 % busy).
5. **Step 3.5: the force stop.** The longest list again; after 1 s `am force-stop dev.autospinner.client`. The trail must go on to its end; `P: 0 / 1`; `dumpsys input` shows no touching pointer; no helper in `ps -A` after 7 s. If a pointer stays down: STOP, send nothing more, start the phone again (the rule of `drag.py`), and no game move with this helper.
6. The longest list again; the owner puts one finger on the screen during the drag and lifts it. After it: `dumpsys input` shows no touching pointer, and a real tap works. Write down the answer of the helper (expected `sent`, although the drag was cut: so "hands off" stays a rule, and the picture of the board is the judge).
7. The same with the finger down BEFORE the DOWN.

Only after all of this: the first preview move in the game, with a short route, `dumpsys input` after it, and the real time against the list time.

### Test E3: the emulator

`recorder/` is a test app: a screen that writes down each touch event. **Never install it on the phone.** `recorder/e3.py` refuses a serial that is not `emulator-N`.

```
./gradlew --offline assembleDebug
python android/recorder/e3.py touch   --serial emulator-5570 --maatouch FILE    the installed touch tool against the helper
python android/recorder/e3.py capture --serial emulator-5570                    the picture against the shell line of drag.py
python android/recorder/e3.py app     --serial emulator-5570                    RootHelper itself, and the end of the app process (a closed pipe)
python android/recorder/e3.py group   --serial emulator-5570                    a helper that is a child of an app: refused, and what a force stop does to a child
```

- Android 10 image, 1080x2340. Start it with `-gpu swiftshader_indirect`: with `-gpu host` the graphics driver of the PC ended the emulator two times during captures.
- **A phone and an emulator at one time:** the adb server then has two devices, and each `adb` line without `-s SERIAL` fails with `more than one device/emulator`, also in a tool of another pane. So each adb line has `-s`, here and in each tool. Do not start an emulator while a phone session runs, and end yours with its own command: `adb -s emulator-N emu kill`.
- Run one test at a time. A busy PC makes single events late, and the helper then says `late` for a list: the table of `touch` has the planned time, the time of the helper and the time of the tool for each list.
- `--out DIR` keeps the events of each list. `android/build/` is deleted with the worktree: keep the output of a run that a report names.

## Install on the phone

The commander does this step, not a builder. Set `SERIAL` to the identified phone.

```
adb -s "$SERIAL" install -r android/app/build/outputs/apk/debug/app-debug.apk
adb -s "$SERIAL" shell am start -n dev.autospinner.client/.MainActivity
```

- MIUI can ask on the phone for permission to install over USB.
- An APK from another computer has another debug key. Android then refuses the update. Uninstall the app first: this also deletes its settings.
- To remove the app: `adb -s "$SERIAL" uninstall dev.autospinner.client`.

The app has three permissions: `INTERNET` (the PC service), `SYSTEM_ALERT_WINDOW` (the overlay) and `FOREGROUND_SERVICE` (Android keeps the overlay alive).

## First run

1. On the PC, start the service (`bridge/README.md`). It shows the address, the port and where the token is.
2. On the phone, open **Autospinner**. The keys and the boxes are at the top, the fields below them. Type the PC address, the port and the token. Type the team ID and the stage if you have them.
3. Tap **Test connection**. The yellow line at the top must say "Connected: the PC service answers".
4. Tap **Ask for root**, and allow it in Magisk for all time. The screen must say "Root: given".
5. Tap **Overlay permission**, switch it on for Autospinner, and go back. The screen must say "Overlay permission: given".
6. Leave **NO TOUCH** and **Enemy read** on for the first tests (below). Tap **Start overlay**. The bar comes at the bottom edge of the screen at once, above the settings screen, and says `NO TOUCH | W1 · plain | Tap Strategy to set your spin strategy` when the PC and the root helper are ready.
7. Tap **Fold** (the key at the right end of the status line) ONE time. The bar goes away, and only a small handle stays, at the top edge of the screen ("The fold" below). Open the game and go to the battle: on the screens of the table in "The fold" no key of the game is covered.
8. On the board, tap the handle **Autospinner** at the top edge. The bar is back below the board and says what it said before.

To end: open Autospinner (the notification opens it too) and tap **Close overlay**. A move that has started still runs to its end. The settings screen and the test screen keep the display on while they are in front (a flag of their window; the app has no wake lock). Above the game the app changes nothing: the game keeps the display on there.

The two screens of the app are "not resizeable": Android 10 does not put them into a split screen or a free-form window (emulator). **Do not open the app as a floating window of MIUI.** What MIUI does with such an app is not proven on the phone.

### NO TOUCH

The box **NO TOUCH** on the settings screen is on after a fresh install. With it the app does each step of a turn except the touch: plan, path, ticket, new picture and the check of the PC. Then it tells the PC `not_sent`, and the bar says "Nothing was played: the switch on the settings screen is on". The root helper is never asked to play. Auto stops after its first turn for the same reason.

- The status line of the bar begins with "NO TOUCH" while the switch is on. **While it is off, the keys Go and Auto have the word LIVE below their name** (and Plan too, while "no Go" is on: below). The box stays as you left it, also on the next day: look at these keys after each Start overlay.
- The switch belongs to the overlay that runs. To change it: Close overlay, change the box, Start overlay.
- Switch it off only for a move that somebody watches.

The box **Enemy read** below it is another switch: see "Enemy read ON or OFF".

**MIUI [not tested]:** if the bar goes away or does not come, look at three settings of the app: "Display pop-up windows while running in the background" on, battery saver "No restrictions", and the lock on the app in the list of recent apps.

### Which addresses the app accepts, and why

The connection is plain HTTP, because the PC service has no certificate. The token and the pictures are not encrypted. So the app refuses each address that is not in one of these ranges, and it takes no names:

| Range | What it is |
|---|---|
| 10.x.x.x, 172.16.x.x to 172.31.x.x, 192.168.x.x | private networks |
| 100.64.x.x to 100.127.x.x | the range that a private VPN such as Tailscale uses. Phone companies use the same range for mobile data: there it is NOT private. Use such an address only while the VPN is on |
| 127.x.x.x | the phone itself, for `adb reverse` |

On a Wi-Fi with devices that you do not trust, use the VPN: other devices can read plain HTTP. The manifest permits plain HTTP for the whole app, because Android has no rule for address ranges. The app has only this one connection.

The settings are in the private storage of the app, and no backup takes them. The app never logs the token or the address.

"Private" is true against other apps. It is not true against a computer with adb access to this phone: the only build is a debug build, so `adb shell run-as dev.autospinner.client` can read the settings with the token, and the phone has root. Keep USB debugging for computers that you trust.

## The overlay

| Key | What it does |
|---|---|
| Plan (Start without a session) | a picture, then the path of the PC on the board. With "no Go" on: one move for each tap (see "no Go" below) |
| Go | checks a new picture, then plays this path one time. After the move the next plan comes by itself |
| Re-plan | another path for the same board |
| Auto | plays turn after turn in this wave, without Go. It stops at each doubt |
| Next wave | asks "Wave N?" one time |
| Stop | ends what is under way. It cannot stop a move that has started. It also takes your "no rule" about the enemy away (see "Enemy read"). While the app rests, the key is alive only while your "no rule" counts: one tap takes it away, and nothing else happens |
| Strategy | the seventh key (its name was "Rules"). It opens the panel of your spin strategy: the rules of this wave, or of the next one after a wave change and after the end of a battle. Only with a PC service that has the list of rules; else the place is empty. **Alive each time that the app rests in a session**, also when Plan and Auto are grey. It never starts a plan or a move. See "Strategy" below |
| Enemy read | the eighth place, only while the PC asks about the enemy; at each other time the place has the key Board, or it is empty. It opens one question. See "Enemy read" below. With the box Enemy read off it comes in the arena only |
| Board | the eighth place while "Enemy read" is not there, and always while the panel of the strategy is open (Strategy, then Board). Only with a PC service that takes the runes of the owner. Alive at rest when the PC has read a board of this wave. It opens the pane in which you say what a rune is. See "Board" below |
| Fold | at the right end of the status line. It folds the bar to its handle, so that you reach the keys of the game below the bar. Alive only while the app rests without a path and without a question. (With "no Go" on also from your tap on Plan until the finger moves: there it is a Stop, and the next tap folds.) It also takes your "no rule" about the enemy away, as Stop does. See "The fold" below |

- **The row has eight places of 135 pixels** (it had seven of 154): Plan, Go, Re-plan, Auto, Next wave, Stop, Strategy, Enemy read or Board. Each key has its place in each view. The key Fast / Full is gone from the bar: the search speed is the box "Fast search" of the settings screen, and it belongs to the overlay that runs (Close overlay, change the box, Start overlay).
- **Brown bar: look at the game before the next tap.** "Still wave N?" comes only when the app does not know it. After a touch that is not sure the bar names the reason in one word: `touched` (the app saw a real finger), `late` (the whole path was played, but not on time), `fault`.
- **The bar is gone: the finger moves. Do not touch the screen at all until the bar is back.** A real touch during a move makes Android cancel the move (seen on the emulator). The app then counts the move as not sure, if it saw the touch (below).
- The path has a green S (start) and a yellow E (end). Cells that the PC refuses have a red frame. The path takes no touches.
- A key takes no tap in the first half second after it came alive or changed its name, so a second tap on the same place does not answer a key that you did not read. (Stop is free of this rule, but for the half second after Back: Back has the same place, and a double tap on it does not drop your path.) Go waits one second and a half in front of the path that comes after Use of the pane "Board" or after Yes, and so does Auto in front of the question "Another enemy?". Stop always counts. At rest this means: a tap on Stop that you aimed at a running auto, and that lands just after auto stopped by itself, still counts when you had said "no rule". It takes that "no rule" away, and nothing else happens. The bar then keeps the reason of the stop: "Enemy read is gone: read the enemy again. The picture was too old. Tap Plan or Auto again."
- The app never taps a key of the game and never closes a dialog.
- **The texts of the bar are those of the PC.** Each refusal, each stop of auto and each "Looking again" comes with a short text in the answer of the PC, and the bar shows that text. The app has texts of its own only for what it decides itself (`[too_late]`, `[not_sent]`, a lost connection) and for a PC that sends none. **"Capturing again." is never on a bar that rests:** some texts of the PC end with these words, and at rest nothing captures by itself. The bar then says the key in their place: "Tap Go again." while a path waits, "Tap Plan or Auto again." without a path. One exception more: when the PC only cannot name the enemy icon, the bar says "The PC cannot name the enemy icon. ..." and not the text of the PC ("The enemy has a rule ..."), because the key of the app says "No rule". And while only Next wave is alive after a wave change, the bar puts "The wave has changed." in front of a text of the PC that names another reason (the PC names only the first one, for example "The phone is not sure of the last touch.").
- **"The battle is over. New battle: tap Strategy or Next wave."** After a move the PC saw a screen without a battle: VICTORY, a black screen, a result page, a reward screen. No key that plans or plays is alive then. While the PC looks, the bar says "No board is on the screen. Is the battle over? Looking again."; it can take up to 30 seconds after the move when the PC cannot read a word on the screen. See "A new battle" below.
- **"... Looking again." in auto, or after a tap on Plan with "no Go" on: do nothing.** A spark, a heart or a hit effect can hide an enemy HP bar for a moment, or the PC was too slow with one picture. The PC then asks for another picture of the same screen, and the app takes it by itself: a new permission, a new picture, a new check, at most 5 pictures for one path. The finger moves only after the GO for the newest picture. When no GO comes, auto stops with the text of the last refusal, as before. With "no Go" on the path then waits for Go. After a Go nothing is taken by itself: the path waits for another Go.
- **"First live use (NAME): look at the path before Go"** in front of a plan: the board is of a kind that no live wave has proven (sticky runes, shocked runes, a spark of a locked rune over the rune beside it, runes that clear in twos, runes that you set). Look at each cell of the path, then tap Go or play by hand. Auto never plays such a board: it stops with "A rare kind of board. Look at the path and tap Go yourself.", or, for a rule of your own, "Auto does not play with 轉化 yet. Tap Plan, look at the path, then tap Go." (the same for 2消). Tap Plan (this goes back to preview). Seven kinds have their live proof and are ordinary boards now, in Auto too: runes with the no-entry sign, a GO or END mark on a glass rune, locked runes, the L, T and + shapes, and the green grid.

### The line at the top: what the path clears

`首消: 木4 火3 | 之後: 暗3 心2+5` (work order 172). 首消 is the first batch, 之後 is everything that clears after it. "2+5" are two groups of one rune type, one of 2 runes and one of 5. A dash: nothing clears there. A long line is broken into two at the `|`.

- **It comes with the path, stays while the finger moves and after it,** until the next plan, a step of the wave, Stop, Fold, the end of the battle or Close overlay. In Auto it comes with the check of each plan. A path that leaves without a move takes its line with it.
- The PC counts these groups again with code that is not its search. **Runes that fall from above are not in it:** nobody knows them before the move. Under the green grid only the first batch clears, so 之後 has a dash.
- It has no line with a PC service from before this order, or when the two counts of the PC differ (the log of the PC says why). The path is then as good as always.
- It stands in the ornament at the top of the battle screen (rows 16 to 163), above the chest and the coins, and it takes no touch: a tap there goes to the game. A stage of a player ("關卡編號") has a QR sign and its number in this ornament (rows 128 to 178): a line of two rows covers the sign and a part of the number. Outside of a battle it would cover the header of the game, so **fold the bar before you leave the board**: the fold takes the line away.
- It blinks at each picture, as the bar does: no picture for the PC has it.

### The fold

The bar takes each touch from row 2145 to the bottom edge. Outside a battle the game has keys there on almost each screen: the row 隊伍 to 召喚, the row of 心動之約 with 古神遺跡, 確定 of 戰鬥準備. So fold the bar before you leave the board, and unfold it on the next board.

- **Fold** is the key at the right end of the status line. It is alive only while the app rests without a path and without a question (the first key says Start or Plan, or only Next wave is alive). It is grey while the app works: **auto and a move are never folded. Tap Stop first, then Fold.** With a path on the board: Stop first. With a question on the bar: answer it first.
- **Folded, the app does nothing:** no plan, no picture, no call to the PC, nothing for the root helper. No key exists but the handle. Close overlay on the settings screen works as always.
- **Tap Fold ONE time, and give it half a second.** The bar is gone from the picture at once, but its window stays for half a second as a shield of its place: it shows nothing, no key of it counts, and each tap there is for nobody. So a second tap on the place of Fold ("did my tap count?") does not reach the game. Under that place the game has 召喚 (the city, 心動之約, 召喚師自設關卡), the row of a slot, a corner of 確定 (戰鬥準備: it enters the battle) and a card of 選擇戰友. After the half second the whole place belongs to the game: a tap there is a tap on the key of the game, also a slow second tap. The handle does the same after the tap on it: it stays for half a second, takes no tap, and then it goes.
- **Where a fold needs no care at all:** on the settings screen of the app, on the board of a battle (under the place of Fold is decoration), in the editor and in the window of a slot (nothing of the game is under the bar). On each other screen of the table below the rule of the one tap counts.
- **The handle** is a dark strip with a magenta square and the word Autospinner: 240 x 40 pixels at the top edge of the screen, from column 170 to 410. Its window has exactly this size (`dumpsys input`: `autospinner handle`, frame `[170,0][410,40]`). A tap on it never reaches the game, and a tap beside it always does. It is thin on purpose: only the top 55 rows are free of keys on each screen (the table below). Put the finger on the upper edge of the glass.
- **Outside a full-screen app Android has its status bar at this place.** On the settings screen and on the home screen the handle is behind the icons of the status bar, and a tap there is for the status bar: the bar does not come back (emulator, Android 10). In the game, which is a full screen, the handle is free.
- **A tap on the handle brings the bar back** with the text, the colour and the keys that it had. It starts nothing. No key takes a tap in the first half second after that, and the handle takes none in its first half second on the screen. The handle itself stays for half a second more, as a shield of its place (it takes no tap), beside the bar that is back.
- **A fold takes your "no rule" about the enemy away,** as each Stop: you do something in the game that the app does not see. The bar that comes back then says "Enemy read is gone: read the enemy again." in front of its text.
- **After a battle you do not need a new session** (work order 157; before, you had to close and start the overlay). See "A new battle". The number of the wave goes on. Close overlay and Start overlay is still a way to a clean start.

Where the handle is on each recorded screen of the walk to the free stage and of its battle (the captures of 2026-12-25; "key" = something of the game that takes a tap; the test `PanesTest` has the numbers):

| Screen | Under the bar (rows 2145 to 2340) | Under the handle (columns 170 to 410, rows 0 to 40) | The nearest key to the handle |
|---|---|---|---|
| the title ("tap the screen to enter") | a part of the one key that is the whole screen | the same: a tap beside the handle enters the game | - |
| the city; 古神遺跡; 活動 | 隊伍, 背包, BATTLE, 商店, 召喚 | the frame above the name of the player | the name of the player, 15 rows below |
| 心動之約 (邂逅地點) | 古神遺跡, 任務, 精靈觀測, 活動技能, 召喚 | the top of the picture row | the key ?, 435 columns to the right |
| 召喚師自設關卡; 創作者頁 | 隊伍, BATTLE, 召喚; the row of a slot | the frame above the name of the player | the name of the player, 26 rows below |
| the window of a slot (開始編輯, 取消) | nothing | the dimmed frame | 開始編輯, in the middle of the screen |
| the editor (進入預覽) | nothing | the frame | 進入預覽, 200 rows below |
| 戰鬥準備 | 確定, the three items, the flag | the frame above the name of the player | the name of the player, 26 rows below |
| 選擇戰友 | a row of cards | the frame above the title | the round Back key, 15 columns to the left |
| the battle (free stage) | 重置技能 | the frame | 離開預覽, 222 rows below |

Not in the table, because the walk of 2026-12-25 does not have them: the arena, a stage that costs stamina, the backpack, a story dialog, the windows of the daily login. The builder looked at the top strip (columns 120 to 460, rows 0 to 90) of 1,042 older captures of 8 folders with such screens on one sheet: 99 distinct strips, and no key in rows 0 to 40 by eye (a notice window has its text from row 67, the card filter of the backpack has its slots from row 57). This look is no proof for those screens. **If a screen has a key under the handle: Close overlay for that screen, and tell the commander the name of the screen.**

**The capture never shows the panel of the rules.** No picture is taken while the panel is open: the app takes none in that state, each picture removes the window of the panel first (also in the half second after Back or Use, when the window is still there and shows nothing), and the panel has its own magenta square at its left edge (rows 1204 to 1227): a picture that shows it is thrown away ("the panel of the rules is still on it"). For a move the panel is removed with each other window. A window that Android cannot remove gives no picture and no move. **The pane "Board" follows the same rules and has the same square.** It has no veil, so a picture of it would look like a board: the PC looks for the square too.

**The capture never shows the bar.** Before each picture the bar and the path draw nothing. The app waits until Android says that this frame went to the display, and then for two more frames. After the picture it looks for the small magenta square of the bar: if it is there, the picture is thrown away. So the bar blinks at each picture. **The handle has the same square at its own place, and a picture that shows it is thrown away in the same way** ("the handle of the bar is still on it"). While the bar is folded no picture is taken at all: the state machine asks for none, and the windows refuse one. This is also why the shield of the bar (the half second after Fold) is never on a picture: it exists only while the bar is folded. The shield of the handle (the half second after the tap on it) is removed before a picture, whatever its time says, and it keeps its magenta square until then.

**During a move ONE window of the app is on the screen: the line at the top, by the word of the owner (issue #165, 2026-12-27).** Before, there was none. A window of another app above the game, also one that draws nothing, makes Android mark each touch of the game as "partly covered" (0x2); the touch of the PC tools has no such mark. The owner knew this and chose the line: a finger of his own has the same mark while the bar is on the screen, and the game took a move by hand with it (issue #118). **So each touch of the app has this mark when the plan has a line.** Each other window leaves as before: the app removes the bar and the path before the helper plays, waits three frames of the display, and puts the bar back after the UP. With any other window that is still there no move follows. Android has no call that says when its input system has forgotten a window. On the emulator (Android 10) the mark was still there in 9 of 24 moves with no or one frame of wait, and in 0 of 72 moves with three frames. The phone is not measured. No move begins from a folded bar: the state machine takes no tap but the one on the handle then. If a move were asked for all the same, the handle would leave the screen with the other windows, and the move would be refused (`not_sent`). A shield leaves for a move as each other window: the app removes the bar, the path and the handle, in each state, before the helper plays.

**Real fingers and a move.** The bar sees each touch on itself, and the handle of a folded bar does the same: the watcher stays while the bar is folded, and a tap on the handle counts as a touch of the screen (no move in the half second after it). **A finger that is down on the bar is known to the app until it lifts,** through each change of what the bar shows (Planning, Checking, Watching, "... Looking again."): a thumb that rests on the bar, or a Stop that is pressed and held, stops the next move. The app forgets such a finger at one moment only: when Android has removed that window from the screen (for a move, at the end of a shield, at Close overlay), because the end of that touch never comes then. **A finger that was on the panel Strategy or on the pane "Board" when it closed counts as down until your next touch** ("A finger was on the panel when it closed: no move. Lift it, then tap again"): it can still be on the glass above the board. The bar and the handle are counted apart. Android also tells a window each touch that begins somewhere else on the screen: one event for each new touch, with the device that made it, without the place and without the end. **This is so for each touch while the overlay is on, also in other apps.** The app keeps a count and the time of the last touch, in memory, and sends nothing of it. **Close the overlay when you do not play.** The bar asks for these events, and a third window does the same while the bar is away: the *watcher*, 1 x 1 pixel, in the first column outside the right edge of the screen. It draws nothing, takes no touch, and covers no part of the game (`dumpsys input` shows its frame `[1080,0][1081,1]`). The touch of the root helper comes from device 0, which no touch screen has. So during a move the app expects one touch of device 0, and each other touch is a real finger. The log has one line for each move: `move: the app saw no real finger and 1 DOWN of the helper`. With `0 DOWN of the helper` the line ends with `BLIND`: on such a phone the watcher does not work, and only the user can keep "hands off".

A finger that was on the game before the move began and stays there makes no new event: the app does not see it.

| What the app saw | What it does |
|---|---|
| a finger on the bar when the move comes (also the tap on Go or Stop that is not lifted yet) | waits for the UP and then 0.5 s, 1 s in all at most. Stop still counts in this time. A finger that stays: no move, the PC hears `not_sent` |
| a touch of the bar or of the game less than 0.5 s before | waits until the 0.5 s are over. So the bar leaves for a move half a second after the tap on Go or Auto at the soonest: a second tap on the same place lands on the bar, and the half second begins again |
| a touch while the bar goes away | no move, `not_sent`: nobody would see that finger lift |
| a real touch between this look and the UP (also a second touch of device 0), and the helper says `sent` | the move counts as `uncertain`: the PC hears it, auto stops, the bar is brown with `(touch: touched)` |
| the helper says something else than `sent` | this answer counts: `not_sent`, or `uncertain` (a fault, or `late`) |

**Log for measurements:** `adb -s "$SERIAL" logcat -s autospinner`. It has each phase, the refusal codes, the times of each picture (`hide`, `stamp after`, `picture after`) and of each move (`move: waited ... for the fingers`, `the windows are away ... after MOVING`, `the app saw ...`, `sent, DOWN ... ms after MOVING, DOWN to UP ...`, and `helper: planned ... ms, real ... ms, largest lateness ... ms, smallest gap before a MOVE ... ms, gaps ... to ... ms, DOWN to UP ... ms`: the times that the root helper measured, in the words of the test screen), and the reason of the helper for a move that is not sent or not sure. A stop of auto after a move has its code in the line of its phase (`IDLE wave 1  no_damage`). It never has the token, the address or a text of the PC. logcat is a ring: start it into a file before the first move. One line of each game move is also kept in the private log file of the app, `files/test-screen.log` (the file of the test screen and of the settings screen, with its 2 MB rule): `TIME game: move: helper: planned ...`, the times that the helper measured. It is written after the UP; a write that fails is lost and changes nothing. Read it with `adb -s "$SERIAL" exec-out run-as dev.autospinner.client cat files/test-screen.log`. Each other line of the game is in logcat only.

### A new battle

1. The last move ends the battle. The bar says "The battle is over. New battle: tap Strategy or Next wave." The rules of that battle are off the bar: they do not count any more.
2. Tap **Fold**, leave the result screens, enter the next battle, tap the handle. The bar says the same as before.
3. With a strategy: **Strategy**, the values, **Use**. The panel is for the next wave and starts with no mark. Use also makes the step to that wave: you do not need Next wave. Without a strategy: **Next wave**, Yes.
4. After Next wave the bar says one time what is gone: `W2 · plain | New battle. Cleared: never: 木. Tap Strategy to set your spin strategy`. Then Plan or Auto.

- **If the battle is not over** (the PC was wrong), the way is the same: Strategy, or Next wave. You set the strategy again; nothing was played.
- **You ended the battle with your own hand, or with a skill:** the app did not see it, and the bar still has the strategy of the battle before. Tap Next wave before you do anything else. If you forget it and the enemy has another place or another picture, the PC sees that at the next Plan or Auto: the bar is brown with `strategy?`, a path comes with "Check it: tap Strategy", and Auto does not play. This does not see each new enemy (288 of 339 on recorded pictures), and it never sees the SAME stage again: its first enemy is the same one. A strategy that is right for each enemy (`total most` alone, a rule about the path only) is never to check: it stays until Next wave. With Enemy read off, Auto then asks one time: "Another enemy? ..." ("Enemy read ON or OFF" below).
- After GAME OVER the bar says "The battle is over" too when the PC sees it. The window that offers a revival is a question of the game: there the bar asks "Same enemy ... New enemy ...".

### Strategy: the rules of a wave

A rule tells the PC which path to look for: "no Fire rune clears in the first batch", "keep one shielded rune", "at least 6 combos in the first batch". The PC service has the list of the rules that the app can offer, and the app asks for it at each Start. The app has no rule of its own: each title and each choice of the panel is a text of the PC. **With a PC service that has no such list (each service before that order) the bar has no key Strategy, and everything is as before.** This is also so when the list has something that this app cannot show (a PC service that is newer than the app): the first line after Start overlay is brown and says "The PC has a list of rules that this app cannot show: there is no key Strategy".

- **The status line shows the rules that COUNT, as the PC has them,** after the wave number: `W2 · plain` (no rule), `W2 · never: 火 · shield: keep 1`. It never shows a choice that was not sent.
- **Strategy** opens the panel. It covers the team row and the board (rows 970 to 2144), and it takes each touch there: a finger beside a key touches the panel, never a portrait or a rune. The enemy stays free above it.
- **The rows scroll: drag them up or down. Wait until you see the rows. Then drag.** A drag that comes before the panel is there is for the game. (The list of 13 lines is on the screen whole. A longer one comes from the PC service. Below a yellow note, drag up for the last line.) A white sign at the left edge with an arrow and a number says how many lines are hidden above or below. The head, "no Go" and the keys of the bar stay. A quick drag lets the list run on; a touch stops it and marks nothing (also in the first quarter of a second after it has stopped).
  - A drag never marks a key, also when it begins on one. A tap never moves the list.
  - You can drag over the bar or over the enemy: the touch belongs to the panel until you lift all fingers. Use one finger.
  - **The yellow words in the head name every value that is marked**, also in a row that you do not see: `Marked: Shape alone, 1st batch: T, 2, 水`. `+2` at the end: two more rules are marked. They count only after Use; "counts now" is what the PC has.
  - The panel opens at the top each time.
- **Each rule is one row. Tap a value to mark it;** tap it again to take the mark away (half a second later at the soonest: a double tap is one tap). A row of numbers takes one value; in a row of colours each colour is its own switch. A grey value cannot go with a marked one (one colour cannot be "must clear" and "never"). The panel opens with the rules that count, marked. When the panel opens, no key takes a tap for half a second. After that you can tap quickly: "T, 2" gives T, 2. Only a key whose mark or number has just changed waits half a second again.
- **A row with groups of keys, for example the shape alone (L, T or +), the number (1, 2, 3) and the rune type.** Mark the shape first: the other keys are grey before that. The number begins with 1. The type can stay without a mark: then each type counts. A second tap on the shape takes the whole row away.
- The keys of the bar while the panel is open: **Use** (the place of Go) sends the marked set to the PC. **Clear** (the place of Re-plan) takes each mark away; the plain wave counts only after Use. **Back** (the place of Stop) leaves the panel, and nothing was sent. No tap on the panel closes it.
- **Use starts nothing.** The bar goes back to rest, shows the new line and says "Strategy set. Tap Plan or Auto" (after a Stop of your own in auto: "The rules of this wave were set. Tap Auto to go on."). Then tap Plan or Auto. Auto can still ask about the enemy then. **A path that waited for Go is gone after Use,** also when the set is the same: tap Plan. After Back the same path is there again.
- **Each wave starts with no rule. Only 2消 and 轉化 stay (below).** After Next wave the line says `plain`, and the bar says one time what was cleared and where to set a new strategy. A wave without a rule says the second part at its first view: "Tap Strategy to set your spin strategy".
- **2消 (the row "Clears in twos") counts for the whole battle, or for one turn.**
  - Mark the rune types and tap Use: a team skill. 2消 stays after Next wave until the battle ends. The bar says `2消: 水火`, or `2消 1st: 水火` with the key `1st only` (首消).
  - Mark `1 turn` too: the skill of a card, for one turn (一回合). The bar says `2消: 水火 (1 turn)`. After the move that is played it goes away by itself, and a 2消 of the battle that you had before comes back. The next path says so ("2消 (1 turn) is over."). Next wave ends it too.
  - Your team has 2消 already, and a card adds a type for one turn: leave the marks of the team, mark the new type and `1 turn`.
  - A path that you do not play, Re-plan and a Go that the PC refuses do not use the turn up. When the PC did not see if the move was played, 2消 stays, and the bar asks with the next path ("Was the last move played? 2消 (1 turn) still counts.").
  - **You played the turn with your own hand: the app does not always see it.** Then mark that row as it was before the card: only the types of your team, or none. Then Use. Do not take only `1 turn` away: then the type of the card counts for the whole battle.
  - You ended the battle with your own hand and began another one: `strategy?` on the bar and "Another battle. ... Check 2消" (or 轉化) ask you to look at it when the coin count of the stage has started again. The PC does not always see it (the arena and some bosses give no coins, or you played the first waves by hand too): look at the bar.
- **轉化 (the row "First runes turn") counts for the whole battle, or for one turn.** The first runes that the finger touches turn into the type of the start rune. The start rune does not count, and a rune that you touch two times counts two times. The PC chooses the start rune and the path.
  - The row has the keys `−`, the number, `+` and `1 turn`. It is off (dark) until you mark it. There is no keyboard.
  - `−` and `+` change the number by one, from 1 to 30, and mark the row. You can tap them quickly. A tap on the number marks the row, or takes the mark away. **A number without a mark counts nothing.** It stays there for the next time.
  - Tap Use: the bar says `轉化 5`. It stays after Next wave until the battle ends (a team skill).
  - Mark `1 turn` too: the skill of a card, for one turn. The bar says `轉化 5 (1 turn)`. After the move it goes away by itself, as 2消 does, and the next path says so.
  - Mark it only when the runes really turn in the game. If they do not, the path is made for another board.
  - The first moves with it are supervised: "First live use (turned_runes + 1 more): look at the path before Go". Auto does not play them. After each such move the log of the PC (`actions.log`, the line `turned runes`) says which number of turned runes the board fits. One line is no proof: three lines for your number and none for another one are.
  - **You played the turn with your own hand: the app does not always see it.** Then set this row as it was before the card: the number of your team, or no mark. Then Use. A tap on the number alone also takes the 轉化 of the team away.
  - The keys are grey while an L shape is marked: that rule goes alone.
- **After "The wave has changed" and after "The battle is over" the panel is for the NEXT wave.** Its head says so, no value is marked (only 2消 and 轉化 of the battle, when they stay), and a note names the rules that end there ("Cleared: never: 木."), so that you can mark them again. Use makes the step to that wave and then sets the rules: Strategy, the values, Use. After Back nothing has changed.
- **The bar is brown and asks for a look at the game ("Same enemy: tap Plan or Strategy. New enemy: tap Next wave."):** nobody knows if it is still the same wave. Strategy asks "Still wave N?" first. Yes opens the panel. A new enemy: No, then Next wave.
- **Use takes your "no rule" about the enemy away** ("Enemy read is gone: read the enemy again."): it was "no rule beside the rules of then". The next Auto asks again, and the question names the rules in the words of the PC: "... no rule for this wave beside never: 火".
- **`strategy?` on a brown bar: the rules are to check.** The enemy may be another one, or the same one with a new HP bar. Auto does not play: "The enemy may have changed. Tap Strategy, then Use, then Auto." Tap Strategy, look at each mark, change what is wrong, tap Use (with no change it says "they are still right"), then Auto. It also stands there after a Use without an answer (below). In preview the path comes with "Check it: tap Strategy" behind its combos (and behind "First live use ...", when the board has that), and you tap Go yourself.
- **"The PC did not answer to Use. Tap Strategy, then Use.":** nobody knows if the PC has your rules, because the request can still come there late. The app does not send it again, and nothing plays: no Plan, no Auto, also with "no Go". Tap Strategy: the app asks the PC which rules count, and the panel opens with them. Look at each mark, change what is wrong, tap Use. That is your newest word, and the PC takes no older one after it. Then Plan and Auto work again.
  - Plan and Auto only show the rules that the PC has at that moment, with `strategy?` in front of them.
  - Next wave makes the step, and the bar still says it: 2消 or 轉化 of a late request can count in the new wave. Tap Strategy, then Use there too.
  - "The PC did not answer to Use, and this app has no list of rules any more. Tap Start.": the session is over, because the key Strategy is gone. Tap Start.
  - When the bar says "... The same enemy: tap Plan, then Yes. A new enemy: tap Next wave." after that Use, the PC wants to hear about the wave first. Yes opens the strategy: tap Use one more time.
  - With a PC service from before 2026-12-28 the bar says "not known: tap Strategy". There Strategy, Plan or Auto asks the PC one time and shows its rules, and the next tap works.
- **A refusal:** the bar shows the text of the PC ("The PC does not take this rule: TITLE. The rules did not change.") and the rules that still count. After "The list of rules on the PC is new. Tap Strategy again." the next tap on Strategy gets the new list. **After a refusal that says the wave or the HP bar changed, the bar is brown and Plan, Auto and Strategy ask "Still wave N?"**: look at the game, then answer Yes, or tap Next wave.
- **A rule of the wave that the panel cannot show** (a rule from "Use rule" that the list does not have): the panel says "1 of the rules that count is not in this list: Use takes it away." The status line still names it, in the words of the PC.
- The panel has no key Save and no presets yet (a later order), and the choices of a session (team, search, HP floor) stay on the settings screen.
- **What a wrong rule does:** the move is right for the PC and wrong for the game. No rule of the panel changes a check before the touch. Read the enemy text before you choose.

### no Go: a tap on Plan is a move

You asked for it on 2026-12-27 (issue #166). The switch is in the panel **Strategy**, at the right end of its head: `no Go: OFF`. It is OFF until you switch it on.

- **One tap changes it.** Use is not necessary, and Back keeps it. The bar says "no Go is ON: Plan plays the path at once, one move for each tap". It stays until you change it: over waves, over battles, and after Close overlay and Start overlay. While it is on, each line of the bar begins with `no Go`, and the key Plan has the word LIVE.
- **Plan:** the PC makes the path, checks a new picture, and the finger moves at once. You do not see the path first; the line at the top says what it clears. Each check of a Go is there.
- **With the switch on, a tap on Plan has the same checks as Auto**, because nobody looks at the path: the HP bars and the picture of the enemy against the last move, the text on the screen after it, and the stops after a move. When a picture is not clear, the app looks again as Auto does: three more pictures for the path, and at most 5 before the finger moves ("... Looking again."). When that does not help, the path waits for Go. After a refused check only Go plays that path.
- **One tap is one move.** After the move the next path comes by itself and waits on the board. A tap on Plan plays it. (Go does the same.) Nothing moves before you tap.
- **Sometimes the path waits for Go all the same.** Plan is grey then, and the bar says why:
  - you set a rune (Board);
  - the kind of board or rule was never played live ("First live use ...", for example 2消);
  - the PC warns: maybe a new enemy ("The enemy HP bar is still full ...", "Another enemy? ..."), `strategy?`, the question about the enemy icon, the green grid that it does not see, a text of the screen after the last move. Look, then tap Go. A line that only tells you something (`水火 14/16`, `火 stays 93%`, "2消 (1 turn) is over.") does not stop the move.
- **With the box Enemy read on, each path waits until the question about the enemy icon is answered** (Enemy read, then No rule): in the recorded sessions 95 of 131 paths came with that question. With the box off (you read each enemy yourself) 17 of 27 recorded paths had nothing to look at.
- **Do not touch the game after your tap.** A finger on the game between the tap and the move ends it: "You touched the game: nothing was played." The path waits on the board, or you tap Plan again. Stop and Fold end it too. A second tap on Plan does nothing.
- After "Still wave N?" and Yes, after Re-plan and after Use the path waits: tap Plan or Go.
- With NO TOUCH nothing moves, as with Go. Auto does not change.
- The PC service must be from the same day as the app or newer. With an older one each path waits: "No Go needs a newer PC service: look at the path before Go".

### Board: you say what a rune is

The PC stops when it cannot read a rune: "A rune is not known. Look at the red cells. Tap Board to set it." With the pane "Board" you say what the rune is, and the PC plans with it. Your word counts for ONE plan of ONE picture, in preview only: you see the path and tap Go yourself. Auto never plays such a path.

**One unknown rune is three taps: Board, the type, Use.**

1. **Board** opens the pane over the team row and the board. The game stays visible: there is no veil. Each cell has a small disc in its upper left corner with the sign that the PC reads (水 火 木 光 暗 心), or a red `?`. A mark has its word at the lower edge of the cell. The first unknown rune is selected (the bright blue frame).
2. **Tap the type.** The rune gets a thick frame and a large sign. The selection goes to the next `?`. Tap a cell to select another one; you can also set a rune that the PC reads.
3. **Use** plans at once. The path comes with a ring on each of your runes, and the bar begins with "Your runes: 3,1 Heart. Look at the path before Go." Go has the place of Use, so it takes no tap for one second and a half after this path came: look at the path first.

- **Don't touch** (for the selected rune, when it has a colour): the path never starts on it, never passes it and never ends on it. The rune can still clear in a group. It has a cross.
- **Remove** takes your mark of the selected cell away. **Clear** takes each mark away; Clear, then Use, plans without your runes. **Back** leaves the pane, and nothing was sent.
- **A dashed frame is a proposal:** your runes of the last picture of the same board, or what the PC remembers from earlier words of yours. It counts only after Use. Look at each dashed rune before Use, and remove a wrong one. Your runes are proposed until a move, the next wave, or a picture with another board (also when the PC now reads another colour on a rune that it could not read before).
- "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand.": Board, Don't touch, Use (a skull, or brackets around the rune). "The PC cannot play a rune with this mark. Play this turn by hand.": each other mark (a frozen rune, for example). Don't touch does not help there. "Under the green grid the PC takes no rune that you set. Clear them, then tap Plan.": the green grid of 結界地型.
- "The picture is old. Tap Plan, then Board: your runes are kept.": the PC keeps a picture for 3 minutes. Plan, Board, Use.
- "The PC needed new pictures. Tap Board, then Use: your runes are kept.": the board has marks for which the PC wants five pictures. The runes of these pictures are on the pane now: look at them, then Use.
- "The PC answered for other runes. Tap Plan again.": no path is shown.
- The key Board is grey beside a path or after a Plan: the PC did not say how it reads this board (its reader for the pane has a fault). Plan, Go and Auto work as before. Tell the commander.
- While "Enemy read" has the eighth place, the key is one tap further: Strategy, then Board.
- The free place beside Remove is for the marks of a shape shield (拼圖盾), a later order. Nothing is there yet.
- **What a wrong word does:** the path is right for the runes that you said and wrong for the game. A move without damage is the usual cost. No word of yours changes a check of another rune, and the picture before the touch is compared with the picture of the plan as always.

### Enemy read: the PC does not know what the enemy wants

The PC reads the skill icon of the enemy. The examples of this reader come from the arena, so on a stage it can almost never name the icon (460 of 473 recorded planning pictures). Then Auto does not start. The bar says "The PC cannot name the enemy icon. Read the enemy text. Then tap Enemy read." (For an icon that the PC names: "The enemy has a rule that the settings do not cover. Read it. ...") In the arena, Plan does not start either before the user has read each new enemy.

1. In the game: hold the finger on the enemy, read its text, close the dialog.
2. Tap **Enemy read**. The bar is brown and has one question. The first key gives the answer that the question has in words. **Back** says nothing.
3. Tap the answer only when each word of it is true. It starts nothing: the bar says "Wave N. Enemy read: ...". Then tap Auto or Plan.

| The PC | The key | What the app tells the PC |
|---|---|---|
| cannot name the icon (`unknown`) | No rule | the user read the text, and it has no rule for this wave (`icon_read`) |
| names the icon and its rule | Use rule | the rule is one more rule of this wave. The question shows it in the words of the panel, for example `Combos, whole move: at least 5` (without the list of the rules: `--total-combos=5+`) |
| names an icon for which it always stops (a puzzle, sticky runes, a time cut and others) | there is no key, or Use rule when a second icon has a rule. That rule does not open Auto | nothing. The bar says "Auto does not play an enemy with this icon. Plan each turn, or play by hand." |
| names the icon and its rule, and the wave has other rune types in that row (for example "Never clear" and "Not in 1st batch" both have a mark) | there is no key | nothing. The bar says "Tap Strategy and mark the type.": mark the type of the icon beside the others, tap Use, then Auto. When its key is grey beside another mark, or the rule is a number of combos, the bar has the words of the PC: "The enemy icon has a rule that the settings do not have. Read it and set the rule." |
| sees a new enemy in the arena | No rule | the read of the arena, with a new picture. With the dialog open: "The read did not count" |

- **The enemy has a rule, and the key says "No rule": tap Back and play this wave by hand.** The app cannot type a rule or the name of an enemy.
- **"No rule" is for ONE enemy and for ONE of its HP bars.** The next bar of the same enemy can have another skill. The app drops your "no rule" at each sign that the enemy may be another one or has another bar. The bar then says **"Enemy read is gone: read the enemy again."** Read the enemy text again. The next Auto does not play: the PC asks again, and Enemy read is back.
  - It is gone after: **each tap on Stop**; a move after which the HP bar ended, or was full before and after; "The enemy may be another one"; "The enemy HP bar cannot be read"; each stop of auto after a move (also "The HP of the team is low": the PC names only the first reason of a stop, and a hard hit of the enemy can stand behind this one), and each stop of auto that comes with a plan or with the start of auto; a touch that is not sure; a brown "Still wave N?"; "The board changed"; a rune that the PC does not know, or another mark of an enemy skill; "No path meets the rules"; a skill that waits for your choice; a lost connection; Next wave.
  - It stays after a stop that says nothing about the enemy: "The picture was too old", "Too slow", "Nothing was played" (NO TOUCH), "The search took too long". It also stays when the PC first refused a live picture and then gave the GO for a later picture of the same path ("... Looking again."): the PC judged that picture from zero. The next tap on Auto then says the same "no rule" to the PC again, because the PC forgets it at each start of auto. The tap on Auto itself never makes a "no rule".
  - The list for each text of the PC, with the reason: `app/src/main/kotlin/dev/autospinner/client/session/STATES.md`.
- A rule that you took with **Use rule** stays until Next wave. It is one more rule for each path.
- **You played with your own hand (a move, or a skill): the app does not see it.** The enemy is another one now: tap Next wave before you do anything else. The same enemy has another HP bar now: your "no rule" must go. **Tap Stop before you play by hand: Stop takes it away** (the bar says "Enemy read is gone: read the enemy again."). This is one tap also while the app rests: the Stop key is alive there as long as your "no rule" counts, and the bar then says "Enemy read is gone: read the enemy again. Stopped". A grey Stop key at rest means that no "no rule" is stored: there is nothing to take away. If you play by hand without this tap, the answer for the old enemy or the old bar counts for the new one.
- You tapped a wrong answer: Close overlay, then Start overlay. The new session does not have it.
- The arena, after "No rule": the PC does not compare the icon any more, so the app does. When the PC names the icon, preview asks "does the path obey its rule?", and auto stops with `[icon_rule]` before the touch.

### Enemy read ON or OFF (work order 159)

The box **Enemy read** on the settings screen is on after a fresh install and after an update of the app. The PC then asks about the enemy icon, as the section above says. Switch it off when you read each enemy yourself and set the rules of the wave with the key **Strategy**.

- **With OFF the icon of the enemy stops nothing and asks nothing.** This is also so for an icon that the PC can name, and for an icon for which it always stops with ON (a shape, a time cut, sticky runes, shock and others). The app offers no "Use rule".
- **Auto plays each wave with the rules that the bar shows, and `plain` means no rule.** Each new wave starts with no rule, and with OFF nothing reminds you. Read the enemy, set the rules, then tap Auto.
- **An enemy that cuts your move time (an hourglass): set "Move time, at most" yourself.** With OFF nothing tells you about the hourglass, and no check sees that the game cut a move: Auto goes on with cut moves.
- **One question stays in Auto: "Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again."** It comes when you tap Auto, another enemy stands there, and you did not tap Next wave: you ended the battle with your own hand, or you went to another stage. Nothing moves before your answer. It comes one time for such an enemy, and only while the strategy has no rule about the enemy (`plain`, `total most`, a move time, `2消`); a rule about the enemy is "to check" then, as with ON. With Plan the PC does not ask: you see the path and tap Go yourself. The PC does not see it when you start the SAME stage again, because its first enemy is the same one.
- **The bar says the mode.** The first line after Start overlay is "Enemy read is OFF: you set the rules". After that each line has the short word `no ER` in front (behind NO TOUCH).
- **OFF changes nothing else.** The PC still stops after an HP bar that ended, after a picture that shows nothing sure and after a change of the wave. `strategy?` still comes after a sign that the enemy can be another one, and after the end of a battle Auto waits for the next wave. The question about shielded runes, the hold for a first live use and each check of the board are as with ON.
- **In the arena the PC still asks for the read of each new enemy.** That is a rule of the PC tools. The key Enemy read comes, and its question is the one of ON. After the read the icon stops nothing.
- **With ON and with OFF: Auto sees a move without damage only while the HP bar is full.** Below full it plays on, also when a shield takes all the damage (before work order 167 it stopped from 95 % on). The bar does not fall for two moves: tap Stop and read the enemy.
- The switch belongs to the overlay that runs. To change it: Close overlay, change the box, Start overlay.
- OFF needs a PC service with this switch (work order 159 or later). An older service ends the start: "This PC service has no switch Enemy read: ... [no_enemy_read]". With the box on, the app works with an older service as before.

## The first phone test of the app

The owner is present, on a free stage. The commander does these steps, not a builder. Every adb line names the serial of the phone. **Stop at the first line that is not as written.** Keep `adb -s "$SERIAL" logcat -s autospinner` open in one pane.

The root helper has its own steps ("The first phone test of the helper", work order 124), with the numbers 0.1 to 3.7. The app with NO TOUCH is the tool for the steps of that list that need a start or a capture. Its steps 3.1 to 3.7 (a touch into a harmless screen) come before any move in the game. The test screen of the app does them (part B).

**Part 0: before**
1. **Build a new APK from the commit of this session. Never install one that was there before.** Git does not know the APK, so an old one can stay in the folder for days (on 2026-12-24 the one there had no test screen).
   ```
   git log -1 --oneline && git status --short
   node docs/shared-harness/harness-check.js --android
   cd android && ./gradlew --offline clean assembleDebug && cd ..
   ls -l android/app/build/outputs/apk/debug/app-debug.apk
   ```
   `git status` prints nothing, the check passes, and the file has the time of now and more than 400 KB (work order 132 round 2: 426 KB). Else: stop.
2. Install `app-debug.apk` only (the repository check also builds `recorder-debug.apk`: never install it). `pm list packages | grep autospinner` shows `dev.autospinner.client` and nothing else.
3. `sha256sum /data/local/tmp/maatouch` (read-only): it starts with `4ea8590cd0349ce9`. If not: stop.
4. "Pointer location" in the developer options is OFF. It draws into the captures. Only part B has it on.
5. Start the PC service in its own pane. "PC off" in this list always means: end THIS process on the PC (Ctrl+C in its pane). Never switch off Wi-Fi on the phone, and never touch the phone to do it.
6. "First run" above, steps 1 to 5 (Start overlay and the fold come in part A, step 1.1). **NO TOUCH stays on.** Give root in Magisk for all time: else the question of Magisk comes again while the bar is above the game.

**Part A: with NO TOUCH on. Go and Auto are safe: the helper is never asked to play**

Step 1, no touch:
1. The overlay and the walk to the board, in this order (work order 150: the bar covers keys of the game on the way, so it is folded for the walk):
   1. On the settings screen tap Start overlay. The bar comes at the bottom edge at once. Wait until it says `NO TOUCH | W1 · plain | Tap Strategy to set your spin strategy`: the helper started with the real `su`. "No root: ..." or "No safe root helper: ...": stop.
   2. Tap **Fold** (the right end of the status line). The bar goes away. The handle is behind the icons of the status bar here, and a tap on it does nothing: unfold in the game.
   3. Open the game and walk to the stage. The handle Autospinner is at the top edge (columns 170 to 410). Each key of the game works, also 古神遺跡 and 確定 of 戰鬥準備. **A tap of the walk that does nothing, or a key of the app that reacts: STOP**, and write down the screen. One tap more, for the handle: on 選擇戰友 tap the round Back key of the game (its centre is 108,83; it ends 15 columns to the left of the handle). The game must go back to 戰鬥準備 [the effect of this key is not checked on the phone; it is the usual Back key of a list]. Then tap the helper slot again.
   4. On the board at rest, tap the handle. The bar is back below the board and says what it said before. Its keys count half a second later.
   - The way that was proven on the phone on 2026-12-25, if the fold does not work: Close overlay, walk to the board with no overlay, open Autospinner, Start overlay, go back to the game through the recent apps.
   - The Fold key is grey while the bar says "Starting ..." or "Connecting": wait for `W1 · plain`.
2. **Where the helper runs (read-only; step 1.5 of the helper).** `ps -A -o PID,PPID,USER,ARGS | grep -E 'autospinner|app_process'`, then `cat /proc/HELPER_PID/cgroup` and `cat /proc/APP_PID/cgroup`. The parent of the helper is not the app, and no line of the helper has the `uid_N` of the app. If not: STOP. No move in the game with this helper, and NO TOUCH stays on.
3. The bar: is it below the board, over decoration only? Does it stay for 5 minutes? Does a tap reach each key (the gesture area at the bottom edge)? Can the owner read a long text in the status line and hit the keys?
4. `dumpsys input | grep -A2 autospinner` (read-only): two windows, `autospinner bar` and `autospinner watcher`. The frame of the watcher is `[1080,0][1081,1]`. A watcher inside the screen: STOP (it would mark each touch as covered). While the bar is folded (do this one time on the walk, later than one second after the tap on Fold: in the first half second the bar is still in the list, as the shield of its place): two windows, `autospinner handle` with the frame `[170,0][410,40]` and the watcher, and no `autospinner bar`. A handle with another frame, or a bar beside it: STOP.
5. Tap Plan on 10 boards that stand still (Stop, then Plan again). From the log, for each: `hide`, `stamp after`, `picture after`. No text "the bar is still on it".
6. **The whole frame.** Take the frame that the PC saved for one of these plans, and one frame of `drag.py --capture-ref` of the same still screen with the overlay CLOSED. Compare all 1,170 rows, not only the board: rows 1072 to 1169 are the place of the bar, rows 620 to 1069 the place of the path, rows 8 to 81 the place of the line at the top (columns 30 to 509). Differences are permitted only where the game itself moves (the enemy rows). A difference in the rows of the bar or of the line: STOP.
7. One move BY HAND while the bar is on the screen. The game takes it as usual? (A real finger has the mark "partly covered" while the bar is there. The touch of the app has it too since work order 172, because the line at the top stays during a move.)
8. Lock the screen, and put another app in front: Plan says "The game is not in front, or the screen is off."
9. After about 30 pictures: `ps -A | grep screenrecord` shows nothing, and `dumpsys SurfaceFlinger | grep -i ScreenRecorder` shows nothing.
10. Close overlay: after 7 s `ps -A -o PID,PPID,USER,ARGS | grep -E 'autospinner|app_process|screenrecord'` shows only the app, and `dumpsys input | grep autospinner` shows no window of the overlay.

Step 2, preview only, 3 boards:
1. Plan: compare the path and the board by eye. Re-plan gives another path. Stop during a plan.
2. Go: nothing moves. The bar says "Nothing was played: the switch on the settings screen is on [not_sent]", and the log of the PC has `not_sent`. All steps before the touch were done: write down the times of the picture.
3. Auto, on an enemy without a skill: nothing moves. The bar says "The PC cannot name the enemy icon. Read the enemy text. Then tap Enemy read.", and the last key is Enemy read. "The enemy HP bar cannot be read. Auto has stopped.": tap Auto again.
4. Hold the finger on the enemy, read its text, close the dialog. Tap Enemy read: the bar is brown, and the keys are No rule and Back. Tap Back, then Enemy read again, then No rule: nothing moves, and the bar says `W1 · plain | Enemy read: no rule`.
5. Auto: one turn, "Nothing was played: ..." as in 2, and auto is off. Auto again: the PC does not ask about the enemy any more ("Nothing was played" says nothing about the enemy, so the app says your "no rule" again). "The enemy may be another one" or "The enemy HP bar cannot be read" (the PC did not read the HP bar in the same way on two pictures): the bar also says "Enemy read is gone: read the enemy again." Then: look at the enemy, Auto (the PC asks again), Enemy read, No rule, Auto.
6. Next wave with Yes, then Auto: the bar says "W2", and the PC asks about the enemy again.
7. Next wave with No.
- Stop when a path does not fit the board, when anything moves, or when auto starts a turn on a wave without your answer.

Step 3, the PC off, then Go:
1. Plan. When the path is there, end the PC service on the PC.
2. Go: nothing moves, and the bar says that the PC does not answer ("No connection to the PC (ticket) [no_connection]", or "The PC does not answer (ticket) [timeout]").
3. Start the service again on the PC. **The bar has no key Start yet:** the app still has its session, so the first key says Plan. Tap Plan one time. The new service does not know that session: the bar says "session: no such session (start one) [status_400]", and now the first key says Start.
4. Tap Start: `W1 · plain`. (Seen on the phone on 2026-12-25 in this order, with the line of that day, "Wave 1".)

Step 4, the fold (work order 150; NO TOUCH is on, so nothing can move):
1. On the board at rest tap Fold. The bar goes away, and the handle is at the top edge. Tap the place where Plan was (76,2278): the app does nothing (no bar, no new line in the log of the PC, no line `PLANNING` in logcat).
2. `dumpsys input | grep -A2 autospinner`: the handle with the frame `[170,0][410,40]`, the watcher, no bar. That a tap beside the handle reaches the game was shown on the walk (step 1.1.3, the Back key of 選擇戰友).
3. One frame from the PC with the handle on the screen: `drag.py --capture-ref FILE.raw` (read-only for the game). Look at it: the magenta square of the handle is at columns 89 to 100, rows 4 to 15 of the frame (540 x 1,170). The four points that the app reads there (92,7 98,7 92,13 98,13) are magenta: a picture of the app with the handle on it would be thrown away. Keep the file: it is the first recorded picture of the handle.
4. Tap beside the handle, at about 500,20 and at 100,20: nothing of the app reacts. Tap the handle: the bar is back, with the text that it had, and the handle stays for half a second beside it. Tap the handle's place again at once: nothing (the handle takes that tap and does nothing with it). One second later the handle is gone.
5. Plan, 5 times (Stop, then Plan). The log has no "the handle of the bar is still on it" and no "the bar is still on it".
6. Auto (or Plan) and, while the bar says "Planning", look at Fold: it is grey, and a tap on it does nothing.
7. With "no rule" stored (step 2.4): Fold, then the handle. The bar says "Enemy read is gone: read the enemy again." in front of its text, and Stop is grey.
8. **A double tap on Fold must not reach the game** (review 150; on the walk of step 1.1, on 戰鬥準備 of the free stage, before 確定): tap the handle, wait until the bar is back for one second, then tap Fold TWO times fast (two taps in less than half a second, on the same place). The bar goes, and the game stays on 戰鬥準備: it does NOT enter the battle, and no window of the game opens. If the game enters the battle: the shield did not work. Write it down and STOP the fold steps (it is the battle of the walk, on the free stage: nothing is spent). Do the same one time in the city (the place of Fold is 召喚 there): the summon screen must not open.
- The rule "a finger that stays on the bar: no move" (review 150) has NO step in this list. With NO TOUCH on the app asks for no move, and in part C a test of it would put a finger on the screen at the moment at which a move can start. It is proven on the JVM only (`FingerOnBarTest`). In part C keep the hand off the bar. If the bar says "A finger is on the bar, or the screen was touched a moment ago: no move [not_sent]", this rule stopped the move: lift the finger and tap Go again.

Step 5, Enemy read OFF (work order 159; NO TOUCH is on, so nothing can move):
1. Close overlay. Switch the box Enemy read off, Start overlay. The first line at rest: `NO TOUCH | no ER | W1 · plain | Enemy read is OFF: you set the rules. Tap Strategy to set your spin strategy`. The box is grey while the overlay runs.
2. On a stage board at rest: Plan. The path comes. The last place of the row has the key Board (with a PC service that takes your runes; else it is empty) and never says Enemy read. The line begins with "NO TOUCH | no ER |" and has no word about the icon.
3. Auto: one turn with no question about the enemy, then "Nothing was played: the switch on the settings screen is on". The PC log has `session start ... enemy_read=off` and no `enemy_rule`; the `plan` line of `bridge.jsonl` still has `icon.label`.
4. Another battle that the PC did not see begin: Plan on this stage. Fold, leave the stage, enter ANOTHER stage, tap the handle. Do not tap Next wave. Auto: the bar is brown and says "Look at the game. Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.", and the PC log has no `ticket`. Tap Auto again at once: nothing happens, because the key waits one second and a half. After that time Auto again: one turn as in 3. No question, or a turn at the first tap: stop.
5. Close overlay, switch the box Enemy read on again, Start overlay, Auto on the same enemy: "The PC cannot name the enemy icon ..." as in step 2.3.

**Part B: the first touches of the helper, into the test screen of the app (work order 129). NO TOUCH stays on. The game is CLOSED**

The test screen is a harmless place for the helper steps 3.1 to 3.7: our own screen, with a pad that draws each touch and that no touch can change. It is a second way to a touch, so it is closed in these ways:

- **Only as the whole screen. Never open the app as a floating or split window; the test screen says `FULL SCREEN: yes` in its first line before any play.** The root helper touches places of the real display. In a floating window the test screen is a smaller picture at another place, and a list would go into whatever is at the real place (the game). `FULL SCREEN: NO: WHY` in red: STOP, nothing is played, write down the line.
- **How it opens.** Only the key "Test screen of the root helper (no game, no PC)" of the settings screen opens it. The key is grey while the overlay runs: Close overlay first. For some seconds after that the key opens nothing ("... wait some seconds until its last move is over"): the overlay still ends its last move and its root helper. "Start overlay" does nothing while the test screen is open: go Back first. The screen is not exported, and a start by another way ends at once. So no session, no plan and no GO exist while it is open. The key opens nothing when the settings screen is not the whole screen (a floating window, a split screen, the keyboard on the screen): the yellow line says why.
- **What it plays.** Two lists that are constants of the APK, inside the board rectangle of the helper (90 1330 990 2050). "Short L": 128 events, 1,008 ms, from cell 2,2 to the right to 3,2 and down to 3,3. "Long L": 548 events, 4,368 ms, along the top row and down the right column. Each pause is 8 ms, and the finger moves with the first event. No list comes from the PC: the screen has no network call and no token.
- **One question before each play.** Tap a list, read the question, tap "Yes, play it one time". Yes takes no tap in the first half second. A Yes does not wait: when the screen is paused after it (HOME, the root question, the screen off), that Yes does not count any more.
- **The guard, in code.** Directly before the helper gets the list, the app asks again: the overlay does not run, the test screen is resumed, its window has the focus (no dialog, no shade), Android names our app as the app in front, the window is the whole screen, and the pad covers the whole rectangle. Before that the root helper says that the screen is on, that the game is NOT in front and that the screen is 1080x2340. One "no": nothing is played, and the screen says why.
- **"The whole screen", in code.** Three looks. They are not three proofs: the place of the root view in (2) and the place of the tap in (3) come from the same window frame of Android, so they are two readings of ONE number. If Android gives the app a wrong frame, both are wrong together. (1) The manifest: both screens are "not resizeable". (2) At each look the guard reads Android again: not multi-window, not picture-in-picture; the real display is 1080x2340; the bounds of the window are 0,0 to 1080,2340 and its mode is `fullscreen`; the size and the density that the app gets are those of the display; the root view of the window is at 0,0 with 1080x2340 and is not scaled; the visible part of the window has the whole width and reaches to the system bars. (3) The touch itself: the tap on a list, the tap on Yes and the tap on the key of the settings screen must come at the place of the screen where the key is drawn in a whole screen (2 pixels at most beside it). In a window that is moved or shown smaller the finger is at another place of the screen: nothing is asked and nothing is played.
  Emulator, Android 10, with only the test screen marked "not resizeable": in a split screen and in a free-form window the test screen kept the layout of a whole screen and Android showed it as a smaller picture. It was resumed, it had the focus, and Android named the app as the app in front. Sign (2) said no (multi-window; the root view at 587,2404), and a tap on "Short L" at 410,1343 of the screen came as 856,2805 where the key is drawn at 269,401: no question. With both screens marked, Android 10 kept the task in the full screen.
  **NOT proven on the phone: what the floating window of MIUI reports.** If MIUI says the numbers of a whole screen for a smaller picture, only the tap is left, and the tap does not see a smaller picture whose corner is exactly at 0,0 of the screen. So the rule above stays a rule for the hands.
- **The way of the touch is the way of a real move:** the same code waits for the fingers, removes the windows, waits three frames, asks the helper and puts the bar back. The bar here has no key. It says "TEST". The watcher is there too.
- **NO TOUCH:** the test screen does not read the box and does not change it. Leave it on.

What the screen shows, and what it writes to its log:

| Line | Content |
|---|---|
| `touch DOWN 450,1690 device 0 flags 0x0 +0 ms` | one line for each touch event that the window of the screen gets, also for your own taps: the action, the place, the device number (the helper is device 0), the flags (0x2: a window covers a part of this one), the time from the DOWN |
| `touch of device 0: DOWN 1, MOVE 126, UP 1, CANCEL 0, 128 events in 1008 ms, flags 0x0 x128, all 128 events of the list SHORT, each at its place` | one line for each touch that ended: the counts, and if the places are those of a list |
| `FULL SCREEN: yes \| multi-window false, picture-in-picture false, display 1080x2340, app 1080x2208, density 2.75 of 2.75, decor 0,0 to 1080,2340, visible 0,66 to 1080,2208, scale 1.0x1.0, winConfig={ mBounds=Rect(0, 0 - 1080, 2340) ... mWindowingMode=fullscreen ...}` | what Android says about the window of the screen: one line when the screen opens and one for each change. The first part is the first line of the screen. `app` and `visible` depend on the system bars of the phone |
| `question: SHORT \| the tap was 0.0 px from the place of its key`, `yes: SHORT \| ...` | the two taps before a play, and how far each was from the place where its key is drawn. `tap: no proof: ...`: the tap did not count |
| `move: waited ...`, `the windows are away ...`, `the app saw ...` | the lines of a real move (see "Log for measurements") |
| `settings: the key of the test screen opened nothing: WHY \| overlay permission true, overlay runs false \| window: ... \| tap: ... \| multi-window ...` | from the settings screen: one line for each tap on its key that opened nothing. `window` has EVERY sign that says no, and `tap` has the distance in pixels also when another sign was the reason. The numbers of the window follow |
| `play SHORT: sent \| helper: planned 1008 ms, real 1008.6 ms, largest lateness 1.9 ms, gaps ..., DOWN to UP 1009 ms \| at the end: the test screen is still in front` | the answer of the helper with its times. Other answers: `uncertain (late)`, `uncertain (touched)`, `uncertain (fault)`, `nothing was played: WHY` |

The pad shows the trail: green dots for device 0, red dots for each other device, a yellow ring for flags that are not 0. The log is a file in the private storage of the app. Each line is written at once, so the lines before a force stop stay. To get it (the app can be stopped):

```
adb -s "$SERIAL" exec-out run-as dev.autospinner.client cat files/test-screen.log > test-screen.log
```

`adb -s "$SERIAL" logcat -s autospinner` has the same lines with `test:` in front (`settings:` for the settings screen), without the single events. A file above 2 MB becomes `test-screen.log.old` when the screen opens.

Step B0, before the first list:
1. **Close the game.** The owner swipes it out of the recent apps. `adb -s "$SERIAL" shell "dumpsys activity recents | grep -c com.madhead.tos.zh"` says 0, and `adb -s "$SERIAL" shell pidof com.madhead.tos.zh` prints nothing [both commands are not tested on the phone]. **Not 0, or a process ID: STOP.** Reason: the test screen cannot know that the game runs. After the force stop of step B7 Android shows the task below ours. With the game closed that is the launcher. With the game below, the rest of the list would be a move in the game without a plan and without a GO.
   **Nothing is above the screen:** no floating window, no split screen, no bubble of another app, no small video (picture-in-picture), no quick ball. The app cannot see a window of another app that is above its pad and takes no focus: a touch at that place goes to that window.
2. Close overlay. The owner switches ON "Pointer location" in the developer options. Open Autospinner from its icon, as the whole screen: **never as a floating or split window.** The key of the test screen is white. Tap it. "The test screen opens only from a settings screen that is the whole screen ...": close the keyboard or the floating window, and tap again. The second time: STOP, and write down the lines `settings: the key of the test screen opened nothing: ...` of the log.
3. **The first line of the screen says `FULL SCREEN: yes` in green. `FULL SCREEN: NO: ...` in red: STOP**, and write down the line `FULL SCREEN: NO ... | ...` of the log (it has each number that the phone reports). Below it the screen says "Ready: the root helper answers. Choose a list", and the bar below says TEST and has no key. "No root: ..." or "No safe root helper: ...": STOP.
4. The log has `helper: started. parent P, groups G`. P is not the process ID of the app, and G has no `uid_N` of the app (step A1.2, said by the app itself).
5. `dumpsys input | grep -E "autospinner (bar|watcher)"`: the bar at `[0,2145][1080,2340]`, the watcher at `[1080,0][1081,1]`. `dumpsys input | grep -A2 TouchStates`: no display is touched (helper step 3.1).

Step B1, your own finger, the bar is on the screen:
1. Tap the pad two times. Each tap makes red dots and two or more lines `touch ... device N flags F`.
2. Write down N, the device number of the touch screen. **N = 0: STOP.** The app cannot tell a finger from the helper then.
3. Write down F. Emulator: `0x2`, because the bar TEST covers a part of the screen. If F is `0x0` with the bar on the screen, this phone does not mark a window of the same app, and the flags of step B2 prove nothing about the game: write it down and go on.

Step B2, the short list (helper step 3.2). Hands off from the tap on Yes until the bar is back:
1. Tap "Short L", then Yes. The bar goes away, a green L comes on the blue line, the bar comes back.
2. The log: `touch of device 0: DOWN 1, MOVE 126, UP 1, CANCEL 0, 128 events ..., flags 0x0 x128, all 128 events of the list SHORT, each at its place`; `move: the app saw no real finger and 1 DOWN of the helper`; `play SHORT: sent | ...`.
3. Write down `the windows are away N ms after MOVING`, and the line `play SHORT`.
4. `dumpsys input | grep -A2 TouchStates`: no display is touched.
- **Flags of device 0 that are not `0x0`:** three frames are not sufficient on this phone: the touch of the app has the mark that the touch of the tools does not have. No danger. Tell the commander before part C.
- **`0 DOWN of the helper ... BLIND`:** the watcher does not work on this phone. Tell the commander before part C: no auto.
- **Places that are not the list, `uncertain (fault)`, or a touch that stays down: STOP.**
- **`FULL SCREEN: yes` in green, and `tap: no proof` or a distance that is not `0.0 px`: STOP, also in each later step of part B.** The app plays nothing at `tap: no proof`. Do not tap again: a finger that slides gives 0.0 px too, so this phone says "whole screen" for a window that is at another place. No other line shows that. Write down both lines (`FULL SCREEN: ...` and `tap: no proof: ...`, or `question: ...`) and tell the commander. No list and no game move before a builder has seen them.
- **`play SHORT: uncertain (late)` at this first list:** write the line down and play one more short list. The first list of a new helper can be late for no reason of the phone (emulator, review 124: 1 of 3).
- **`nothing was played: too late for the DOWN`:** the phone needed more than 0.3 s from the moment when the fingers were quiet to the DOWN (emulator: 46 to 64 ms in 9 plays). No danger: nothing was touched. Write down `the windows are away N ms after MOVING` and `waited N ms`, and tell the commander: the limit is a constant of the APK (`Trial.DOWN_WITHIN_MS`).
- Helper step 3.3 (a DOWN limit in the past) is not possible on this screen: its limit is always 0.3 s after the fingers were quiet. The refusal is proven on the JVM only.

Step B3, the times (helper step 3.4):
1. "Short L" five times, then "Long L" five times. A new question each time. Write down each line `play ...`.
2. **Stop rule: one answer that is not `sent`. Then no game move before a builder has seen the numbers.** `uncertain (late)` names the bound: one event more than 8 ms after its time in the list, or the real time more than 8 ms above the planned time.
3. Read two numbers of each line: `largest lateness`, and the SECOND number of `gaps A to B` (the longest gap). With a lateness of more than 8 ms the move counts as not sure, and auto stops. The first number of `gaps` means nothing here: it is the gap before the UP, which each list has at the time of its last MOVE (0.4 to 0.7 ms on the emulator), not the shortest gap before a MOVE.
4. **A pass here is a pass for a phone that does nothing else.** The game is closed in part B, so these numbers do not say how late the helper is beside the game. That comes only from the supervised moves of part C, and the app writes no times for a game move yet (issue: one line of times for each game move). Do not decide about auto from this step alone. Emulator (fine timer, PC about 45 % busy): 1.2 to 6.9 ms when the answer was `sent`; 4 of 12 short lists and 3 of 8 long lists were `late` (8.2 to 17.7 ms).

Step B4, a finger during a list (helper step 3.6):
1. "Long L", Yes. About 1 s after the bar went away, the owner puts one finger on the pad and lifts it.
2. Expected: the log has `touch of device 0: ... CANCEL 1 ... the first N of the 548 events of the list LONG, then another thing` (Android cancelled the touch of the helper), the lines of the finger with `flags 0x0` (the bar is away), `move: the app saw a real finger and 1 DOWN of the helper`, and `play LONG: uncertain (touched)` (or `uncertain (late)` when the helper itself was late).
3. After the bar is back: `dumpsys input | grep -A2 TouchStates` shows no touch, and a tap on the pad makes a red dot.
- **`play LONG: sent` and `the app saw no real finger`, although the finger was on the screen:** the app does not see a finger during a move on this phone. Tell the commander before part C: no auto.

Step B5, a finger before a list (helper step 3.7):
1. "Short L", Yes, and at once put a finger on the bar TEST and hold it for 2 s. Expected: no list, `play SHORT: nothing was played: A finger is on the bar, or the screen was touched a moment ago: no move`.
2. "Short L". Put one finger on the pad and hold it. With another finger tap Yes. Lift the first finger after the bar is back. The app cannot see a finger that rests (README, "Real fingers and a move"), so the list is played. Write down the lines `touch ...` of both devices and the line `play SHORT`. After it: no touch in `dumpsys input`, and a tap makes a red dot.

Step B6, the end of the pipe: go Back. After 7 s `ps -A -o PID,PPID,USER,ARGS | grep -E "autospinner|app_process"` shows only the app.

Step B7, the force stop in the middle of a list (helper step 3.5). **Do step B0.1 again first: the game is closed.**
1. Open the test screen. `adb -s "$SERIAL" shell "ps -A -o PID,PPID,USER,ARGS | grep root.Helper"`: write down the process ID of the helper, HELPER.
2. Make this line ready in a pane, with the number in the place of HELPER:
   ```
   adb -s "$SERIAL" shell "am force-stop dev.autospinner.client; sleep 0.5; ps -p HELPER; sleep 1.5; ps -p HELPER; dumpsys input | grep -A2 TouchStates; sleep 4; ps -p HELPER; dumpsys input | grep -A2 TouchStates"
   ```
3. The owner taps "Long L", then Yes, and says "now" when the bar goes away. Start the line at "now". `am` needs some tenths of a second to start, so the stop comes in the first half of the list.
4. Expected: the launcher is in front. The first two `ps` show the helper (it lives 0.5 s and 2 s after the stop). The first `dumpsys` can show a touch of device 0 that is down with no window (emulator: `0: down=true, split=true, deviceId=0`, `Windows: <none>`): the helper still plays, and no window gets it. The last `ps` shows no helper, and the last `dumpsys` says `TouchStates: <no displays touched>`. A tap of the owner on the launcher works.
5. Get the log: its last `touch MOVE` line before the stop has the time of the stop (`+N ms`). **The trail is not the proof in this step:** the window that was touched died with the app.
- **The helper is gone at the first `ps`:** Android ended it with the app, in the middle of a touch, without an UP. **STOP.** If the last `dumpsys` shows a touch that is down: send nothing more, start the phone again (the rule of `drag.py`), and no game move with this helper.

**Do not go on to part C before steps B3 and B7 have passed.** B1 to B5 have no effect outside our own screen. In B7 the rest of the list can reach the launcher: the list moves from its first event, so it is a slow swipe at most.

**Part C: moves in the game. "Pointer location" OFF. NO TOUCH off: Close overlay, switch the box off, Start overlay**

**Before the first picture of this part the owner switches "Pointer location" OFF again.** It can draw the line of the last touch on the screen, also into the capture [general Android knowledge, not tested on the phone]. The PC then reads other runes, or refuses the board. Make sure: move a finger over the board, then make one capture. It shows no line.

Look at the bar after Start overlay: the keys Go and Auto have the word LIVE below their name. Without this word NO TOUCH is still on.

Step 4, one move with Go, nobody touches the screen:
1. The app cannot ask for a short path. Use Re-plan until the path is short, or accept the first one.
2. Tap Go and take the hand away at once. The bar goes away: the finger moves. The bar comes back after the UP.
3. The log of this move: `move: waited N ms for the fingers` (N below 500), `the windows are away N ms after MOVING` (emulator: 36 to 90), `the app saw no real finger and 1 DOWN of the helper`, `sent, DOWN N ms after MOVING, DOWN to UP M ms`. With `0 DOWN of the helper ... BLIND` the watcher does not work on this phone: write it down and tell the commander before step 5.
4. During one long move (2 s or more), read-only: `dumpsys input | grep -c 'autospinner bar'` says 0, and `dumpsys input | grep -A2 'autospinner result'` has the frame `[60,16][1020,164]` and the flag NOT_TOUCHABLE. The line is readable at the top of the screen while the finger moves, and no other window of the app is there.
5. Compare the board after the release with the plan, and DOWN to UP with the time of the list. `dumpsys input` after the move: no finger is down.
6. A brown bar with `(touch: late)` in the first 5 moves: stop, and report the line `move: uncertain (late): ...` of the log.
7. The lost result: Plan, Go, and end the PC service on the PC directly after the GO line in its log. The bar is brown, and Plan or Auto asks "Still wave N?".
- Stop when the bar says nothing about the touch and the board is not the plan, with no finger on the screen; when a finger stays down; when the bar says `too_late` more than one time.

Step 4b, the switch "no Go" (work order 172), after step 4 is good:
1. Strategy, then `no Go: OFF` at the right end of the head of the panel. It says `no Go: ON`, and the bar begins with `no Go`. Each title and each key of the panel is readable, and no line of the list is gone. Back.
2. Plan, one tap. The finger moves without Go. The log has `NO GO` behind PLANNING, CHECKING and MOVING. After the move the next path is on the board, and nothing moves for 30 s.
3. Plan with a double tap: one move. If the bar says "You touched the game" then, this Android tells the watcher of the taps on the bar too: write it down and tell the commander (nothing moved, and one tap still works).
4. Plan, and touch a portrait while the bar says "Planning": no move, "You touched the game: nothing was played."
5. Plan, then Stop while the bar says "Planning": no move. Plan, then Fold: no move; the second tap on Fold folds.
6. Close overlay, Start overlay: `no Go` is still there. Switch it off again if you do not want it.
- Stop when anything moves without a tap on Plan, Go or Auto, or when one tap makes two moves.

Step 5, five moves with Go, then one wave with Auto:
1. Each board against its plan. Stop at the first difference.
2. Tap Stop only while the bar is on the screen. A tap on its place while it is away lands on the game and cancels the move.
3. **For Auto the HP bar of the enemy must be below full after the first move.** While it stays full, the PC cannot see that the move did damage. The base enemy of the free stage has 9,000,000,000,000,000,000 HP. Its bar stays at 100 %, and auto stops after each turn: "The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave." (13 of 13 recorded turns of this stage, replayed through the app and the PC service in work order 137). In the editor give it 10,000,000,000,000 HP, attack 1 and no skill (one move of team 1-29 did 0.24 to 3.1 x 10^12 on 2026-12-18). Then Close overlay and Start overlay. The weakest of these moves takes only 2.4 % of that bar, and since work order 167 that is enough. Each stop with that text also takes your "no rule" away (step 5).
4. Auto, Enemy read, No rule, Auto, as in steps A2.3 to A2.5. The first turn starts after the second Auto, never before it.
5. Auto plays turn after turn. It ends at the wave change, at the end of the battle and at each doubt. A stop with a text is no fault. **After each stop look at the enemy first.** Another enemy is on the screen: tap Next wave, not Auto. The same enemy: tap Auto again. When the bar says "Enemy read is gone: read the enemy again." (after each stop that has to do with the enemy, its HP bar or the move), read the enemy text again; Auto then does not play, the PC asks again: Enemy read, No rule, Auto. Expect some stops. When something hides an HP bar on the picture before the touch, the bar says "... Looking again." and the app takes another picture by itself; only when no GO comes after that does auto stop. The PC can also take the key 離開預覽 of this stage for a dialog: "the screen is no battle screen (dialog)".
6. After "Still wave N?" with Yes the PC asks about the enemy again. This is right.
- Stop when auto goes on after the wave has changed, or, with Enemy read ON, when it starts a wave without your answer about the enemy or plays a turn after "Enemy read is gone" without a new answer. (With OFF no such answer is asked on a stage.)

At the end of part C: Close overlay, and switch NO TOUCH on again. The box stays as you leave it, also after a restart of the phone.

## What stays out of the repository

`.gitignore` excludes build outputs, `local.properties`, key stores, APKs and IDE files. `docs/shared-harness/test_privacy.py` refuses them by name. It also refuses a key, a password or a tool path in a build file.
