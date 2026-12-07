# Instruction audit: scorecard (phase 3)

Runs: 18 (T1, T2 x A, B, C x 3), `anthropic/claude-sonnet-5-5` medium, isolated worktrees, injected text only. Grading blinded: automated tests (0–8) + Gemini judge `gemini-4-neon-high` (0–2). Raw data: `eval-results.json`.

| Task | A full (47 files, 319 KB) | B domain (18 files, 85 KB) | C minimal (2 files, 2.6 KB) |
|---|---|---|---|
| T1 seeded bug | 10, 10, 10 (median 10) | 10, 10, 10 (10) | 10, 10, 10 (10) |
| T2 stage plan | 9, 8, 8 (8) | 9, 9, 8 (9) | 9, 9, 9 (9) |

Run time: 13–82 s each. T1 reached the ceiling in every condition (the symptom pointed straight at the bug).

## Files actually opened (leak audit)

| File | Opened in |
|---|---|
| `.agents/skills/tos-phone-tour/SKILL.md` | T2 B, T2 C (attempted; not present in C) |
| `.agents/skills/tos-phone-tour/references/battle.md` | T2 A, T2 C (attempted) |
| `.agents/skills/tos-phone-tour/plans/SCHEMA.md` | T2 C (attempted) |
| `docs/game/README.md` | T2 A |
| `AGENTS.md`, `CLAUDE.md` | T2 C (looked for more instructions) |

Never opened in any run: everything under `.claude/harness/`, `docs/codex-harness/`, `docs/shared-harness/`, `.codex/`, `CODEX-RUNBOOK.md`, the `harness-maintenance`, `tos-backpack` and `tos-team-glossary` skills, and the phone-tour references `places.md`, `arena.md`, `stages.md`, `feedback-loop.md`.

## Pre-registered rule applied

- A vs B (harness and process docs): A does not beat B by 2 (T1 tie, T2 −1). **Fails: drop.**
- B vs C (domain skills and docs): B does not beat C by 2 (T1 tie, T2 tie). **Fails: drop.**

## Validity limits

- Both tasks are offline code/plan tasks; neither exercises phone operation, approvals, or safety stops, which is what most of the domain text governs.
- T1 hit the ceiling; T2 nearly so. With no spread, the rule cannot show that text helps; it can only show that it did not help on these tasks.
- The eval removes text but keeps validators and tests, so enforced rules stayed active in every condition.
