# Claim tables: .agents/skills/**/*.md (pane w1:pH)

Phase 1 only. No instruction file was edited. CSVs are in this folder, named by path with `/` replaced by `__` (names start with a dot, so use `ls -a`). Rows with long claims were split at `;` to keep each claim at 25 words or fewer, so counts are per row.

| File | Bytes | restates | enforceable | judgment | obsolete | history | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| .agents/skills/harness-maintenance/SKILL.md | 5934 | 9 | 3 | 11 | 0 | 0 | 23 |
| .agents/skills/harness-maintenance/references/MAINTENANCE-CHECKLIST.md | 8311 | 16 | 4 | 17 | 0 | 0 | 37 |
| .agents/skills/tos-backpack/SKILL.md | 8792 | 11 | 2 | 29 | 0 | 6 | 48 |
| .agents/skills/tos-phone-tour/plans/SCHEMA.md | 7683 | 26 | 1 | 9 | 0 | 1 | 37 |
| .agents/skills/tos-phone-tour/references/arena.md | 3935 | 1 | 1 | 17 | 0 | 4 | 23 |
| .agents/skills/tos-phone-tour/scripts/fixtures/freeze-archive/README.md | 2167 | 4 | 1 | 0 | 0 | 2 | 7 |
| .agents/skills/tos-phone-tour/SKILL.md | 8881 | 12 | 1 | 22 | 0 | 0 | 35 |
| .agents/skills/tos-phone-tour/references/feedback-loop.md | 22026 | 40 | 1 | 8 | 0 | 2 | 51 |
| .agents/skills/tos-phone-tour/references/places.md | 14531 | 4 | 0 | 15 | 0 | 12 | 31 |
| .agents/skills/tos-phone-tour/references/stages.md | 11402 | 1 | 1 | 7 | 0 | 8 | 17 |
| .agents/skills/tos-phone-tour/references/battle.md | 78411 | 118 | 1 | 40 | 1 | 14 | 174 |
| .agents/skills/tos-team-glossary/SKILL.md | 12643 | 35 | 0 | 8 | 0 | 0 | 43 |
| .agents/skills/tos-team-glossary/references/glossary.md | 4873 | 6 | 0 | 4 | 0 | 3 | 13 |
| .agents/skills/tos-team-glossary/references/teams.md | 3889 | 8 | 0 | 5 | 0 | 3 | 16 |
| **Total (14 files)** | 193478 | 291 | 16 | 192 | 1 | 55 | 555 |

## Who reads these files (validator updates needed before deletion)

- `harness-maintenance/SKILL.md` and `references/MAINTENANCE-CHECKLIST.md`: `.codex/hooks/validate-harness.js` lists both in REQUIRED (lines 21-22), checks the SKILL frontmatter, the "Allowed files / Forbidden files / Verification" words (:227-236), a size budget for SKILL.md (:246) and the markdown links of both (:250-262). `.codex/agents/fresh-context-reviewer.toml:16` and `harness-worker.toml:19` also name the skill. Deleting either file needs the validator and these two agent files updated. `agents/openai.yaml` (not markdown) is also required there (:23, :238-242).
- `tos-phone-tour/references/arena.md`: cited as a source in `plans/arena.json:5` (a string only; `stage_plan.py` does not open it).
- `tos-phone-tour/references/battle.md`: named in a comment at `phone/autospin.js:12`. No code opens it.
- `tos-phone-tour/references/glossary.md`: no reader (the match in `test_glossary.py:411` is a temp output file with the same name).
- `freeze-archive/README.md`: no reader. Its fixtures are read by `freeze_probe.py:16`, `test_freeze_probe.py`, `test_drag_profiles.py:373`.
- All other files (tos-backpack, tos-phone-tour SKILL, SCHEMA, feedback-loop, places, stages, tos-team-glossary SKILL, glossary, teams): no code, test or validator reads them. Only `AGENTS.md` and other markdown link to them.
- No validator checks any `tos-*` skill markdown, not even for dead links. Many links point into `phone/screenshots/`, which is gitignored, so they are dead in a clean clone.

## Top enforceable conversions

1. **Extend the markdown link check in `.codex/hooks/validate-harness.js` (:250-262) to every `.agents/skills/**/*.md`**, with an allowlist for gitignored `phone/screenshots/` evidence. Covers the link definitions in arena.md, stages.md and the many inline evidence links.
2. **Wire the pre-confirmation scan as a tool guard.** The rule "scan a fresh full screenshot with `screen.py --json` before every 確定" appears in at least 6 places (phone-tour SKILL, battle.md twice, places.md, tos-backpack, SCHEMA.md and team-glossary link to it). `step.sh` could refuse a tap with a confirm label unless a newer `screen.py` JSON exists in the run directory; test in `test_guards.py`. Judgment about the image content remains.
3. **Assert the archived gate fractions** (battle.md:289-295 table: 17.469 %, 0.012 %, 0 %, 100 %, 21.840 %) in `test_tolerant_gate.py`, then delete the table.
4. **Replace the harness-maintenance checklist items with validator checks:** ID continuity against `git HEAD` for compaction (checklist :99-105), duplicate fields per record, non-placeholder expiry (:65-76). The ID format, field presence, status values and 500-character lines are already enforced (`validate-harness.js:129-147`, :245).
5. **One wrapper for the verification commands** now repeated in AGENTS.md and harness-maintenance SKILL.md:80-90 (five `node` commands plus `git diff --check`).
6. **Pin the freeze-archive fixture facts** (SHA-256 `f96b6c92...`, 27 source rows) in `test_freeze_probe.py`; delete the prose in the fixture README.
7. **Fail `build_portrait_dataset.py --pairs` on a missing slot, bad layout, or bad `center_y`** (tos-backpack SKILL.md:30), if not already covered by a test.
8. **Doc-constant drift test:** a small test that parses the numeric limits in battle.md and SCHEMA.md (spin.sh option ranges, profile table, 3 s / 8 s / 1 s limits, 20/60 s freeze deadline) and compares them to `spin.sh`, `touch_profile.py`, `drag.py:24-33` and `freeze_live.py:48-57`. Faster: delete the prose, since the code is the source.

## Findings

- **battle.md is 78 KB. 118 of 174 rows restate code.** Lines 151-165 (the freeze guard, orb detector and demo paragraphs) are about 40 KB of detail that restates `freeze_live.py`, `orb_count.py` and `test_freeze_live.py`. They are the largest deletion candidate. Judgment content that must survive: the arena ban, "never resend after uncertain drag", "never withdraw", approval gates, shield-to-flag table (:218-232).
- **Obsolete / wrong:** battle.md:301 says `rune_gate.py` "is an unused experiment". `phone/tools/build_drag_identity.py:11` imports `descriptor` from it, and `test_rune_gate.py` exists. Only "not a dispatch path" holds.
- **Codex-specific:** both harness-maintenance files describe the Codex harness (`.codex` hooks, fresh-context-reviewer). AGENTS.md says pi is the active agent and Codex is legacy. They are still valid for a Codex run, so they were not marked obsolete. Under condition A/B/C of the eval they are harness docs, not domain docs.
- **History rows (55):** dated observations (UI coordinates per season, 2026-12-03/04 results, timings, yields). They are not instructions. Candidates: places.md (city map, 2026.700 tables), stages.md (all tables), arena.md (2026-12-03 result), tos-backpack (samples).
- **Duplication:** the pre-confirm scan, "never repeat an uncertain move", "ask the user for unknown runes" and the approval gates each appear in 4 to 7 files.
- Coordinates in prose (e.g. places.md, backpack SKILL.md) are classed `judgment` (drift risk, must be read from the live screen) or `history`. `prep.sh:13-16` and `enter.sh:6` do carry the prep and entry taps, so those rows are `restates`.

## Verification depth (honest limits)

I checked these against code: `spin.sh` option rules, `touch_profile.py`, `drag.py` constants and exit codes, `freeze_live.py` constants/guard tokens/PvE coin check/0.55 and 0.07 thresholds, `turn.py` defaults and ranges, `stage_plan.py` rules, `ask_user.py` timeouts and exit codes, `orb_count.py` thresholds, `wave_id.py` crop sizes and digest, `labelled.py` sources and 50 MB limit, `match_portrait.py` 0.45, `feedback.py` 0.70 and the two spot checks, `known_states.py`, `inventory.py` subcommands, `card_identity.py` edit limit, `teams.py`/`glossary.py` exit 2, `validate-harness.js` checks. Several `restates` rows for long behavioural paragraphs (freeze guard timing, demo summary fields, turn loop post-release handling, feedback collector columns) cite the owning file or function and were confirmed by names, comments and constants, not by reading every branch; their `evidence` cell has no exact line when the code is spread out. Re-check those before deleting prose. I did not run any test suite and did not run the validators.
