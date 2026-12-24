# Autospinner client (Android)

The phone client of the autospinner (issue #82): one settings screen, and an overlay above the game. The PC service is in `bridge/`.

| Folder in `app/src/main/kotlin/.../client/` | Content |
|---|---|
| `MainActivity.kt`, `OverlayService.kt` | the settings screen; the foreground service |
| `ui/` | the bar and the path, their texts, hide-capture-show, the rules around a move (`Moves.kt`), the start of the root helper |
| `session/` | the state machine (`STATES.md` has each state) |
| `net/` | the client of the PC service (`bridge/PROTOCOL.md`) |
| `root/` | the root helper: capture and touch (work order 124) |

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

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (about 330 KB after a clean build; a build that changes an old APK can leave unused space in it). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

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
| The helper ends, is silent, or gives a broken answer | each later capture fails and each later play is "not sent", with the text "The root helper is gone (...). Tap Start". Nothing starts it again by itself |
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

`TIMES` is `DOWN_MS UP_MS PLANNED_MS REAL_US LATEST_US SHORTEST_US LONGEST_US`, measured by the helper on its steady clock: the time of the DOWN and the UP, the time of the UP in the list, the real time from before the DOWN to after the UP, the largest time that one event went in after its planned time, and the shortest and the longest time between two events. `RootHelper.lastTiming` has them after each touch: write them to the log.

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
3. 10 pairs of captures 0.3 s apart on the battle board: count the pairs with equal bytes (each one would be `old_frame` in the service).
4. Screen off, and another app in front: the state in the answer says so.
5. 30 captures in a row: no `screenrecord` left, no display with the name `ScreenRecorder` in `dumpsys SurfaceFlinger`, the game still runs.

**3. Injected touches into the harmless screen (the game is NOT in front). Hands off the screen, except in 3.6 and 3.7**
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
2. On the phone, open **Autospinner**. Type the PC address, the port and the token. Type the team ID and the stage if you have them.
3. Tap **Test connection**. The yellow line at the top must say "Connected: the PC service answers".
4. Tap **Ask for root**, and allow it in Magisk for all time. The screen must say "Root: given".
5. Tap **Overlay permission**, switch it on for Autospinner, and go back. The screen must say "Overlay permission: given".
6. Leave **NO TOUCH** on for the first tests (below). Tap **Start overlay**, then open the game. The bar below the board says "NO TOUCH | Wave 1" when the PC and the root helper are ready.

To end: open Autospinner (the notification opens it too) and tap **Close overlay**. A move that has started still runs to its end.

### NO TOUCH

The box **NO TOUCH** on the settings screen is on after a fresh install. With it the app does each step of a turn except the touch: plan, path, ticket, new picture and the check of the PC. Then it tells the PC `not_sent`, and the bar says "Nothing was played: the switch on the settings screen is on". The root helper is never asked to play. Auto stops after its first turn for the same reason.

- The status line of the bar begins with "NO TOUCH" while the switch is on.
- The switch belongs to the overlay that runs. To change it: Close overlay, change the box, Start overlay.
- Switch it off only for a move that somebody watches.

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
| Plan (Start without a session) | a picture, then the path of the PC on the board |
| Go | checks a new picture, then plays this path one time. After the move the next plan comes by itself |
| Re-plan | another path for the same board |
| Auto | plays turn after turn in this wave, without Go. It stops at each doubt |
| Next wave | asks "Wave N?" one time |
| Stop | ends what is under way. It cannot stop a move that has started |
| Fast / Full | shows the search of the PC. The speed belongs to the session, and a new session counts from wave 1. So the key is a switch only while there is no session (it then starts one with the other speed). In a session: Close overlay, change the box on the settings screen, Start overlay |

- **Brown bar: look at the game before the next tap.** "Still wave N?" comes only when the app does not know it. After a touch that is not sure the bar names the reason in one word: `touched` (the app saw a real finger), `late` (the whole path was played, but not on time), `fault`.
- **The bar is gone: the finger moves. Do not touch the screen at all until the bar is back.** A real touch during a move makes Android cancel the move (seen on the emulator). The app then counts the move as not sure, if it saw the touch (below).
- The path has a green S (start) and a yellow E (end). Cells that the PC refuses have a red frame. The path takes no touches.
- A key takes no tap in the first half second after it came alive or changed its name, so a second tap on the same place does not answer a key that you did not read. Stop always counts.
- The app never taps a key of the game and never closes a dialog.

**The capture never shows the bar.** Before each picture the bar and the path draw nothing. The app waits until Android says that this frame went to the display, and then for two more frames. After the picture it looks for the small magenta square of the bar: if it is there, the picture is thrown away. So the bar blinks at each picture.

**During a move no window of the app is on the screen.** A window of another app above the game, also one that draws nothing, makes Android mark each touch of the game as "partly covered"; the touch of the PC tools has no such mark. So the app removes the bar and the path before the helper plays, waits three frames of the display, and puts the bar back after the UP. Android has no call that says when its input system has forgotten a window. On the emulator (Android 10) the mark was still there in 9 of 24 moves with no or one frame of wait, and in 0 of 72 moves with three frames. The phone is not measured.

**Real fingers and a move.** The bar sees each touch on itself. Android also tells a window each touch that begins somewhere else on the screen: one event for each new touch, with the device that made it, without the place and without the end. The bar asks for these events, and a third window does the same while the bar is away: the *watcher*, 1 x 1 pixel, in the first column outside the right edge of the screen. It draws nothing, takes no touch, and covers no part of the game (`dumpsys input` shows its frame `[1080,0][1081,1]`). The touch of the root helper comes from device 0, which no touch screen has. So during a move the app expects one touch of device 0, and each other touch is a real finger. The log has one line for each move: `move: the app saw no real finger and 1 DOWN of the helper`. With `0 DOWN of the helper` the line ends with `BLIND`: on such a phone the watcher does not work, and only the user can keep "hands off".

A finger that was on the game before the move began and stays there makes no new event: the app does not see it.

| What the app saw | What it does |
|---|---|
| a finger on the bar when the move comes (also the tap on Go or Stop that is not lifted yet) | waits for the UP and then 0.5 s, 1 s in all at most. Stop still counts in this time. A finger that stays: no move, the PC hears `not_sent` |
| a touch of the bar or of the game less than 0.5 s before | waits until the 0.5 s are over |
| a touch while the bar goes away | no move, `not_sent`: nobody would see that finger lift |
| a real touch between this look and the UP (also a second touch of device 0), and the helper says `sent` | the move counts as `uncertain`: the PC hears it, auto stops, the bar is brown with `(touch: touched)` |
| the helper says something else than `sent` | this answer counts: `not_sent`, or `uncertain` (a fault, or `late`) |

**Log for measurements:** `adb -s "$SERIAL" logcat -s autospinner`. It has each phase, the refusal codes, the times of each picture (`hide`, `stamp after`, `picture after`) and of each move (`move: waited ... for the fingers`, `the windows are away ... after MOVING`, `the app saw ...`, `sent, DOWN ... ms after MOVING, DOWN to UP ...`), and the reason of the helper for a move that is not sent or not sure. It never has the token, the address or a text of the PC.

## The first phone test of the app

The owner is present, on a free stage. The commander does these steps, not a builder. Every adb line names the serial of the phone. **Stop at the first line that is not as written.** Keep `adb -s "$SERIAL" logcat -s autospinner` open in one pane.

The root helper has its own steps ("The first phone test of the helper", work order 124), with the numbers 0.1 to 3.7. The app with NO TOUCH is the tool for the steps of that list that need a start or a capture. Its steps 3.1 to 3.7 (a touch into a harmless screen) come before any move in the game, and **no tool can do them yet** (part B).

**Part 0: before**
1. Install `app-debug.apk` only (the repository check also builds `recorder-debug.apk`: never install it). `pm list packages | grep autospinner` shows `dev.autospinner.client` and nothing else.
2. `sha256sum /data/local/tmp/maatouch` (read-only): it starts with `4ea8590cd0349ce9`. If not: stop.
3. The owner switches on "Pointer location" in the developer options.
4. Start the PC service in its own pane. "PC off" in this list always means: end THIS process on the PC (Ctrl+C in its pane). Never switch off Wi-Fi on the phone, and never touch the phone to do it.
5. "First run" above. **NO TOUCH stays on.** Give root in Magisk for all time: else the question of Magisk comes again while the bar is above the game.

**Part A: with NO TOUCH on. Go and Auto are safe: the helper is never asked to play**

Step 1, no touch:
1. Start overlay, open the game, a board at rest. The bar says "NO TOUCH | Wave 1": the helper started with the real `su`. "No root: ..." or "No safe root helper: ...": stop.
2. **Where the helper runs (read-only; step 1.5 of the helper).** `ps -A -o PID,PPID,USER,ARGS | grep -E 'autospinner|app_process'`, then `cat /proc/HELPER_PID/cgroup` and `cat /proc/APP_PID/cgroup`. The parent of the helper is not the app, and no line of the helper has the `uid_N` of the app. If not: STOP. No move in the game with this helper, and NO TOUCH stays on.
3. The bar: is it below the board, over decoration only? Does it stay for 5 minutes? Does a tap reach each key (the gesture area at the bottom edge)? Can the owner read a long text in the status line and hit the keys?
4. `dumpsys input | grep -A2 autospinner` (read-only): two windows, `autospinner bar` and `autospinner watcher`. The frame of the watcher is `[1080,0][1081,1]`. A watcher inside the screen: STOP (it would mark each touch as covered).
5. Tap Plan on 10 boards that stand still (Stop, then Plan again). From the log, for each: `hide`, `stamp after`, `picture after`. No text "the bar is still on it".
6. **The whole frame.** Take the frame that the PC saved for one of these plans, and one frame of `drag.py --capture-ref` of the same still screen with the overlay CLOSED. Compare all 1,170 rows, not only the board: rows 1072 to 1169 are the place of the bar, rows 620 to 1069 the place of the path. Differences are permitted only where the game itself moves (the enemy rows). A difference in the rows of the bar: STOP.
7. One move BY HAND while the bar is on the screen. The game takes it as usual? (A real finger has the mark "partly covered" while the bar is there. The touch of the app does not: its windows are away then.)
8. Lock the screen, and put another app in front: Plan says "The game is not in front, or the screen is off."
9. After about 30 pictures: `ps -A | grep screenrecord` shows nothing, and `dumpsys SurfaceFlinger | grep -i ScreenRecorder` shows nothing.
10. Close overlay: after 7 s `ps -A -o PID,PPID,USER,ARGS | grep -E 'autospinner|app_process|screenrecord'` shows only the app, and `dumpsys input | grep autospinner` shows no window of the overlay.

Step 2, preview only, 3 boards:
1. Plan: compare the path and the board by eye. Re-plan gives another path. Stop during a plan.
2. Go: nothing moves. The bar says "Nothing was played: the switch on the settings screen is on [not_sent]", and the log of the PC has `not_sent`. All steps before the touch were done: write down the times of the picture.
3. Auto: one turn, the same text, and auto is off.
4. Next wave with No. The key Fast/Full only shows the speed here.
- Stop when a path does not fit the board, or when anything moves.

Step 3, the PC off, then Go:
1. Plan. When the path is there, end the PC service on the PC.
2. Go: nothing moves, and the bar says that the PC does not answer. Start the service again, then Start on the bar.

**Part B: the first touches of the helper, into a harmless screen. NOT POSSIBLE with this build.**
Steps 3.1 to 3.7 of the helper list need a list that the helper of the APP plays into our own screen: the trail and the times, the force stop 1 s after the DOWN (3.5), a real finger during the drag (3.6) and before it (3.7). The app plays only what the PC permits for a board of the game, so it has no such key. **Do not go on to part C before a tool for these steps exists and steps 3.4 and 3.5 have passed.**

**Part C: moves in the game. NO TOUCH off: Close overlay, switch the box off, Start overlay**

Step 4, one move with Go, nobody touches the screen:
1. The app cannot ask for a short path. Use Re-plan until the path is short, or accept the first one.
2. Tap Go and take the hand away at once. The bar goes away: the finger moves. The bar comes back after the UP.
3. The log of this move: `move: waited N ms for the fingers` (N below 500), `the windows are away N ms after MOVING` (emulator: 36 to 90), `the app saw no real finger and 1 DOWN of the helper`, `sent, DOWN N ms after MOVING, DOWN to UP M ms`. With `0 DOWN of the helper ... BLIND` the watcher does not work on this phone: write it down and tell the commander before step 5.
4. During one long move (2 s or more), read-only: `dumpsys input | grep -c 'autospinner bar'` says 0.
5. Compare the board after the release with the plan, and DOWN to UP with the time of the list. `dumpsys input` after the move: no finger is down.
6. A brown bar with `(touch: late)` in the first 5 moves: stop, and report the line `move: uncertain (late): ...` of the log.
7. The lost result: Plan, Go, and end the PC service on the PC directly after the GO line in its log. The bar is brown, and Plan or Auto asks "Still wave N?".
- Stop when the bar says nothing about the touch and the board is not the plan, with no finger on the screen; when a finger stays down; when the bar says `too_late` more than one time.

Step 5, five moves with Go, then one wave with Auto:
1. Each board against its plan. Stop at the first difference.
2. Tap Stop only while the bar is on the screen. A tap on its place while it is away lands on the game and cancels the move.
3. Auto ends at the wave change and at each doubt.

## What stays out of the repository

`.gitignore` excludes build outputs, `local.properties`, key stores, APKs and IDE files. `docs/shared-harness/test_privacy.py` refuses them by name. It also refuses a key, a password or a tool path in a build file.
