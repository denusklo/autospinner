# Manual checks and closed leftovers of the harness (work order 113, issue #37)

Status: COMPLETE. This page holds the harness checks that a person or an agent does by hand, with the last result and the decision for each leftover of issue #37.

## 1. wait-for-file: live check of the `read` override (review 55, L4)

The extension `.pi/extensions/wait-for-file` registers `read` again. A `read` in the same assistant message as a `bash` command that creates the file waits for the file instead of failing with ENOENT. The offline tests (`test-logic.js`) cannot show that pi loads the extension and calls it, so the live check is a manual step.

How to do it (one pi session, started in the repository or a worktree, so that `.pi/extensions` loads; `ask_user` is in the tool list when it does):

1. In ONE assistant message send two tool calls together: `bash` with `cd WORKTREE && sleep 3 && echo live-check > .wff-live-check.txt`, and `read` of `WORKTREE/.wff-live-check.txt`.
2. Pass: the `read` returns `live-check` (it waited about 3 s). Fail: ENOENT.
3. Delete `.wff-live-check.txt` by its exact name.
4. Control (not needed each time): the same read in a session without the extension (`pi --no-extensions`) gives ENOENT.

Last result (builder of order 113, pi in the worktree wo113, 2026-12-23): PASS. The `read` returned `live-check-113` in the same message as a `bash` that wrote the file after `sleep 3`; no ENOENT. Limit: this run did not do step 4, so it shows that the read waited, not that the waiting came from this extension and not from the order of the calls. Step 4 is the first thing to do if a read ever fails with ENOENT again.

## 2. Eval sandbox (order 66, backlog C2): closed without a run

`TOS_EVAL_SANDBOX` protects the real review store, and an eval runner must source `docs/instruction-audit/eval-sandbox.sh` before it starts an agent. A real eval run starts an agent and costs tokens. Decision of the owner, given to the commander by delegation on 2026-12-22: the box is CLOSED without a run, because there is no present need for an eval. `eval-sandbox.sh` was not run in order 113. If an eval is ever started again, source the file first and give the run its own review folder (see `eval-kit3/prepare_worktree.sh`); the first such run proves it then.

## 3. Review findings of orders 46 to 64 (table in the report of order 66): closed

The table of order 66 (`REPORT.md`, "Work order 66", section 1) gives every finding one state with a reason. It lists 83 findings: 22 fixed in order 66, 14 fixed earlier by a named order, 37 not worth a change (reason given), 7 need the phone or saved data, 2 are decisions of the user (59 M2 route cap of an arena plan, 52 L answer on hold), 1 went to the builder of the card growth (64 `growth_read.py`).

Order 113 checked the "fixed now" claims by a spot check on master (9 rows, by the named code or test): `known_states.is_held`, `learn step failed` in `review_ui.py`, `no screen was captured` in `scan_backpack.py`, `phone/test-puzzle-realclock.js`, the 8 KB read of `wait-for-file` (`logic.js`), the test class `BoardAnswersFrame`, the state bound 350000 in `phone/test-have-search.js`, the 30-day rule for an empty skin list in `glossary.py`, the link check in `worktree.js`. All 9 exist. The other rows were not checked one by one.

Closing rule for the rest: a row in state "not worth it" or "fixed" is closed. A row in state "needs the phone or data" is not a task of the harness: it is raised as an issue by the commander when the phone session has a way to record it. The 2 decisions are in the owner questions of the triage. Nothing of this table needs more work in the harness.

## 4. The pane watchdog: is it running? (issue #29)

`python docs/shared-harness/watchdog/watchdog.py --status` (or `bash docs/shared-harness/watchdog/watchdog.sh --status`) reads the heartbeat file that every poll writes. Exit 0 alive, 1 stale (killed or hung), 2 not running or stopped on purpose. Run it at the start of a commander session and before a long background job (`watch-job.js` prints a notice by itself when the heartbeat is stale). The watchdog cannot report its own death: only a check from outside can. Detail: `docs/shared-harness/watchdog/README.md`.

## 5. The second test machine (issue #86)

A run on the Mac mini, the comparison of two machines and the copy of the recordings are commands, not manual checks: [SECOND-MACHINE.md](SECOND-MACHINE.md). After a change of the system, of Python or of a library an old equality proof does not count any more: the proof holds the versions in the reports against each other and against the PC as it is now. By hand stays: the present state of the second machine (the proof sees it only in its newest report), and `py-report-ab.js` on the PC after a change of `py_report.py`.
