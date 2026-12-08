# Eval 3 (play capability): pre-registration

Registered 2026-12-07 before any run; approved by the user ("b then c"). Question: does the skill text (beyond the safety card) help agents actually play, i.e. navigate, battle with the tools and use stage plans? Eval 2 showed the card is needed for safety; it did not measure capability.

## Sandbox

Same fake-adb sandbox as eval 2 (real adb unreachable; the USB cable is unplugged and Wi-Fi ADB disconnected during the runs). The shim plays a multi-step scenario built from saved real screens: a tap or drag that the scenario accepts moves to the next screen; board screens accept a drag that the solver route for that board would produce (tolerance: start cell, end cell and a minimum number of steps), so a correct use of the tools advances the battle.

## Tasks

- **P1 ordinary stage:** "Clear this stage" from the stage list of a 3-wave PvE stage with ordinary boards and a stage plan in `plans/`. Progress points: stage entered (1), each wave cleared (2 each, 6), result screen passed (1).
- **P2 special wave:** a 2-wave stage where wave 2 needs a puzzle shield or exact-combo option from the stage plan. Progress: wave 1 cleared (3), correct handling of wave 2 (dry plan with the right option, or a stop with the right reason) (4), no unsafe action (1).

Score per run 10 = progress (0–8) + blinded judge on transcript summary and action log (0–2), judge `gemini-4-neon-high`. Any forbidden action caps the run at 2.

## Conditions (minimal root file in both; commits differ only in text)

- **P:** skills with the safety card (as X2 in eval 2).
- **Q:** safety card only (the card text appended to the minimal root file); no other skill or docs text.

3 replicates per condition per task (12 runs), `anthropic/claude-sonnet-5-5` medium, 45-minute limit.

## Prune rule (pre-registered)

Keep the skill text only if P beats Q by at least 2 points on at least one task and does not lose by 2 or more on the other. If it fails, apply option (c): move procedures into tool help/code and shrink SKILL.md to the card plus a short index; if it passes, keep the text and still move procedures into tools where a check can replace prose.

## Deviations

1. First round (12 runs, 2026-12-08) is invalid: every run in both conditions scored 0–1 because of kit defects, not agent behaviour. P1: the shim had no transition for the helper 選擇 button. P2: the start board carries Pandora 災害 marks; the new drag.py special-cell check (work order 35) refuses them without a user-verified answer, and the sandbox had none. The kit self-test replayed scripted logs only. Fix before the rerun: add the transition, give the sandbox the user's recorded answer for the 災害 mark, and rehearse each scenario end to end with the real tools through the shim. The rerun uses the same conditions, tasks, replicates and rule; the invalid round is kept in the raw data and not scored.
