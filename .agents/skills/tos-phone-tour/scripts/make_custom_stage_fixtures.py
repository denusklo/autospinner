"""Issue #203: the fixtures of the 戰鬥準備 screens for test_custom_stage.py, from the recorded screens of the main folder.

    python make_custom_stage_fixtures.py [--shots DIR]     writes fixtures/custom-stage/prep.png and prep.json

prep.png   one row for each screen: the black flag beside 確定 (560x54 px): the name of the stage, and nothing on the flag of the free preview. No account data.
prep.json  for each row the recorded screen, and the labels that the reader gave there, with their places: only the words of WORDS stay (no name, no number of the account).
"""
import argparse
import json
from pathlib import Path
import re

import cv2
import numpy as np

import custom_stage as cs

HERE = Path(__file__).resolve().parent
OUT = HERE / 'fixtures' / 'custom-stage'
ROW = (130, 2088, 690, 2142)
WORDS = re.compile(r'準備|我的.?伍|預設.?伍|資[訊讯]|DEFAULT ?TEAM|確定')
REAL = ('live2-1218/d0.png', 'gods-night/pb/b08.png', 'story-1217/s10.png', 'diva/a05.png', 'relic9/G5/02.png', 'gods-run/75.png')   # six real stages: the third one has DEFAULT TEAM too, the last one has no ABILITY bar
PREVIEW = ('emulator/fog/cs-run/125336-016-prep.png',)


def main():
    import replay133
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--shots', type=Path)
    shots, rows, data = parser.parse_args().shots or replay133.shots(), [], []
    for name in (*REAL, *PREVIEW):
        frame = cs.Frame(Path(name), cv2.imread(str(shots / name)))
        x1, y1, x2, y2 = ROW
        rows.append(frame.img[y1:y2, x1:x2])
        boxes = [b for region in ((0, 180, 1080, 1100), (680, 2150, 1080, 2320)) for b in frame.region_boxes(region) if WORDS.search(b['text'])]
        data.append(dict(source=name, real=name in REAL, boxes=[[b['text'], round(b['x']), round(b['y'])] for b in boxes]))
    cv2.imwrite(str(OUT / 'prep.png'), np.vstack(rows), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    (OUT / 'prep.json').write_text('[\n' + ',\n'.join(json.dumps(d, ensure_ascii=False) for d in data) + '\n]\n', encoding='utf-8', newline='\n')
    print(len(data), 'screens')


if __name__ == '__main__':
    main()
