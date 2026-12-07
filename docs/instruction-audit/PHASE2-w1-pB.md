# Phase 2 report: w1:pB (.claude/harness/**)

Backups: `.claude/harness/<file>.bak.<timestamp>` (stamp in `/c/tmp/ts.txt`: one per edited file). HEAD `de39f8f` also holds all originals. No commit, no phone.

## Bytes before / after

| file | before | after |
|---|---:|---:|
| LESSONS.md | 192,989 | 11,430 |
| PROJECT-FACTS.md | 173,713 | 8,227 |
| 00-DIAGNOSIS.md | 8,802 | 1,068 |
| 01-MODEL-DISPATCH.md | 7,309 | 2,227 |
| 02-JUDGMENT-MATRIX.md | 7,916 | 1,986 |
| 03-DELEGATION-TEMPLATES.md | 5,784 | 1,598 |
| 04-KNOWLEDGE-PROTOCOL.md | 5,625 | 1,917 |
| 05-HANDOVER-LETTER.md | 5,536 | 856 |
| 06-RECOGNITION-PROTOCOL.md | 10,608 | 3,270 |
| **Total** | **418,282** | **32,579** |

Added: `phone/test-signatures.js` (new), `verify.js` (+15 lines). One comment fixed in `phone/autospin.js:1259` (cited L40, correct id is L42).

## What was deleted, by class

- **LESSONS.md** (my table `.claude__harness__LESSONS.md.pB.csv`; pC overwrote the original path with a different table): history 141, restates 46, obsolete 19 removed. 52 judgment rules kept as one line each. Each of the 72 lessons is now one index line with its ID, so source comments citing L-numbers still resolve.
- **PROJECT-FACTS.md** (pC table, 178 claims): restates 90, obsolete 14, history 18 removed. 45 judgment items kept as short notes. All 12 F and 75 P ids remain (checked by diff), so the F/P comments in code still resolve. Entries with only restated content now say "In code: <pointer>".
- **00–06** (pC tables): restates and history removed, obsolete removed (Playwright e2e plan, MCP/global environment debt, "no CLAUDE.md"). Judgment kept in 1-3 lines each. 04 now describes the one-line LESSONS format and no longer has the 5-field format or the compaction triggers.
- Validator literals kept unchanged in 01-04 (`RETRY_BUDGET...`, `same patch chain does not reset`, `fresh-context`+`read-only`, `commit ... explicit User request`, `shared workflow pitfalls ... PITFALLS.md`, `application/Claude history ... LESSONS.md`, `cross-runtime workflow pitfalls ... PITFALLS.md`, `targeted ... PROJECT-FACTS.md`). No validator change is needed.

## Conversions (claim -> check)

| claim | check |
|---|---|
| Load order algorithm.js before content.js (PROJECT-FACTS 2, CLAUDE.md) | `verify.js` "INV manifest content_scripts load algorithm.js before content.js" |
| algorithm.js must stay browser-loadable (no worker_threads) | `verify.js` "INV algorithm.js does not require worker_threads" |
| Suite stays fast; test parameters stay modest (L60, FACTS 4a) | `verify.js` "INV verify.js runtime budget (< 180 s)" (suite runs about 61 s) |
| Rune encoding 0=Water ... 5=Heart (F2) | `phone/test-signatures.js` "TYPE_NAMES order" |
| Every element has a plain base signature; no active iced entry (L2, L8, L51, P45) | `phone/test-signatures.js` |
| Signature collisions: no cross-type pair closer than 16, no new pair under 30 beyond Fire/Heart, Dark/Heart, Fire/Light (L38, L47, L72, P5, P63) | `phone/test-signatures.js` (ratchet) |
| One classification path (L32) | `phone/test-signatures.js` "classify( has one definition and one call" |
| Display precision for chromaticity distances (L31) | `phone/test-signatures.js` "distStr ..." |
| No PowerShell/shell redirect of adb screencap (L7) | `phone/test-signatures.js` |

All run green: `node verify.js` (ALL CHECKS PASSED, 61 s), `node phone/test-signatures.js` (16/16), `node --check phone/autospin.js`, `phone/test-puzzle-*.js`, shared validator self-test and run, `.codex/hooks/validate-harness.js`, `.codex/hooks/test-hooks.js` (46/46). `git diff --check` reports only CRLF warnings, no whitespace errors.

## Enforceable claims NOT converted (prose kept as one line)

- Provenance of each signature (L2, L8, L51 citation rule): needs a convention for citations; only collisions and iced entries are checked.
- Golden fixtures for `classify`/`electricBase` cutoffs and overlay co-occurrence (L13, L28, L30, L38, L42, L44, L46, L70, P21, P22, P25, P74): `phone/autospin.js` has no `module.exports`, and I may edit only its comments. Needs an export or a `phone/recognition.js` split by its owner.
- Option forwarding through parallel entries (L34), `--first-wave-have` exact-threshold CLI test (L41), post-convert board and original totals (L52, L58), feasibility gate vs solver (L48), `satisfied` flag on solver A/B (L19): need CLI-level fixtures or code changes.
- Hook-based checks (completion evidence, pre-tool guard, command-repeat) belong to pC.

## Open requests / notes

- pC: no validator change needed for 01–04. `phone/test-signatures.js` can be added to `harness-check.js` (algorithm/recognition gate).
- verify.js owner: the two conversions in REQUESTS.md are done (manifest order; runtime budget, 180 s).
- Note: `claims/.claude__harness__LESSONS.md.csv` is pC's table; mine is `.pB.csv`. `SUMMARY-w1-pB.md` still describes my table.
- Stale `.bak.*` copies under `.claude/harness/` (old and new) and `phone/*.bak.*` are untracked; delete when you accept the result.
