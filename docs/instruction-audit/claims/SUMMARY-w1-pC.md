# Claim-table summary: pane w1:pC (.claude/harness/**)

Scope: 9 tracked files under .claude/harness/ (bytes as of commit de39f8f working tree). Tables: docs/instruction-audit/claims/.claude__harness__<name>.csv (dotfile-prefixed names; use ls -a). No instruction file edited, offline, no commit.

## Per file

| file | bytes | claims | restates | enforceable | judgment | obsolete | history |
|---|---|---|---|---|---|---|---|
| 00-DIAGNOSIS.md | 8802 | 25 | 7 | 1 | 6 | 2 | 9 |
| 01-MODEL-DISPATCH.md | 7309 | 23 | 11 | 0 | 12 | 0 | 0 |
| 02-JUDGMENT-MATRIX.md | 7916 | 20 | 11 | 1 | 8 | 0 | 0 |
| 03-DELEGATION-TEMPLATES.md | 5784 | 11 | 3 | 0 | 8 | 0 | 0 |
| 04-KNOWLEDGE-PROTOCOL.md | 5625 | 19 | 7 | 4 | 8 | 0 | 0 |
| 05-HANDOVER-LETTER.md | 5536 | 13 | 0 | 0 | 9 | 1 | 3 |
| 06-RECOGNITION-PROTOCOL.md | 10608 | 27 | 7 | 2 | 18 | 0 | 0 |
| PROJECT-FACTS.md | 173713 | 178 | 90 | 11 | 45 | 14 | 18 |
| LESSONS.md | 192989 | 215 | 42 | 10 | 16 | 4 | 143 |
| **total** | 418282 | 531 | 178 | 29 | 130 | 21 | 173 |

## Who reads each file (code/tests/validators)

- **00-DIAGNOSIS.md**: No code/validator reads it. Prose refs: CLAUDE.md routing table, 05-HANDOVER, docs/shared-harness policy list.
- **01-MODEL-DISPATCH.md**: READ by docs/shared-harness/validate-shared-harness.js (lines 25,88-90,142-146,162: required literals RETRY_BUDGET/"same patch chain does not reset"/fresh-context+read-only; forbidden small-change exemption regex; 450-line/32KiB/500-col caps; local links). Update validator before deleting or shrinking.
- **02-JUDGMENT-MATRIX.md**: READ by validate-shared-harness.js (lines 26,90-91,155-158: forbidden exemption/routing regexes; required "application/Claude history ... LESSONS.md" and "cross-runtime workflow pitfalls ... PITFALLS.md"; size caps).
- **03-DELEGATION-TEMPLATES.md**: READ by validate-shared-harness.js (lines 27,94,153-154: required "targeted ... PROJECT-FACTS.md"; forbidden "first read ... PROJECT-FACTS.md"; size caps).
- **04-KNOWLEDGE-PROTOCOL.md**: READ by validate-shared-harness.js (lines 28,92,147-149: required commit-explicit-User-request and shared-pitfalls->PITFALLS.md; forbidden "must be an independent commit"; size caps). Also .codex hooks list harness paths in prose only.
- **05-HANDOVER-LETTER.md**: No code/validator reads it. Referenced by CLAUDE.md routing table and PROJECT-FACTS 4c.
- **06-RECOGNITION-PROTOCOL.md**: No validator. Referenced by CLAUDE.md routing, docs/shared-harness/REPOSITORY-POLICY.md:152, CODEX-RUNBOOK.md:80 (policy names it as a knowledge-owner store; update policy before deleting).
- **PROJECT-FACTS.md**: No validator reads content. Pointers: CLAUDE.md R1/R2, policy:151, CODEX-RUNBOOK.md:14,79, completion docs; code COMMENTS cite F4/F9/P6/P9/P10/P14/P16/P24/P32/P33/P37 (algorithm.js lines 4,17,37,57,1018,1024,1289,1911,2223,2344; content.js:1024) - dangling after deletion. Validator requires only that CLAUDE.md/03 text mention "targeted PROJECT-FACTS.md".
- **LESSONS.md**: No validator reads content. Pointers: CLAUDE.md R1/R5, policy:153 ("historical evidence; do not load wholesale") and policy:155 ("preserve obsolete/superseded history; do not silently delete it"). Code comments cite L-ids (algorithm.js:1172,1203,1432,1597,2516,2863,2982,3109; phone/autospin.js:381,442,643) - dangling after deletion.

## Notes for phase 2

- **Untracked backups**: 9 `.bak.` copies under .claude/harness/ (one each for 01-04, LESSONS x2, PROJECT-FACTS x3) are untracked sibling backups (git ls-files lists only the 9 files above); duplicates of tracked text, not instructions, so no CSV. They can be deleted freely once reviewed (not touched here).
- **Rule violations by the files themselves** (04-KNOWLEDGE-PROTOCOL.md:51-53 compaction triggers): LESSONS 582 lines/72 entries (limit 150/20), PROJECT-FACTS 215 lines (limit 120); CLAUDE.md 66 lines passes. Nobody enforces these today.
- **PROJECT-FACTS is mostly a change log**: 90 restates + 18 history + 14 obsolete of 178 claims. Stale anchors found: class-line overview (Board:6 ... DoraSolver:983 vs real 163...1300, BoardSimulator:863 vs 1020), Node v20.19.6 (real v22.19.0), 9-name export list (real 33 names), "no automated test framework", duplicate id P56 (lines 182 and 185), P55-P59 out of order.
- **Verified live**: node verify.js = 262 PASS, ALL CHECKS PASSED, 64s (matches the 262 quoted in PROJECT-FACTS:37).
- **Policy caveat**: docs/shared-harness/REPOSITORY-POLICY.md:155 says preserve obsolete/superseded history; deleting LESSONS/FACTS history needs a policy edit with approval (git history is the AGENTS.md backup route).
- **Recognition facts cannot be deleted safely yet**: phone/autospin.js has no module.exports, so SIGNATURES/classify logic has no test; most P22-P71 calibration claims are 'restates' of table values in code but the calibration (not the prose) is what would regress. A golden-fixture recognition test is the single enabler.
- **Claim-length**: 22 claims over 25 words were truncated with an ellipsis; claims for dense P-rows are grouped (one P row = 1-6 claims), not exhaustive per sub-sentence. History rows for LESSONS cover the Symptom/Root cause/Evidence span of each entry as one claim.
- **Verification depth**: 'restates'/'obsolete' evidence was checked by grep against algorithm.js, phone/autospin.js, phone/parallel.js, content.js, manifest.json, verify.js (line numbers from the working tree). Not verifiable offline (device, game-side behaviour, live captures): marked judgment, most with 'uncertain:' where the code side was checked but the game side was not.

## Top enforceable conversions (by value)

1. **Recognition golden-fixture test** (phone/recognition.js export of classify/classifyBoardCell + test over phone/datasets/labelled and archived captures). Covers P5, P22, P25-P28, P39-P40, P43-P45, P56, P62-P63, P65-P69, P71, L30, L35, L38, L46-L47, L68 (~20 claims) and lets the 100-plus calibration rows go.
2. **Size/format lint for the harness docs** in docs/shared-harness/validate-shared-harness.js: CLAUDE.md <=100 lines, LESSONS entry format (5 fields, <=10 lines) and 20 entries/150 lines, PROJECT-FACTS <=120 lines and non-empty verification cell (00:55, 04:27-36, 04:43, 04:51-53, L-file row). Currently violated; either enforce or drop the rule.
3. **verify.js runtime budget assertion** (L60, PROJECT-FACTS:37 REA/DC/CP/CA beam values): fail above ~120s total (now 64s).
4. **manifest load-order assertion** in verify.js (PROJECT-FACTS:12): content_scripts js == [algorithm.js, content.js].
5. **Owed-count helper extraction** into algorithm.js plus unit tests (P48, L52): counters for clear-all/reserve/shield/curse currently live in phone/autospin.js and phone/parallel.js, only live-tested.
6. **Pre-solve gate property test** (P41/P42, L48): gate says feasible implies TargetPlanner/DoraSolver can satisfy; gate needs extraction from autospin.js.
7. **algorithm.js change guard** (02 DoD-4/PROJECT-FACTS:37): completion check requires verify.js evidence when algorithm.js is in the diff; legacy-solver golden outputs in verify.js.
8. **Pairwise signature-distance lint** (P5, P63, P69): enabled SIGNATURES/BRIAR entries keep a minimum margin or carry a documented ambiguity flag.
