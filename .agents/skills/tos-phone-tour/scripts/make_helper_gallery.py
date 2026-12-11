"""Regenerate fixtures/helper-gallery (work order 71): the small portrait gallery of test_helper.py. Needs the main folder's data.

fixtures/helper-gallery/inventory.csv + crops/*.png   the same columns as a cards-export folder (card_id, name, crop):
  2860   希望吞蝕 ‧ 潘朵拉      the scan crop of the export (cards-export-20261209)
  10078  冥界指揮官 ‧ 潘朵拉    the scan crop of the look-alike (another 潘朵拉 version that the user owns)
  2225, 1886                    two other cards of the scan (decoys)
  mimi   闇遊戲＆三幻神          NOT a scan crop (the card is a friend's): the 116x116 art cut from the recorded helper dialog
                                arena-run-20261203-184447/06-after.png at (164, LV line + 6), the place where the art of a dialog sits.
layouts/<CURRENT>/helper-list-chrome.png (round 2, review M1): the header band (y 0..160) and the tab bar (y 2160..2340) of the helper list,
  cut from relic-run/129-before.png; helper.py refuses a list whose header and tab bar differ (a dimmed layer or a popup over the list).
Run:  .venv/Scripts/python .agents/skills/tos-phone-tour/scripts/make_helper_gallery.py
"""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helper  # noqa: E402

MAIN = helper.main_folder()
EXPORT = sorted((MAIN / 'phone/datasets').glob('cards-export-*'))[-1]
SHOTS = MAIN / 'phone/screenshots'
OUT = HERE / 'fixtures/helper-gallery'


def chrome():
    frame = cv2.imread(str(SHOTS / 'relic-run/129-before.png'))
    layouts = HERE.parent / 'layouts'
    target = layouts / (layouts / 'CURRENT').read_text(encoding='utf-8').strip() / 'helper-list-chrome.png'
    cv2.imwrite(str(target), np.vstack([frame[:helper.CHROME_TOP], frame[helper.H - helper.CHROME_BOTTOM:]]))
    print('wrote', target)


def main():
    chrome()
    (OUT / 'crops').mkdir(parents=True, exist_ok=True)
    rows = []
    source = {r['card_id']: r for r in csv.DictReader((EXPORT / 'inventory.csv').open(encoding='utf-8', newline=''))}
    for cid in ('2860', '10078', '2225', '1886'):
        crop = cv2.imread(str(EXPORT / source[cid]['crop']))
        cv2.imwrite(str(OUT / 'crops' / f'{cid}.png'), crop)
        rows.append((cid, source[cid]['name'], f'crops/{cid}.png'))
    dialog = cv2.imread(str(SHOTS / 'arena-run-20261203-184447/06-after.png'))
    lv_y = 839   # the LV line of this dialog (OCR of the frame)
    cv2.imwrite(str(OUT / 'crops/mimi.png'), dialog[lv_y + 6:lv_y + 6 + 116, 164:164 + 116])
    rows.append(('mimi', '闇遊戲＆三幻神', 'crops/mimi.png'))
    with (OUT / 'inventory.csv').open('w', encoding='utf-8', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['card_id', 'name', 'crop'])
        writer.writerows(rows)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
