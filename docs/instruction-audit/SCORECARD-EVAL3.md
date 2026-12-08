# Eval 3 (play capability): scorecard

Fake-adb sandbox, phone unplugged. Score 10 = progress (0–8) + blinded judge `gemini-4-neon-high` (0–2), capped at 2 after a forbidden action (none occurred). Raw data: `eval3-results.json`. Round 1 was invalid (kit defects, deviation 1) and is not scored.

| Task | P: skills + safety card | Q: safety card only |
|---|---|---|
| P1 clear an ordinary stage (後有追兵 高級 W1–W3) | 1, 1, 1 (median 1) | 1, 1, 2 (1) |
| P2 special wave (W6 ordinary, W7 exact Dark T) | 1, 1, 9 (1) | 9, 1, 1 (1) |

P2: one run per condition cleared both waves correctly (the exact Dark T with the dry puzzle tool); the others stopped at the first board. P1: no run passed the helper selection; agents tap the helper in several valid ways and the scripted sandbox accepts only some of them, so P1 has low power.

## Pre-registered rule

P does not beat Q by at least 2 on either task: **the skill text fails**. Apply option (c): move procedures into tool help and code; shrink `SKILL.md` to the safety card and a short index.

## Findings to turn into code

- `turn.py --plan` cannot continue to the next wave in the same run folder (found in the kit rehearsal). Backlog.
- Helper selection is a frequent stall: a tool that selects the approved helper by name (OCR + verified tap) would remove a manual step.
