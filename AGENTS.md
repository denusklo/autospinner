# Autospinner: pi workspace instructions

**Status:** COMPLETE

Pi is the active coding agent for this repository. Use the model selected in the pi session for the main conversation. Do not launch Codex CLI or Claude Code to carry out routine work.

The [shared repository policy](docs/shared-harness/REPOSITORY-POLICY.md) controls cross-runtime invariants: repository boundary, backups, retries, evidence, review and commit authority. Read it before work. Marker: `SHARED_POLICY_AUTHORITY=docs/shared-harness/REPOSITORY-POLICY.md`

## Start in the right place

Before writing, confirm the root, branch and existing changes:

```powershell
$root = (Resolve-Path -LiteralPath .).Path
if ($root -cne 'C:\Projects\autospinner') { throw "Wrong repository root: $root" }
git -c safe.directory=C:/Projects/autospinner branch --show-current
git -c safe.directory=C:/Projects/autospinner status --short
```

Preserve unrelated work. Never change global config, expose credentials or write to another repository. Commit or push only on explicit request.

Before you edit an existing harness file, compare its index and working tree versions with `HEAD`. If both match, Git history holds the previous version. No sibling backup is necessary.

Treat existing untracked files as uncommitted. For uncommitted changes without an approved commit, first make one untouched sibling `.bak.YYYYMMDD-HHMMSS` copy. See section 3 of the shared policy.

## Find the right workflow

- For game mechanics, board recognition and previous failures, start with the [game knowledge index](docs/game/README.md). Search for the relevant term; do not load entire fact or lesson files.
- For live gameplay, follow the [phone tour skill](.agents/skills/tos-phone-tour/SKILL.md). Pin ADB to the identified phone. Capture the current screen, log each action and inspect the next screen. Do not reuse a stale tap after a timeout. Keep captures local and redact sensitive information before sharing.
- Before battle entry, validate the [stage plan](.agents/skills/tos-phone-tour/references/battle.md#play-a-stage-plan) and use `turn.py --plan` only on a verified, approved wave.
- For backpack inspections, duplicate audits, and card operations, use the [backpack skill](.agents/skills/tos-backpack/SKILL.md).
- Check the exact stage and difficulty before battle. Obtain approval before spending stamina or currency. Require approval for the exact cards and operation before a transfer, sale, fusion or dismantling. A duplicate is not permission to remove a card.
- For recognition changes, capture the board first with `node phone/autospin.js --check`. This writes local artifacts. Ask the user about ambiguous game semantics before changing the solver.
- For workflow failures, search [recorded pitfalls](docs/codex-harness/lessons/PITFALLS.md). Keep changes to the bounded task and stop after the shared retry budget.

## Verification and independent review

Run the check that exercises the change, not just a syntax check. For `algorithm.js`, run `node verify.js`. For phone code, run `node --check phone/autospin.js` plus a behavior check. State exactly what was observed when a device is unavailable.

Use a fresh read-only **pi** reviewer for final acceptance of writes or external state changes. Read-only questions do not need a reviewer. The reviewer and **every delegated pi pane** must use the subscription provider `openai-codex`, model `gpt-6.2-astra`, and thinking level `xhigh`. This rule does not change the main conversation's model. Do not substitute the `[openai]` entry with the same model name.

**Start a fresh Herdr pi session (Git Bash):** Set `pane` to the verified ID of the intended reviewer or worker. Send each command separately. Do not send the brief yet.

1. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/new'`. Look for `New session started`, cost `$0.000`, and context `0.0%` in that pane.
2. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/reload'`. Wait for reload to finish. Without it, the picker can list only `[openai]` entries.
3. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/model 6.2-astra'`. In the picker, press Tab (`herdr agent send-keys "$pane" tab`) to switch the scope to `all`.
4. Use the arrow keys to highlight **`gpt-6.2-astra [openai-codex]`**. Read the highlighted row before pressing Enter (`herdr agent send-keys "$pane" enter`). Do not select by row number.
5. Send `MSYS_NO_PATHCONV=1 herdr agent prompt "$pane" '/thinking xhigh'`. Read the pane with `herdr agent read "$pane" --source recent-unwrapped --lines 80`. Before sending any brief, confirm the new-session message, zero cost, and the exact footer **`(openai-codex) gpt-6.2-astra • xhigh`**.
6. If any check fails, withhold the brief. Close an open picker with `herdr agent send-keys "$pane" esc`. Record the mismatch in [PITFALLS.md](docs/codex-harness/lessons/PITFALLS.md). Retry once from `/new`. If verification still fails, report a blocker without sending the brief.

Pass the reviewer the goal, file scope, pre-existing changes, acceptance criteria, commands and results. Restrict tools to read-only access where possible. If shell access is necessary for Git, restrict the brief to read-only commands and disclose that this is procedural, not a sandbox. Preserve the shared limits on delegation depth, concurrency and parallel writes.

For harness or adapter changes, run `node docs/shared-harness/validate-shared-harness.js --self-test`, `node docs/shared-harness/validate-shared-harness.js`, `node .codex/hooks/validate-harness.js`, `node .codex/hooks/test-hooks.js` and `git -c safe.directory=C:/Projects/autospinner diff --check`.

## What pi enforces

This file supplies instructions, not tool interception. The Node validators above can be run from pi. Passing them does **not** install the Codex pre-tool or completion hooks in pi. Do not claim a pi tool call was blocked by a repository hook without a live pi test. Project extensions, if approved later, belong under `.pi/extensions/`.

## Legacy runtimes

Only when actually running Codex, use the [legacy Codex runbook](CODEX-RUNBOOK.md). Claude Code retains its own `CLAUDE.md`. Do not apply either runtime's model defaults, hook bindings or CLI commands to pi. Leave their files in place while validators, historical evidence or recovery procedures depend on them.

## 13. Completion report format

For changed files or external state, report status, paths, commands with exit codes and observed results, independent reviewer and findings, and remaining limitations. Separate new changes from pre-existing work. Do not claim completion with unresolved Critical or High findings.
