"""Work order 133: the fixtures of the key 離開預覽 of the free custom stage, from the recorded frames of the main folder (frames.json lists the frames of the tables; it is written by hand).

    python make_wo133_fixtures.py [--ocr FILE]     writes fixtures/wo133/preview-key.png, keys.png, keys.json and rows.json (--ocr: the memory of replay133.py, else the real OCR runs: 20 minutes)

preview-key.png  the four characters of the lit key, 66x20 px of a 540x1170 capture of the tools: the picture that screen.preview_key compares.
keys.png         one row per entry of keys.json: the whole key and its frame, 140x50 px (no HUD number, no name): lit, dim, the fade between them, a dimmed screen, and the key 進入預覽 of the editor.
rows.json        for each frame of frames.json the OCR rows that the screen decision reads: a word of a dialog, a warning, a button, the word Battle, the key itself, and the team HP (as 1000/1000).
                 Every other text of the frame is left out (names, numbers, the account). Work order 144: a row that stays can hold a count of the account (the refill offer says how many Magic Stones
                 are left after it). So every number in such a row is written as NEUTRAL, except in the texts of CONSTANTS. The raw pictures and the raw OCR answers stay local.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'fixtures' / 'wo133'
BOX = (0, 100, 140, 150)   # x1, y1, x2, y2 in the 540x1170 frame
# Work order 144 (issue #116). NEUTRAL stands for a count of the account. It cannot be one: more than a billion Magic Stones (screen.parse reads 1 to 6 digits as the count of the top bar, this has ten).
# No rule of the screen decision reads a number in these rows, so the decision is the same (test_wo133.TheCount). docs/shared-harness/test_privacy.py accepts it by its exact value and
# in this kind of sentence only (what is left after a use, ALLOW): change both together, and give each other sentence that needs it an entry of its own there.
NEUTRAL = '1234567890'
CONSTANTS = ('以1粒魔法石完全回復體力', '獲贈1粒魔法石')   # a price and a reward: the same for every player, so the whole text stays as it was read. An exact list: any other number becomes NEUTRAL
COUNT = re.compile(r'(?<=剩[餘余馀])[^\u3400-\u9fff]+(?=[粒支])|\d+(?:[,.]\d+)*')   # what stands between 剩餘 (left) and its unit, also a digit that OCR read as a letter, and every other number
KEYS = [   # (recorded frame, what screen.preview_key says, what the frame shows)
    ('dmg-1218/n2.ref.raw', 'lit', 'a capture of the tools, the board waits'), ('free-1218/b_goend/s1.png', 'lit', 'the GO/END board of team 1-30'), ('free-1218/b_goend28/s1.png', 'lit', 'the GO/END board of team 1-28'),
    ('diva/hl/p08.png', 'lit', 'another background'), ('gods-night/sd6.png', 'lit', 'after the last tap of a skill choice'), ('emulator/heart/c12.png', 'lit', 'the emulator draws the characters a little differently'),
    ('phone-heart/s0.png', 'dim', 'a skill dialog'), ('phone-heart/s1.png', 'dim', 'the choice of a column'), ('phone-heart/e0.png', 'dim', 'the banner of the first wave'), ('dmg-1218/b4/f12.png', 'dim', 'the dissolve'),
    ('emulator/tour3/c29.png', 'dim', 'the loading panel'), ('gods-night/b/drag-gate-1797305185155155900.post.raw', 'dim', 'GAME OVER, the whole screen is dark'),
    ('emulator/heart/wt/sim900_03_191713-label.png', 'dim', 'a skill dialog opens: the key fades'), ('emulator/heart/wt/sim500_01_191630-label.png', 'dim', 'the attack ends: the key fades in'), ('dmg-1218/b11/f09.png', 'dim', 'a drag starts: the key fades out'),
    ('phone-heart/x2.png', None, 'the editor: the key 進入預覽 at the same place'), ('cap-1224/25-left.png', None, 'the editor again'),
]


def crop_of(frame):
    x1, y1, x2, y2 = BOX
    return frame[y1:y2, x1:x2]


def paste(crop, frame=None):
    """A copy of FRAME (540x1170, default black) with a key crop at its place."""
    out = np.zeros((1170, 540, 3), np.uint8) if frame is None else frame.copy()
    x1, y1, x2, y2 = BOX
    out[y1:y2, x1:x2] = crop
    return out


def load():
    """[(crop, dict(frame, key, shows))] of keys.png and keys.json."""
    rows = json.loads((FOLDER / 'keys.json').read_text(encoding='utf-8'))
    sheet = cv2.imread(str(FOLDER / 'keys.png'))
    height = BOX[3] - BOX[1]
    return [(sheet[i * height:(i + 1) * height], row) for i, row in enumerate(rows)]


def neutral(text):
    """TEXT with NEUTRAL in the place of every number, or TEXT itself when it is one of CONSTANTS."""
    return text if text.replace(' ', '') in CONSTANTS else COUNT.sub(NEUTRAL, text)


def decision_rows(rows):
    """The OCR rows (text, score, x, y) that turn.scan and screen.parse use to name the screen. Their words, score and place are kept as they were read, the HP is a fixed number and every other number
    is NEUTRAL."""
    import screen
    words = tuple(map(screen.normalize, ('確定', '取消', '是否', '繼續', '復活', '關閉', '離開', '確認', '重試', 'LEVEL UP', '獲得召喚師', '領取', 'battle', '結算', 'complete', 'victory', *screen.WARN, *screen.BUTTONS)))
    out = []
    for text, score, x, y in rows:
        plain = text.replace(' ', '')
        t = screen.normalize(text)
        if re.fullmatch(r'[0-9]{1,8}/[1-9][0-9]{0,7}', plain) and 600 <= x <= 1000 and 1190 <= y <= 1240:
            now, full = map(int, plain.split('/'))
            text = '1000/1000' if now == full else f'{max(0, min(999, round(1000 * now / full)))}/1000' if now < full else '2000/1000'   # a misread number stays one that is not valid
        elif any(w in t for w in words) or t in ('ok', 'yes', 'no', 'confirm', 'cancel', 'retry'):
            text = neutral(text)
        else:
            continue
        out.append([text, round(score, 3), round(x), round(y)])
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--ocr')
    a = p.parse_args(argv)
    import replay133
    import screen
    frames = replay133.FRAMES
    x1, y1, x2, y2 = screen.PREVIEW_AT
    FOLDER.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(FOLDER / 'preview-key.png'), replay133.frame_of('dmg-1218/n2.ref.raw')[y1:y2, x1:x2])
    cv2.imwrite(str(FOLDER / 'keys.png'), np.vstack([crop_of(replay133.frame_of(name)) for name, _, _ in KEYS]))
    (FOLDER / 'keys.json').write_text(json.dumps([dict(frame=n, key=k, shows=s) for n, k, s in KEYS], ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    reader, out = replay133.Reader(a.ocr), {}
    for group in ('free55', 'dialogs', 'busy', 'prompts'):
        for name in frames[group]:
            frame = cv2.resize(replay133.frame_of(name), (1080, 2340), interpolation=cv2.INTER_CUBIC)
            out[name] = decision_rows(screen.rows(reader, frame))
            reader.save()
    (FOLDER / 'rows.json').write_text('{\n' + ',\n'.join(json.dumps(n, ensure_ascii=False) + ': ' + json.dumps(r, ensure_ascii=False) for n, r in out.items()) + '\n}\n', encoding='utf-8', newline='\n')
    print(len(KEYS), 'keys,', len(out), 'frames with their decision rows')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
