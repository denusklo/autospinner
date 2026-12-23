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

`RootHelper.start(applicationInfo.sourceDir)` does this one time, at Start, and blocks until the user has answered the question for root (30 s). Never call it on the main thread. `RootHelper` is the `FrameSource` and the `TouchPlayer` of the session. `close()` stops the helper.

| No root, or a problem | What happens |
|---|---|
| `su` is missing, root is denied, no answer, the helper is not user 0 | `start` throws `NoHelper` with a text for the user. Nothing runs |
| The helper ends, is silent, or gives a broken answer | each later capture fails and each later play is "not sent", with the text "The root helper is gone (...). Tap Start". Nothing starts it again by itself |
| The app ends | the input of the helper ends. A touch that has started runs to its UP (6 s at most), then the helper ends |

It talks only over its input and its output: no port, no file. One line for each command:

| Command | Answer |
|---|---|
| (the start) | `autospinner-helper 1 uid 0` |
| `check` | `state AWAKE GAME DISPLAY`, for example `state true true 1080x2340`: the three questions of `drag.py` before a capture |
| `capture LIMIT_MS` | `frame recorder AWAKE GAME DISPLAY`, then a head of 16 bytes (time stamp in ns: 8, counter: 4, size: 4, big-endian), then the picture. Or `none WHY` |
| `play DOWN_BEFORE_MS LEFT TOP RIGHT BOTTOM EVENTS` | `sent DOWN_MS UP_MS MIN MEDIAN MAX` (the gaps in us), `not WHY` (nothing was injected) or `fault WHY` |
| `quit` | the helper ends |

`EVENTS` is `0 d X Y,8 m X Y,...,MS u`. A line without its line feed did not arrive and is not done.

**Capture.** The helper runs the program of `drag.py` with the same options (`screenrecord --size 540x1170 --output-format=raw-frames --time-limit 1 -`), takes the first 1,895,400 bytes and ends the recorder. A test compares the command with the text of `drag.py`. This is the only way to a picture, and only it gives the label `recorder`.

- The shell line of `drag.py` ends only when the recorder writes its next frame. On a still screen this can take seconds or forever, although the picture is already there. The helper does not wait for this end.
- The raw output has no time stamp. The stamp is the time directly before the start of the recorder, on `elapsedRealtimeNanos`. The recorder makes its virtual display after that, so the picture is never older than the stamp says.
- Each capture starts a new recorder and gets a new number. The app refuses a number or a stamp that is not new.
- No complete frame in 1.5 s: "no frame", no picture, no touch.

**Touch.** The helper gets the complete list first. It refuses a list that is not one DOWN, the moves and one UP, that leaves the board, goes back in time, is longer than 5 s or has a pause over 1 s. Then it waits the pause of the list after each injection and never makes up for a delay. The UP is in a `finally` block. A gap over 1 s, a touch over 6 s, or an event that Android does not take: UP at the last point, and a fault.

### Test E3: the emulator

`recorder/` is a test app: a screen that writes down each touch event. **Never install it on the phone.** `recorder/e3.py` refuses a serial that is not `emulator-N`.

```
./gradlew --offline assembleDebug
python android/recorder/e3.py touch   --serial emulator-5570 --maatouch FILE    the installed touch tool against the helper
python android/recorder/e3.py capture --serial emulator-5570                    the picture against the shell line of drag.py
python android/recorder/e3.py app     --serial emulator-5570                    RootHelper itself, and the death of the app
```

- Android 10 image, 1080x2340. Start it with `-gpu swiftshader_indirect`: with `-gpu host` the graphics driver of the PC ended the emulator two times during captures.
- Run one test at a time. A busy PC makes the gaps longer.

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
