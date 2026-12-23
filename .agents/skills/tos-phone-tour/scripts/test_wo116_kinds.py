"""Work order 116 (issues #18, #14, #20): cells that stop every plan: fog, the 淨化印記 mark, a darkened board.

Crops in fixtures/wo116 (cells of recorded boards, no HUD): fog-cells (4 emulator and phone clouds and 2 more), fog-spill (a fog cell and the plain Heart beside it), hurricane-column (a real
whirl: stays Hurricane), purify-cells (5 marked Light runes, 2 of them under a no-entry sign), dim-rows (rows 0-2 of the 異轉 board behind a story dialog: the false `Wood*` of issue #18),
stone-wood (Wood of the same stage without a dialog), thorn-column (a real thorn column: stays `X*`), buoy-rows (the playable dimmed board of a buoy move). No device access.
The class RecordedFrames needs the local recordings and is skipped without them.
"""
import os
import re
import subprocess as sp
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(ROOT/'phone'/'tools')]
import special_cells
import state_kinds

FIX = HERE/'fixtures'/'wo116'
SHOTS = Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots')
PLAIN = cv2.imread(str(HERE/'fixtures'/'turn-plain.png'))
ALL = [(x, y) for y in range(5) for x in range(6)]


def fixture(name):
    image = cv2.imread(str(FIX/f'{name}.png'))
    assert image is not None, name
    return image


def cells(name):
    image = fixture(name)
    return [image[90*y:90*y + 90, 90*x:90*x + 90] for y in range(image.shape[0]//90) for x in range(image.shape[1]//90)]


def frame(placed=None, board=None):
    """A 540x1170 frame with the plain board (or BOARD) and the cells PLACED {(x, y): crop}."""
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = PLAIN if board is None else board
    for (x, y), crop in (placed or {}).items():
        out[620 + 90*y:620 + 90*y + crop.shape[0], 90*x:90*x + crop.shape[1]] = crop
    return out


def node(image, *flags):
    full = cv2.resize(image, (1080, 2340), interpolation=cv2.INTER_NEAREST)
    done = sp.run(['node', str(ROOT/'phone'/'autospin.js'), '--turn-frame', '--dry', *flags], input=cv2.cvtColor(full, cv2.COLOR_BGR2RGBA).tobytes(),
                  stdout=sp.PIPE, stderr=sp.STDOUT, timeout=60)
    return done.stdout.decode('utf-8')


def labels(image):
    text = node(image, '--inspect-cells', '--cell-rgb')
    plain = re.search(r'^\[TOS\] ORDINARY_CELLS=(.*)$', text, re.M)
    if plain:
        return dict(zip(ALL, plain[1].strip().split(','), strict=True)), text
    return dict(zip(ALL, [c.split(':')[0] for c in re.search(r'^\[TOS\] CELL_RGB=(.*)$', text, re.M)[1].strip().split(',')], strict=True)), text


BASE, _ = labels(frame())


def dim_board():
    rows = fixture('dim-rows')
    return np.vstack([rows, rows[:180]])


class Reader(unittest.TestCase):
    def test_the_plain_board_is_plain(self):
        self.assertTrue(set(BASE.values()) <= set(special_cells.PLAIN), BASE)

    def test_fog_is_its_own_label_and_the_neighbours_stay_plain(self):
        crops = cells('fog-cells')
        placed = {(k, k % 5): crop for k, crop in enumerate(crops)}
        read, text = labels(frame(placed))
        self.assertEqual({c for c, v in read.items() if v == 'Fog'}, set(placed))
        self.assertEqual({c: v for c, v in read.items() if c not in placed}, {c: v for c, v in BASE.items() if c not in placed})
        self.assertRegex(text, r'(?m)^\[TOS\] FOG_CELLS=0,0 5,0 1,1 2,2 3,3 4,4 \(')
        self.assertRegex(text, r'(?m)^\[TOS\] ABORT=unknown-or-special 0,0:Fog\s*$')

    def test_three_fog_cells_in_a_column_are_no_hurricane(self):
        fog = cells('fog-cells')
        spill = fixture('fog-spill')
        read, _ = labels(frame({(3, 1): fog[0], (3, 2): fog[1], (3, 4): fog[2], (2, 0): spill}))
        self.assertNotIn('Hurricane', read.values())
        self.assertEqual((read[2, 0], read[3, 0]), ('Fog', 'Heart'))   # on master 3,0 was `Hurricane`
        self.assertEqual(read[3, 3], BASE[3, 3])

    def test_a_real_hurricane_column_stays_a_hurricane(self):
        read, text = labels(frame({(0, 0): fixture('hurricane-column')}))
        self.assertEqual({c for c, v in read.items() if v == 'Hurricane'}, {(0, y) for y in range(5)})
        self.assertNotIn('FOG_CELLS', text)

    def test_the_mark_is_its_own_label_on_a_plain_and_on_a_blocked_rune(self):
        placed = {(k + 1, k % 4): crop for k, crop in enumerate(cells('purify-cells'))}
        read, text = labels(frame(placed))
        self.assertEqual({c for c, v in read.items() if v == 'PurifyMark'}, set(placed))
        self.assertEqual({c: v for c, v in read.items() if c not in placed}, {c: v for c, v in BASE.items() if c not in placed})
        self.assertIn('ABORT=unknown-or-special 1,0:PurifyMark', text)

    def test_a_dark_board_names_no_colour(self):
        read, text = labels(frame(board=dim_board()))   # issue #18: master read Wood*, Fire* and plain (wrong) Fire here
        self.assertEqual(set(read.values()), {'Dim'})
        self.assertIn('[TOS] BOARD_DARK=', text)

    def test_the_buoy_board_is_not_dark(self):
        rows = fixture('buoy-rows')
        read, text = labels(frame(board=np.vstack([rows, rows[:180]])))
        self.assertNotIn('Dim', read.values())
        self.assertNotIn('BOARD_DARK', text)

    def test_stone_skin_wood_is_plain_and_real_thorn_stays_thorn(self):
        wood = cells('stone-wood')
        read, _ = labels(frame({(k, 2): crop for k, crop in enumerate(wood)}))
        self.assertEqual([read[k, 2] for k in range(len(wood))], ['Wood'] * len(wood))
        read, _ = labels(frame({(5, 0): fixture('thorn-column')}))
        self.assertEqual([read[5, y] for y in range(5)], ['Water*', 'Water*', 'Wood*', 'Heart*', 'Light*'])   # the labels of master

    def test_mark_cells_cannot_put_a_colour_on_a_stopped_cell(self):
        for crop, label in ((cells('fog-cells')[0], 'Fog'), (cells('purify-cells')[0], 'PurifyMark')):
            text = node(frame({(2, 2): crop}), '--mark-cells=2,2:l', '--raw-board-log')
            self.assertIn(f'ABORT=unknown-or-special 2,2:{label}', text)
            self.assertNotIn('[TOS] PATH=', text)


class Kinds(unittest.TestCase):
    def test_the_limits_of_both_readers_are_the_same(self):
        source = (ROOT/'phone'/'autospin.js').read_text(encoding='utf-8')
        for name in ('FOG', 'PURIFY'):
            body = re.search(rf'^const {name} = \{{(.*?)\}};', source, re.M)[1]
            self.assertEqual({k: float(v) for k, v in re.findall(r'(\w+): ([\d.]+)', body)}, {k: float(v) for k, v in getattr(state_kinds, name).items()}, name)

    def test_every_crop_is_its_kind_and_nothing_else_is(self):
        for name, test in (('fog-cells', state_kinds.is_fogged), ('purify-cells', state_kinds.has_purify_mark)):
            for other in ('fog-cells', 'purify-cells', 'hurricane-column', 'stone-wood', 'thorn-column', 'buoy-rows', 'dim-rows'):
                for k, crop in enumerate(cells(other)):
                    with self.subTest(name, crop=f'{other} {k}'):
                        self.assertEqual(test(crop), other == name)
        self.assertEqual([state_kinds.is_fogged(c) for c in cells('fog-spill')], [True, False])

    def test_the_saved_examples_of_the_other_kinds_are_not_blocked(self):
        paths = sorted(state_kinds.FIXTURES.glob('*.png'))
        self.assertGreater(len(paths), 20)
        for path in paths:
            image = cv2.imread(str(path))
            if image.shape[0] == image.shape[1]:
                with self.subTest(path.name):
                    self.assertFalse(state_kinds.is_fogged(state_kinds.small(image)) or state_kinds.has_purify_mark(state_kinds.small(image)))

    def test_recognise_names_the_kinds(self):
        seen = state_kinds.recognise(frame({(1, 1): cells('fog-cells')[3], (4, 2): cells('purify-cells')[0]})).cells
        self.assertEqual({c: [s.state for s in v if s.confident] for c, v in seen.items()}, {(1, 1): ['fogged'], (4, 2): ['purify_mark']})


def plan_text(route='0,0 0,1'):
    rows = [','.join(BASE[x, y] for x in range(6)) for y in range(5)]
    return '\n'.join(f'[TOS] BOARD_ROW{y}={row}' for y, row in enumerate(rows)) + f'\n[TOS] PATH={route}\n'


class AnswersAll:
    """A store in which every pixel and every state has a user answer: it must not open a blocked board."""
    def covered(self, png): return True, ''
    def kind_handling(self, state): return special_cells.ORDINARY_HANDLING, ''
    def exemplars(self, state): return []
    def exemplars_with_base(self, state): return []
    def skipped_lines(self): return []


class Gate(unittest.TestCase):
    def gate(self, image, inspector=lambda f: [], **kw):
        pre = special_cells.PreTouch(None, route=[(0, 0), (0, 1)], plan_text=plan_text(), inspector=inspector, **kw)
        pre.rules = AnswersAll()
        pre.veto(image)
        return pre

    def test_a_plain_board_passes(self):
        self.gate(frame())

    def test_a_blocked_cell_off_the_route_is_refused_by_name_although_every_answer_exists(self):
        for crop, state in ((cells('fog-cells')[4], 'fogged'), (cells('purify-cells')[0], 'purify_mark'), (cells('purify-cells')[3], 'purify_mark')):
            with self.subTest(state), self.assertRaisesRegex(special_cells.Refused, rf'Rune state {state} at 5,4: .*No touch'):
                self.gate(frame({(5, 4): crop}))

    def test_an_overlay_option_does_not_open_it(self):
        with self.assertRaisesRegex(special_cells.Refused, 'Rune state fogged at 5,4'):
            self.gate(frame({(5, 4): cells('fog-cells')[0]}), overlay='frost', overlay_keep={(0, 0), (0, 1)})

    def test_a_label_of_the_node_reader_alone_refuses(self):
        for label, state in special_cells.BLOCK_LABELS.items():
            with self.subTest(label), self.assertRaisesRegex(special_cells.Refused, f'Rune state {state} at '):
                self.gate(frame(), inspector=lambda f, label=label: [(3, 3, label)])

    def test_the_real_reader_refuses_a_dark_board_by_name(self):
        with self.assertRaisesRegex(special_cells.Refused, 'Rune state dark at the board: .*capture again'):
            self.gate(frame(board=dim_board()), inspector=special_cells.inspect)


@unittest.skipUnless((SHOTS/'emulator/fog/state-library/fog-01.png').is_file() and (SHOTS/'daji-yizhuan/v1.ref.raw').is_file(), 'the local recordings are not on this machine')
class RecordedFrames(unittest.TestCase):
    A = {(1, 0), (2, 0), (1, 1), (3, 1), (4, 1), (1, 2), (3, 2), (5, 3), (1, 4), (3, 4)}
    B = {(1, 0), (2, 0), (4, 0), (5, 0), (0, 1), (2, 1), (0, 2), (3, 3), (0, 4), (3, 4)}
    ROW = {(x, 2) for x in range(6)}
    MARKS = {(2, 0), (3, 0), (0, 1), (2, 1), (3, 2), (3, 4)}
    CASES = {   # frame: (label, cells)
        'emulator/fog/state-library/fog-01.png': ('Fog', A), 'emulator/fog/state-library/fog-02.png': ('Fog', A), 'emulator/fog/state-library/e2-before.png': ('Fog', A),
        'emulator/fog/state-library/s67.png': ('Fog', B), 'emulator/fog/state-library/c4-after.png': ('Fog', B),
        'sat-1212/relic/cmd-kill-before.png': ('Fog', ROW), 'sat-1212/relic/cmd-w5-after.png': ('Fog', ROW), 'enota9-20261203-114650/boss.png': ('Fog', {(3, 2), (4, 3), (5, 3), (3, 4)}),
        'daji-yizhuan/v1.ref.raw': ('PurifyMark', MARKS), 'daji-yizhuan/c1.ref.raw': ('PurifyMark', MARKS), 'daji-yizhuan/c1-after.png': ('PurifyMark', {(2, 0), (5, 3)}),
        'daji-yizhuan/c2.ref.raw': ('PurifyMark', {(2, 0), (5, 3)}), 'gods-night/b/c44-after.png': ('PurifyMark', {(3, 0), (4, 0), (2, 2)}),
        'yizhuan-2/b/d11.ref.raw': ('Dim', set(ALL)), 'yizhuan-2/b/t10.png': ('Dim', set(ALL)), 'phone-heart/b/c2.ref.raw': ('Dim', set(ALL)),
        'yizhuan-2/b/d12.ref.raw': (None, set()), 'yizhuan-2/b/t1.ref.raw': (None, set()), 'gods-night/m359-after.png': (None, set()), 'gods-night/b/m392.ref.png': (None, set())}

    def test_both_readers_name_the_cells(self):
        import drag
        for name, (label, wanted) in self.CASES.items():
            path = SHOTS/name
            if not path.is_file():
                continue
            image = drag.raw_frame(path.read_bytes()) if path.suffix == '.raw' else cv2.imread(str(path))
            listed = special_cells.inspect(image, timeout=60) or []
            with self.subTest(name):
                self.assertEqual({(x, y) for x, y, seen in listed if seen in special_cells.BLOCK_LABELS}, wanted)
                self.assertTrue(all(seen == label for x, y, seen in listed if (x, y) in wanted))
                if label != 'Dim':
                    self.assertEqual(set(state_kinds.blocked_cells(image)), wanted)


if __name__ == '__main__':
    unittest.main()
