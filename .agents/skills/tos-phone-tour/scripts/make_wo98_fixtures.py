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
