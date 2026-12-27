# The second test machine (work order 135, issue #86)

Status: COMPLETE. The Mac mini of the user runs the full test tier in 5 to 7 minutes (10 jobs); the merge check on the PC takes about 25 (5 jobs). This page says what a result from there counts for, how to get one, and how the machine is set up. No address, host name or user name is in a tracked file: they stand in one local settings file.

## 1. What the result counts for

- **Now: an EARLY check only.** Use it during work (`--changed`), before a review and before a merge (`--full`). Its last line says `An early check, NOT the merge check`.
- **The merge check stays on the PC:** `harness-check.js --full` in the main folder (`worktree.js merge` starts it) and `harness-check.js --android`. A PASS of the second machine never replaces it, and a FAIL there is a reason to look, not a verdict about the merge.
- `INCOMPLETE` (exit 3) is neither a pass nor a failure: a lost connection, the time limit, a busy machine, a damaged report, slow files, missing local data there (section 3), fewer jobs than the commit holds. Run again after the cause is gone.
- The owner of the second machine plays through it, and the tests go on while he plays (his decision of 2026-12-26). A run never takes the machine away from him: the bound and the lock below (work orders 151 and 156; [SECOND-MACHINE-ANDROID.md](SECOND-MACHINE-ANDROID.md), section 9). The sign "the owner plays" is for a day when he wants the machine alone. While it is there, `remote-run.js` sends nothing and starts nothing, and a tier under way ends itself: `INCOMPLETE` with `the owner plays through this machine`. Wait until the commander removes the sign; do not try again in a loop. Only the commander switches the sign.
- A tier ends itself above 2,000 TCP connections on that machine (`INCOMPLETE` with the number and the test files that ran), and it does not start above them or without the number.
- ONE test run at a time is there, for `remote-run.js` and `remote-android.js` together (one lock). A second call waits (`--wait`, 30 minutes) and then ends `INCOMPLETE` with `busy: process N holds the lock of that machine`.
- **What can change this:** `compare-results.js --proof FOLDER` passes, and then the user decides. The row of the proof is the THREE NEWEST commits of master (first-parent line), whatever reports exist. Each of them needs a passed full check of the PC in its main folder AND a passed full run of the second machine, and every single test has the same status on both. Two differences are allowed: a test that `platform-skips.json` names for that platform, and a test that skips on the PC with the reason `planned skip on Windows: ...` and passed on the other machine.
- No commit is passed over. A commit of the row without a report of one machine breaks the proof and is named (`no report`): a merge check without `RUN_TESTS_JSON` writes none. So from the start of a proof `RUN_TESTS_JSON` is set at EVERY merge check, and every merge is followed by a run of the same commit on the second machine. A new commit on master moves the row.
- A pass of the proof is evidence, not a permission. Each report holds the versions of node, Python and the system and a hash of the installed libraries. The proof prints them, and it fails when they change inside the row or when the PC is not in the state of its reports any more. The present state of the second machine is not seen from the PC: its newest report tells it.

What a comparison cannot see: a wrong test that is wrong in the same way on both machines, the single tests of a JavaScript file that prints no line for them (four files today: only their exit code is compared), a recording that a library opens by itself (`cv2.imread` of a missing file: the test then fails in most cases), and the content of a recording that has the right size (`remote-data.js verify` takes a sample).

## 2. Commands (on the PC)

| Command | What it does |
|---|---|
| `node docs/shared-harness/remote-run.js [COMMIT] [--full, --fast or --changed]` | Sends the commit to the second machine (not through GitHub), runs the tier there, brings the result of every test back. It is a watched job (`remote-ORDER`). Exit 0 pass, 1 a test failed, 2 refused here, 3 INCOMPLETE. |
| `bash docs/shared-harness/macrun/macrun.sh prep, put, run, wait, get ...` | Any other command of a builder or a reviewer there: replays, tables, experiments, mutations. It has a working copy of the commit for each order, all recordings, and an own copy of the saved answers. 8 commands run at a time, at the lowest priority, with a guard for the TCP connections. The first lines of the file are the help. |
| `python docs/shared-harness/cmpbad.py COMMIT` | The failures of a tier there that no earlier report of another commit has. |
| `node docs/shared-harness/compare-results.js PC.json OTHER.json` | Compares two reports of one commit test by test. Exit 0 equal, 1 different, 2 not comparable. |
| `node docs/shared-harness/compare-results.js --proof FOLDER` | The proof of section 1 over all reports in FOLDER. |
| `node docs/shared-harness/remote-data.js check`, `send` or `verify` | The copy of the recordings there: what is missing, send it, compare SHA-256 of a sample. |
| `node docs/shared-harness/run-tests.js --full --skipped-on darwin` | Here: only the files that hold a test which the second machine leaves out. Its last line says that it is a PART of the tier. |
| `node docs/shared-harness/py-report-ab.js` | On the machine where it runs: every Python test file twice, directly and through `py_report.py`; a file whose result the layer changes is named. Its header: slices, summary. On the second machine it is a load like a full tier: `remote-run.js` waits for it as for a `run-tests.js` that runs by hand. |

The last line of `run-tests.js`, `harness-check.js` and `remote-run.js` carries the platform skips on every machine: `... PASS (full; N platform skips: F files, T tests, S steps)`. On the PC all four numbers are 0. `remote-run.js` counts them, and the jobs of the tier, on the PC from git (the list and the tier file of the commit), not from the report of the other machine.

The report of a full check on the PC: set `RUN_TESTS_JSON` to an existing folder before `worktree.js merge` or `harness-check.js --full`. A report made while the working tree was not clean (for example with regenerated caches that are not committed yet) does not count for the proof.

One pair for the proof, after EACH merge from the start of the proof: (1) the full check of the PC with `RUN_TESTS_JSON=FOLDER`; (2) `remote-data.js check` (only folders without recordings may differ, for example reports); (3) `remote-run.js master --full --out FOLDER` (the same folder: the report of the PC is the witness for a test that both machines skip); (4) `compare-results.js --proof FOLDER`.

## 3. Tests that do not run on every platform

- `platform-skips.json` names each of them with the reason. The names are exact, there are no patterns, and `run-tests.js` and `harness-check.js` check the list at the start of every run on every platform: an entry without its test stops the run. The run prints the number and every name (`PLATFORM SKIP`).
- **Never on Windows.** The PC is the merge machine: it runs every file, every test and every step. An entry whose `runsOn` does not hold `win32` is refused by the list check, on every machine. The list has one reader, and it checks before it gives an entry out (`platform.js`, `loadSkips`). On Windows the code that leaves something out gives nothing in any case. The only step of `harness-check.js` that an entry may name is `.codex/hooks/validate-harness.js`.
- Put a test there only when it cannot run elsewhere (drive paths, a program of one system). A test that only needs a small change to run everywhere gets the change. An entry takes the test out of every run there and out of the comparison, so the review of its order must accept each new one.
- A test that runs on Windows only needs its entry in the list: a plain `SKIP` on the second machine makes every remote run INCOMPLETE (next lines). A test that cannot run on Windows can have no entry: it prints `SKIP name :: reason` there, and the last line of the PC counts it (`N tests skipped`).
- A test without its recording is a skip with a reason. The run counts them on every machine (`SKIPPED TESTS`); a file whose tests were all skipped shows `SKIP`, not `PASS`.
- A Python test that passes although it looked in vain for a recording is named in the report (`missing`). `remote-run.js` compares these names with the recordings of the PC: when the PC has the file, the call is INCOMPLETE. JavaScript tests are read from their printed lines: a test without its recording must print `SKIP name :: reason`.
- **Missing local data there are never a PASS of `remote-run.js`.** INCOMPLETE, with the number and the names: a recording of the PC that a test there did not find; a folder that the tests listed with fewer recordings there than here; a run in a worktree there (another layout than the merge check); a test that was skipped there and is not in `platform-skips.json`.
- The reason of a skip cannot be judged from the PC. A skip there counts only when a report of the PC for the same commit, in the folder of `--out`, shows the same test as skipped (the full check of the PC with `RUN_TESTS_JSON`). Without such a report, remove the cause (send the recordings) or read the names in the line.
- Not seen by any of this: a recording that a child process of a test or a library opens by itself, and the content of a recording with the right name.
- **The saved answers of the user name their evidence with the paths of the PC, so no gate there counts them as they are.** Each run in the clone makes its own copy with the names of that machine (`run-tests.js`, line `SAVED ANSWERS`, issue #176) and removes it at the end. The answers in the clone are only read, and nothing is sent back. So a red test there is a fault, not a missing answer. A test must not name an answer by its key: the key is a hash of the evidence, and the copy has other keys.

## 4. Set-up

On the PC, one local file, `<main folder>/.git/info/remote-run.json` (all worktrees see it; git cannot track it):

```json
{"host": "SSH_ALIAS", "repo": "path/of/the/clone", "path": ["/folder/with/node"]}
```

`host` is an entry of the ssh configuration of the user with a key that needs no password; `repo` counts from the home folder there; `path` is needed when a program call over ssh does not find `node`.

On the second machine:

1. A clone that belongs to `remote-run.js`: each run moves its HEAD (detached). Nobody works in it; work there goes into a worktree beside it. Nothing is committed or pushed from it.
2. `.venv` in the clone with Python 3.12 and `requirements.txt`, Node 22, git. macOS has no `timeout`: the tests get a stand-in (`posix-bin/timeout`).
3. The recordings below `phone/` of the clone (`remote-data.js send`). They hold account data: only a machine of the same user gets them, only over ssh.
4. Only when somebody runs `harness-check.js` there by hand: declare the folder, in the folder itself: `pwd -P > docs/shared-harness/harness-root.local`. Git ignores the file. Every other folder is refused, a tracked declaration too. On Windows `harness-check.js` does not read it (only the fixed root counts there), but `worktree.js merge` refuses on every platform when the file exists in the main folder. In a declared folder the last line says that the check is an early check, and `worktree.js merge` refuses.

Why the clone and not a worktree beside it: the merge check runs in the main folder of the PC, where the local data stand inside the checkout. In a worktree the saved answers (`phone/datasets/review`) and some recordings are not found, so tests skip or read something else. Measured on 2026-12-25 on the Mac mini: 222 of 6,309 tests skipped in a worktree, 2 of 6,419 in a clone with the data.
