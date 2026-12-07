# Phase 4 report: w1:pB (.claude/harness, source comments)

## Files deleted (bytes before, from the phase 2 state; after = 0)

| file | bytes |
|---|---:|
| .claude/harness/00-DIAGNOSIS.md | 1,068 |
| .claude/harness/01-MODEL-DISPATCH.md | 2,227 |
| .claude/harness/02-JUDGMENT-MATRIX.md | 1,986 |
| .claude/harness/03-DELEGATION-TEMPLATES.md | 1,598 |
| .claude/harness/04-KNOWLEDGE-PROTOCOL.md | 1,917 |
| .claude/harness/05-HANDOVER-LETTER.md | 856 |
| .claude/harness/06-RECOGNITION-PROTOCOL.md | 3,270 |
| .claude/harness/LESSONS.md | 11,430 |
| .claude/harness/PROJECT-FACTS.md | 8,227 |
| **Total** | **32,579** |

01–04 were deleted after pC removed every `.claude/harness` read from `validate-shared-harness.js` (REQUESTS.md, Phase 4). Git history (`de39f8f`, `12eaf71`) holds all text. `.bak.*` copies in `.claude/harness/` are untracked; delete when accepted.

## Source comments (inline reasons instead of lesson/fact ids)

Removed every `PROJECT-FACTS`, `LESSONS` and `L/P/F<number>` citation from comments (and two test labels) in `algorithm.js` (86 lines), `phone/autospin.js` (131), `phone/parallel.js` (13), `verify.js` (35), `content.js` (1), `phone/test-signatures.js` (15). The explanatory sentence next to each citation stays, so the reason is inline. Comment lines only; no code line changed (`node --check` passes, `verify.js` passes). A few lines were reworded by hand where removing the id left a gap (`phone/autospin.js:306` now says "Real-game channel: demo account only...", `algorithm.js:1017` names the spec encoding swap, `content.js:1023`).

Check: `grep -nE "PROJECT-FACTS|LESSONS|\b[LPF][0-9]{1,2}\b"` over these six files returns nothing. Some comments still use the words "earlier" or "the original" where an id used to be; they are harmless.

## Readers of the deleted files

No code, test or validator reads `.claude/harness/*` any more: `grep` over `*.js *.py *.json *.toml` (excluding backups and the eval worktrees) finds none. No tracked prose points there either: `grep` finds no `claude/harness`, `PROJECT-FACTS` or `LESSONS` in CLAUDE.md, AGENTS.md or docs/game/README.md. `test_skill_docs.py` and `harness-check.js` pass.

## Checks run

`node docs/shared-harness/harness-check.js` PASS (shared validator 34 checks, codex validator 85, hook tests 46/46, skill/game doc links, `git diff --check`); `harness-check.js --app` PASS (syntax of 4 files, `phone/test-signatures.js`, `verify.js`); `node verify.js` ALL CHECKS PASSED (73 s); `node phone/test-signatures.js` pass.

## Checks changed

None added or removed by pB in phase 4. The test labels in `verify.js` and `phone/test-signatures.js` lost their id suffixes only.
