# Read the stage info (work order 92)

`scripts/stage_info.py` reads the 關卡資訊 of a stage on the phone: every wave, every enemy, every bar (階段), every skill text, with a list of what the eye must check. It replaces the hand taps (10 to 25 minutes per stage) and it is the source that beats the wiki. It is read-only: it taps only inside the 關卡資訊 list of 戰鬥準備 (and the tab 關卡資訊), never 確定, and it stops without a tap on every other screen. **Replay-proven only until the first supervised live run** (see REPORT, section WO92).

## Steps

1. Open the stage by hand up to 戰鬥準備: tap the difficulty row. If the helper list, a refill offer or any dialog shows, deal with it first: the tool refuses those screens (exit 3). Do not press 確定. The tab 關卡資訊 may be open or not.
2. Pin the serial. **First run: supervised, watch every tap** (the log `taps.log` lists every input with the screen it was made on):
   `TOS_SERIAL=SERIAL .venv/Scripts/python .agents/skills/tos-phone-tour/scripts/stage_info.py --out phone/screenshots/RUN/si --stage "NAME" [--wiki FILE]`
   No phone: `stage_info.py --dry FRAME...` prints the screen of each saved frame and the first input the walk would make.
3. Read `STAGE-INFO.md` (one row per wave, enemy and bar), then `NEEDS-LOOK.md`: open the crops listed there with the eye and fix the line by hand. Do not trust a flagged line.
4. What a text line means (`STAGE-INFO.json`, field `basis`): `confirmed_by_known` = the OCR of the phone agrees with a known text (hand reading, glossary, `--known FILE`, the wiki dump) above 0.85 with the same numbers and the same rune colours, and the known text is shown; `phone_ocr` = no known text for that title, the OCR text is kept; `phone_ocr_differs_from_known` = the title is known but the phone text differs: both texts are in the entry. Source is always `phone`. `fixes` names every repair of the OCR (敵 is never emitted by the OCR; 擎 for 擊; simplified-only characters); `lines` keeps the raw OCR line next to the repaired one.
5. Numbers (HP, ATK, DEF, CD) come from at least two captures and must agree; the count of skill icons beside the portrait is compared with the count of skill rows read (flag `icons`).
6. `--wiki FILE`: `WIKI-DIFF.md`. A skill dump (`es.json`) gives same / different / not in the dump. A stage file `{"waves": [{"label", "enemies": [{"name", "bars": [{"hp", "atk", "def", "skills": [{"title", "text"}]}]}]}]}` also gives missing and different numbers. The wiki never fills a text.
7. A stop (exit 3 unknown screen, 4 limit, 5 phone not ready) saves `progress.json`: fix the screen by hand, then run again with `--resume` and the same `--out` (waves in `progress.json` are not read again). `--fast` takes one capture per look instead of two equal ones: use it only after a supervised run showed that the panel is still after `--settle`.

## Still needs the eye

- Every `NEEDS-LOOK.md` entry; a rare glyph that the OCR drops (屬, 疊, 禦: a known text restores them only when the rest agrees); a text that differs from a known one.
- The first live run: every tap (the sideways scroll of a portrait row, the tap on a second portrait, the scroll of the skill list and its end are replay-proven on recorded frames and on the stand-in `fake_stage.py`, not on the phone).
- Skills that show only after the move starts (`freeze_live.py`, [LESSONS](LESSONS.md) 12) and the battle itself: the in-battle read of the enemy info (work order item 6) is not built.
