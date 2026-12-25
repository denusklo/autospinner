# The Android tests on the second machine (work order 146, issue #124)

Status: COMPLETE. The Mac mini of the user runs the Gradle tests of `android/` for one commit in about 1 minute, so that Gradle does not load the PC. This page says what a result counts for, how to get one, what is installed there and how to remove it. No address, host name or user name is in a tracked file.

## 1. What the result counts for

- **An EARLY check only.** Use it during the work on an order for `android/`, and before a review. The last line of a pass says `An early check, NOT the merge check`.
- **The merge check stays on the PC:** `node docs/shared-harness/harness-check.js --android`. A PASS of the second machine never replaces it. A FAIL there is a reason to look.
- `INCOMPLETE` (exit 3) is neither a pass nor a failure. Read the cause in the last line, remove it, and run again.
- **An APK from the second machine is never for the phone.** Another debug key signs it. Android refuses it as an update, and to uninstall the app deletes its settings. The command does not send the APK back. (Its content is right: for commit `494f686` each byte outside of the signature was equal to a clean build on the PC.)
- Not in the check: a test that is right on macOS and wrong on Windows (line ends, paths), the emulator tests of `android/recorder/`, and each test on the list of permitted skips (section 2).

## 2. The command (on the PC)

```
node docs/shared-harness/remote-android.js [COMMIT] [--build]
```

- Without COMMIT it takes the `HEAD` of the worktree in which you start it. `--build` also makes the debug APK and prints its size and SHA-256.
- Only committed files run. If the worktree of the commit has uncommitted files, the first and the last line say `(N uncommitted file(s) NOT in it)`. For a trial merge they say nothing.
- It is a watched job (`remote-android-ORDER`). The result of every test is in a JSON file. The line `REPORT:` names it.
- Exit 0 PASS, 1 FAIL (a test failed, or the commit does not build), 2 refused here, 3 INCOMPLETE. The header of the file has the full rules.
- One call at a time runs there. A second call waits (`--wait`). A test tier of `run-tests.js` can run beside it. The output names the load.
- The PC counts the tests of the commit by itself, by name. These are never a PASS: a test without a result, a result of another test, a skipped test that is not on the list (below), another commit, a changed tree, settings of its own in the Gradle folder there (`gradle.properties`, `init.d`) and a lost connection.
- The last line has the first three names of each gap. The output has one line for each name: `FAILED`, `SKIPPED`, `NO RESULT`, `NOT PLANNED`. If no result came at all, only the JSON file has the names.

It needs one local file on the PC, `<main folder>/.git/info/remote-run.json`. All worktrees see it, and Git cannot track it: `{"host": "SSH_ALIAS"}`. `host` is an entry of the ssh configuration of the user with a key that needs no password. Other keys in this file belong to other programs.

### The permitted skips

`docs/shared-harness/android-skips.json` names each test that can skip there, as `CLASS :: TEST`, with the reason. There are no patterns. Today these are the four tests of `LiveServiceTest`: a person runs them by hand against the real service.

- A skipped test that is not on the list makes the call INCOMPLETE, with its name. The last line of a pass says how many tests skipped, and that each one is on the list.
- An entry without its test in the commit is an error: `REFUSED`, exit 2, and nothing runs. If a test gets another name, change the entry in the same commit.
- The list of the commit counts, not the file in your folder. A commit from before this list has none. Then the list in the `HEAD` of the worktree of the program counts. The first line says which list it is.
- The list excuses only a skip. A test on the list that fails is a FAIL, and one without a result is INCOMPLETE.
- The program cannot see why a test skipped: the result files of Gradle do not say it.

A branch from before the merge of order 137 does not have all four tests, so the call refuses it. Merge master into the branch, or send a trial merge. This is a commit without a branch:

```
T=$(git merge-tree --write-tree HEAD master) && node docs/shared-harness/remote-android.js $(git commit-tree "$T" -p HEAD -p master -m "trial merge")
```

To add a test to the list:

1. Make sure that the test cannot run without a person or a program that is not there. If a small change lets it run, change the test.
2. Add `{"test": "PACKAGE.CLASS :: NAME", "reason": "..."}` in the commit that adds the test. The reason has 20 characters or more.
3. Tell the reviewer of the order about the new entry.

## 3. What is installed there

All of it is in ONE folder, `~/.autospinner-android` (1.7 GB on 2026-12-25). Nothing is outside of it: no sudo, no system folder, no start file of a shell.

| Part | In the folder | Version | Source and check |
|---|---|---|---|
| JDK | `jdk/` | Eclipse Temurin 17.0.21, patch 1, build 2, for macOS on Apple chips | `.tar.gz` of the Temurin 17 releases of adoptium.net. SHA-256 `2a88ccb044a8fb00957be93245da6357c11b55717511509d147cbcc5d93b2109`. PGP signature good, key `3B04D753C9050D9A5D343F39843C48A565F8F04B`. Apple signature: Eclipse Foundation, Inc. |
| Android command-line tools | `sdk/cmdline-tools/latest/` | 19.0, as on the PC | `dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip`. SHA-1 as in the package list of Google: `c3e06a1959762e89167d1cbaa988605f6f7c1d24`. SHA-256 `5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e` |
| `platforms;android-35` | `sdk/platforms/` | revision 2, as on the PC | `sdkmanager`. SHA-1 in the package list: `0bb560a90a7a2cbd0dd8348224d518b638fe7949` |
| `build-tools;34.0.0` | `sdk/build-tools/` | 34.0.0, as on the PC | `sdkmanager`. SHA-1 in the package list: `00e1301387028f33753e38274401694e1a27c62f` |
| Licence | `sdk/licenses/` | `android-sdk-license` only: the licence of these packages, the same text as on the PC | accepted in `sdkmanager` for these two packages |
| Gradle 8.13, the plugins, the Kotlin compiler, JUnit | `gradle/` | the versions in the build files | one first build with the network. The wrapper checks the SHA-256 of Gradle |
| State of the Android tools, debug key | `android-home/` | | the first build made it |
| Commits, worktrees of the calls, lock | `repo.git/`, `runs/`, `lock` | | `remote-android.js` |
| Variables | `env.sh` | | written by hand (section 5). Only the calls of the PC read it |

Not installed: Android Studio, an emulator, a system image, `platform-tools` (adb). So each build prints `WARNING: platform-tools package is not installed`. The tests and the APK do not need it.

## 4. How to remove it

```
rm -rf ~/.autospinner-android
```

This is all. Before it, make sure that no call runs (`ls ~/.autospinner-android/runs` is empty). Java also leaves an empty folder `hsperfdata_USER` in the temp folder of the user.

## 5. How to install it again

On the second machine, with a Node 22 and Git on it. `JDK_URL` is the `.tar.gz` for macOS aarch64 on adoptium.net. Stop at each line that is not `OK`.

```
A=~/.autospinner-android; mkdir -p $A/runs $A/sdk/cmdline-tools && cd $A
curl -fsSL -o jdk.tar.gz "$JDK_URL" && echo "SHA256_OF_THE_VENDOR  jdk.tar.gz" | shasum -a 256 -c -
curl -fsSL -o tools.zip https://dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip
echo "5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e  tools.zip" | shasum -a 256 -c -
mkdir jdk && tar -xzf jdk.tar.gz -C jdk --strip-components 1 && codesign --verify --deep --strict jdk && echo OK
unzip -q tools.zip -d sdk/cmdline-tools && mv sdk/cmdline-tools/cmdline-tools sdk/cmdline-tools/latest && rm jdk.tar.gz tools.zip
cat > env.sh <<END
# The Android tools of the autospinner repository: docs/shared-harness/SECOND-MACHINE-ANDROID.md
A="\$HOME/.autospinner-android"
export JAVA_HOME="\$A/jdk/Contents/Home" ANDROID_HOME="\$A/sdk" GRADLE_USER_HOME="\$A/gradle"
export ANDROID_PREFS_ROOT="\$A/android-home" ANDROID_USER_HOME="\$A/android-home/.android"
unset ANDROID_SDK_HOME ANDROID_SDK_ROOT GRADLE_OPTS JAVA_OPTS JAVA_TOOL_OPTIONS _JAVA_OPTIONS JDK_JAVA_OPTIONS
NODE=$(command -v node)
END
. ./env.sh && sdk/cmdline-tools/latest/bin/sdkmanager "platforms;android-35" "build-tools;34.0.0"
git init --bare repo.git
```

Both `ANDROID_` folders of the state are necessary. With only one of them, `sdkmanager` or the Android plugin writes into `~/.android`. Then do the first build (section 6).

## 6. A first build, and new versions

The calls run Gradle with `--offline`. A commit that needs a new library or plugin ends INCOMPLETE with `No cached version of ... available for offline mode`.

The Gradle wrapper does not know `--offline`. It would download another Gradle version without a question. So the call looks for the version of the commit first. If it is not there, the call ends INCOMPLETE before the wrapper starts (`the Gradle version of the commit (gradle-X-bin.zip) is not installed there`).

In both cases one build with the network is necessary. From the PC, `COMMIT` is that commit:

```
git push SSH_ALIAS:.autospinner-android/repo.git COMMIT:refs/remote-android/first
ssh SSH_ALIAS
. ~/.autospinner-android/env.sh && cd ~/.autospinner-android && git -C repo.git worktree add --detach ../runs/first COMMIT
cd runs/first/android && ./gradlew -Pandroid.builder.sdkDownload=false testDebugUnitTest assembleDebug
cd ~/.autospinner-android && git -C repo.git worktree remove ../runs/first
```

`sdkDownload=false`: without it the Android plugin installs an SDK package by itself. A new SDK package or a new licence needs the go of the user. Change the table in section 3 with it.

## 7. What can stay there

- `runs/ID` stays when a run changed the tree (the last line names it). Look at it, then `git -C ~/.autospinner-android/repo.git worktree remove --force ~/.autospinner-android/runs/ID`.
- `lock` holds the process ID of the call that runs. The next call takes it when this process has ended. If another program has this number now, delete the file.
- `repo.git` keeps one ref for each different COMMIT text, `refs/remote-android/NAME`. A ref does no harm. To delete one: `git -C ~/.autospinner-android/repo.git update-ref -d refs/remote-android/NAME`.

## 8. An emulator there (not installed, a later order)

- The packages for macOS on Apple chips, from the list of Google on 2026-12-25: `emulator` (420 MB), `platform-tools` (17 MB) and `system-images;android-29;default;arm64-v8a` (498 MB), each with the licence `android-sdk-license`. The x86 images of the PC do not run on an Apple chip.
- To find out: does it start from an ssh session with `-no-window`, does `screenrecord` of this image give the raw frames that `e3.py` needs, and are the times of the touches stable. Homebrew on that machine has its own `adb`: two versions of one adb server disturb each other.
- It needs the go of the user, and a rule which order can start it.
