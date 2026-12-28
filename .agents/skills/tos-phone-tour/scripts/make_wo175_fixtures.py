"""Work order 175: make the fixtures of the light on a rune (rune_light.py). No device. The recordings of the main folder are read only; the crops show the board alone, without HUD, names or numbers.

    python make_wo175_fixtures.py [--out DIR]                 light/saved-runes.png, from the tracked pictures of turn.py: no recording is needed
    python make_wo175_fixtures.py --recordings [--only NAME,NAME] [--out DIR]    wo175/: the recorded cells and boards of the tests

  light/saved-runes.png   what rune_light.py compares a cell with. Five rows of six cells (the columns Water, Fire, Wood, Light, Dark, Heart), 90x90 pixels each: the lowest value, the highest value and the middle
                          value of each pixel and channel over the saved pictures of the PLAIN rune (turn.atlas: 90 cells of three boards, of the recorder and of a phone picture that was made smaller); the lowest
                          value of the ENHANCED rune (turn.enhanced_atlas: one picture); and in the first cell of the last row the part of a cell that a Pandora skull covers (turn.skull_mask, white). The lowest
                          and the highest value are taken over the pixel and its eight neighbours: two captures of one rune differ by less than one pixel. The cells of the outer columns and of the bottom row are
                          left out where a colour has at least four others: the frame of the board reaches into them.
  wo175/cells.png         recorded cells, one beside the other, in the order of CELLS: for each colour the locked runes with the lowest and the highest numbers of all recorded ones (texture, light, colour of the
                          light), the same for the sticky runes, and what looks like one of the two
  wo175/NAME.png          boards of 540x450 pixels (BOARDS). A board with a second name in BOARDS is saved as its difference to that board: two captures of one still board are nearly equal
  wo175/left-light.png    the first five pixels of each row of one more picture of the board `twenty` (LEFT_LIGHT): there the light of the locked runes on the wood passes for the border of a shape (issue #184)
"""
import argparse
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import turn

COLOURS = ('Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart')
NEAR = np.ones((3, 3), np.uint8)
FOLDER = HERE / 'fixtures' / 'wo175'
OP, GO, T1 = 'op-20261227/', 'celestial-go-20261204-0904/', 'arena-t1/'   # the free stage of 2026-12-27; the celestial stage of 2026-12-04; the arena of 2026-12-09
LIGHT, WATER = OP + '8/', OP + '8w/'
# (what is on it, the colour of the rune, the picture, column, row)
CELLS = (
    *(('lock', 'Water', *at) for at in ((OP + '5/b1.png', 2, 2), (OP + '5/entry-1.png', 4, 0), (OP + '5/s1.png', 2, 2), (OP + '5/l2.ref.raw', 5, 0), (OP + '5/s7.png', 2, 2), (GO + 'start.png', 3, 2), (OP + '5/entry-5.png', 3, 3))),
    *(('lock', 'Fire', *at) for at in ((GO + 'w1a-pre.png', 2, 2), (OP + '5/entry-1.png', 2, 3), (GO + 'w1t1r-ref.png', 4, 1), (OP + '5/entry-2.png', 3, 0), (GO + 'drag-gate-1796346932890468500.raw', 2, 3),
                                        (GO + 'w1t1r-pre.png', 4, 0), ('celestial-20261204-0735/drag-gate-1796342026980295000.raw', 4, 0))),
    *(('lock', 'Wood', *at) for at in ((OP + '5/s1.png', 2, 0), (T1 + 'v2.ref.raw', 0, 1), (T1 + 'v2-now.png', 4, 4), (OP + '5/s7.png', 2, 0), (OP + '5/s3.png', 1, 1), (OP + '5/s4.png', 0, 2), (OP + '5/s8.png', 1, 1))),
    *(('lock', 'Light', *at) for at in ((OP + '5/entry-3.png', 3, 2), (OP + '5/s4.png', 3, 3), ('celestial-20261204-0735/locks-ref.png', 2, 0), (GO + 'start.png', 4, 3), (OP + '5/h8.png', 0, 1), (OP + '5/s3.png', 0, 0),
                                         (OP + '5/entry-8.png', 0, 1))),
    *(('lock', 'Dark', *at) for at in ((OP + '5/entry-6.png', 1, 2), (OP + '5/entry-5.png', 5, 1), (GO + 'w1t1-pre.png', 5, 2), (GO + 'drag-gate-1796346530128877200.raw', 0, 2), (GO + 'w1t1-pre.png', 0, 1),
                                        (OP + '5/entry-4.png', 0, 0), (OP + '5/entry-7.png', 5, 0))),
    *(('lock', 'Heart', *at) for at in ((OP + '5/h8.png', 3, 2), (GO + 'start.png', 0, 0), (OP + '5/entry-7.png', 1, 1), ('celestial-20261204-0735/locks-ref.png', 2, 4), (OP + '5/s6.png', 1, 2), (OP + '5/b1.png', 1, 2),
                                         (GO + 'w1t1-post.png', 0, 0), (OP + '5/entry-1.png', 4, 2))),
    ('lock', 'Light', OP + '5/e3.png', 3, 2),   # with the splash of 8/k8.ref.raw only the BLUE part of rune_light.ROUGH refuses it (issue #194)
    *(('splash', 'Light', LIGHT + name, 1, 3) for name in ('st-8.png', 'k8.ref.raw', 'phase/p00.png', 'phase/p24.png', 'phase/p25.png', 'phase/p26.png', 'phase/p31.png', 'phase/p43.png', 'st-5.png', 'pulse-18.raw', 'k7.ref.raw')),
    *(('splash', 'Water', WATER + name, 4, y) for name, y in (('phase/p03.png', 0), ('phase/p03.png', 1), ('phase/p03.png', 4), ('st-8.png', 0), ('n1.ref.raw', 1), ('phase/p10.png', 0), ('phase/p47.png', 4), ('st-6.png', 0),
                                                              ('s1.ref.raw', 4))),
    ('splash', 'Water', 'relic-run/w2b.ref.raw', 2, 3), ('splash', 'Water', 'relic-run/139.png', 2, 3), ('splash', 'Heart', 'relic-run/w2b.ref.raw', 1, 4),
    ('glass', 'Wood', 'free-1218/c_glass_g/s2.png', 3, 1), ('glass', 'Wood', 'gods-night/b/cd399-after.png', 5, 3), ('flames', 'Heart', 'story-1217/e0.png', 0, 0), ('flames', 'Heart', 'story-1217/e0.png', 5, 1),
    ('flames', 'Dark', 'story-1217/e0.png', 5, 4), ('shock', 'Light', 'gods-night/b/m32.full.png', 1, 0), ('dissolve', 'Fire', 'relics-20261204-1121/rank1/drag-gate-1796357607807640300.post.raw', 3, 2),
    ('dissolve', 'Dark', 'relics-20261204-1121/rank1/drag-gate-1796357607807640300.post.raw', 3, 3))
# name -> (the picture, the board that it is saved as a difference to, or None)
BOARDS = {
    'wood6': (OP + '5/l4.ref.raw', None),                                          # six locked Wood runes: the planning capture of the move that the exact comparison refused
    'wood6-live': (OP + '5/drag-gate-1798345271841923000.raw', 'wood6'),           # and its capture before the touch
    'wood6-phone': (OP + '5/j9.png', None),                                        # the same board as a phone picture that was made smaller (the pictures of the app)
    'wood6-phone-live': (OP + '5/j11.png', 'wood6-phone'),
    'wood6-stars': (OP + '5/j4.png', 'wood6-phone'),                               # the same board while the enemy locks the runes: the stars of the effect fly over it
    'seven': (GO + 'w1t2-1-pre.png', None),                                        # seven locked runes of five colours, a Pandora skull on a plain Dark rune, an enhanced Light one (2026-12-04)
    'seven-live': (GO + 'w1t2r-b-pre.png', 'seven'),
    'thirty': (OP + '5/entry-7.png', None),                                        # the first board of 弱化符石: all 30 runes are locked
    'twenty': (OP + '5/l2.ref.raw', None),                                         # after one move: 20 locked ones of five colours; the ten new runes are plain or enhanced
    'light': (LIGHT + 'phase/p00.png', None),                                      # one sticky Light rune, 1,3
    'light-live': (LIGHT + 'k7.ref.raw', 'light'),                                 # the same board in another phase of the slime
    'water': (WATER + 'phase/p00.png', None),                                      # three sticky Water runes, 4,0 4,1 4,4
    'water-live': (WATER + 'phase/p47.png', 'water'),                              # of all recorded pairs the one with the most light in a neighbour (47 pixels of 3,4 by more than 60 levels)
}

LEFT_LIGHT = (OP + '5/h5.png', 5)


def pictures(colour):
    """The saved pictures of the plain rune COLOUR."""
    plain = turn.atlas()[:90]
    inner = [cell for i, (name, cell) in enumerate(plain) if name == colour and 0 < i % 6 < 5 and i // 6 % 5 < 4]
    return inner if len(inner) >= 4 else [cell for i, (name, cell) in enumerate(plain) if name == colour and i // 6 % 5 < 4]


def lowest(pics):
    return np.min([cv2.erode(p, NEAR) for p in pics], axis=0)


def sheet():
    enhanced, columns = dict(turn.enhanced_atlas()), []
    for i, colour in enumerate(COLOURS):
        pics = pictures(colour)
        skull = np.zeros((90, 90, 3), np.uint8)
        if i == 0:
            skull[turn.skull_mask()] = 255
        columns.append(np.vstack([lowest(pics), np.max([cv2.dilate(p, NEAR) for p in pics], axis=0), np.median(pics, axis=0).round().astype(np.uint8), lowest([enhanced[colour]]), skull]))
    return np.hstack(columns)


def recorded(name):
    """The board (450x540) of the recorded picture NAME."""
    import drag
    import marks
    import replay93
    if replay93.SHOTS is None:
        raise SystemExit('the recordings of the main folder are not here')
    data = (replay93.SHOTS / name).read_bytes()
    frame = drag.raw_frame(data) if name.endswith('.raw') else cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return marks.board(drag.small_frame(frame)).copy()


def saved_cells():
    """[(what, colour, 90x90 picture, row)] of wo175/cells.png, in the order of CELLS."""
    strip = cv2.imread(str(FOLDER / 'cells.png'))
    return [(what, colour, strip[90 * (i // 12):90 * (i // 12) + 90, 90 * (i % 12):90 * (i % 12) + 90], y) for i, (what, colour, _, _, y) in enumerate(CELLS)]


def saved_board(name):
    """The board NAME of BOARDS (450x540)."""
    picture, base = cv2.imread(str(FOLDER / f'{name}.png')), BOARDS[name][1]
    return picture if base is None else picture + saved_board(base)   # uint8: the sum runs over 255 as the difference did


def lit_left(name):
    """The board NAME with the light of LEFT_LIGHT on the wood at its left border."""
    board = saved_board(name).copy()
    board[:, :LEFT_LIGHT[1]] = cv2.imread(str(FOLDER / 'left-light.png'))
    return board


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, default=HERE / 'fixtures')
    parser.add_argument('--recordings', action='store_true')
    parser.add_argument('--only', default='', help='with --recordings: only these pictures of wo175/, by name, joined by commas')
    args = parser.parse_args(argv)
    if args.recordings:
        out = {'wo175/cells.png': None}
        tiles = [recorded(name)[90 * y:90 * y + 90, 90 * x:90 * x + 90] for _, _, name, x, y in CELLS]
        tiles += [np.zeros((90, 90, 3), np.uint8)] * (-len(tiles) % 12)
        out['wo175/cells.png'] = np.vstack([np.hstack(tiles[i:i + 12]) for i in range(0, len(tiles), 12)])
        for name, (picture, base) in BOARDS.items():
            out[f'wo175/{name}.png'] = recorded(picture) - (0 if base is None else recorded(BOARDS[base][0]))
        out['wo175/left-light.png'] = recorded(LEFT_LIGHT[0])[:, :LEFT_LIGHT[1]]
    else:
        out = {'light/saved-runes.png': sheet()}
    for name, picture in out.items():
        if args.only and Path(name).stem not in args.only.split(','):
            continue
        (args.out / name).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(args.out / name), picture, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        print(name, picture.shape, (args.out / name).stat().st_size)


if __name__ == '__main__':
    main()
