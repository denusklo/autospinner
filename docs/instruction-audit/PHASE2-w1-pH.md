# Phase 2 report: w1:pH (.agents/skills/** and docs/game/**)

Backups: one `.bak.20261208-001354` sibling per edited file (git-ignored). No commit, no phone.

## Bytes before and after

| File | Before | After |
|---|---:|---:|
| harness-maintenance/SKILL.md | 5934 | 2415 |
| harness-maintenance/references/MAINTENANCE-CHECKLIST.md | 8311 | 3293 |
| tos-backpack/SKILL.md | 8792 | 4660 |
| tos-phone-tour/SKILL.md | 8881 | 6280 |
| tos-phone-tour/plans/SCHEMA.md | 7683 | 2127 |
| tos-phone-tour/references/arena.md | 3935 | 2129 |
| tos-phone-tour/references/battle.md | 78411 | 19039 |
| tos-phone-tour/references/feedback-loop.md | 22026 | 5734 |
| tos-phone-tour/references/places.md | 14531 | 3231 |
| tos-phone-tour/references/stages.md | 11402 | 1593 |
| tos-phone-tour/scripts/fixtures/freeze-archive/README.md | 2167 | 396 |
| tos-team-glossary/SKILL.md | 12643 | 4215 |
| tos-team-glossary/references/glossary.md | 4873 | 1300 |
| tos-team-glossary/references/teams.md | 3889 | 1673 |
| docs/game/README.md | 2120 | 1775 |
| docs/game/backlog.md | 5042 | 1543 |
| docs/game/mechanics-plan.md | 15552 | 7989 |
| docs/game/puzzle-shield.md | 3463 | 1530 |
| **Total** | **219,655** | **70,922** (-68%) |

## Deletions by class

- restates (291 rows in the skills tables, plus the restating rows in docs/game): deleted. Where useful, one pointer to the owning script or test remains (battle.md header, SCHEMA.md, puzzle-shield.md, SKILL.md).
- obsolete: battle.md "rune_gate.py is unused" removed (it is imported by `phone/tools/build_drag_identity.py`); backlog.md built or queued items (orb counter, review page, wave detection, `ask_user --wait`, puzzle solver) removed; mechanics-plan.md broken `phone/screenshots/../` links fixed.
- history (55 rows plus docs/game tables): deleted all dated tables, results, coordinates by season, OCR measurements, stage tables, demo-team and lineup tables, "Done" and "Game tasks" tables.
- judgment: kept and shortened (approval gates, never withdraw, never resend, stop-and-ask, rune state vocabulary and handling rules, shield-to-flag table, freeze arena ban, calibration approval, visual compare before send, mechanics research rules).

## Conversions (enforceable)

| Claim | Check |
|---|---|
| Relative links and anchors in skill and docs/game markdown resolve (arena.md and stages.md link definitions, cross-skill links, README index) | `.agents/skills/tos-phone-tour/scripts/test_skill_docs.py: test_relative_links_and_anchors_resolve` (new; passes) |
| Script and data paths named in backticks exist (battle.md, feedback-loop.md, puzzle-shield.md and others) | same file: `test_named_script_paths_exist` (new; passes) |
| Pitfall IDs, fields, status, 500-char lines, links of harness-maintenance docs | already in `.codex/hooks/validate-harness.js` (:129-147, :245, :250-262); prose removed |
| Option ranges, profile table, gate thresholds, freeze limits, exit codes | already code: `spin.sh`, `touch_profile.py`, `drag.py`, `freeze_live.py`, `stage_plan.py`, `ask_user.py`; prose removed, header of battle.md points to them |

## Not converted (prose kept or dropped without a check)

- Pre-confirmation scan guard in `step.sh` (suggested in phase 1): not built. The rule stays as judgment text.
- Gate-fraction table (battle.md old :289-295) was deleted as history/enforceable without adding the assertion to `test_tolerant_gate.py`. `test_tolerant_gate.py` already prints the fractions and asserts the 25% rule; it does not pin the five numbers.
- Freeze-archive fixture SHA and 27 source rows: README prose deleted; `freeze_probe.py --archive` and `test_freeze_probe.py:110` already check the SHA, the row list is not asserted.
- Checklist compaction rules (ID continuity against HEAD, duplicate fields, placeholder expiry): see REQUESTS.md item 2; one line of prose kept.

## Verification run

- `node docs/shared-harness/validate-shared-harness.js --self-test`: PASS 7/7.
- `node docs/shared-harness/validate-shared-harness.js`: PASS checks=85.
- `node .codex/hooks/validate-harness.js`: PASS checks=139 warnings=0.
- `node .codex/hooks/test-hooks.js`: PASS 46/46.
- `git diff --check`: exit 0 (CRLF notices only).
- `test_skill_docs.py` and `test_stage_plan.py`: 14 tests OK.
- tos-team-glossary suite: 56 tests; 1 error under the default cp1252 console (`UnicodeEncodeError` in `inventory.py:587`, test_card_numbers); `test_card_numbers` passes 30/30 with `PYTHONIOENCODING=utf-8`. Unrelated to this change.

## Open requests

See `docs/instruction-audit/REQUESTS.md`, section "From w1:pH" (3 items for w1:pC).

## Risks for the eval

battle.md lost the long freeze-guard, orb-detector and demo-summary detail (about 40 KB). Agents must now read `freeze_live.py --help` and the code. Old coordinate tables in places.md are gone; agents must read labels on screen.
