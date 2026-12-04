# Codex Harness Pitfalls

**Status:** COMPLETE
**Purpose:** Store only verified or explicitly provisional Codex workflow failure records in a compact structured form.
**Intended readers:** Harness maintainers, Commanders, and fresh-context reviewers.
**Source-of-truth status:** Canonical Codex workflow lesson store; format and authority are defined in [05-KNOWLEDGE-ITERATION-PROTOCOL.md](../05-KNOWLEDGE-ITERATION-PROTOCOL.md).
**Related files:** [lessons index](README.md), [diagnosis](../01-HARNESS-LEAK-DIAGNOSIS.md)

## CH-20260710-001 — Legacy routing was invisible to Codex

- Status: PROVISIONAL
- Date: 2026-07-10
- Task type: harness maintenance
- Symptom: Codex had no repository-native instruction source even though a detailed Claude harness existed.
- Root cause: The root contained `CLAUDE.md` but no `AGENTS.md`; project `.codex/` and `.agents/` were empty, global `AGENTS.md` was zero bytes, and no fallback filename configured Codex to load `CLAUDE.md`.
- Failed approach: Rely on a tool-specific legacy router and assume another coding agent will discover it.
- Evidence: `CLAUDE.md:1-52`; `docs/codex-harness/01-HARNESS-LEAK-DIAGNOSIS.md:42-117`; Phase 1 inventories found no root override or Codex fallback.
- Correct approach: Keep a concise root `AGENTS.md` and route detail to Codex-native project documents, agents, hooks, and skills.
- Prevention mechanism: Root instruction router, project config, missing-entry-point validation, and new-session loaded-instruction check.
- Verification: Structural files can be validated in this session; actual loading remains `PARTIALLY VERIFIED` until a new trusted Codex session reports its instruction chain.
- Generalization scope: Applies when repositories depend on instruction filenames specific to another agent; does not mean legacy files must be deleted.
- Confidence: high for root cause; prevention loading is pending a new session.
- Related files: `AGENTS.md`, `.codex/config.toml`, `docs/codex-harness/00-README.md`
- Expiration or review condition: Review when Codex instruction discovery behavior changes or after the first new-session loading check.

## CH-20260710-002 — Line-count-only compaction missed context-heavy records

- Status: CONFIRMED
- Date: 2026-07-10
- Task type: harness maintenance
- Symptom: Mandatory facts and lesson sources exceeded their own compaction thresholds and contained very long physical lines, while the routing rule still required wholesale reading.
- Root cause: Advisory compaction used physical line/entry thresholds without an executable byte, maximum-line, duplication, or instruction-budget gate.
- Failed approach: Treat a documented compaction threshold as self-enforcing and use long table rows to retain entire incident histories.
- Evidence: `.claude/harness/PROJECT-FACTS.md` was 66,040 bytes/131 lines with a 12,967-character line; `.claude/harness/LESSONS.md` was 76,716 bytes/297 lines; diagnosis evidence is at `docs/codex-harness/01-HARNESS-LEAK-DIAGNOSIS.md:119-198`.
- Correct approach: Route targeted facts, measure both bytes and lines, limit individual line length, preserve immutable IDs, and require independently reviewed compaction.
- Prevention mechanism: `validate-harness.js` budgets plus the quantitative thresholds and archival process in the knowledge protocol.
- Verification: `node .codex/hooks/validate-harness.js --self-test` exited 0 with `VALIDATOR_SELF_TEST PASS 6/6`; the full validator detected the deliberately unfinished reports and a 501-character skill line, proving active status/limit enforcement.
- Generalization scope: Applies to instruction, fact, and lesson stores where physical lines can hold large records; not to generated logs that are never loaded as instructions.
- Confidence: high; both the historic threshold breach and executable detection behavior were directly observed.
- Related files: `.codex/hooks/validate-harness.js`, `docs/codex-harness/05-KNOWLEDGE-ITERATION-PROTOCOL.md`, `docs/codex-harness/lessons/README.md`
- Expiration or review condition: Review after any threshold/parser change or the first compaction.

## CH-20260710-003 — Prose-only controls allowed unsupported completion

- Status: CONFIRMED
- Date: 2026-07-10
- Task type: harness maintenance
- Symptom: The legacy harness called documentation rules “physical blocking measures,” allowed small changes to skip independent review, and preserved no durable verification report for its own completion claim.
- Root cause: Retry, safety, review, and completion obligations were advisory text with no repository hook, validator, reviewer role, or required evidence shape.
- Failed approach: Ask the same implementation context to remember, enforce, and attest to every rule.
- Evidence: `.claude/harness/00-DIAGNOSIS.md:28-45`; `.claude/harness/01-MODEL-DISPATCH.md:59-67`; `.claude/harness/05-HANDOVER-LETTER.md:38-40`; diagnosis evidence is at `docs/codex-harness/01-HARNESS-LEAK-DIAGNOSIS.md:199-285`.
- Correct approach: Separate Commander, bounded worker, and fresh-context reviewer; block high-risk commands; require completion evidence fields; persist review and verification reports.
- Prevention mechanism: Project agent definitions, PreToolUse guard, Stop completion-evidence guard, hook fixture tests, and TC-01 through TC-10.
- Verification: `node .codex/hooks/test-hooks.js` exited 0 with `HOOK_TESTS PASS 46/46`, including separate Commander/subagent completion schemas, Critical/High counts, quoted Windows/Git Bash/WSL/POSIX paths, common copy/move/delete aliases, mandatory-control update/move/delete cases, destructive actions, self-disable, unauthenticated-reviewer limitation, and invalid-input cases.
- Generalization scope: Applies to deterministic workflow obligations; hooks remain defense in depth and cannot resolve subjective judgment or unavailable infrastructure.
- Confidence: high for root cause and deterministic fixture behavior; actual Codex hook loading still requires a new trusted session.
- Related files: `.codex/hooks.json`, `.codex/hooks/pre-tool-use-guard.js`, `.codex/hooks/completion-evidence-guard.js`, `.codex/agents/fresh-context-reviewer.toml`
- Expiration or review condition: Review after first trusted-session execution or a Codex hook schema change.

## CH-20261203-001 — Git Bash changed a pi slash command into a path

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: review
- Symptom: The reviewer replied to a chat message instead of starting a new session.
- Root cause: MSYS converted `/new` to `C:/Program Files/Git/new` before Herdr received the argument. Shell quotes did not prevent conversion.
- Failed approach: `herdr agent prompt w1:p9 "/new"` did not reset the session. `/model openai/gpt-6.2-astra:xhigh` returned `No matching models`.
- Evidence: `phone/screenshots/skill-task-20261203/TASK-2.md`, part B. After a successful `/new`, the footer showed `gpt-6.1-sol • medium`.
- Correct approach: Use `MSYS_NO_PATHCONV=1` for each slash command. For current provider selection after `/new`, follow the [pi session procedure](../../../AGENTS.md#verification-and-independent-review). See `CH-20261204-001` below.
- Prevention mechanism: Use the Herdr reviewer procedure in `AGENTS.md`. Do not send the brief until the pane confirms the new session, zero usage, and the required model and effort.
- Verification: In Git Bash, `node -p 'process.argv[1]' /new` printed `C:/Program Files/Git/new`. With `MSYS_NO_PATHCONV=1`, it printed `/new`. Both exited 0.
- Generalization scope: Git Bash arguments to native Windows programs. This does not establish a reset or model change in any other pane.
- Confidence: High for path conversion. The model and footer observations come from the recorded reviewer session.
- Related files: `AGENTS.md`, `phone/screenshots/skill-task-20261203/TASK-2.md`
- Expiration or review condition: Review after a change to MSYS, Herdr, pi command syntax, or the reviewer model.

## CH-20261203-002 — A solver path preceded a failed shield result

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: The commander sent the Episode 9 boss route despite `FIRST_WAVE_NO_RESULT=Dark:6 MISS`.
- Root cause: A `PATH=` line describes a candidate. It appears before the solver reports whether the candidate satisfies the shield.
- Failed approach: Send the candidate without reading the rest of the log.
- Evidence: `phone/screenshots/enota9-20261203-114650/bd.log:17,29-30` contains the path, then `MISS` and `ABORT`.
- Correct approach: Inspect the complete log. Require every result to say `ok` and the final dry-run marker to be present. Do not extract a path from a refused log.
- Prevention mechanism: `drag.py` refuses `MISS`, `ABORT`, and any `[TOS]` log without its final `DRY_RUN=1` marker.
- Verification: `drag.py --plan-test` refused `bd.log` (1). `test_guards.py` also rejects a copy cut before `FIRST_WAVE_NO_RESULT`.
- Generalization scope: Autospin logs for guarded drags. A standalone plan has a different format and still requires route verification.
- Confidence: High. The saved log and offline refusal cover the same incident.
- Related files: `.agents/skills/tos-phone-tour/scripts/drag.py`, `.agents/skills/tos-phone-tour/scripts/test_guards.py`
- Expiration or review condition: Review when the solver changes its result lines or dry-run marker.

## CH-20261203-003 — A sleeping phone produced a false board

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: A black capture produced `Wood!` in every cell or the message `did not settle`.
- Root cause: The phone was asleep. Recognition had no visible board to read.
- Failed approach: Interpret the output as a board or a solver failure without inspecting the capture.
- Evidence: `phone/screenshots/skill-task-20261203/FACTS.md`, section D, records the screen-off capture and recognition symptoms.
- Correct approach: Require `mWakefulness=Awake` before each action batch. Inspect a fresh capture with the game in the foreground. Never unlock a secure lock screen. Ask the user.
- Prevention mechanism: The phone tour requires an awake phone. The device checks in `snap.sh` and `drag.py` stop before capture or input if the phone is asleep.
- Verification: An offline `device_ready` test supplied `mWakefulness=Asleep`. The guard refused after the power check, before capture. No phone access.
- Generalization scope: Screen-based recognition on the observed Android phone. An awake phone alone does not prove the board is ready.
- Confidence: High for the recorded screen-off case and the guard. Other recognition failures can have other causes.
- Related files: `.agents/skills/tos-phone-tour/SKILL.md`, `.agents/skills/tos-phone-tour/scripts/snap.sh`, `.agents/skills/tos-phone-tour/scripts/drag.py`
- Expiration or review condition: Review when Android power reporting or the capture procedure changes.

## CH-20261203-004 — Image-based puzzle mode refused an enhanced rune

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: Episode 7 puzzle planning stopped with `Uncertain or modified puzzle cell 0,2 (no touch)`.
- Root cause: Image mode rejects uncertain or modified cells. The captured cell contained an enhanced rune.
- Failed approach: Use the screenshot as solver input after image mode refused to assign a reliable type.
- Evidence: `phone/screenshots/enota7-20261203-112122/pz-water.log:1` and `phone/screenshots/skill-task-20261203/FACTS.md`, section F.
- Correct approach: Transcribe all 30 base types from the PNG. Stop if a type or an overlay effect is unclear. Use `planPuzzle` for a fixed mask or `planCross` for a cross. Verify each candidate with `verifyPuzzle` using the mask, path, and required type and combo count.
- Prevention mechanism: Keep puzzle CLI modes dry-only. If the search finds nothing, do not send a route. In Episode 7, an A* route with extensions passed `verifyPuzzle` after `planPuzzle` found none.
- Verification: `node phone/test-puzzle-route.js` passed eight offline tests (0). Episode 7 `verified.log` records the Water line with five first-batch combos.
- Generalization scope: Typed puzzle boards with known base types and overlay effects. A verified route does not prove the live board still matches the PNG.
- Confidence: High for the recorded cell, route, and offline verifier. Do not assume all modified cells are safe to model as base runes.
- Related files: `phone/autospin.js`, `phone/puzzle-route.js`, `.agents/skills/tos-phone-tour/references/battle.md`
- Expiration or review condition: Review when image mode or the puzzle planner changes its support for modified cells.

## CH-20261203-005 — Git selected the wrong GitHub account for a push

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: GitHub returned HTTP 403 on a push to `denusklo/autospinner`.
- Root cause: Windows Credential Manager supplied the `denjzs` account instead of `denusklo`.
- Failed approach: Use `git push` with the default credential helper. Local commit authorship does not select a push account.
- Evidence: `phone/screenshots/skill-task-20261203/TASK-5.md`, part C, records the 403 and the command that worked.
- Correct approach: Only for an explicitly approved push from this repository, use `git -c credential.helper= -c 'credential.helper=!gh auth git-credential' -c credential.username=denusklo push https://denusklo@github.com/denusklo/autospinner.git master`.
- Prevention mechanism: Confirm the approved account, remote, and branch first. Keep the helper change local to the command. Never print credentials.
- Verification: Use `gh api repos/denusklo/autospinner/commits/SHA --jq '[.author.login,.committer.login]'` with the intended SHA. For `0469e06`, both logins were `denusklo` (exit 0). These fields identify the commit author and committer, not the push account. No push in this work order.
- Generalization scope: HTTPS pushes to this repository from this Windows setup. A 403 on another repository can have a different cause.
- Confidence: High for the recorded incident and the remote commit metadata.
- Related files: `AGENTS.md`, `phone/screenshots/skill-task-20261203/TASK-5.md`
- Expiration or review condition: Review if the remote owner, active GitHub account, or credential helper changes.

## CH-20261203-006 — The 分解 confirmation does not always show a rarity warning

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: The eight-duplicate selection showed `分解內容包含稀有或有潛力的封印卡`. The five-soul-card selection did not.
- Root cause: The warning depends on the selection. It is not a fixed part of the confirmation screen. The full game rule is not verified.
- Failed approach: Treat a missing warning as proof that a selection is safe or approved.
- Evidence: Compare `phone/screenshots/dismantle8b-20261203-000956/004-after.png` with `phone/screenshots/dismantle-souls-20261203-142654/003-after.png`. The latter selection contained three 精華搜捕者 and two 金果蛾龍.
- Correct approach: Confirm the exact approved cards and inspect the dialog. Stop and ask the user if a rarity warning appears. Without approval, stop even if no warning appears.
- Prevention mechanism: Use OCR only as an additional warning check. A missing text match does not authorize 確定.
- Verification: The archived eight-card and five-card dialogs show different text. `test_ocr.py` found the warning and 確定 in the eight-card PNG (exit 0). No phone access.
- Generalization scope: The observed 分解 dialog for these two selections. Do not infer rarity or value for another card from this observation.
- Confidence: High for the two saved dialogs. The warning criteria for other selections are not verified.
- Related files: `.agents/skills/tos-backpack/SKILL.md`, `.agents/skills/tos-phone-tour/references/places.md`, `.agents/skills/tos-phone-tour/scripts/test_ocr.py`
- Expiration or review condition: Review if the confirmation screen or warning text changes.

## CH-20261203-007 — The Wi-Fi PNG exceeded the drag time limit; arena withdrawal used a ticket

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: The arena plan and saved board matched. The old gate refused the drag: `Capture is older than 1.0 s. No touch.`
- Root cause: The one-second limit included the full PNG transfer and comparison. A Wi-Fi PNG capture can take 2 to 30 seconds. The old log did not record the exact age.
- Failed approach: Treat 離開戰鬥 as a harmless return to the lobby after a refusal. At round 0, withdrawal gave `Defeated`, score 0. Tickets fell from 5/5 to 4/5. The 回鍋任務 counter for 競技場戰鬥 5 次 stayed at 0/5.
- Evidence: `phone/screenshots/arena-task/LIVE-ISSUES.md` and `phone/screenshots/arena-run-20261203-184447/{actions.log,13-after.jpg,18-after.jpg}`.
- Correct approach: Capture the reference before planning with `drag.py --capture-ref`. Use the same raw recorder for the live gate. **Never withdraw from an arena battle.** After a refusal, leave the battle untouched and report the reason. Do not retry the drag.
- Prevention mechanism: Compare each unmasked board pixel and refuse a capture older than 3.0 seconds. Record the measured age in `actions.log`.
- Verification: The archived arena board and plan passed their offline checks. Mock captures at 2.9 s passed. A capture at 3.1 s and a one-channel edge change each stopped before touch-down. No live timing test.
- Generalization scope: This arena withdrawal did not count. Task credit for a defeat after normal play is not verified.
- Confidence: High for the archived outcome. Raw capture latency on the arena phone is not verified.
- Related files: `.agents/skills/tos-phone-tour/scripts/drag.py`, `.agents/skills/tos-phone-tour/references/battle.md`
- Expiration or review condition: Review if the capture format, timing rule, ticket debit, or task credit changes.

## CH-20261203-008 — MaaTouch headers and exit 137 do not confirm a drag

- Status: CONFIRMED
- Date: 2026-12-03
- Task type: operations
- Symptom: In three no-touch trials, the installed injector printed `^ 10 1080 2340 255` and `$ 255`, but no acknowledgment of `c` or a tagged 50 ms wait. All three streams printed `Killed` and exited 137 after stdin closed.
- Root cause: The header shows readiness, not command completion. Each separate `u 0` / `c` release file produced `Ignore touch event, it was generated for a different device size` and exit 137. The exact build and source of the kill signal are not verified.
- Failed approach: Require a tagged acknowledgment before touch, trust a release from a fresh injector, or infer move delivery from the process exit code.
- Evidence: `phone/screenshots/skill-task-20261203/maatouch-probe/{actions.log,pair-1.json,pair-2.json,pair-3.json}`. In an earlier arena battle, the old tool reported an error but `phone/screenshots/arena-run-20261203-192938/fire-after.jpg` showed seven combos.
- Correct approach: Attempt release once on the original stream. Close it and observe fresh board frames. Require a change outside the animated mask and a stable changed region for at least one second.
- Prevention mechanism: Use exit 1 only before touch-down. After a touch-down attempt, uncertainty gives exit 3. Inspect the phone. Never resend the drag or the release.
- Verification: Offline mocks used the probe header and exit 137. A changed, stable board gave exit 0. An unchanged board and a board that never stabilized gave exit 3. No new phone access.
- Generalization scope: These probe facts apply to the installed injector on this phone. Screen observations do not prove the exact route, physical release, or battle result.
- Confidence: High for the archived probe output. Live performance of the screen check is not verified.
- Related files: `.agents/skills/tos-phone-tour/scripts/{drag.py,test_guards.py}`, `.agents/skills/tos-phone-tour/references/battle.md`
- Expiration or review condition: Review if the injector, board geometry, or capture path changes.

## CH-20261204-001 — The pi model name alone did not identify the subscription provider

- Status: CONFIRMED
- Date: 2026-12-04
- Task type: review
- Symptom: The picker showed only `[openai]` entries without `/reload`. Two direct model commands returned `No matching models`.
- Root cause: The picker had not loaded the subscription entries. The model name alone did not distinguish `[openai]` from `[openai-codex]`.
- Failed approach: `/model openai-codex/gpt-6.2-astra` and `/model openai/gpt-6.2-astra:xhigh` did not select the subscription model.
- Evidence: The user supplied the picker observations, unsuccessful commands, and verified selection sequence in Work order 11 (2026-12-04).
- Correct approach: After `/new` and `/reload`, enter `/model 6.2-astra`. Press Tab for `all`. Highlight `gpt-6.2-astra [openai-codex]`, press Enter, then send `/thinking xhigh`.
- Prevention mechanism: Withhold the brief until the pane shows `New session started`, zero cost, and `(openai-codex) gpt-6.2-astra • xhigh`.
- Verification: The user verified the picker and footer in a pi session. This documentation update did not start a pane or repeat the live check.
- Generalization scope: The pi reviewer and all delegated pi panes. This is not a native Codex or Claude provider setting.
- Confidence: High for the user-verified sequence. Do not assume the picker order is fixed.
- Related files: `AGENTS.md`, `docs/shared-harness/REPOSITORY-POLICY.md`
- Expiration or review condition: Review if pi changes provider discovery, picker scope, or footer format.

## CH-20261204-002 — Exact pixels and rune identity checks refused animated boards

- Status: CONFIRMED
- Date: 2026-12-04
- Task type: recognition
- Symptom: The exact gate refused all 30 shimmering locks. The later identity gate refused unchanged ordinary Heart, Water, and Light cells before touch-down.
- Root cause: Animation changes pixels without changing the layout. In `w1t2r-final-send.log`, the base and variant labels actually matched in both frames. The additional local color check still refused three cells. A different opening frame produced 30 uncertain readings.
- Failed approach: Require pixel equality, or rely on a classifier and small local color limits to establish every rune's identity.
- Evidence: `phone/screenshots/celestial-20261204-0735/locks-send.log`, `phone/screenshots/celestial-go-20261204-0904/{actions.log,w1t1-send.log,w1t2-1-send.log,w1t2r-final-send.log}` and `phone/screenshots/celestial-local-20261204-0919/actions.log`.
- Correct approach: Before every send, visually compare all runes, effects, and the complete path with a fresh screen. Use the tolerant pixel comparison on captures from the same recorder. Stop if the board is unclear.
- Prevention mechanism: `drag.py` refuses if any unmasked 90×90 sample has more than 25% of pixels with a channel difference above 60. Each mask must stay off the entire path. Never replay a drag after attempted touch-down.
- Verification: The earlier full-size local tool sent eight drags in 天體運行的規律. The run ended at Complete. Offline tests of the skill accepted eight reference/gate pairs and refused a single rune replacement. No live skill test in this change.
- Generalization scope: Animation can hide differences, especially in adjacent masked cells. A small corner mark or same-color swap can pass. A passing gate is not a board reading.
- Confidence: High for the archived pairs. These results do not establish a live safety rate.
- Related files: `.agents/skills/tos-phone-tour/scripts/{drag.py,test_tolerant_gate.py}`, `.agents/skills/tos-phone-tour/references/battle.md`
- Expiration or review condition: Review if the capture size, sample size, thresholds, or game effects change.
