# Autospinner client (Android)

The phone client of the autospinner (issue #82): one settings screen, and an overlay above the game. The PC service is in `bridge/`.

| Folder in `app/src/main/kotlin/.../client/` | Content |
|---|---|
| `MainActivity.kt`, `OverlayService.kt` | the settings screen; the foreground service |
| `ui/` | the bar and the path, their texts, hide-capture-show, the start of the root helper |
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

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (about 250 KB). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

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
6. Tap **Start overlay**, then open the game. The bar below the board says "Wave 1" when the PC and the root helper are ready.

To end: open Autospinner (the notification opens it too) and tap **Close overlay**. A move that has started still runs to its end.

**MIUI [not tested]:** if the bar goes away or does not come, look at three settings of the app: "Display pop-up windows while running in the background" on, battery saver "No restrictions", and the lock on the app in the list of recent apps.

### Which addresses the app accepts, and why

The connection is plain HTTP, because the PC service has no certificate. The token and the pictures are not encrypted. So the app refuses each address that is not in one of these ranges, and it takes no names:

| Range | What it is |
|---|---|
| 10.x.x.x, 172.16.x.x to 172.31.x.x, 192.168.x.x | private networks |
| 100.64.x.x to 100.127.x.x | the range that a private VPN such as Tailscale uses |
| 127.x.x.x | the phone itself, for `adb reverse` |

On a Wi-Fi with devices that you do not trust, use the VPN: other devices can read plain HTTP. The manifest permits plain HTTP for the whole app, because Android has no rule for address ranges. The app has only this one connection.

The settings are in the private storage of the app, and no backup takes them. The app never logs the token or the address.

## The overlay

| Key | What it does |
|---|---|
| Plan (Start without a session) | a picture, then the path of the PC on the board |
| Go | checks a new picture, then plays this path one time. After the move the next plan comes by itself |
| Re-plan | another path for the same board |
| Auto | plays turn after turn in this wave, without Go. It stops at each doubt |
| Next wave | asks "Wave N?" one time |
| Stop | ends what is under way. It cannot stop a move that has started |
| Fast / Full | the search of the PC. It belongs to the session, so a tap starts a new session, and the count begins again at wave 1 |

- **Brown bar: look at the game before the next tap.** "Still wave N?" comes only when the app does not know it.
- **Red bar, "MOVING: hands off": do not touch the screen at all.** Each touch, also one on the bar, makes Android cancel the move (seen on the emulator).
- The path has a green S (start) and a yellow E (end). Cells that the PC refuses have a red frame. The path takes no touches.
- The app never taps a key of the game and never closes a dialog.

**The capture never shows the bar.** Before each picture the bar and the path draw nothing. The app waits until Android says that this frame went to the display, and then for two more frames. After the picture it looks for the small magenta square of the bar: if it is there, the picture is thrown away. So the bar blinks at each picture.

**Log for measurements:** `adb -s "$SERIAL" logcat -s autospinner`. It has each phase, the refusal codes and the times of each picture, and nothing else.

## What stays out of the repository

`.gitignore` excludes build outputs, `local.properties`, key stores, APKs and IDE files. `docs/shared-harness/test_privacy.py` refuses them by name. It also refuses a key, a password or a tool path in a build file.
