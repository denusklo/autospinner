"""The tables of work order 103 (issue #65), reproducible: per symbol (cells, right, no answer, WRONG) for the checked symbol reading, and per colour for the dragon-glow board.

  python symbol_tables.py            # tables 1 to 4: the stored cells (no recording needed); tables 5 and 6 need the recordings (TOS_SHOTS or the main folder's phone/screenshots)

Reads only; writes nothing; no device. Run time about 40 s.
"""
import collections
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import symbol_runes as sr
import test_wo103_symbols as t


def row(name, r):
    print(f'  {name:7s} cells {r[0]:3d}  right {r[1]:3d}  no answer {r[2]:3d}  WRONG {r[3]:3d}')


def main():
    tables = t.Tables
    tables.setUpClass()
    case = tables('test_table_of_the_90_black_and_white_cells_has_no_wrong_and_no_unread_cell')
    out, lowest = case.table()
    print('1. the 90 black-and-white cells (three boards of 2026-12-17), each board left out, production templates (other boards + 206 colour cells), checked rule')
    for letter in 'lgwdfh':
        row(sr.LETTER_NAME[letter], out[letter])
        print(f'          lowest right reading: similarity {lowest[letter][0]:.2f}, margin {lowest[letter][1]:.2f}')
    print('\n2. the 206 colour cells, a whole kind left out (eye 96, butterfly 50, plain 60)')
    bw = list(zip(case.features, case.labels))
    colour = collections.defaultdict(lambda: [0, 0, 0, 0])
    for left_out in ('eye', 'butterfly', 'plain'):
        train = bw + [(f, l) for (k, l, c), (f, _) in zip(case.colour, case.colour_features) if k != left_out]
        for (k, l, c), (f, _) in zip(case.colour, case.colour_features):
            if k != left_out:
                continue
            letter, sim, margin = t.best(f, train)
            name = t.checked(letter, sim, margin, sr.mirror_score(c))
            r = colour[l]
            r[0] += 1
            if name is None:
                r[2] += 1
            elif sr.NAME_LETTER[name] == l:
                r[1] += 1
            else:
                r[3] += 1
    for letter in 'lgwdfh':
        row(sr.LETTER_NAME[letter], colour[letter])
    print('\n3. the glow board from the stored cells: three glow phases of the fixed board of 12-17 (m1c, m1, e2), 90 cells')
    boards, truth = t.glow_boards()
    glow = collections.defaultdict(lambda: [0, 0, 0, 0])
    how = collections.defaultdict(collections.Counter)
    for name in ('m1c', 'm1', 'e2'):
        got = sr.dragon_board(t.board_frame(boards[name]))
        for cell, letter in truth[name].items():
            r = glow[letter]
            r[0] += 1
            reading, h = got[cell]
            how[letter][h] += 1
            if reading is None:
                r[2] += 1
            elif sr.NAME_LETTER[reading] == letter:
                r[1] += 1
            else:
                r[3] += 1
    for letter in 'lgwdfh':
        row(sr.LETTER_NAME[letter], glow[letter])
        print('          by', dict(how[letter]))
    print('\n4. silhouette of a Water gem (IoU with the mean Water gem of the other two kinds), 206 colour cells')
    case = t.Silhouette
    case.setUpClass()
    me = case('test_the_templates_are_the_six_colours')
    for left_out in ('eye', 'butterfly', 'plain'):
        template = (np.mean([m for k, l, m in case.masks if k != left_out and l == 'w'], axis=0) > 0.5).astype(np.float32)
        water = [me.iou(m, template) for k, l, m in case.masks if k == left_out and l == 'w']
        other = [me.iou(m, template) for k, l, m in case.masks if k == left_out and l != 'w']
        print(f'  {left_out:9s} Water {len(water):2d} cells {min(water):.2f} to {max(water):.2f}; other colours {len(other):3d} cells at most {max(other):.2f} (limit {sr.SILHOUETTE_MIN})')
    shots = t.SHOTS
    if shots is None:
        print('\nno recordings on this machine: tables 5 and 6 skipped')
        return
    import shock_colour
    print('\n5. every recorded capture of the two dragon boards of 12-17 (19 frames, 570 cells), truth = the typed boards that the commander checked')
    fixed = [line.split() for line in (shots / 'story-1217/m1i.board').read_text().splitlines() if line.strip()][:5]
    lh = ['lhhhhl'] * 5
    files = [('story-1217/m1c.png', fixed), ('story-1217/m1b.ref.raw', fixed), ('story-1217/m1.ref.raw', fixed), ('story-1217/e2.png', fixed), ('story-1217/k6.ref.png', fixed),
             ('story-1217/n8.ref.png', fixed), ('story-1217/tW.ref.png', fixed), ('story-1217/k5.png', fixed), ('story-1217/n7.png', fixed), ('story-1217/o23.png', fixed),
             ('story-1217/q8.png', fixed), ('gods-night/b/st15.ref.raw', fixed), ('gods-night/b/st1.ref.raw', fixed),
             ('story-1217/b5.ref.png', lh), ('story-1217/o10.png', lh), ('story-1217/o11.png', lh), ('story-1217/w5f.png', lh), ('story-1217/w5g.png', lh), ('gods-night/b/st13.ref.raw', lh)]
    rec = collections.defaultdict(lambda: [0, 0, 0, 0])
    where = collections.Counter()
    for rel, rows in files:
        got = sr.dragon_board(shock_colour.load(shots / rel))
        for (x, y), (name, h) in got.items():
            letter = rows[y][x]
            r = rec[letter]
            r[0] += 1
            if name is None:
                r[2] += 1
                where[(rel.split('/')[-1], x, y, h)] += 1
            elif sr.NAME_LETTER[name] == letter:
                r[1] += 1
            else:
                r[3] += 1
    for letter in 'lgwdfh':
        row(sr.LETTER_NAME[letter], rec[letter])
    print('  cells with no answer:', dict(where))
    print('\n6. the shocked Dark of arena-1214/cmd/b2w2.mp4 (3,4), every 4th frame: what the symbol says (review 101, High)')
    import cv2
    import marks
    video = shots / 'arena-1214/cmd/b2w2.mp4'
    if video.is_file():
        cap = cv2.VideoCapture(str(video))
        i = 0
        plain, strict = collections.Counter(), collections.Counter()
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            i += 1
            if i % 4:
                continue
            patch = marks.cell_of(marks.board(frame), 3, 4)
            letter, sim, margin, _ = sr.classify_patch(patch)
            if sim >= sr.SIM_MIN and margin >= sr.MARGIN_MIN:
                plain[letter] += 1
            name = sr.read_checked(frame, 3, 4)[0]
            if name:
                strict[sr.NAME_LETTER[name]] += 1
        print(f'  frames {i // 4}: plain confident readings {dict(plain)}, checked readings {dict(strict)} (truth: d). NOT fixed by this order: a shocked rune is a state of its own.')


if __name__ == '__main__':
    main()
