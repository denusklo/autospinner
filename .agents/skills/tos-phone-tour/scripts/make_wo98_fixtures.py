"""Work order 98: the OCR boxes of the stage-list frames of the second supervised run (2026-12-20), sanitized like make_entry_fixtures.py (no account name, no coins, no stamina).

  make_wo98_fixtures.py [--shots DIR]      run the OCR on the recorded frames (local archive only) and write fixtures/wo98/stagelist-boxes.json

The boxes hold the words of the rows as the OCR read them (`祭记永生果實` for 祭祀永生果實, `書寫命運卷` for 書寫命運卷軸): the evidence of `fixtures/entry/ocr-confusions.json`. The pixels stay in the local archive.
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE / 'fixtures' / 'wo98' / 'stagelist-boxes.json'
FRAMES = {
    'list_a': 'live2-1218/b_dry/frames/001.png',        # rows: 引英靈魂 | 祭记永生果實 | 書寫命運卷 | 印證無常北域 | 記錄罗神歷史 (the stage list of 遺跡特許 > 遠古遺跡)
    'list_b': 'live2-1218/b_dry2/frames/001.png',
    'list_fee': 'live2-1218/b_wrongfee/frames/001.png',
    'list_back': 'live2-1218/h_after4.png',             # issue #178: the same list after the back arrow of 戰鬥準備: 戰鬥：5 in the place of each fee
}
# Issue #178: the frames that prove the other pairs of ocr-confusions.json. Only the rows of the list (y 420 to 1900) or the flag of 戰鬥準備 (y 2095 to 2150) are kept.
NAMES = {
    'name_hell': 'live2-1218/e0.png', 'name_battle': 'story-1217/j16c.png', 'name_officer': 'story-1217/f3.png', 'name_butterfly': 'stone-run/s2/n0.png', 'flag_butterfly': 'relic9/SR2/h3.png',
    'name_water': 'relic9/S3/00.png', 'name_practice': 'diva/h6/r03.png', 'name_spirit': 'preset-run/s2/r3-after.png', 'name_weapon': 'relic-list/264-before.png', 'name_shot': 'relic-list/rows/E3c3-list.png',
    'name_eclipse': 'relic-list/rows/E2c3-list.png', 'name_guard': 'relic-list/rows/H24c3-list.png',
    'network_error': 'arena-1215/10.png',               # the dialog 與伺服器連接中斷 #3 after 確定 (also return-run/w1.png and b1-w1.png)
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--shots', type=Path)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    import make_entry_fixtures as MF
    import screen
    import stage_reader as R
    shots = a.shots or MF.default_shots()
    engine = screen.engine()
    data = {}
    for name, rel in FRAMES.items():
        boxes = screen.rows(engine, R.load(shots / rel))
        data[name] = dict(source=rel, boxes=MF.sanitize('stage_list', boxes))
        print(name, len(boxes), 'boxes')
    for name, rel in NAMES.items():
        low, high = (2095, 2150) if name.startswith('flag') else (420, 1900)
        data[name] = dict(source=rel, boxes=[b for b in MF.sanitize('stage_list', screen.rows(engine, R.load(shots / rel))) if low < b[3] < high])
        print(name, len(data[name]['boxes']), 'boxes')
    bad = MF.leaks(data)
    if bad:
        print('LEAK:', bad)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=0, separators=(',', ':')), encoding='utf-8')
    print('written', OUT)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
