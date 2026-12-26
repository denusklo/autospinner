# Autospinner: pi workspace instructions

**Status:** COMPLETE

Pi is the active coding agent for this repository. Use the model selected in the pi session for the main conversation. Do not launch Codex CLI or Claude Code to carry out routine work.

The [shared repository policy](docs/shared-harness/REPOSITORY-POLICY.md) controls cross-runtime invariants: repository boundary, backups, retries, evidence, review and commit authority. Read it before work. Marker: `SHARED_POLICY_AUTHORITY=docs/shared-harness/REPOSITORY-POLICY.md`

## Start in the right place

Before writing, run `node docs/shared-harness/harness-check.js --preflight`. It fails on the wrong repository root and shows branch and existing changes.

Preserve unrelated work. Never change global config, expose credentials or write to another repository. Commit or push only on explicit request.

Before you edit an existing harness file, compare its index and working tree versions with `HEAD`. If both match, Git history holds the previous version. No sibling backup is necessary.

Treat existing untracked files as uncommitted. For uncommitted changes without an approved commit, first make one untouched sibling `.bak.YYYYMMDD-HHMMSS` copy. See section 3 of the shared policy.

Rebuild the Python environment (3.12) with `python -m venv .venv` and `.venv\Scripts\python -m pip install -r requirements.txt`.

## Find the right workflow

- For game mechanics, board recognition and previous failures, start with the [game knowledge index](docs/game/README.md). Search for the relevant term; do not load entire fact or lesson files.
- For live gameplay, follow the [phone tour skill](.agents/skills/tos-phone-tour/SKILL.md). Pin ADB to the identified phone. Capture the current screen, log each action and inspect the next screen. Do not reuse a stale tap after a timeout. Keep captures local and redact sensitive information before sharing.
- Capture first, read after: run the command that creates a screenshot or file, wait for its result, then read the file in the NEXT step. Tool calls sent in one message run at the same time, so a read sent together with the capture fails with ENOENT (47 of 48 such errors in one phone session, 2026-12-09).
- Before battle entry, validate the [stage plan](.agents/skills/tos-phone-tour/SKILL.md) (`stage_plan.py --help`, `turn.py --help`) and use `turn.py --plan` only on a verified, approved wave.
- The play sheet is the entry check of the plans that HAVE one (`diva-hell`, `forged-witch`): `stage_plan.py check PLAN --entry --stage-info STAGE-INFO.json` (the reading of `stage_info.py`; a blocked, incomplete or foreign reading is refused) must pass before entry (kill method, casts, first-batch rule, tool notes, decision rules, every mechanic proven or unknown; an unknown that can kill needs the user's words).
  The other plans have no sheet yet (`check` says so): for them the stop rules of the plan and LESSONS.md apply. At the end of a run `stage_plan.py stops LOG --plan PLAN --append` counts since the last `STOPS` line and writes the `STOPS n` line.
- The commander reports the STOP count of a run (hand-offs, questions, waits), not the move count. Plain spinning is the default kill method; a launch or a cast needs a reason in the sheet (detail: LESSONS.md lessons 16 and 19 of the tour skill).
- For backpack inspections, duplicate audits, and card operations, use the [backpack skill](.agents/skills/tos-backpack/SKILL.md).
- Check the exact stage and difficulty before battle. Obtain approval before spending stamina or currency. Require approval for the exact cards and operation before a transfer, sale, fusion or dismantling. A duplicate is not permission to remove a card.
- For recognition changes, capture the board first with `node phone/autospin.js --check`. This writes local artifacts. Ask the user about ambiguous game semantics before changing the solver.
- For workflow failures, keep changes to the bounded task and stop after the shared retry budget.

## Code graph (graphify)

The main folder has a local knowledge graph of this repository in `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`, `graph.html`). Git does not track it (`.git/info/exclude`). The tool is `graphifyy` (a `uv tool`), and the pi skill is `graphify` (issue #75).

- Use the graph to find structure before you read large files: `graphify query "QUESTION"`, `graphify explain NAME`, `graphify path A B`. A worktree has no graph: add `--graph C:/Projects/autospinner/graphify-out/graph.json` (forward slashes; backslashes break in Git Bash). The graph shows `master` of the main folder, not your branch.
- The graph is a guide, not proof. An `INFERRED` edge is a guess of the model. Read the source before you change code or report a fact.
- Only the main folder builds the graph. A builder never builds a graph in a worktree and never runs a graphify command that writes in the main folder (it only reads the graph with `--graph`).
  Local git hooks of the main folder rebuild the code part after a commit, merge, checkout or rebase (local AST, no LLM, about 80 s in the background; `GRAPHIFY_SKIP_HOOK=1` stops it). Linked worktrees skip the hooks. If the graph is stale, the commander or the operator runs `graphify update .` in the main folder.
- Commands that call an LLM cost tokens: do them only when the user approves it. These are the doc pass (`graphify extract . --backend gemini --token-budget 12000`), `graphify label`, and `graphify cluster-only` without `--no-label`.
  `GEMINI_API_KEY` is set on this machine, so graphify selects Gemini with no question. The tracked `.graphifyignore` keeps images and CSV files out. Never send `phone/screenshots`, `phone/datasets` or any picture to the doc pass.

## Tasks are GitHub issues

- Open tasks live as issues of `denusklo/autospinner` (`gh issue create -R denusklo/autospinner`), not in `docs/game/backlog.md` (it keeps rules and durable facts). Labels and the full rule: [backlog.md](docs/game/backlog.md), section Tasks.
- Every work order has an issue and names it. The commander merges with `node docs/shared-harness/worktree.js merge ORDER --fixes N`, so the merge commit says `Fixes #N` and closes the issue.
- The repository is PUBLIC. An issue never holds a game account or user ID, login mail, device serial, IP address, local user name in a path, account counts (currency, stamina) or names of other players.
- `gh` cannot upload a picture: name the local evidence file and write "picture on request".
- Raise an issue at the moment you see a gap; do not carry it in your head.
- Before a push, scan the outgoing change for private data by VALUE: read the added lines, not the list of changed files (a fixture with one long line shows the whole file as changed).

## Builders work in a separate copy

The main folder `C:\Projects\autospinner` belongs to the live phone operator. It receives only reviewed work (user rule, 2026-12-09).

- A builder (any agent that edits code, tests, skills or docs for a work order) works in its own Git worktree: `git worktree add C:\Projects\autospinner-wt\<order> -b wo/<order> master`. Never create it inside `phone/screenshots`.
- No junctions or symlinks from a worktree into the main folder. Run Python with `C:\Projects\autospinner\.venv\Scripts\python.exe` and read local data (`phone/datasets`, `phone/screenshots`) from the main folder by absolute path, read-only.
- `node docs/shared-harness/worktree.js create|check|merge|remove ORDER` does these steps (see its header): check fails on any junction or symlink, merge refuses a dirty main folder, merges with `--no-ff` and runs `harness-check.js --full`, remove runs check first and never forces.
- The builder commits on its branch. After an accepted review the commander merges the branch into `master` in the main folder, runs `node docs/shared-harness/harness-check.js --full`, and removes the worktree with `git worktree remove` (without `--force`).
- The phone operator never edits tracked files and reports any tool message it does not know.
- **Never kill a process by image name or by a pattern that can match another agent** (no `taskkill /IM`, `pkill NAME`, `killall`, `Stop-Process -Name`, `wmic ... delete` by name). Kill only a process ID that you started in this session, after you read its command line. A hung test waits for its own time limit.
  `run-tests.js` ends the process tree of its own run on a timeout and says so. Every work order and every delegation prompt repeats this rule. (Shared policy, section 3. 2026-12-20: one such kill ended every agent session on the machine; issue #69. The Codex hook and the pi extension `no-kill-by-name` refuse these commands; the extension is a tripwire, see "What pi enforces".)
- A worker at about 90% context writes a hand-over file ([template](.agents/skills/tos-phone-tour/OPERATOR-HANDOVER.md)) and is replaced by a fresh session. The commander hands off the same way when its session file grows large; the first act of the new commander session is `python docs/shared-harness/watchdog/watchdog.py --register` (without it the reports go nowhere).
- The pane watchdog (`docs/shared-harness/watchdog/`, README: install) tells the commander when a worker pane stopped working, sits idle with a changed screen (a question or a result), or has been inside one command for 20 minutes.
- The watchdog follows the commander's session (not the pane id: `watchdog.py --register` in a new commander pane) and says so in `ALERT.txt` and a herdr notification when it cannot reach the commander for 3 polls.
  It repeats an unanswered report once after 10 minutes and reports a background job that ended: start long checks with `node docs/shared-harness/watch-job.js NAME -- command ...` (`worktree.js merge` does it for the merge check).

## Verification and independent review

Run the check that exercises the change, not just a syntax check. For application code run `node docs/shared-harness/harness-check.js --app` (syntax plus the fast test files in parallel), then a behavior check for phone code. State exactly what was observed when a device is unavailable.

Test runs share the machine with the emulator and other panes (work order 78): `run-tests.js` starts every test at below-normal priority and uses logical CPUs minus 2 jobs (`RUN_TESTS_PRIORITY=normal`, `RUN_TESTS_JOBS=N`, `--jobs N` override). During work use `node docs/shared-harness/run-tests.js --changed` (only the test files that can see a changed file; it prints what it skips); run `--full` once at the end of a work order. `--changed` is not the merge check.

**The heavy work runs on the Mac mini** (the owner, 2026-12-26; issue #147; [page](docs/shared-harness/SECOND-MACHINE.md)). The PC is for the live service, the phone, the merge check, the signing of the app, and short checks (one process, below 30 s).

| Work | Program |
|---|---|
| Test tiers and single test files of a commit | `node docs/shared-harness/remote-run.js [COMMIT] [--only NAME]` |
| Android tests and the debug APK | `node docs/shared-harness/remote-android.js [COMMIT] [--build]` |
| Replays, tables, experiments, and mutations of Python and Node code | `bash docs/shared-harness/macrun/macrun.sh` (its first lines are the help) |

`python docs/shared-harness/cmpbad.py COMMIT` says which failures of a tier there are new. Before a run that needs a new recording: `node docs/shared-harness/remote-data.js send`.

**The owner plays through that machine, and the work there goes on while he plays** (his decision of 2026-12-26). Three things keep his way free: the bound of TCP connections in each of the three programs, ONE test run at a time (one lock for the first two; a second call waits and says who has it), and the low priority of `macrun.sh`.
So use the programs of the main folder or merge master first: an older copy has no bound. A test in a loop, and a changed Android test that can open connections without an end, go there ONLY on the word of the commander.

The sign "the owner plays" (`remote-android.js --owner-plays`, [page](docs/shared-harness/SECOND-MACHINE-ANDROID.md), section 9) is off. It is for a day when he wants that machine alone. Only the commander switches it. While it is there, a call of the first two programs ends `INCOMPLETE` with `the owner plays through this machine`, and the commands of `macrun.sh` stand still: wait, do not try again in a loop, and start nothing there by hand.

A changed file that no test reaches makes `--changed` run the full tier (`UNKNOWN DEPENDENCY`).

After a change of the solver or the shadow reader (`algorithm.js`, `phone/autospin.js`, `phone/parallel.js`, `phone/puzzle-*.js`, `phone/mech-*.js`; the exact list: `node docs/shared-harness/solver-files.js`) or after merging master into your branch with such a change, run `node docs/shared-harness/regen-test-caches.js` and commit the cache files before your own `--full`.

Strict mode makes 6 test files fail on a stale key (two branches that regenerate conflict: take either side, regenerate). `worktree.js merge` does it again on the merged tree, inside its watched job, when the merge touches such a file; it lists the changed cache files and the commander commits them (the tool never does).

`INCOMPLETE` is not a pass. A test class that starts after `unittest.main()` never runs: `run-tests.js` and `harness-check.js` stop with an error.

Before a review starts, the commander checks that the fix commit exists on the branch (`git log`); a pane that stopped is not proof (network errors look the same).

Use a fresh, independent, read-only reviewer session (never the implementer's session) for final acceptance of writes or external state changes. Read-only questions do not need a reviewer. The reviewer and every delegated pi pane use the strongest model currently available to the user, at high reasoning effort. Record the model actually used in the review findings. This rule does not change the main conversation's model.

**Start a fresh Herdr pi session (Git Bash):** Set `pane` to the verified ID of the intended reviewer or worker. Send each command separately. Do not send the brief yet.

1. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/new'`. Look for `New session started`, cost `$0.000`, and context `0.0%` in that pane.
2. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/reload'`. Wait for reload to finish. Without it, the model picker can be stale.
3. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/model'`. In the picker, press Tab (`herdr agent send-keys "$pane" tab`) to switch the scope to `all` if the strongest model is not listed.
4. Use the arrow keys to highlight the strongest available model. Read the highlighted row before pressing Enter (`herdr agent send-keys "$pane" enter`). Do not select by row number.
5. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/thinking high'` (or the highest level the model offers). Read the pane with `herdr agent read "$pane" --source recent-unwrapped --lines 80`. Before sending any brief, confirm the new-session message, zero cost, context `0.0%`, and that the footer shows the model and thinking level you chose.
6. If any check fails, withhold the brief. Close an open picker with `herdr agent send-keys "$pane" esc`. Report the mismatch. Retry once from `/new`. If verification still fails, report a blocker without sending the brief.

**One command for a review round:** `node docs/shared-harness/review-round.js ORDER REVIEWER-PANE ROUND --model MODEL --brief PATH --findings PATH --worktree PATH --expect-commit SHA` (header of the file: the pane checks, the kept copy of the previous findings, the footer check, the exit codes). ROUND is the number of THIS review (round 1 = first review). It starts nothing without the fix commit and never touches a fixer pane. Use a reviewer pane of 100 columns or more.

Pass the reviewer the goal, file scope, pre-existing changes, acceptance criteria, commands and results. Restrict tools to read-only access where possible. If shell access is necessary for Git, restrict the brief to read-only commands and disclose that this is procedural, not a sandbox. Preserve the shared limits on delegation depth, concurrency and parallel writes.

For harness or adapter changes, run `node docs/shared-harness/harness-check.js`. It runs `validate-shared-harness.js` and the other validators, `git diff --check` and the fast test tier via `run-tests.js`; add `--full` for the slow files and `verify.js --full`. A file that times out on a busy machine runs once more alone: `SLOW (machine busy)` is a warning in `--fast` and `--changed`; in `--full` it makes the run `RUN_TESTS INCOMPLETE` (exit 3, not a pass: run again); `TIME` is a hang.

## What pi enforces

This file supplies instructions, not tool interception. The checks above run from pi. Passing them does **not** install the Codex pre-tool or completion hooks in pi. Do not claim a pi tool call was blocked by a repository hook without a live pi test. Project extensions, if approved later, belong under `.pi/extensions/`.

One project extension DOES intercept a tool call: `.pi/extensions/no-kill-by-name` (work order 111, issue #76; user-approved 2026-12-22). It blocks a `bash` (or `powershell`) call whose command text matches the kill-by-name list of the Codex hook (`.codex/hooks/kill-by-name.js`, one list for both runtimes), before the call runs.
It is a **tripwire, not a sandbox**: it reads the command text only, so a script file, `node -e` or Python that ends a process by name is not caught, and a command that only mentions these words (grep, echo, a commit message) is refused too (give such text from a file: `git commit -F FILE`, `herdr agent prompt PANE "$(cat FILE)"`). One exception: `adb [-s SERIAL] shell pkill -2 screenrecord` (the recorder on the phone). What it cannot catch is in its README.
The rule itself stays in "Builders work in a separate copy". A pi session must be restarted or reloaded (`/reload`) to load the extension. An exception inside it fails open with a visible warning line.

## Legacy runtimes

- Project extension `.pi/extensions/ask-user` (tool `ask_user`: in-pane rune/decision questions; user-approved 2026-12-09) is tracked; it never sends phone input.
- Project extension `.pi/extensions/wait-for-file` (user-approved 2026-12-09) re-registers `read`. It waits while a bash call of the same message still writes the file, so no ENOENT. It changes no other tool.
- Project extension `.pi/extensions/no-kill-by-name` (user-approved 2026-12-22) blocks a bash command that ends a process by image name or pattern (see "What pi enforces"). Other calls pass unchanged.
- Codex runtime config lives in `.codex/`; Claude Code retains its own `CLAUDE.md`. Do not apply either runtime's model defaults, hook bindings or CLI commands to pi. Leave their files in place while validators depend on them.

## 13. Completion report format

For changed files or external state, report status, paths, commands with exit codes and observed results, independent reviewer and findings, and remaining limitations. Separate new changes from pre-existing work. Do not claim completion with unresolved Critical or High findings.
