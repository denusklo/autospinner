# The second test machine (work order 135, issue #86)

Status: COMPLETE. The Mac mini of the user runs the full test tier in 5 to 7 minutes (10 jobs); the merge check on the PC takes about 25 (5 jobs). This page says what a result from there counts for, how to get one, and how the machine is set up. No address, host name or user name is in a tracked file: they stand in one local settings file.

## 1. What the result counts for

- **Now: an EARLY check only.** Use it during work (`--changed`), before a review and before a merge (`--full`). Its last line says `An early check, NOT the merge check`.
- **The merge check stays on the PC:** `harness-check.js --full` in the main folder (`worktree.js merge` starts it) and `harness-check.js --android`. A PASS of the second machine never replaces it, and a FAIL there is a reason to look, not a verdict about the merge.
- `INCOMPLETE` (exit 3) is neither a pass nor a failure: a lost connection, the time limit, a busy machine, a damaged report, slow files, old recordings there. Run again.
- **What can change this:** `compare-results.js --proof FOLDER` passes, and then the user decides. The proof needs the last three full checks of master on the PC in a row, each with a full run of the same commit on the second machine: every single test has the same status on both. The only difference that is allowed is a test that `platform-skips.json` names for that platform.
- A pass of the proof is evidence, not a permission. A new system, Python or library version on either machine, or one unequal result, makes an old proof worthless.

What a comparison cannot see: a wrong test that is wrong in the same way on both machines, the single tests of a JavaScript file that prints no line for them (four files today: only their exit code is compared), a recording that a library opens by itself (`cv2.imread` of a missing file: the test then fails in most cases), and the content of a recording that has the right size (`remote-data.js verify` takes a sample).

## 2. Commands (on the PC)

| Command | What it does |
|---|---|
| `node docs/shared-harness/remote-run.js [COMMIT] [--full, --fast or --changed]` | Sends the commit to the second machine (not through GitHub), runs the tier there, brings the result of every test back. It is a watched job (`remote-ORDER`). Exit 0 pass, 1 a test failed, 2 refused here, 3 INCOMPLETE. |
| `node docs/shared-harness/compare-results.js PC.json OTHER.json` | Compares two reports of one commit test by test. Exit 0 equal, 1 different, 2 not comparable. |
| `node docs/shared-harness/compare-results.js --proof FOLDER` | The proof of section 1 over all reports in FOLDER. |
| `node docs/shared-harness/remote-data.js check`, `send` or `verify` | The copy of the recordings there: what is missing, send it, compare SHA-256 of a sample. |
| `node docs/shared-harness/run-tests.js --full --skipped-on darwin` | Here: only the files that hold a test which the second machine leaves out. |

The report of a full check on the PC: set `RUN_TESTS_JSON` to an existing folder before `worktree.js merge` or `harness-check.js --full`. A report made while the working tree was not clean (for example with regenerated caches that are not committed yet) does not count for the proof.

One pair for the proof, after a merge: (1) the full check of the PC with `RUN_TESTS_JSON=FOLDER`; (2) `remote-data.js check` (only folders without recordings may differ, for example reports); (3) `remote-run.js master --full --out FOLDER`; (4) `compare-results.js --proof FOLDER`.

## 3. Tests that do not run on every platform

- `platform-skips.json` names each of them with the reason. The names are exact, there are no patterns, and `run-tests.js` checks the list at the start of every run on every platform: an entry without its test stops the run. The run prints the number and every name (`PLATFORM SKIP`).
- Put a test there only when it cannot run elsewhere (drive paths, a program of one system). A test that only needs a small change to run everywhere gets the change. An entry takes the test out of every run there and out of the comparison, so the review of its order must accept each new one.
- A test without its recording is a skip with a reason. The run counts them on every machine (`SKIPPED TESTS`); a file whose tests were all skipped shows `SKIP`, not `PASS`.
- A Python test that passes although it looked in vain for a recording is named in the report (`missing`). `remote-run.js` compares these names with the recordings of the PC: when the PC has the file, the call is INCOMPLETE. JavaScript tests are read from their printed lines: a test without its recording must print `SKIP name :: reason`.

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
4. Only when somebody runs `harness-check.js` there by hand: declare the folder, in the folder itself: `pwd -P > docs/shared-harness/harness-root.local`. Git ignores the file. Every other folder is refused, a tracked declaration too, and Windows does not read it. In a declared folder the last line says that the check is an early check, and `worktree.js merge` refuses.

Why the clone and not a worktree beside it: the merge check runs in the main folder of the PC, where the local data stand inside the checkout. In a worktree the saved answers (`phone/datasets/review`) and some recordings are not found, so tests skip or read something else. Measured on 2026-12-25 on the Mac mini: 222 of 6,309 tests skipped in a worktree, 2 of 6,419 in a clone with the data.
