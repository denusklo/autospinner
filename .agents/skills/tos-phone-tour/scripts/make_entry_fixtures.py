"""Make the OCR fixture of the stage entry tests (work order 95): the words of the recorded frames, WITHOUT the account and the other players.

  make_entry_fixtures.py [--shots DIR] [--out FILE]      run the OCR on the recorded frames (the archive of the stone run, local only) and write fixtures/entry/boxes.json

Why not the shared OCR cache: that cache stores the raw OCR of a frame, and the helper list holds the names of other players (issue #62). The frames themselves are never committed. This file keeps, for every
logical frame of the tests, only the OCR boxes (text, score, x, y), after `sanitize`: the account name, the coins, the stones, the level and the stamina become constants; the names, titles and levels
of other players in the helper list become `Player`; the official card names and the game's own words stay. A test gives a frame these boxes as `frame.meta` (`stage_entry.Eyes`), the pixels
come from the local archive (the tests skip without it). `leaks()` lists strings that must never be in the file (the tests call it).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE / 'fixtures' / 'entry' / 'boxes.json'

# logical name -> path under phone/screenshots/stone-run (the frames of 2026-12-17)
FRAMES = {
    'stage_list': 'r3w/n0.png',          # 遙古獸鳴: 暗 光 火 CLEAR, 木 水 NEW (the list before the 木 run: the coins are those of its 戰鬥準備)
    'bag_dialog': 'r2b/p0.png',          # 背包上限已滿 after the row tap (the incident of 2026-12-17)
    'prep_1_28': 'r4w/p0.png',           # 戰鬥準備, team 1-28, helper slot empty, tab 隊伍資訊
    'prep_1_29': 'r3w/p0.png',           # 戰鬥準備, team 1-29, helper slot empty (the run of 木 with the slot that the user had left)
    'helper_h0': 'r3w/h0.png',           # the top of the helper list (friends)
    'helper_s2': 'r3w/s2.png',           # after one swipe of 1500 px: no row of h0 is on it
    'helper_s4': 'r3w/s4.png',
    'helper_s5': 'r3w/s5.png',           # official 公主 ‧ 夜刀神十香 rows (2)
    'helper_s6': 'r3w/s6.png',           # the same page: the end of the list
    'helper_dialog': 'r3w/h2.png',       # the card dialog of the official 十香
    'prep_helper': 'r3w/h3.png',         # 戰鬥準備 after 選擇
    'prep_info': 'r3w/p1.png',           # 戰鬥準備, tab 關卡資訊 (after the stage reading)
    'loading': 'dryA/e0.png',            # 正在前往
    'battle': 'r3w/e0.png',              # the first wave
}
COINS, STAMINA, LEVEL, BAG = '12,345,678', '90/100', '100', '51 /50'
KEEP = re.compile(r'消除符石|World ?Guild|官方|戰友|公會|成員|朋友|夜刀神|時崎狂三|選擇戰友|招募傭兵|推薦隊長|^EP-?\d+|^CD\d*$|Max|^[IVX]+$|^\d+$|^[A-Z]{1,3}$')


def sanitize(name, boxes):
    out = []
    helper_list = name.startswith('helper_') and name != 'helper_dialog'   # the dialog of an official helper holds no name of a player
    for text, score, x, y in boxes:
        t = text
        if y < 190 and not helper_list:
            if x < 480 and y < 130 and not re.fullmatch(r'[\d,%/]+', t):
                t = 'Player'                      # the account name
            elif re.fullmatch(r'\d{1,3}(,\d{3})+', t):
                t = COINS
            elif re.fullmatch(r'\d+', t) and 140 <= y <= 175:
                t = LEVEL if x < 200 else '0'    # level; stones
        if re.fullmatch(r'\d{1,3}/\d{2,3}', t) and y > 2000 and not helper_list:
            t = STAMINA
        if name == 'bag_dialog' and re.fullmatch(r'\d+\s*/\s*\d+', t):
            t = BAG
        if helper_list and 170 < y < 2150 and x >= 250 and not KEEP.search(t):
            t = 'Player' + hashlib.md5(t.encode('utf-8')).hexdigest()[:3]   # the same name is the same placeholder on every page (the tool matches rows of two pages by it)
        if helper_list:
            t = re.sub(r'(Lv\.?\s*)\d+', r'\g<1>100', t)
        out.append([t, round(float(score), 2), round(float(x), 1), round(float(y), 1)])   # floats as the OCR gives them (an int here hid a slice bug)
    return out


def leaks(data):
    """What is left of the account or of other players in the sanitized data (empty = clean). Structural: no name of a person is written here. In a helper list every text right of the
    portrait must be one of the kept words or a `Player` placeholder; on the other screens the header (name, coins, level, stones) and the stamina must be the constants."""
    found = []
    for name, entry in data.items():
        helper_list = name.startswith('helper_') and name != 'helper_dialog'
        for text, score, x, y in entry['boxes']:
            if helper_list and 170 < y < 2150 and x >= 250 and not KEEP.search(text) and not re.fullmatch(r'Player[0-9a-f]{3}', text):
                found.append(f'{name}: {text!r} at {x},{y} is neither a kept word nor a placeholder')
            if not helper_list and y < 130 and x < 480 and text != 'Player' and not re.fullmatch(r'[\d,%/]+', text):
                found.append(f'{name}: {text!r} at {x},{y} may be the account name')
            if re.fullmatch(r'\d{1,3}(,\d{3})+', text) and y < 190 and text != COINS:
                found.append(f'{name}: {text!r} at {x},{y} may be the coins')
            if re.fullmatch(r'\d{1,3}/\d{2,3}', text) and y > 2000 and text != STAMINA:
                found.append(f'{name}: {text!r} at {x},{y} may be the stamina')
    return found


def default_shots():
    sys.path.insert(0, str(HERE))
    import helper
    base = os.environ.get('TOS_SHOTS')
    return Path(base) if base else helper.main_folder() / 'phone' / 'screenshots'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--shots', type=Path, help='the screenshots archive (default TOS_SHOTS or the main folder)')
    ap.add_argument('--out', type=Path, default=OUT)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    import screen
    import stage_reader as R
    shots = a.shots or default_shots()
    engine = screen.engine()
    data = {}
    for name, rel in FRAMES.items():
        path = shots / 'stone-run' / rel
        boxes = screen.rows(engine, R.load(path))
        data[name] = dict(source=f'stone-run/{rel}', boxes=sanitize(name, boxes))
        print(name, len(boxes), 'boxes')
    bad = leaks(data)
    if bad:
        print('LEAK: private strings left in the data:', bad)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, ensure_ascii=False, indent=0, separators=(',', ':')), encoding='utf-8')
    print('written', a.out)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
