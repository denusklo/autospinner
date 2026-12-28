# The Android tests on the second machine (work orders 146 and 151, issues #124 and #128)

Status: COMPLETE. The Mac mini of the user runs the Gradle tests of `android/` for one commit in about 1 minute, so that Gradle does not load the PC. This page says what a result counts for, how to get one, what is installed there and how to remove it. No address, host name or user name is in a tracked file.

**The owner plays through that machine: section 9.**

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
- One call at a time runs there. A second call waits (`--wait`). The output names the load, and the number of the test tiers beside it that somebody started by hand.
- A run has 5 minutes from its start there (`--limit`). A usual run takes 45 to 50 s. The longest one took 99 s, beside a full test tier. The first one after an empty Gradle cache took 71 s.
- A run ends itself when that machine has more than 2,000 TCP connections. A usual run comes to 526 to 615 at most, beside other programs. (Until 2026-12-28 it came to 1,327 and then to 1,775: each test left its ended connections behind for 30 s, issue #189. The fake service of the tests ends them now, and a test guards it.) When a run comes above about 1,600, decide on the bound (issue #133). Section 9 tells why.
- The number is of the whole machine: a test tier of `remote-run.js` (878 connections at most) beside an Android run would come above the bound, and both would end. So ONE test run at a time is on that machine (work order 156): `remote-android.js` and `remote-run.js` take the same lock, `~/.autospinner-android/lock`. A call waits for it (`--wait`: 10 minutes for an Android call, 30 for a tier) and then ends `INCOMPLETE` with `busy: process N holds the lock of that machine`. A copy of one of the two programs from before work order 156 does not take this lock: beside it a run can still come above the bound and end `INCOMPLETE`. Then run it again alone.
- When a run ends itself, the last line is `INCOMPLETE` with the reason. For the time and for the connections it also names the test that ran, and the lines `STACK` show where this test was.
- The line has the number of connections at the start of the run too. The named test ran at that time. It is the cause only when the number went up during the run: another program can hold the connections.
- The line `THE END there` has each step of the end with its time and the number of connections.
- The PC counts the tests of the commit by itself, by name. These are never a PASS: a test without a result, a result of another test, a skipped test that is not on the list (below), another commit, a changed tree, settings of its own in the Gradle folder there (`gradle.properties`, `init.d`) and a lost connection.
- The last line has the first three names of each gap. The output has one line for each name: `FAILED`, `SKIPPED`, `NO RESULT`, `NOT PLANNED`. If no result came at all, only the JSON file has the names.

It needs one local file on the PC, `<main folder>/.git/info/remote-run.json`. All worktrees see it, and Git cannot track it: `{"host": "SSH_ALIAS"}`. `host` is an entry of the ssh configuration of the user with a key that needs no password. Other keys in this file belong to other programs.

### The permitted skips

`docs/shared-harness/android-skips.json` names each test that can skip there, as `CLASS :: TEST`, with the reason. There are no patterns. Today these are the five tests of `LiveServiceTest`: a person runs them by hand against the real service.

- A skipped test that is not on the list makes the call INCOMPLETE, with its name. The last line of a pass says how many tests skipped, and that each one is on the list.
- An entry without its test in the commit is an error: `REFUSED`, exit 2, and nothing runs. If a test gets another name, change the entry in the same commit.
- The list of the commit counts, not the file in your folder. A commit from before this list has none. Then the list in the `HEAD` of the worktree of the program counts. The first line says which list it is.
- The list excuses only a skip. A test on the list that fails is a FAIL, and one without a result is INCOMPLETE.
- The program cannot see why a test skipped: the result files of Gradle do not say it.

A branch from before the merge of order 137 does not have all these tests, so the call refuses it. Merge master into the branch, or send a trial merge. This is a commit without a branch:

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
| Commits, worktrees of the calls, lock, the sign of section 9 | `repo.git/`, `runs/`, `lock`, `owner-plays` | | `remote-android.js` |
| Variables | `env.sh` | | written by hand (section 5). Only the calls of the PC read it. It stops each start while the owner plays |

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
# While the owner plays through this machine no run starts (section 9). The sign has ONE place, also for another folder of tools. A program that looks at it by itself says so with OWNER_PLAYS.
if [ -e "\$HOME/.autospinner-android/owner-plays" ] && [ -z "\$OWNER_PLAYS" ]; then echo "the owner plays through this machine since \$(cat "\$HOME/.autospinner-android/owner-plays")" >&2; return 3; fi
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
- `owner-plays` stays until the commander removes it (section 9).
- If somebody ends the program of a run from outside in the second in which it ends its own run, Gradle processes can stay there that stand still (state `T` in `ps`). `--owner-plays on` then says `NOT FREE` with their process IDs. End each one by its process ID, after you read its command line.
- `lock` holds the process ID of the call that runs: an Android run, or a test tier of `remote-run.js` (work order 156: ONE lock for both, always `~/.autospinner-android/lock`, also for a call whose settings name another folder of tools). The next call takes it when this process has ended. It also takes it when the process with this number started a minute or more after the file was written (another program has the number now, for example after a restart), and when the file has had no number for a minute (a full disk).
- `repo.git` keeps one ref for each different COMMIT text, `refs/remote-android/NAME`. A ref does no harm. To delete one: `git -C ~/.autospinner-android/repo.git update-ref -d refs/remote-android/NAME`.

## 8. An emulator there (not installed, a later order)

- The packages for macOS on Apple chips, from the list of Google on 2026-12-25: `emulator` (420 MB), `platform-tools` (17 MB) and `system-images;android-29;default;arm64-v8a` (498 MB), each with the licence `android-sdk-license`. The x86 images of the PC do not run on an Apple chip.
- To find out: does it start from an ssh session with `-no-window`, does `screenrecord` of this image give the raw frames that `e3.py` needs, and are the times of the touches stable. Homebrew on that machine has its own `adb`: two versions of one adb server disturb each other.
- It needs the go of the user, and a rule which order can start it.

## 9. The owner plays through that machine

The owner can play from outside his home: the app calls the second machine, and that machine sends each connection to the service on the PC (`bridge/PASSTHROUGH.md`). A test run can take this from him. On 2026-12-25 one test with the app in a loop used all 16,384 ports of the machine for minutes, so no program there could open a connection. A run also uses the home network and the processors.

**Since 2026-12-26 the tests go on while he plays** (his decision). The bound of the ports and the ONE lock (both below) keep his way free, and the sign stays off. The sign is for a day when he wants the machine alone. Then, on the PC:

```
node docs/shared-harness/remote-android.js --owner-plays on
```

The command takes 20 s or more: it looks at that machine until no test run was there for 20 s in a row (45 s at most).

| Last line | Exit | What to do |
|---|---|---|
| `OWNER_PLAYS ON since ...: no test run was there for 20 s in a row` | 0 | He has the machine alone |
| `OWNER_PLAYS ON since ..., but NOT FREE` | 3 | A test run was there in the last 20 s. The line names what was seen. The command ends nothing. Wait, then look again with `--owner-plays status` (20 s or more) |
| `OWNER_PLAYS NOT KNOWN` | 3 | No answer, or two ways to read the sign do not agree. Do not tell him that the machine is free. Find out why |

**After it:** the same command with `off`. `status` only looks.

**Only the commander switches the sign** (or the operator of the phone session, when the commander tells him to). A builder never does `on` or `off`. A builder who gets `the owner plays through this machine` waits, and does not try again in a loop.

The two lines in front of the last line say what the look could see and what not:

- `LOOKED AT there`: the sign (read in two ways: the file, and a shell); the process list of the whole machine (each Gradle process, each test tier of `run-tests.js`, each call of `remote-android.js` or `remote-run.js`, also one that waits for its lock or checks its commit out, each checkout of git); the ONE lock of the test runs there (an Android run or a tier of `remote-run.js` holds it); the lock of `remote-run.js` in its clone (`repo` of the settings file).
- `NOT SEEN`: a test run that starts AFTER the look with a program that does not look at the sign. This is each test that somebody starts by hand there, and a `remote-run.js` from before work order 156 (an older worktree: it does not look at the sign). So while the sign is there: no call of such a copy. Tell this to each pane.

What the sign does:

- It is ONE file on that machine, `~/.autospinner-android/owner-plays`. No setting of a caller moves it: a call whose settings name another folder of tools (`android`) looks at the same file. It has the time when it was made. It stays after a restart, until the commander removes it.
- An Android call ends `INCOMPLETE` (exit 3) with `the owner plays through this machine since ...`. Nothing of the commit is sent, and nothing starts.
- An Android run that is under way ends itself with the same words. On the real machine this took 2 s.
- An older copy of `remote-android.js` cannot start a run: `env.sh` stops it (section 5). If a run of an older copy is under way, it does not end itself. Then the command says `NOT FREE`.
- A call whose settings name another folder of tools also makes a copy of the sign in that folder with `on`, and removes it with `off`. A copy alone is a sign for the calls with these settings (`status` with them names it).
- `remote-run.js` (the Python and Node tests) looks at this file too (work order 156). A call ends `INCOMPLETE` with the same words: nothing of the commit is sent, and no tier starts. A tier that is under way ends itself: its runner gets SIGTERM and ends its test processes.
- `remote-run.js` also has the bound of 2,000 TCP connections (below): it starts no tier above it or without the number, and a tier ends itself above it. Its test processes then stand still at once and end, by process ID. It does not ask which test ran: the line names the test FILES that ran.
- A `remote-run.js` from before work order 156 (an older worktree) does NOT look at the sign and has no bound. Use the one of the main folder, or merge master first. The command `--owner-plays` sees a run of such a copy only while it looks.
- The commands of `macrun.sh` (replays, tables; [SECOND-MACHINE.md](SECOND-MACHINE.md), section 2) stand still while the sign is there, and no new one starts. `--owner-plays` does not name them.
- It does not touch the program that sends the calls of the owner to the PC, and not its port. That program can stay on all the time.

Two guards work without the sign, for the day when nobody made it:

- **The ports.** The program there reads the number of all TCP connections of the machine 100 times a second (`sysctl net.inet.tcp.pcbcount`, no administrator). The number has also the closed connections that still hold a port. A loop opens 15,000 to 25,000 connections a second there, and the machine has 16,384 ports. Above 2,000 all processes of the run stand still at once (the program knows them from a process list that it reads beside the run). Then the test process goes on only to say which test ran: 3 ms at a time, and not above 2,800. Then the run ends.
  - Computed: the number counts both ends of each connection, and in the real proof it went up by 54 in a ms (59 at most). With that: 2,760 at the stop (one look and its delay, 14 ms), 2,960 at most with the question. A quarter of the ports is 4,096. A usual run (1,327 at most) is 673 below the bound.
  - Shown on the real machine with a test in a loop (2026-12-26, 03:09): the run ended itself after 29 s, `INCOMPLETE`. The loop went from 1,719 to 2,219 connections in 10 ms, and there the run stood still. The most was 2,831 connections and 1,442 ports in use, so 14,942 of 16,384 ports stayed free. 35 s later the machine was at rest again.
  - In that proof the test was NOT named (`the test that ran is not known`): the test process did not answer the question before 2,800 connections. It is named when the connections come slowly (a lowered bound, 4 of 4 real runs). So after a fast loop the line names no test: the new or changed tests of the commit are the first to look at. This is only a loop with plain sockets: a loop through `FakeService` ends at connection 61, and the test itself has its name in the result (below).
  - Not covered: a process of the run that is younger than the last process list (0.3 s), and a slow loop (below 3,300 connections a second) in a process of the run that is no test process.
- **The limit** of 5 minutes for a run.

In the tests of the app, `FakeService` has a bound of its own: 60 connections for one test. A test that needs more says so with `@Connections(N)`. A test in a loop then fails at once with `A loop: more than 60 connections to the fake service in one test`. This is also so on the PC.
