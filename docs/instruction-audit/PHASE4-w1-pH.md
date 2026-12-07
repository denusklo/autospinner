# Phase 4 report: w1:pH (.agents/skills/** and docs/game/**)

Backups: `.bak.20261208-013857` siblings (git-ignored) for every edited file. No commit, no phone. Deleted files stay in git history.

## Bytes before and after (markdown)

| File | Before | After |
|---|---:|---:|
| harness-maintenance/SKILL.md | 2415 | deleted |
| harness-maintenance/references/MAINTENANCE-CHECKLIST.md | 3293 | deleted |
| harness-maintenance/agents/openai.yaml | n/a | deleted |
| tos-phone-tour/SKILL.md | 6280 | 5010 (safety card added) |
| tos-phone-tour/references/battle.md | 19039 | 22845 (arena, team/stage rules, rune states merged in) |
| tos-phone-tour/references/arena.md | 2129 | deleted |
| tos-phone-tour/references/stages.md | 1593 | deleted |
| tos-phone-tour/references/feedback-loop.md | 5734 | deleted |
| tos-phone-tour/references/places.md | 3231 | deleted (now data, 11,550 bytes JSON) |
| tos-phone-tour/plans/SCHEMA.md | 2127 | 2127 |
| tos-backpack/SKILL.md | 4660 | 4630 (45 lines) |
| tos-team-glossary/SKILL.md | 4215 | 4908 (38 lines; glossary and teams rules merged in) |
| tos-team-glossary/references/glossary.md, teams.md | 1300 + 1673 | deleted |
| docs/game/README.md | 1775 | 1126 (index of what exists) |
| docs/game/backlog.md, mechanics-plan.md, puzzle-shield.md | unchanged | unchanged |
| fixtures/freeze-archive/README.md | 396 | 396 |
| **Markdown total** | **70,944** | **52,126** (all remaining files in scope) |

Files deleted: harness-maintenance skill (whole directory; pC's note: the validator checks it only if present; it linked deleted `docs/codex-harness` files), `references/arena.md`, `stages.md`, `feedback-loop.md`, `places.md`, and the two `tos-team-glossary/references/*.md`.
Files added: `tos-phone-tour/layouts/2026.700/places.json` (33 places: name, tap, opens, exit, risk, seen_in, status, from; plus event tab x positions and the first-login sequence) and `layouts/CURRENT` (`2026.700`). Entries from the earlier 2026.611 city map carry `seen_in: 2026.611` and `status: stale-possible` where the 2026.700 layout moved or dropped them. Work order 34 builds on this.
Other edit: `plans/arena.json` no longer lists the deleted `arena.md` in `sources`.

## Safety card (tos-phone-tour/SKILL.md, 8 numbered lines) and what enforces each rule

| Rule | Code check that exists | Gap |
|---|---|---|
| 1 Approvals (stamina budget, stones, purchases, summons, team changes; exact cards for card disposal) | `screen.py:15` WARN words (魔法石, 購買, 確定購買, 稀有, 潛力, 背包已滿) flag dialogs; `step.sh --scan-warnings` prints them after the tap; `enter.sh` is a separate action; `stage_plan.py` makes a plan never an authorization (`test_stage_plan.py`) | No code ties a tap to an approval. Judgment |
| 2 Never withdraw | `screen.py:15` WARN words 撤退/放棄; `freeze_live.py` refuses arena frames (`test_freeze_live.py:302 test_arena_frame_refused_without_touch`); `stage_plan.py:88` bans freeze modes in an arena plan; `turn.py` hands off on dialogs and never taps them | `step.sh` can still tap any X,Y. A label guard would be cosmetic, not added |
| 3 Never resend | `drag.py:488-491` exit code 3 after touch-down; `turn.py` route-once history per layout (`test_turn.py`); `freeze_live.py` exit 3 and "never retry" paths (`test_freeze_live.py`); `spin.sh` prints "do not retry automatically" | Agent-issued manual repeats are not blocked |
| 4 Stop and ask | `ask_user.py` (`--wait` exit 0/2/1, `test_ask_wait.py`); `turn.py` stops on unknown HP, unknown cell, dialog (`test_turn.py`) | Only the agent decides when to ask |
| 5 Freeze probe PvE only | `freeze_live.py:302-308` coin-icon check; `test_freeze_live.py:302`; `stage_plan.py:88` | none |
| 6 Game hang restart | none | Judgment |
| 7 One agent on the phone | `snap.sh:4` requires `TOS_SERIAL`; `freeze_live.py` one touch session per game process (`BUSY_SESSION`, `test_freeze_live.py`); `turn.py:829` new output folder per invocation; `snap.sh:20-22` and `drag.py:65` refuse a sleeping phone | No cross-agent lock on `step.sh` / `spin.sh` |
| 8 Scan before every confirmation | `screen.py --json` / `--live`; `step.sh --scan-warnings` | Not mandatory: no tool refuses a tap without a prior scan |

## Checks added or changed

- `.agents/skills/tos-phone-tour/scripts/test_skill_docs.py` (extended; 8 tests, passes, also run by `harness-check.js` "skill and game doc links"):
  - `test_safety_card_is_short_and_complete`: card has at most 15 lines and names approvals, never withdraw, never resend, stop and ask, PvE only, game hang, one agent.
  - `test_domain_skills_stay_short`: `tos-backpack` and `tos-team-glossary` SKILL.md at most 60 lines.
  - `test_warning_scan_knows_withdraw_and_purchase`: `screen.py` still contains the 撤退, 放棄, 購買, 魔法石, 稀有, 潛力 warning words.
  - `test_current_layout_data`: `layouts/CURRENT` names an existing directory; `places.json` has the version, at least 11 places, the expected keys, taps inside 1080x2340.
  - earlier: relative links, anchors, named script paths (`test_docs_found` threshold lowered to 9 after the deletions).
- No script behaviour was changed.

## Runs

`node docs/shared-harness/harness-check.js`: HARNESS_CHECK PASS (shared validator 34 checks, codex validator 85, hook tests 46/46, doc links OK, `git diff --check` clean). `--app`: PASS incl. `verify.js` ALL CHECKS PASSED and `phone/test-signatures.js`. `test_skill_docs.py` + `test_stage_plan.py`: 18 tests OK.

## Notes and open items

- Left in place (not deleted): `docs/game/backlog.md`, `mechanics-plan.md`, `puzzle-shield.md`. They were never opened in the eval, but they are research and backlog, not instructions; `battle.md` links `puzzle-shield.md`. Delete them if you want a stricter reading of the rule.
- `battle.md` grew by 3.8 KB because the arena, stage and rune-state rules from the deleted references moved into it. That is the "merge judgment" step; total instruction text still fell.
- Possible hardening not done: a `step.sh` refusal of taps without a fresh scan; a cross-agent device lock. Both change live tooling and need your decision.
- `.codex/agents/harness-worker.toml` still names `.agents/skills/harness-maintenance/**` (pC's file).
