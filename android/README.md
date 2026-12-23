# Autospinner client (Android)

The phone client of the autospinner (issue #82). It is an empty app now: one screen with one text line. The PC service is in `bridge/`.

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

The APK is `android/app/build/outputs/apk/debug/app-debug.apk` (about 15 KB). Android signs it with the debug key of the machine. There is no release build, because a release needs a private key.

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

## What stays out of the repository

`.gitignore` excludes build outputs, `local.properties`, key stores, APKs and IDE files. `docs/shared-harness/test_privacy.py` refuses them by name. It also refuses a key, a password or a tool path in a build file.
