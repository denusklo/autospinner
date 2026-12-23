"""Work order 114 (issues #21, #15): replay every recorded defender dialog and defender icon of the arena day 2026-12-15 (phone/screenshots/arena-1215, read only).

No device, no adb. The recordings of the main folder are read only (a builder worktree has none: `TOS_SHOTS` or the main folder is found by git).

    python replay114.py              the ICON table: one line per frame of the dialog pairs (wN-e.png = long-press dialog open, wN-x.png = the frame after it closed):
                                     the label of defender.read, and the verdict: right / unknown (the safe answer) / WRONG (a name that the dialog contradicts)
    python replay114.py --dialogs    the DIALOG table: the OCR of the dialog panel of every wN-e.png, mapped to an entry of plans/arena/defenders.json (or `unlisted`)

The truth of each wave is what its dialog says (the title and the text, read by a person from the picture and by the OCR): TRUTH below, one line per defender: the entry key of the
defender list (None = the list has no entry for it) and the parts that the icon label may be made of (a label with another part is WRONG, `unknown` is always allowed).
Importable: `WAVES`, `icon_rows()`, `dialog_rows()`.
"""
import argparse
import os
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import defender  # noqa: E402

MARKS = {'combo_floor:6@side', 'time_cut@side', 'time_cut', 'combo_floor:6'}   # the side marks that other waves carry over (潔琪's hourglass of 4 turns, 鐵拐李's six combos of 5 turns)

# defender -> (entry key of the list or None, parts that the icon label may be made of)
TRUTH = {
    '柯內莉亞': ('n-rune-shield', {'accumulate:l'}),
    '莎塔如帕': ('clear-all-shield', {'light_cross', 'clear_all:l'}),
    '米基利': ('shock-first-no', {'shock', 'first_no:d'}),
    'ZERO': ('fixed-combo-shield', {'combo_exact:6'}),
    '2234': ('weathering', {'none'}),
    '鐵拐李': ('combo-side-mark', {'combo_floor:6'}),
    '洛基': ('shape-loose', {'puzzle'} | MARKS),
    '潔琪': (None, {'time_cut'} | MARKS),
    '瑪麗居禮': (None, MARKS),
    '費蕾雅': ('n-colour-shield', {'five_colour'} | MARKS),
    '莫比烏斯': (None, {'five_colour'}),
    '愛蜜莉雅': ('n-rune-shield', {'accumulate:l'}),
    '黑嘉嘉': ('disguise-runes', {'disguise', 'clear_all:d@slot2'}),
    '月讀': ('tsukuyomi', {'convert', 'first_no:d@slot2'}),
    '巴風特': ('combo-shield-8', {'combo_floor:8'}),
    '木法沙': ('shape-strict', {'puzzle'}),
    '毛倡妓': ('move-time-light', {'light_cross'}),
    '魯迪烏斯': ('first-no-colour', {'convert', 'first_no:l@slot2', 'first_no:l'}),
    '肯': ('clear-all-shield', {'clear_all:g'}),
    '小桃': ('n-rune-shield', {'accumulate:g'}),
}
# battle -> {wave stem: defender}; the five battles 6 to 10 are the same five defenders (木法沙, 毛倡妓, 魯迪烏斯, 肯, 小桃)
TOWER = ['木法沙', '毛倡妓', '魯迪烏斯', '肯', '小桃']
WAVES = {
    'b1': {'w1': '柯內莉亞', 'w2': '莎塔如帕', 'w3': '米基利', 'w4': 'ZERO', 'w5': '2234'},
    'b2': {'w1': '柯內莉亞', 'w2': '莎塔如帕'},
    'b3': {'w1': '鐵拐李', 'w2': '洛基', 'w3': '潔琪', 'w4': '瑪麗居禮', 'w5': '費蕾雅'},
    'b5': {'w1': '莫比烏斯', 'w2': '愛蜜莉雅', 'w4': '黑嘉嘉', 'w5': '黑嘉嘉', 'w5n': '月讀', 'w6': '巴風特'},
}
for _b in ('b6', 'b7', 'b8', 'b9', 'b10'):
    WAVES[_b] = {f'w{i + 1}': name for i, name in enumerate(TOWER)}
WAVES['b7']['w4b'] = '肯'


# The dialogs of the two other arena days (2026-12-14: arena-1214b `bN/wM-skill.png` and arena-1214c `bN/wM-e.png`, 45 more recorded dialogs of other defenders) and what each says:
# path under phone/screenshots -> (defender as the title reads, entry key or None). None = the list has no entry for the rule, or the dialog holds two rules (真崎杏子, 志村新八: a heal and
# counter rule next to GO and END) of which the entry would explain only one.
OTHER = {
    'arena-1214b/b2/w1-skill.png': ('達貢', 'n-rune-shield'), 'arena-1214b/b2/w2-skill.png': ('琳叩斯', 'shock-first-no'), 'arena-1214b/b2/w3-skill.png': ('可露', 'clear-all-shield'),
    'arena-1214b/b2/w4-skill.png': ('羅莎莉雅', 'n-colour-shield'), 'arena-1214b/b2/w5-skill.png': ('依蓮尼亞', 'start-end'), 'arena-1214b/b3/w1-skill.png': ('真崎杏子', None),
    'arena-1214b/b3/w2-skill.png': ('愛蜜莉雅與帕克', 'n-rune-shield'), 'arena-1214b/b3/w3-skill.png': ('亞絲娜', 'first-no-colour'), 'arena-1214b/b3/w4-skill.png': ('愛蜜莉雅', 'n-colour-shield'),
    'arena-1214b/b3/w5-skill.png': ('安妮亞', 'fixed-combo-shield'), 'arena-1214b/b4/w1-skill.png': ('洛基', 'shape-loose'), 'arena-1214b/b4/w2-skill.png': ('銀時', 'start-end'),
    'arena-1214b/b4/w3-skill.png': ('祝融', 'n-colour-shield'), 'arena-1214b/b4/w4-skill.png': ('綠谷出久', 'fixed-combo-shield'), 'arena-1214b/b4/w5-skill.png': ('夸父', 'sticky'),
    'arena-1214b/b5/w1-skill.png': ('洛基', 'shape-loose'), 'arena-1214b/b5/w2-skill.png': ('銀時', 'start-end'), 'arena-1214b/b5/w3-skill.png': ('祝融', 'n-colour-shield'),
    'arena-1214b/b5/w4-skill.png': ('綠谷出久', 'fixed-combo-shield'), 'arena-1214b/b5/w5-skill.png': ('夸父', 'sticky'),
    'arena-1214c/b1/w2-e.png': ('鈴子', 'combo-side-mark'), 'arena-1214c/b1/w3-e.png': ('Zero-Two', 'first-no-colour'), 'arena-1214c/b1/w4-e.png': ('尤克歷烏斯', 'n-colour-shield'),
    'arena-1214c/b1/w5-e.png': ('雲陽', 'shape-strict'), 'arena-1214c/b2/w1-e.png': ('顎之巨人', None), 'arena-1214c/b2/w2-e.png': ('艾爾文', 'first-no-colour'),
    'arena-1214c/b2/w3-e.png': ('志村新八', None), 'arena-1214c/b2/w4-e.png': ('志村新八', None), 'arena-1214c/b2/w4b-e.png': ('喀耳刻', 'n-colour-shield'),
    'arena-1214c/b2/w5-e.png': ('星子', 'n-rune-shield'), 'arena-1214c/b3/w1-e.png': ('薇兒丹蒂', None), 'arena-1214c/b3/w2-e.png': ('艾莉亞', 'n-colour-shield'),
    'arena-1214c/b3/w3-e.png': ('渡我被身子', 'shape-loose'), 'arena-1214c/b3/w4-e.png': ('琳叩斯', 'shock-first-no'), 'arena-1214c/b3/w5-e.png': ('明日香', 'fixed-combo-shield'),
    'arena-1214c/b4/w1-e.png': ('波零', 'fixed-combo-shield'), 'arena-1214c/b4/w2-e.png': ('格因與摩因', 'n-rune-shield'), 'arena-1214c/b4/w3-e.png': ('鑽石', None),
    'arena-1214c/b4/w4-e.png': ('睡魔', 'first-no-colour'), 'arena-1214c/b4/w5-e.png': ('優格圖', None), 'arena-1214c/b5/w1-e.png': ('聖果', 'n-rune-shield'),
    'arena-1214c/b5/w2-e.png': ('真崎杏子', None), 'arena-1214c/b5/w3-e.png': ('埃忒耳', None), 'arena-1214c/b5/w4-e.png': ('無垢', 'combo-side-mark'), 'arena-1214c/b5/w5-e.png': ('姬臣', 'shape-strict'),
}


def shots():
    import replay93
    if replay93.SHOTS is None:
        raise SystemExit('the recordings of the main folder are not found (phone/screenshots; set TOS_SHOTS)')
    return replay93.SHOTS / 'arena-1215'


def frame_of(path):
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


def frames(battles=None):
    """[(battle, wave stem, defender, kind 'e' or 'x', path)] of every recorded pair (of the BATTLES named, else all); a frame that is not recorded is left out."""
    root = shots()
    out = []
    for battle, waves in WAVES.items():
        if battles and battle not in battles:
            continue
        for stem, name in waves.items():
            for kind in ('e', 'x'):
                path = root / battle / f'{stem}-{kind}.png'
                if path.exists():
                    out.append((battle, stem, name, kind, path))
    return out


def verdict(name, label):
    """right: every part of the label (the plus-separated parts, ignoring the `x` of a greyed or other mark) is allowed for the defender; unknown: the safe answer; WRONG: any other label."""
    parts = label.split('+')
    if parts[0] in ('unknown', 'convert_unread'):   # the safe stops: the rule was not read
        return 'unknown'
    if parts == ['convert']:                         # round 3: a conversion that goes on without the ban of its crest
        return 'WRONG'
    allowed = TRUTH[name][1]
    return 'right' if all(p in allowed for p in parts) else 'WRONG'


def icon_rows(battles=None):
    rows = []
    for battle, stem, name, kind, path in frames(battles):
        r = defender.read(frame_of(path))
        rows.append((battle, stem, name, kind, r.label, r.stop, verdict(name, r.label), r.ignored))
    return rows


def dialog_rows():
    """[(label, defender, wanted key or None, DialogReading)] of every recorded dialog: the 44 of arena-1215 first, then OTHER (arena-1214b, arena-1214c; only those that are recorded)."""
    import defender_list
    rows = []
    for battle, stem, name, kind, path in frames():
        if kind == 'e':
            rows.append((f'1215/{battle}/{stem}-e', name, TRUTH[name][0], defender_list.read_dialog(frame_of(path))))
    root = shots().parent
    for rel, (name, key) in OTHER.items():
        if (root / rel).exists():
            rows.append((rel.replace('arena-', '').replace('.png', ''), name, key, defender_list.read_dialog(frame_of(root / rel))))
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dialogs', action='store_true', help='the dialog table (runs the OCR model unless the OCR cache is installed)')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.dialogs:
        if os.environ.get('REPLAY114_CACHE') == '1':
            import ocr_cache
            ocr_cache.install()
        count = {'named right': 0, 'unlisted right': 0, 'WRONG': 0}
        for label, name, want, got in dialog_rows():
            ok = got.key == want
            count['named right' if ok and want else 'unlisted right' if ok else 'WRONG'] += 1
            print(f'{label:24} {name:8} want {want or "unlisted":18} got {got.key or got.basis:18} {"ok" if ok else "WRONG"}  [{got.basis}] title={got.title!r}' + (f' why: {got.why}' if not ok else ''))
        print(count)
        return 0
    count = {'right': 0, 'unknown': 0, 'WRONG': 0}
    for battle, stem, name, kind, label, stop, v, ignored in icon_rows():
        count[v] += 1
        print(f'{battle}/{stem}-{kind} {name:8} {label:60} {"stop" if stop else "go  "} {v}' + (f' ignored={list(ignored)}' if ignored else ''))
    print(count)
    return 0


if __name__ == '__main__':
    sys.exit(main())
