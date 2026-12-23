"""Work order 116 (issues #18, #14, #20): cells that stop every plan: fog, the 淨化印記 mark, a darkened board.

Crops in fixtures/wo116 (cells of recorded boards, no HUD): fog-cells (4 emulator and phone clouds and 2 more), fog-spill (a fog cell and the plain Heart beside it), hurricane-column (a real
whirl: stays Hurricane), purify-cells (5 marked Light runes, 2 of them under a no-entry sign), dim-rows (rows 0-2 of the 異轉 board behind a story dialog: the false `Wood*` of issue #18),
stone-wood (Wood of the same stage without a dialog), fog-darkest (round 2: the three darkest
real phone fog cells, mean value 131 to 132), fog-hand (the pointing hand of a selection prompt over fog), hurricane-bright (a whirl over a column, one cell at 113), thorn-column (a real thorn column: stays `X*`), buoy-rows (the playable dimmed board of a buoy move). No device access.
The class RecordedFrames needs the local recordings and is skipped without them.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


def node_labels(crops):
    """The labels of up to five crops on one plain board (no two in one column)."""
    spots = [(k, k % 5) for k in range(len(crops))]
    read, _ = labels(frame(dict(zip(spots, crops, strict=True))))
    return [read[spot] for spot in spots]


def scaled(crop, factor):
    return (crop * factor).astype(np.uint8)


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

    def test_the_darkest_real_fog_is_fog_with_a_margin(self):
        crops = cells('fog-darkest')
        self.assertTrue(all(state_kinds.fog_numbers(crop)[4] - state_kinds.FOG['value'] >= 5 for crop in crops))
        self.assertEqual(node_labels(crops), ['Fog'] * 3)
        self.assertEqual(node_labels([scaled(crop, 0.96) for crop in crops]), ['Fog'] * 3)   # a cloud phase that is a little darker

    def test_a_grey_cell_between_fog_and_hurricane_is_unknown_and_never_a_colour(self):
        for factor in (0.94, 0.88, 0.82):
            with self.subTest(factor=factor):
                dark = [scaled(crop, factor) for crop in cells('fog-darkest')]
                self.assertTrue(all(state_kinds.fog_numbers(crop)[4] < state_kinds.FOG['value'] for crop in dark))
                self.assertEqual(node_labels(dark), ['Fog?'] * 3)
                self.assertEqual([state_kinds.fog_look(crop) for crop in dark], ['unclear_fog'] * 3)
        _, text = labels(frame({(2, 3): dark[0]}))
        self.assertIn('[TOS] UNCLEAR_FOG_CELLS=2,3 (', text)
        self.assertIn('[TOS] ABORT=unknown-or-special 2,3:Fog?', text)

    def test_one_whirl_cell_alone_and_fog_under_the_pointing_hand_are_unknown(self):
        crops = [cells('hurricane-bright')[2], cells('fog-hand')[0]]   # the hand of a selection prompt over fog: before, the reader said plain `Heart`
        self.assertEqual(node_labels(crops), ['Fog?'] * 2)
        with self.assertRaisesRegex(special_cells.Refused, 'Rune state unclear_fog at 5,4'):
            Gate().gate(frame({(5, 4): crops[1]}))

    def test_both_hurricane_columns_keep_their_name_in_both_readers(self):
        for name in ('hurricane-column', 'hurricane-bright'):
            with self.subTest(name):
                image = frame({(4, 0): fixture(name)})
                read, _ = labels(image)
                self.assertEqual({c: v for c, v in read.items() if v != BASE[c]}, {(4, y): 'Hurricane' for y in range(5)})
                self.assertEqual(state_kinds.blocked_cells(image), {})
                self.assertEqual(state_kinds.hurricane_columns(state_kinds.to_board(image)), {4})
                self.assertTrue(all(state_kinds.FOG['value'] - state_kinds.fog_numbers(c)[4] > 3 for c in cells(name) if state_kinds.fog_look(c)))

    def test_a_grey_middle_on_a_plain_border_is_no_fog(self):
        crop = PLAIN[0:90, 0:90].copy()
        crop[9:82, 9:82] = cells('fog-cells')[0][9:82, 9:82]   # the whole inner square: only the border limit keeps it out
        grey, border, saturated, dark, value = state_kinds.fog_numbers(crop)
        limit = state_kinds.FOG
        self.assertTrue(grey >= limit['grey'] and saturated <= limit['saturated'] and dark <= limit['dark'] and value >= limit['value'] and border < 0.1, (grey, border, saturated, dark, value))
        self.assertIsNone(state_kinds.fog_look(crop))
        self.assertNotIn('Fog', node_labels([crop])[0])

    def test_a_gold_rim_without_the_pale_coin_is_no_mark(self):
        crop = cells('purify-cells')[0].copy()
        yy, xx = np.mgrid[:90, :90]
        crop[np.hypot(yy - 22, xx - 75) <= 9.5] = (20, 150, 200)
        self.assertGreater(state_kinds.purify_numbers(crop)[1], state_kinds.PURIFY['gold'])
        self.assertFalse(state_kinds.has_purify_mark(crop))
        self.assertNotEqual(node_labels([crop]), ['PurifyMark'])

    def test_the_puzzle_mode_refuses_fog_and_the_mark(self):
        with tempfile.TemporaryDirectory() as folder:
            for crop in (cells('fog-cells')[0], cells('purify-cells')[0]):
                path = Path(folder)/'board.png'
                cv2.imwrite(str(path), cv2.resize(frame({(5, 4): crop}), (1080, 2340), interpolation=cv2.INTER_NEAREST))
                done = sp.run(['node', str(ROOT/'phone'/'autospin.js'), '--puzzle', '1,1;2,1;3,1', '--puzzle-image', str(path), '--dry'], stdout=sp.PIPE, stderr=sp.STDOUT, timeout=60)
                self.assertIn('Uncertain or modified puzzle cell 5,4 (no touch)', done.stdout.decode('utf-8'))

    def test_the_reader_says_what_is_under_the_mark(self):
        text = node(frame({(2, 0): cells('purify-cells')[0]}))
        self.assertIn('[TOS] PURIFY_UNDER=2,0:Light\n', text.replace('\r', ''))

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
        for name in ('FOG', 'UNCLEAR_FOG', 'PURIFY'):
            body = re.search(rf'^const {name} = \{{(.*?)\}};', source, re.M)[1]
            self.assertEqual({k: float(v) for k, v in re.findall(r'(\w+): ([\d.]+)', body)}, {k: float(v) for k, v in getattr(state_kinds, name).items()}, name)

    def test_every_crop_is_its_kind_and_nothing_else_is(self):
        for name, test in (('fog-cells', state_kinds.is_fogged), ('purify-cells', state_kinds.has_purify_mark)):
            for other in ('fog-cells', 'purify-cells', 'hurricane-column', 'hurricane-bright', 'stone-wood', 'thorn-column', 'buoy-rows', 'dim-rows'):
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
                    self.assertFalse(state_kinds.fog_look(state_kinds.small(image)) or state_kinds.has_purify_mark(state_kinds.small(image)))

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

    def test_the_reference_is_judged_too(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'ref.png'
            cv2.imwrite(str(path), frame({(5, 4): cells('fog-cells')[0]}))
            pre = special_cells.PreTouch(path, route=[(0, 0), (0, 1)], plan_text=plan_text(), inspector=lambda f: [])
            pre.rules = AnswersAll()
            with self.assertRaisesRegex(special_cells.Refused, 'Rune state fogged at 5,4'):
                pre.preflight()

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


MARK = (5, 4)


class Override(unittest.TestCase):
    """drag.py --allow-kind purify_mark --allow-cells: the exception rule for marks (round 2)."""
    def gate(self, image, allow, letter='l', under='Light', board=True, labels_=None, **kw):
        rows = [[BASE[x, y] for x in range(6)] for y in range(5)]
        rows[4][5] = {'l': 'Light', 'f': 'Fire'}[letter]
        text = '\n'.join(f'[TOS] BOARD_ROW{y}={",".join(row)}' for y, row in enumerate(rows)) if board else ''
        marked = [(x, y, 'PurifyMark') for x, y in state_kinds.blocked_cells(image)] if labels_ is None else labels_
        pre = special_cells.PreTouch(None, route=[(0, 0), (0, 1)], plan_text=text, inspector=lambda f: marked, allow_marks=allow, under=lambda f: {MARK: under}, **kw)
        pre.rules = NoAnswers()
        pre.veto(image)
        return pre

    def setUp(self):
        self.marked = frame({MARK: cells('purify-cells')[0]})

    def test_exactly_the_marked_cells_pass_without_an_answer(self):
        pre = self.gate(self.marked, [MARK])
        self.assertTrue(any('exception rule for marks (purify_mark) at 5,4' in note for note in pre.notes), pre.notes)

    def test_a_wrong_list_refuses(self):
        for allow, words in (([(4, 4)], 'marked and not named: 5,4; named and not marked: 4,4'), ([MARK, (4, 4)], 'named and not marked: 4,4')):
            with self.subTest(allow), self.assertRaisesRegex(special_cells.Refused, words):
                self.gate(self.marked, allow)

    def test_the_flag_without_the_mark_refuses(self):
        with self.assertRaisesRegex(special_cells.Refused, 'but the reader marks none'):
            self.gate(frame(), [MARK])

    def test_both_readers_must_mark_the_cells(self):
        with self.assertRaisesRegex(special_cells.Refused, 'but the reader marks none'):
            self.gate(self.marked, [MARK], labels_=[])

    def test_another_unknown_cell_still_needs_its_answer(self):
        with self.assertRaisesRegex(special_cells.Refused, 'without a user answer: 1,1:Water\\+'):
            self.gate(self.marked, [MARK], labels_=[(5, 4, 'PurifyMark'), (1, 1, 'Water+')])

    def test_fog_and_a_dark_board_stay_refused(self):
        with self.assertRaisesRegex(special_cells.Refused, 'Rune state fogged at 0,2'):
            self.gate(frame({MARK: cells('purify-cells')[0], (0, 2): cells('fog-cells')[0]}), [MARK])
        with self.assertRaisesRegex(special_cells.Refused, 'Rune state dark'):
            self.gate(self.marked, [MARK], labels_=[(0, 0, 'Dim')])

    def test_the_colour_and_a_second_state_are_still_checked(self):
        for kw, words in ((dict(letter='f'), 'The plan has f at .5, 4. but the reader calls the marked rune Light'), (dict(letter='f', under='Fire'), 'the rune under the mark is Light'),
                          (dict(under='Light+'), 'carries another mark'), (dict(under=None), 'carries another mark'), (dict(board=False), 'has no board')):
            with self.subTest(**kw), self.assertRaisesRegex(special_cells.Refused, words):
                self.gate(self.marked, [MARK], **kw)

    def test_the_option_of_drag(self):
        import drag
        good = ['RUN', 'REF', 'PLAN', '--allow-kind', 'purify_mark', '--allow-cells', '2,0+3,0']
        self.assertEqual(drag.take_allow_option(good), (['RUN', 'REF', 'PLAN'], ((2, 0), (3, 0))))
        self.assertEqual(drag.take_allow_option(['RUN', 'REF', 'PLAN']), (['RUN', 'REF', 'PLAN'], ()))
        for bad, words in ((['--allow-kind', 'purify_mark'], 'together'), (['--allow-cells', '2,0'], 'together'), (['--allow-kind', 'fogged', '--allow-cells', '2,0'], 'not allowed'),
                           (['--allow-kind', 'purify', '--allow-cells', '2,0'], 'not allowed'), (['--allow-kind', 'purify_mark', '--allow-cells', '2,0 3,0'], 'C,R'),
                           (['--allow-kind', 'purify_mark', '--allow-cells', '2,0+2,0'], 'Duplicate'), (['--allow-kind', 'purify_mark', '--allow-cells'], 'one value'),
                           (['--allow-kind', 'purify_mark', '--allow-kind', 'purify_mark', '--allow-cells', '2,0'], 'once')):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, words):
                drag.take_allow_option(bad)

    def test_a_dry_mode_and_a_mixed_exception_refuse(self):
        import drag
        flags = ['--allow-kind', 'purify_mark', '--allow-cells', '2,0']
        for args, words in ((['--plan-test', 'PLAN'], 'live drag only'), (['--gate-test', 'A', 'B'], 'live drag only'), (['RUN', 'REF', 'PLAN', '--overlay', 'frost'], 'does not go with'),
                            (['RUN', 'REF', 'PLAN', '--animated', '2,0'], 'does not go with'), (['RUN', 'REF', 'PLAN', '--shocked', '2,0'], 'does not go with'),
                            (['RUN', 'REF', 'PLAN', '--start-portrait', '1'], 'does not go with')):
            with self.subTest(args), self.assertRaisesRegex(ValueError, words):
                drag.main(args + flags)

    def test_spin_and_turn_do_not_take_it(self):
        with tempfile.TemporaryDirectory() as folder:
            done = sp.run([shutil.which('bash') or 'bash', str(HERE/'spin.sh'), folder, 'x1', '--allow-kind=purify_mark'], stdout=sp.PIPE, stderr=sp.STDOUT, timeout=60,
                          env={**os.environ, 'TOS_SERIAL': 'no-device'})
            self.assertNotEqual(done.returncode, 0)
            self.assertIn('Unsupported spin option: --allow-kind=purify_mark', done.stdout.decode('utf-8', 'replace'))
        for name in ('turn.py', 'spin_one.py', 'spin.sh'):
            self.assertNotRegex((HERE/name).read_text(encoding='utf-8'), 'allow[-_](kind|cells|marks)', name)


class NoAnswers(AnswersAll):
    def covered(self, png): return False, 'no answer'
    def kind_handling(self, state): return None, 'no answer'


@unittest.skipUnless((SHOTS/'daji-yizhuan/c1.ref.raw').is_file() and (SHOTS/'daji-yizhuan/c1.txt').is_file(), 'the local recordings are not on this machine')
class RecordedOverride(unittest.TestCase):
    """The recorded 異轉 sends through the real drag.main up to the touch: v1 (the board of c1), c1 and c2."""
    SIX, TWO = '2,0+3,0+0,1+2,1+3,2+3,4', '2,0+5,3'

    def send(self, name, plan, *flags):
        import drag
        reached = []

        def stop(adb, path, reference, gate, attempt, animated=(), log=print, frame_veto=None, **kw):
            frame_veto(drag.raw_frame((SHOTS/'daji-yizhuan'/f'{name}.ref.raw').read_bytes()))   # the live frame: the same board
            reached.append(tuple(path[0]))
            raise drag.GuardRefusal('TEST STOP before the touch')

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(drag, 'send_once', stop), mock.patch.object(drag, 'adb_command', lambda: ('no-device',)), \
                contextlib.redirect_stderr(io.StringIO()):
            code = drag.main([folder, str(SHOTS/'daji-yizhuan'/f'{name}.ref.raw'), str(SHOTS/'daji-yizhuan'/plan), *flags])
            self.assertEqual(code, 1)
            return bool(reached), (Path(folder)/'actions.log').read_text(encoding='utf-8')

    def test_refused_without_the_flag_open_with_the_exact_cells_refused_with_a_wrong_list(self):
        for name, plan, right, wrong in (('v1', 'c1.txt', self.SIX, self.TWO), ('c1', 'c1.txt', self.SIX, self.SIX[:-4]), ('c2', 'c2.txt', self.TWO, self.SIX)):
            with self.subTest(name):
                sent, log = self.send(name, plan)
                self.assertFalse(sent)
                self.assertIn('Rune state purify_mark at ' + right.replace('+', ' '), log)
                self.assertNotIn('exception move', log)
                sent, log = self.send(name, plan, '--allow-kind', 'purify_mark', '--allow-cells', right)
                self.assertTrue(sent, log)
                self.assertIn(f'| exception move | purify_mark | {right}\n', log)
                sent, log = self.send(name, plan, '--allow-kind', 'purify_mark', '--allow-cells', wrong)
                self.assertFalse(sent)
                self.assertIn('The list must be exactly the marked cells. No touch.', log)
                self.assertIn(f'| exception move | purify_mark | {wrong}\n', log)

    def test_a_board_without_the_mark_refuses_the_flag(self):
        import drag
        clear = SHOTS/'yizhuan-2/b/t1.ref.raw'
        if not clear.is_file():
            self.skipTest('no clear frame')
        pre = special_cells.PreTouch(clear, route=[(0, 0), (0, 1)], plan_text='', allow_marks=[(2, 0)])
        with self.assertRaisesRegex(special_cells.Refused, 'but the reader marks none'):
            pre.preflight()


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
        'sat-1212/relic/347-a.png': ('Fog', ROW), 'sat-1212/343-before.png': ('Fog', ROW),
        'gods-night/m359-after.png': (None, set()), 'gods-night/rc-m359b.png': (None, set()), 'gods-night/pc/w3c.png': (None, set()),
        'daji-yizhuan/v1.ref.raw': ('PurifyMark', MARKS), 'daji-yizhuan/c1.ref.raw': ('PurifyMark', MARKS), 'daji-yizhuan/c1-after.png': ('PurifyMark', {(2, 0), (5, 3)}),
        'daji-yizhuan/c2.ref.raw': ('PurifyMark', {(2, 0), (5, 3)}), 'gods-night/b/c44-after.png': ('PurifyMark', {(3, 0), (4, 0), (2, 2)}),
        'yizhuan-2/b/d11.ref.raw': ('Dim', set(ALL)), 'yizhuan-2/b/t10.png': ('Dim', set(ALL)), 'phone-heart/b/c2.ref.raw': ('Dim', set(ALL)),
        'yizhuan-2/b/d12.ref.raw': (None, set()), 'yizhuan-2/b/t1.ref.raw': (None, set()), 'gods-night/b/m392.ref.png': (None, set())}

    def test_fog_under_the_pointing_hand_of_a_selection_prompt(self):
        for name, hand in (('sat-1212/relic/351-b.png', (1, 2)), ('sat-1212/352-before.png', (2, 2)), ('sat-1212/relic/345-b.png', (5, 2))):
            path = SHOTS/name
            if not path.is_file():
                continue
            image = cv2.imread(str(path))
            with self.subTest(name):
                self.assertEqual(state_kinds.blocked_cells(image), {c: 'unclear_fog' if c == hand else 'fogged' for c in self.ROW})
                read = re.search(r'^\[TOS\] CELL_RGB=(.*)$', node(image, '--inspect-cells', '--cell-rgb', '--outline-ignored'), re.M)[1].split(',')   # without the flag two of them stop as an uncertain outline
                self.assertEqual({c: v.split(':')[0] for c, v in zip(ALL, read, strict=True) if c in self.ROW}, {c: 'Fog?' if c == hand else 'Fog' for c in self.ROW})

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
