# Claim-table summary, pane w1:pB

## .claude/harness/LESSONS.md

- Size: 192,989 bytes, 582 lines, 72 lessons (L1-L72), at HEAD de39f8f. Table: `docs/instruction-audit/claims/.claude__harness__LESSONS.md.csv` (283 claims).
- Granularity: each lesson is split into 3-5 claims: cause (symptom plus root cause), fix, rule (Lesson bullet), and evidence plus affected files. I did not split one bullet into several sentences.

| class | claims |
|---|---|
| history | 141 |
| restates | 46 |
| judgment | 52 |
| enforceable | 25 |
| obsolete | 19 |

Most bytes are history (symptom, cause, evidence, affected files; not measured exactly). The portable instruction content is the "Lesson" bullet of each entry.

### Who reads the file
- No validator or hook opens `LESSONS.md`. `docs/shared-harness/validate-shared-harness.js` (lines 91, 156, 206) checks only text in `02-JUDGMENT-MATRIX.md` that mentions it. `.codex/hooks/*.js` do not mention it. Its path is not in the `REQUIRED` list.
- Prose pointers (update before deletion): `CLAUDE.md:34,38,60-61`, `docs/shared-harness/REPOSITORY-POLICY.md:153`, `docs/game/README.md:14`, `docs/codex-harness/00-README.md`, `lessons/README.md`, `lessons/PITFALLS.md`, `.claude/harness/02,04,05,06`, `PROJECT-FACTS.md`. The regex at `validate-shared-harness.js:91,156,206` requires "pitfalls -> LESSONS.md" text in `02-JUDGMENT-MATRIX.md`, so changing that routing text needs a validator update.
- Source comments cite lesson IDs (about 18 sites in `phone/autospin.js`, 1 in `algorithm.js:1172`): L2, L8, L11, L12, L17, L18, L32, L34, L37-L47, L61, L62, L68, L70. If lessons are deleted, these comments dangle. One is wrong: `autospin.js:1259` says L40 for the L42 cutoff.

### Defects found
- L34 has no "Affected files" line. It appears as a second one inside L39 (line ~297).
- Many entries cite PROJECT-FACTS P-numbers and "scratchpad" probe files that are not in the repo. The evidence cannot be re-checked.
- `verify.js` has no check labelled MD1-MD3 (L25 cites them). HZ, SH, CU3, CA, PW, REA, CP, DC and PB labels exist.
- Obsolete (19 claims): fixes that later lessons replaced (L9/L10 timing theory, L15 consistency vote, L36 shield as FROZEN, L38/L39/L46 g-b discriminator replaced by r-b gate 30 in L47, L63 capture after release, L67/L69 briar tables, L35 "not rewritten" mitigation, L61 revert undone by L62).
- Uncertain claims (marked `uncertain:`) were not re-grepped: L11 touch mechanism, L15 `--shock-bases`, L20 abort text, L48 shield/curse feasibility lines.

### Top enforceable conversions
1. `phone/test-signatures.js` (new, wired into `verify.js`): every active SIGNATURES entry needs a provenance citation. Minimum cross-type distance, and no unmeasured entry (L2, L8, L51, L72).
2. `phone/test-classify-fixtures.js` (new): replay archived confirmed boards and recorded sample sets through `classify()`, `electricBase()`, `classifyBoardCell()`. Assert all cells correct, winning margins, and brightness invariance. Replaces L28, L30, L31, L38, L39, L42, L44, L46, L47, L50, L70 and their rule text.
3. Lint: only `classifyBoardCell` calls `classify(` in `readBoardFromScreen` (L32).
4. Option-forwarding test: each parallel entry passes unknown option keys to workers (L34).
5. CLI-level tests with `--convert` that assert both the escalation trigger and the final gate read the post-conversion board and original totals (L52, L58), and a `--first-wave-have` exact-threshold case (L41).
6. Solver A/B helper API returns a `satisfied` flag next to the score (L19). A time budget on `verify.js` (L60).
7. Lint for adb/MSYS path pitfalls (L7, L23).

### Delete or compress guidance (for phase 2, not done here)
- Delete: obsolete and history claims, the latter kept in git history. About 160 claims.
- Keep as short rules: about 50 judgment items. Many are general debugging advice that a strong model already follows ("measure first", "ask the user"); the ablation eval should test these.
- Nothing was edited or deleted. Offline, no commit.
