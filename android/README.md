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

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (about 260 KB after a clean build; a build that changes an old APK can leave unused space in it). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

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
