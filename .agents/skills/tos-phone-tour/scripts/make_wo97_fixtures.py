"""Build the fixtures of work order 97 from the recorded live run of stage_info.py (2026-12-18) in the main folder (read only): python make_wo97_fixtures.py [--shots DIR]

fixtures/wo97/*.png   panel-only copies of six recorded frames: the 關卡資訊 list (y 985 to 1958) of the frame pasted on the anchors of 戰鬥準備 (so `stage_reader.classify` says wave_panel) and
                      black everywhere else (the header of the game, the team and the stamina and coin numbers are NOT in the fixtures: the repository is public).
No device access.
"""
import argparse
import os
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fake_stage  # noqa: E402
import stage_reader as R  # noqa: E402

OUT = HERE / 'fixtures' / 'wo97'
FRAMES = {
    'c0-wave3-open-rule-hidden': ('si-1218/c0.png', 'WAVE 3 open at the top of the list; the game scrolled it 5 px too far: its bright rule is under the frame of the list (the false stop of run 1)'),
    'h0-closed-rows': ('si-1218/h0.png', 'WAVE 2 to WAVE 7 closed, WAVE 8 open further down: no wave is open at the top'),
    'h1-w8-end-whole': ('si-1218/h1.png', 'the end of WAVE 8 bar 2 after the wave list was scrolled up: the last row 終結倒數 shows whole; the closed rows BOSS and RANDOM sit under the list'),
    'w3-last-view-cut': ('si-1218/si2/frames/067.png', 'WAVE 3, last view of the skill list: the last row 終結倒數 is cut at the bottom by the frame of the panel'),
    'h2-boss-three-bars': ('si-1218/h2.png', 'BOSS open: three closed bar rows (第 1 階段 to 第 3 階段)'),
    'h4-random-four-portraits': ('si-1218/h4.png', 'RANDOM open: three portraits and the cut fourth, four closed skill rows'),
}


def sanitize(frame):
    out = fake_stage.FakeStage([], opened=None).canvas('info')
    out[R.PANEL[1]:R.PANEL[3], :] = frame[R.PANEL[1]:R.PANEL[3], :]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shots', type=Path, default=Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone' / 'screenshots'))
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    notes = []
    for name, (src, what) in FRAMES.items():
        frame = R.load(a.shots / src)
        ok, buf = cv2.imencode('.png', sanitize(frame), [cv2.IMWRITE_PNG_COMPRESSION, 9])
        (OUT / f'{name}.png').write_bytes(buf.tobytes())
        notes.append(f'{name}.png\t{src}\t{what}')
    (OUT / 'README.txt').write_text('Panel-only copies of recorded frames (work order 97). name <TAB> source under phone/screenshots <TAB> what it shows\n' + '\n'.join(notes) + '\n', encoding='utf-8')
    print('written', len(FRAMES), 'fixtures to', OUT)


if __name__ == '__main__':
    main()
