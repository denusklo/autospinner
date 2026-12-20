# Enter a stage (work order 95)

`scripts/stage_entry.py` replaces the hand-made entry script of the stone run (`enter.sh SUB ROW_Y` with its checker). It does ONE checked sequence from the stage row to the 確定 tap and stops with one line at the first thing that is not as expected. **Replay-proven only until the first supervised live run** (REPORT, section WO95).

What went wrong with the hand-made script in two days, and what stops it now:

| Failure (2026-12-16/17) | Stop |
|---|---|
| it tapped on over the dialog 背包上限已滿 (helper slot, swipes, 確定 place) | step 2: a dialog, a refill offer or an error after the row tap = `STOP step 2 row tap: screen is dialog (dialog: ...)`, no input after it |
| it entered with team 1-29, the slot the user had left | step 3: label, leader skill and leader portrait must be those of `--team`; no switch without `--select-team X,Y` |
| it took a helper without a rule | step 4: `--helper` names (the dialog name decides), `--require-official`, the slot must show the face of the dialog |
| it entered on a sheet with an unknown that killed the run | step 0 and step 6: `stage_plan.py check PLAN --entry` (before any input, and again with the stage reading) |
| the OCR dropped glyphs of the stage name | step 1: a dropped glyph is tolerated (a third of the name), a second row that reads alike is `ambiguous` |

## Before you start

1. The stage list (選擇關卡) is open and the row of the stage is in view. Nobody else touches the phone (one controller per device; pin the serial: `TOS_SERIAL` or `--serial`).
2. You have the approvals (stamina budget, coin fee, the team, the helper rule). The tool never refills, never buys, never spends a stone.
3. You have the plan with its play sheet (`heart_run.py PLAN --show`; `diva-hell` and `forged-witch` have one) or you ask for the degraded mode `--no-sheet` (the summary says NO SHEET and the stop rules of the plan and LESSONS.md apply).
4. A team profile with `text_complete: true` (`teams/ID.json`), or the commander's decision `--team-incomplete-ok` (1-29 has one open gap). You have looked at the team strip yourself: members 2 to 5 are never read by the tool, so `--members-by-eye` is required (step 0 refuses without it).
5. A NEW, EMPTY `--out` folder for every attempt. There is no resume: a used folder is refused and no state of an earlier attempt is read.
6. Backpack space: a full backpack blocks every entry (the dialog 背包上限已滿 stops step 2). Read the card count first, and before a run of several stages count the places that the whole run needs. Freeing space is the user's (card operations).
7. The team: the user may leave another team selected. Verify the approved team on 戰鬥準備 before every entry (the tool checks it in step 3; you still look at the strip).

## The command

```
S=.agents/skills/tos-phone-tour/scripts
TOS_SERIAL=SERIAL .venv/Scripts/python $S/stage_entry.py --out phone/screenshots/RUN/entry \
  --stage "遙古獸鳴‧木" --stamina 15 --fee 200000 --team 1-29 --helper "公主 ‧ 夜刀神十香" --require-official --members-by-eye --plan PLAN-OF-THIS-STAGE
```

* `--dry` reads the stage list and the plan, sends NO input: use it first (the row, the stamina, the fee, the coins).
* Without `--confirm` the entry ends on 戰鬥準備 with the last look done and `READY: all checks passed`. To enter, make the one hand input above and run the command again in a NEW folder with `--confirm` (and `--reading FILE` if you have a corrected stage reading). There is no `--resume`.
* `--require-official`: the official helper is the only acceptable one (a friend or guild copy of the card is never taken; the dialog must show no UID). Without it `--prefer` only orders the rows of one page and the SUMMARY names the `helper_mark`.
* `--stage` is the name as the row shows it (the OCR may drop a glyph); `--level "Lv. 1"` names the level text that must be on the row; `--replay` allows a CLEAR row (the default is only NEW stages).
* `--helper` takes the FULL dialog name(s), best first: `"公主 ‧ 夜刀神十香"`. A shorter text does not match it. A helper of a PLAYER (friend, guild) is opened by its row (the row tap needs a helper row at the place that was read, with its badge; the card is decided by the name in the dialog). The first page of the list that has a listed helper decides; inside that page the order is the name order, then `--prefer`, then the top-most row. At most 10 pages are read. The helper filter of the list is never touched.
* Outputs in `--out`: `taps.log` (every input of the entry, the SEND line before it), `entry.log` (FLAGS, the lines and the SUMMARY), `entry.json` (the state at the end, never read back), `helper-face.png`, `frames/` (the frames of the decisions), `stage-info/` (the walk of `stage_info.py` with its own `taps.log`), `sheet-check.txt`.

## Hand inputs (the only ones)

The tool never sends BACK or a key event (they can leave a paid state), so after READY and after a stop in steps 5 to 7 the phone stays on 戰鬥準備 of the stage. To try again you need exactly ONE hand input, and the tool prints it itself (`HAND INPUT ...`):

| Screen | Input | Why | Check |
|---|---|---|---|
| 戰鬥準備 of the stage (no dialog) | the round back arrow left of the title 戰鬥準備, about (108,293), ONE tap | the stage list is the only start of the tool; READY and a stop on the stage reading leave the phone on 戰鬥準備 | a capture before (戰鬥準備 of the stage, no dialog), a capture after: the stage list shows with the same row. Then start again in a NEW folder |

Never: a tap on 確定 by hand (the paid button; the entry is the tool's `--confirm` run only), `enter.sh` (the old blind tap, with `FINAL` and `RESUME`), a tap in the lower third of 戰鬥準備, a second tap if the first one is not seen on the capture (ask the commander). A stop in steps 0 to 4 has no hand input: nothing was paid and the tool stops where the phone shows (a dialog is the user's to close).

## The steps and what a stop means

| Step | What it checks | A stop means |
|---|---|---|
| 0 plan | the plan loads, its sheet is complete, its `team_profile` is `--team` | write the sheet first (LESSONS 16); nothing was sent |
| 1 row | name, NEW, stamina, fee, coins and stamina enough, nothing else on the row | the row is not the one that you approved (a CLEAR row, a lock, another price); nothing was sent |
| 2 tap | 戰鬥準備 after the row tap | a dialog: read its text in the stop line; 背包上限已滿 = the user frees space (card operations are the user's); never close it by a blind tap |
| 3 team | label, leader skill, leader portrait | wrong team: the user decides or you pass `--select-team X,Y` (the point of the team icon in the strip row, read from a fresh frame; the switch is sent once and the label is checked again) |
| 4 helper | the list, the dialog name, the slot face | no listed helper: the line names the offered helpers; the operator or the commander decides |
| 5 info | the walk of `stage_info.py`; no BLOCKING flag, no `needs_look` entry | exit 6: open `NEEDS-LOOK.md` and the crops, correct a COPY of `STAGE-INFO.json` by eye (empty `needs_look` and `blocking`; a cut wave: read it by hand, then `stage_info.py --out DIR --clear-block WAVE`), go back to the stage list by hand, start again in a NEW folder with `--reading FILE` |
| 6 sheet | `stage_plan.py check PLAN --entry --stage-info STAGE-INFO.json` says ENTRY OK | exit 7: the lines of the check are in the stop line and `sheet-check.txt`; an unknown that can kill needs the user's own words in `sheet.acceptances` (never write them yourself) |
| 7 enter | with `--confirm`: a last look, the 確定 tap, two captures of the battle screen | a dialog or no battle screen: no more input; look at the phone |

The plan is bound to the stage: its `path` names `--stage` (and `--level`), its `cost` is `--stamina` and `--fee`; the row must read as a name of the path. The 確定 tap: the OCR checks (last look) come first; the tap needs two NEW equal captures with the same pixels as the last look, at most 1.2 s old at the moment of the input. Exit codes: 0 done, 2 usage, 3 a check failed, 4 never still or a limit, 5 phone not ready, 6 stage reading blocked or to look at, 7 sheet or plan refused.

## Limits (say them in the report)

* The members 2 to 5 of the team are not read (their portraits are too small for the match); you look at them (`--members-by-eye`). The label and the leader skill name are read by OCR; the leader portrait is a picture test only where the profile lists leader cards (1-28 yes, 1-29 no).
* The lock icon of a stage row was never recorded: any other text on the row stops the entry.
* The helper list: a helper that is a player (friend, guild) is found by the portrait against the card gallery (`phone/datasets/cards-export-*`); a card that is not in the gallery can only be found by an official name.
* The coins and the stamina AFTER the entry are not on the battle screen: the SUMMARY says the expected values.
* Not run on a phone before the first supervised live run: the checklist is in REPORT, section WO95.
