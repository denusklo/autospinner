# Read the stage info (work order 92)

`stage_info.py` reads the 關卡資訊 of a stage on the phone (work order 92), faster and more exact than the wiki. It taps only inside the 關卡資訊 list of 戰鬥準備, never 確定, and stops on every other screen without a tap. Replay-proven only until the first supervised live run (see REPORT WO92).

1. Open the stage by hand up to 戰鬥準備 (tap the difficulty row; if the helper list, a refill offer or any dialog shows, deal with it first: the tool refuses those screens). Do not press 確定. The tab 關卡資訊 may be open or not.
2. Pin the serial. First run, supervised: watch every tap. `TOS_SERIAL=SERIAL .venv/Scripts/python $S/stage_info.py --out phone/screenshots/RUN/si --stage "NAME" [--wiki phone/screenshots/arena-task/relic9-wiki/es.json]`. Dry check on saved frames: `$S/stage_info.py --dry FRAME...` (prints the screen and the first input; no phone).
3. Read `STAGE-INFO.md` (table per wave, enemy, bar), then `NEEDS-LOOK.md`: open the crops listed there with the eye; do not trust a flagged line. A skill text is `confirmed_by_known` only when the phone OCR agrees with a known text (hand reading, glossary, wiki) above 0.85 and with the same numbers; otherwise the OCR text stays (`phone_ocr`, or `phone_ocr_differs_from_known` with both texts). Numbers come from two captures and must agree.
4. A stop (exit 3 unknown screen, 4 limit) saves `progress.json`: fix the screen by hand, then `--resume` with the same `--out`.
5. Still needs the eye: a rare glyph that the OCR drops (屬, 疊, 禦, 敵: the tool repairs 敵 and reports every repair in `fixes`), a bar or enemy flagged `icons`, a scroll that could not be measured, a portrait row that scrolls sideways (unproven on the phone), the battle itself (a skill that shows only after the move, [LESSONS](LESSONS.md) 12).

