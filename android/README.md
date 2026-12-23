# Autospinner client (Android)

The phone client of the autospinner (issue #82). The screen is still empty: one text line. The parts behind it are here: the client and the state machine (`net/`, `session/STATES.md`) and the root helper (see "The root helper"). No part is connected to the screen. The PC service is in `bridge/`.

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

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (less than 300 KB). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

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

## What stays out of the repository

`.gitignore` excludes build outputs, `local.properties`, key stores, APKs and IDE files. `docs/shared-harness/test_privacy.py` refuses them by name. It also refuses a key, a password or a tool path in a build file.
