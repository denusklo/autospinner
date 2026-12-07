# Phase 2 report: w1:pC (validators, root files, docs/codex-harness, bootstrap, shared-harness)

No commit, no phone. Edited files matched HEAD before editing, so per AGENTS.md no `.bak` copy was needed (git history is the backup). Final run (after second pass): `node docs/shared-harness/harness-check.js` = PASS (shared self-test 7/7, shared validator checks=85, validate-harness checks=139 with its self-test 10/10, hook tests 46/46, skill/game doc link test OK, `git diff --check` exit 0). `harness-check.js --app` = PASS (4 syntax checks, `phone/test-signatures.js`, `verify.js` ALL CHECKS PASSED).

## Bytes before (HEAD) / after

| file | before | after |
|---|---:|---:|
| CLAUDE.md | 6722 | 2863 |
| AGENTS.md | 6658 | 6378 |
| CODEX-RUNBOOK.md | 13481 | 13051 |
| docs/codex-harness/00-README.md | 8552 | 8054 |
| docs/codex-harness/01-HARNESS-LEAK-DIAGNOSIS.md | 23145 | 23095 |
| docs/codex-harness/03-JUDGMENT-EXTERNALIZATION-MATRIX.md | 22620 | 22570 |
| docs/codex-harness/06-HANDOFF-TO-FUTURE-SESSIONS.md | 13212 | 13123 |
| .codex/hooks/README.md | 10249 | 10144 |
| .codex/hooks/validate-harness.js | 19867 | 19768 |
| .codex/hooks/test-hooks.js | 9712 | 9657 |
| docs/shared-harness/validate-shared-harness.js | 11825 | 12200 |
| docs/shared-harness/harness-check.js (new) | 0 | ~3300 |
| Tell GPT-5.6 ... Implement Codex Harness.md (deleted) | 3552 | 0 |
| docs/codex-harness/07-ADVERSARIAL-REVIEW.md (deleted) | 10908 | 0 |
| docs/codex-harness/08-VERIFICATION-REPORT.md (deleted) | 14530 | 0 |
| docs/harness-bootstrap/README.md (deleted) | 6288 | 0 |
| docs/harness-bootstrap/prompts/Portable Codex + existing Claude harness prompt.md (deleted) | 15835 | 0 |
| docs/harness-bootstrap/prompts/Tell CC Fable 5 Implement CC Harness.md (deleted) | 10523 | 0 |

Net: about 62.5 KB of prose removed, about 3.3 KB of code added.

## Deletions by class

- **history/obsolete (whole files)**: retired Tell GPT router; docs/harness-bootstrap/** (bootstrap prompts and decision guide, no reader, retired by its own text); codex-harness 07 (adversarial review ledger) and 08 (verification report). Links to them removed from 00-README, 01, 03, 06, hooks README, runbook, a test-hooks.js comment; the two files were dropped from `REQUIRED` in `.codex/hooks/validate-harness.js`.
- **restates (duplicated command lists and prose)**: PowerShell root/branch/status block (AGENTS.md, CODEX-RUNBOOK.md), five-command verification lists (AGENTS.md, CLAUDE.md, CODEX-RUNBOOK.md) replaced by one command each.
- **CLAUDE.md** (file map, R4 retry budget, R6 review/commit, routing table rows, PROJECT-FACTS section/ID cites): kept only non-obvious facts, R1/R2/R3/R5, tool routing and one pointer to `.claude/harness/`. The retry and review rules live only in REPOSITORY-POLICY.md (the validator still checks the policy tokens).

## Conversions (claim -> check)

| claim (prose removed) | check |
|---|---|
| "Confirm root is C:\Projects\autospinner, show branch/status before writing" (AGENTS.md:11-18, RUNBOOK sec 2) | `docs/shared-harness/harness-check.js --preflight` (exits 1 on wrong root) |
| "For harness/adapter changes run both validator modes, validate-harness, test-hooks, diff --check" (AGENTS.md:53, CLAUDE.md:11-16, RUNBOOK sec 9) | `harness-check.js` (stops at first failure, non-zero exit) |
| "Run node verify.js for algorithm.js; node --check for phone code" (AGENTS.md:38, RUNBOOK sec 9, CLAUDE.md R2) | `harness-check.js --app` (node --check on 4 JS files, then verify.js) |
| "CLAUDE.md must stay a thin router, under 100 lines" (00-DIAGNOSIS:55, 04:51-53) | `validate-shared-harness.js` ROUTER_MAX_LINES=100 check plus self-test case "router line limit" |
| "Compaction must keep every PITFALLS ID from HEAD" (checklist prose, pH request) | `.codex/hooks/validate-harness.js` `missingPitfallIds` + self-test "pitfall ID preservation" |
| "No duplicate field in a pitfall record" / "review condition not a placeholder" | `.codex/hooks/validate-harness.js` `pitfallRecordProblems` + 3 self-test cases (validator self-test now 10/10) |
| "Run signature and doc-link tests after edits" (pB/pH) | `harness-check.js` runs `test_skill_docs.py` (default) and `phone/test-signatures.js` (`--app`) |
| Policy command list | `REPOSITORY-POLICY.md` section 11 shows `harness-check.js` (command name only; approved scope) |

## Verified

`node docs/shared-harness/harness-check.js` (all five checks) and `--preflight` ran green. `--app` runs `verify.js` (about 65 s); `--app` was run end-to-end in the second pass.

## Left unchanged (and why) / open

- **Herdr fresh-pane procedure** (AGENTS.md "Start a fresh Herdr pi session", 6 steps): enforceable by a wrapper script, but it needs a live herdr/pi session to test. Not converted.
- **Pi-side guards** (no commit/push, out-of-repo writes, `.bak` before edit): would need a pi extension under `.pi/extensions/`; no pi hook exists. Prose kept in AGENTS.md; policy sections 2-3 own it.
- **docs/codex-harness 00-06, PITFALLS, lessons/README, .codex agents/hooks README, REPOSITORY-POLICY.md**: validator-coupled (exact TC=10/DG=15 IDs, token checks, link/anchor checks) and the policy needs explicit User approval to change. Their enforceable claims (agent model pins, hook behaviour) are already checked by validate-harness.js and test-hooks.js, so the prose is deletable only together with a rewrite of those validators. Not attempted in this pass.
- **AGENTS.md** still carries the `Status: COMPLETE` header, the `## 13. Completion report format` heading and the legacy-runtimes paragraph, because validators and `.codex/hooks/README.md:94` link to them. Rename needs a coordinated validator/link change.
- **CODEX-RUNBOOK.md** is still linked from AGENTS.md and the policy (link-checked). It is mostly a duplicate of the policy and 02/03; a follow-up could shrink it to a stub after the two links are redirected.
- **REQUESTS.md**: every item addressed to pC is marked done or declined in the "pC resolution log" table (all done; none declined). Remaining policy text (retry/review tokens, section 5 duplicates) stays for the user.
