# Phase 4 report: w1:pC (final prune, option 2)

No commit, no phone. Files I edited matched HEAD (git history is the backup, so no `.bak` needed).

## Status (final pass)

All green: `node docs/shared-harness/harness-check.js` PASS (shared self-test 4/4, shared validator checks=34, validate-harness checks=85, hook tests 46/46, skill/game doc link test OK, `git diff --check` exit 0 with only CRLF warnings); `harness-check.js --app` PASS (4 syntax checks, `phone/test-signatures.js`, doc links, `verify.js` ALL CHECKS PASSED); `node .codex/hooks/test-hooks.js` PASS 46/46.

Final-pass changes: pH deleted the harness-maintenance skill, so `.codex/hooks/validate-harness.js` lost its skill, openai.yaml, skill budget and skill link/secret entries (about 25 lines). `harness-worker.toml` lost the `.agents/skills/harness-maintenance/**` allowed path; `fresh-context-reviewer.toml` no longer tells the reviewer to read the skill and `docs/codex-harness/**` (now `docs/shared-harness/**`). All Phase 4 items for pC are marked done in REQUESTS.md ("Phase 4 resolution log"); the policy sentence on preserving history stays open for the user.

## Files deleted (bytes at HEAD)

docs/codex-harness/00-README.md 8054, 01-HARNESS-LEAK-DIAGNOSIS.md 23095, 02-MODEL-DISPATCH-PROTOCOL.md 12987, 03-JUDGMENT-EXTERNALIZATION-MATRIX.md 22570, 04-DISPATCH-PROMPT-TEMPLATES.md 19308, 05-KNOWLEDGE-ITERATION-PROTOCOL.md 11897, 06-HANDOFF-TO-FUTURE-SESSIONS.md 13123, lessons/PITFALLS.md 23797, lessons/README.md 3507; CODEX-RUNBOOK.md 13051; .codex/hooks/README.md 10144. Total 175,533 bytes. (Untracked `.bak` copies inside docs/codex-harness went with the directory.)

## Bytes before / after (kept files)

| file | before | after |
|---|---:|---:|
| docs/shared-harness/validate-shared-harness.js | 12200 | 6544 |
| .codex/hooks/validate-harness.js | 21975 | 15806 |
| docs/shared-harness/REPOSITORY-POLICY.md | 13357 | 12771 |
| AGENTS.md | 6378 | 6166 |
| CLAUDE.md | 2863 | 2356 |
| harness-check.js, test-hooks.js, 2 hook guards, config.toml, 4 agent tomls | comment/path edits only (under 100 bytes each) |

## Checks changed

Removed (target deleted, nothing left to check):
- shared validator: required `docs/codex-harness/*` and `.claude/harness/01-04`; Codex dispatch retry/route-token regexes; Claude mirror regexes (retry, fresh read-only, commit authority, pitfall routing, "targeted PROJECT-FACTS"); `activeLegacyViolations` and its 3 self-test cases. Policy tokens (8 constants), router markers, CLAUDE.md <=100 lines, size caps, links, secrets: kept for AGENTS.md, CLAUDE.md, the policy.
- validate-harness.js: required docs, status COMPLETE for docs, per-doc budgets, doc link/anchor walk, AP/TC/CB/DG ID counts, PITFALLS field/status/ID-preservation/duplicate-field/placeholder checks (and their self-tests, dropped with the file; the PITFALLS ID list was not kept as data because nothing records pitfalls any more), the diagnosis phrases, retry-token search in the joined docs, hooks README requirement.
- Kept: root/status checks, TOML subset parse, config values, 4 agent files (model/sandbox/effort pins, recursion ban, report cap), hooks.json wiring, AGENTS.md budget, stale-data regex, three-attempt rule check (now on AGENTS.md), secrets scan of `.codex/`, links in AGENTS.md and CLAUDE.md. Harness-maintenance skill and openai.yaml checks now run only if the skill exists.
- harness-check.js: unchanged commands (default five plus doc-link test; `--app`).

## Policy lines changed (links, file lists, command names only; no rule text)

From `docs/shared-harness/REPOSITORY-POLICY.md` (line numbers before the edits):
- L7: removed the link to `CODEX-RUNBOOK.md` from the native entry-point list.
- L8: removed the "Detailed adapters" line (links to `docs/codex-harness/02-...` and `.claude/harness/01-...`).
- L151-154 (section 9): removed four bullets naming `.claude/harness/PROJECT-FACTS.md`, `06-RECOGNITION-PROTOCOL.md`, `LESSONS.md`, `docs/codex-harness/lessons/PITFALLS.md`.
- L165: ownership row now lists only `.codex/**` (was `CODEX-RUNBOOK.md`, `.codex/**`, `docs/codex-harness/**`).
- L166: ownership row now `CLAUDE.md`, `.claude/settings*.json` (was ... `.claude/harness/01` through `05`).
Section 9 still contains the rule "Preserve obsolete/superseded history; do not silently delete it"; I did not touch it (user decision).

## Root files

- AGENTS.md: dropped the PITFALLS link twice (workflow failures; herdr step 6 now says "Report the mismatch"), replaced the runbook link with a pointer to `.codex/`.
- CLAUDE.md: R1 rewritten to "read only the code and docs that own the task", R5 and the harness-docs paragraph removed, adapter sentence no longer cites `.claude/harness/01-05`.

## Open

- Hook text: `completion-evidence-guard.js` still says "the dispatch protocol's exact PASS schema" in its message (the doc is gone; behaviour unchanged, test-hooks passes). Left as is to avoid changing hook behaviour.
