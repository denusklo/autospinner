"""Work order 160 (issue #144): the runes that the OWNER set in the app, for one plan of one picture (`owner_cells` of spin_one.run). Core tests: small crops of recorded cells on plain boards
(fixtures/wo160 and the fixtures of older orders), the fake phone, no device, no recordings, no saved answer of the user. The replay of the recorded boards is test_wo160_replay.py.

  Argument     what the argument takes, and how long it is there
  Names        which mark the readers name on a recorded cell; MARKS: with a touch no named mark, without one only the marks that say so
  Closed       what no set cell opens, also not 30 of them: each stop with its own reason
  Others       a set cell makes the check of ANOTHER cell not looser: 0, 1 and 30 set cells, right and wrong colours
  Gate         PreTouch: the pixels, the readings, the letters and the route of the set cells on each capture
  Whole        spin_one.run on the fake phone: a path, the flags, the two log lines, the touch; without the argument everything as before
  NoOtherWay   spin.sh, turn.py, a flag of spin_one.py, an environment variable and a file give no colour
"""
import contextlib
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess as sp
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone' / 'tools'))
import drag  # noqa: E402
import fake_device  # noqa: E402
import marked_board  # noqa: E402
import owner_cells as rules  # noqa: E402
import special_cells  # noqa: E402
import spin_one  # noqa: E402
import symbol_runes  # noqa: E402
import turn  # noqa: E402
from turn import Stop  # noqa: E402

FX = HERE / 'fixtures'
META = json.loads((FX / 'wo160' / 'cells.json').read_text(encoding='utf-8'))
STRIP = cv2.imread(str(FX / 'wo160' / 'cells.png'))
CELL = {m['name']: STRIP[:, 90 * i:90 * i + 90] for i, m in enumerate(META)}
PLAIN = turn.PLAIN   # the 30 letters of fixtures/turn-plain.png
SMALL = ['--search-ms=0', '--search-states=20000', '--first-combos=2+']
ALL = {(x, y) for y in range(5) for x in range(6)}
REAL_RUN, PATIENT = sp.run, None


def setUpModule():
    """A busy machine: the 10 s that the tools give the node reader say nothing about a rule."""
    global PATIENT
    PATIENT = patch.object(sp, 'run', lambda cmd, *a, **k: REAL_RUN(cmd, *a, **{**k, **({'timeout': 600} if 'timeout' in k else {})}))
    PATIENT.start()


def tearDownModule():
    PATIENT.stop()


def frame(board=None):
    """A 540x1170 frame with BOARD (450x540; default: 30 plain runes) and nothing else."""
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[620:1070] = cv2.imread(str(FX / 'turn-plain.png')) if board is None else board
    return out


def put(f, cell, picture):
    x, y = cell
    f[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90] = picture
    return f


def raw(f):
    return cv2.cvtColor(f, cv2.COLOR_BGR2RGB).tobytes()


def letter(cell, rows=PLAIN):
    return rows[cell[1] * 6 + cell[0]]


def rows_text(letters=PLAIN, **more):
    """The board lines of a plan log."""
    names = [turn.NAMES[c] for c in letters]
    for cell, name in more.get('put', {}).items():
        names[cell[1] * 6 + cell[0]] = name
    return ''.join(f'[TOS] BOARD_ROW{y}={",".join(names[6 * y:6 * y + 6])}\n' for y in range(5))


@contextlib.contextmanager
def owner(cells):
    """special_cells.OWNER_CELLS as spin_one.run sets it."""
    with patch.object(special_cells, 'OWNER_CELLS', cells):
        yield


class NoAnswers:
    """In the place of the saved answers of the user (known_states.KnownStates): none, but the two that every tool reads for a bracket and a glass shield when a test gives them."""
    by_state, conflicts = {}, set()

    def __init__(self, **given):
        self.given = given

    def exemplars(self, state):
        return []

    def exemplars_with_base(self, state):
        return []

    def covered(self, png):
        return False, 'no user answer'

    def kind_handling(self, state):
        return self.given.get(state), f'no user answer for the state {state}'


def no_answers(test, **given):
    answers = patch.object(special_cells.PreTouch, '_rules', lambda self: NoAnswers(**given))
    answers.start()
    test.addCleanup(answers.stop)


def spin(folder, pre, flags=(), cells=None, gate=None, post=None, name='x'):
    """spin_one.run on the fake phone. (exit code or the text of the stop, the packets of the drags, the solver calls)"""
    scene = fake_device.Scene(name, pre=[raw(f) for f in pre], gate=None if gate is None else raw(gate), post=None if post is None else raw(post))
    device, solved, real = fake_device.FakeDevice([scene], advance_on_drag=False), [], sp.run

    def watched(cmd, *a, **k):
        if '--spin-frame' in cmd:
            solved.append([str(c) for c in cmd[2:]])
        return real(cmd, *a, **k)
    with device.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), patch.object(sp, 'run', watched):
        try:
            code = spin_one.run(Path(folder), name, [*SMALL, *flags], owner_cells=cells) if cells is not None else spin_one.run(Path(folder), name, [*SMALL, *flags])
        except (Stop, ValueError) as error:
            code = str(error)
    return code, [e for d in device.drags for e in d.events], solved


class Argument(unittest.TestCase):
    def test_only_cells_of_the_board_with_a_letter_and_a_truth_value(self):
        good = {(3, 1): ('h', True), (0, 4): ('w', False)}
        self.assertIs(rules.checked(good), good)
        self.assertEqual((rules.checked(None), rules.checked({})), (None, {}))
        for bad in ({(6, 0): ('h', True)}, {(0, 5): ('h', True)}, {(-1, 0): ('h', True)}, {(True, 0): ('h', True)}, {'3,1': ('h', True)}, {(3, 1, 0): ('h', True)}, {(3.0, 1): ('h', True)},
                    {(3, 1): ('x', True)}, {(3, 1): ('H', True)}, {(3, 1): ('hw', True)}, {(3, 1): ('', True)}, {(3, 1): ('h', 1)}, {(3, 1): ('h', None)}, {(3, 1): ['h', True]}, {(3, 1): 'h'},
                    {(3, 1): ('h',)}, {(3, 1): (None, True)}, [((3, 1), ('h', True))], '3,1:h', 5):
            with self.assertRaisesRegex(ValueError, '^owner_cell_board: '):
                rules.checked(bad)

    def test_a_bad_set_stops_before_the_run_and_the_cells_live_for_one_run_only(self):
        with patch.object(spin_one, '_run', side_effect=AssertionError('the run began')):
            with self.assertRaisesRegex(Stop, '^owner_cell_board: '):
                spin_one.run(Path('.'), 'x', [], owner_cells={(9, 9): ('h', True)})
        self.assertIsNone(special_cells.OWNER_CELLS)
        given, during = {(3, 1): ('h', True)}, []
        for end in (None, Stop('a stop'), KeyboardInterrupt()):
            def run(*_, end=end):
                during.append((special_cells.OWNER_CELLS, special_cells.PreTouch(None).owner))
                if end:
                    raise end
            with patch.object(spin_one, '_run', run), contextlib.suppress(Stop, KeyboardInterrupt):
                spin_one.run(Path('.'), 'x', [], owner_cells=given)
            self.assertIs(during[-1][0], given)          # the same object, as STICKY_DECLARED: the service reads it there
            self.assertEqual(during[-1][1], given)
            self.assertIsNone(special_cells.OWNER_CELLS)
        for none in ((), (None,), ({},)):
            with patch.object(spin_one, '_run', lambda *_: during.append(special_cells.OWNER_CELLS)):
                spin_one.run(Path('.'), 'x', [], *none)
            self.assertIsNone(during[-1])
        self.assertEqual(special_cells.PreTouch(None).owner, {})

    def test_the_words_of_the_logs(self):
        cells = {(0, 4): ('w', False), (3, 1): ('h', True)}
        self.assertEqual(rules.line(cells), 'OWNER_CELLS=3,1:h 0,4:w!')
        looks = {(3, 1): rules.Look('Badge?Heart/Fire', ()), (0, 4): rules.Look('plain', ('skull',))}
        self.assertEqual(rules.log_lines(cells, looks, {(0, 4): 'Dark'}),
                         ['OWNER_CELL 3,1 Heart: set by the owner in the app, for this plan only; the PC reads Badge?Heart/Fire',
                          'OWNER_CELL 0,4 Water (not touched): set by the owner in the app, for this plan only; the PC reads Dark, marks: skull'])
        self.assertTrue(rules.log_lines({(3, 1): ('h', True)}, {(3, 1): rules.Look('Heart', ())}, {})[0].endswith('the PC reads Heart (not sure)'))
        self.assertTrue(rules.log_lines({(3, 1): ('h', True)}, {(3, 1): rules.Look('plain', ())}, {})[0].endswith('the PC reads plain'))


class Names(unittest.TestCase):
    """The readers of the tools on recorded cells, 12 of them on one plain board."""
    AT = {'weathered-water': (0, 0), 'weathered-wood': (1, 0), 'weathered-dark': (2, 0), 'weathered-heart': (3, 0), 'skull-water': (4, 0), 'skull-heart': (5, 0), 'glass-heart': (0, 2), 'curse-dark': (1, 2),
          'fire-dark': (2, 2), 'bomb-dark': (3, 2), 'frozen': (4, 2), 'noentry-light': (5, 2), 'glow-light': (0, 4), 'badge-heart': (1, 4), 'dragon-water': (2, 4), 'thorn-water': (4, 4)}
    NAMED = {'skull-water': 'skull', 'skull-heart': 'skull', 'glass-heart': 'shield', 'curse-dark': 'curse', 'fire-dark': 'fire', 'bomb-dark': 'ice', 'frozen': 'frozen', 'glow-light': 'glow', 'thorn-water': 'thorn',
             'noentry-light': 'no-entry'}   # (the orange sign over a Light rune: the reader knows it since issue #177)

    @classmethod
    def setUpClass(cls):
        cls.board = frame()
        for name, cell in cls.AT.items():
            put(cls.board, cell, CELL[name])
        special_cells.inspect(cls.board)   # one run of the node reader

    def setUp(self):
        no_answers(self)
        again = special_cells.inspect
        kept = patch.object(special_cells, 'inspect', lambda f, *a, **k: self.read if np.array_equal(f, self.board) else again(f, *a, **k))
        self.read = again(self.board)
        kept.start()
        self.addCleanup(kept.stop)

    def look(self, touch, names=None):
        with owner({cell: ('w', touch) for name, cell in self.AT.items() if names is None or name in names}):
            return special_cells.owner_look(self.board)

    def test_the_node_reader_calls_the_recorded_cells_what_it_called_them_in_the_recordings(self):
        labels = {(x, y): label for x, y, label in self.read}
        got = {name: labels.get(cell, 'plain') for name, cell in self.AT.items()}
        self.assertEqual({k: v for k, v in got.items() if v != 'plain'},
                         {'weathered-wood': 'Wood+', 'weathered-dark': 'Dark+', 'weathered-heart': 'Heart+', 'skull-heart': 'Heart+', 'curse-dark': 'Dark&', 'fire-dark': 'Dark$', 'bomb-dark': 'Fire#',
                          'frozen': 'Fire#', 'glow-light': 'Water^', 'thorn-water': 'Water*'})   # (`Badge?Heart/Fire` of the badge Heart needs its neighbours: test_wo160_replay.py)

    def test_a_cell_that_the_route_may_touch_carries_no_named_mark(self):
        with self.assertRaises(special_cells.Refused) as refused:
            self.look(True)
        said = str(refused.exception)
        self.assertTrue(said.startswith('owner_cell_mark:'), said)
        listed = dict(re.findall(r'([0-5],[0-4]) ([A-Za-z-]+)(?:; |:)', said.split(': the readers see', 1)[0] + ':'))
        self.assertEqual(listed, {f'{self.AT[name][0]},{self.AT[name][1]}': mark for name, mark in self.NAMED.items()})
        # taken: weathered runes (three of them with the `+` of a shield signature on a rim that is no glass), a badge, a dragon badge: looks that are known as harmless
        open_ = {name for name in self.AT if name not in self.NAMED}
        self.assertEqual({look.marks for look in self.look(True, open_).values()}, {()})

    def test_a_light_rune_under_the_orange_sign_has_a_name_and_a_dimmed_one_too(self):
        where = self.AT['noentry-light']
        x, y = where
        dim = self.board.copy()   # the same rune without the ring and the bar of the sign: no reader knows it, and its light says that something lies on it
        cell = dim[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90]
        cell[:] = cv2.medianBlur(cell, 31)
        for board, name in ((self.board, 'no-entry'), (dim, 'dimmed')):
            for touch in (True, False):
                with owner({where: ('l', touch)}), self.assertRaisesRegex(special_cells.Refused, f'^owner_cell_mark:5,2 {name}: '):
                    special_cells.owner_look(board)
        lights = {cell: ('l', True) for cell in ALL - set(self.AT.values()) if letter(cell) == 'l'}
        self.assertGreater(len(lights), 3)
        with owner(lights):
            self.assertEqual({look.marks for look in special_cells.owner_look(self.board).values()}, {()})
        import marks
        values = sorted(marks.disc_stats(self.board, *cell)[2] for cell in lights)
        self.assertTrue(marks.disc_stats(self.board, *where)[2] < 150 < marks.CLEAN_V < 180 < values[0], values)

    def test_the_names_of_all_30_cells_for_the_service(self):
        looks = special_cells.marks_of(self.board)
        self.assertEqual(set(looks), ALL)
        self.assertEqual({cell: look.marks for cell, look in looks.items() if look.marks}, {self.AT[name]: (mark,) for name, mark in self.NAMED.items()})
        self.assertEqual((looks[1, 0].label, looks[5, 4]), ('Wood+', rules.Look('plain', ())))
        fog = put(frame(), (2, 1), cv2.imread(str(FX / 'wo116' / 'fog-cells.png'))[:90, :90])
        self.assertEqual(special_cells.marks_of(fog), {})

    def test_without_a_touch_only_the_marks_that_say_so(self):
        self.assertEqual([name for name, (taken, _) in rules.MARKS.items() if taken], ['skull', 'brackets'])
        self.assertEqual({look.marks for look in self.look(False, {'skull-water', 'skull-heart'}).values()}, {('skull',)})
        for name in set(self.NAMED) - {'skull-water', 'skull-heart'}:
            with self.subTest(name), self.assertRaisesRegex(special_cells.Refused, r'^owner_cell_mark:%d,%d %s: ' % (*self.AT[name], self.NAMED[name])):
                self.look(False, {name})

    def test_every_name_of_the_table(self):
        """`named` alone: each reader gives its name, two marks on one cell are refused without a touch too, and a name has at most 12 characters."""
        none = SimpleNamespace(go=None, end=None, skulls=set(), noentry={}, locked={}, position={})
        quiet = SimpleNamespace(cells={})
        kind = lambda state, confident=True: SimpleNamespace(cells={(1, 1): [SimpleNamespace(state=state, confident=confident)]})   # noqa: E731
        shown = lambda core=0.0, look='plain', corner=0.0, rest=0.0: rules.Shown(core, look, 'w', corner, rest)   # noqa: E731
        name = lambda label='', found=none, seen=quiet, rim=0.1, look=shown(), **more: rules.named((1, 1), label, found=found, seen=seen, rim=rim, look=look, **more)   # noqa: E731
        for label, mark in (('Water*', 'thorn'), ('Dark&', 'curse'), ('Wood%$', 'no-entry'), ('Fire$', 'fire'), ('Fire#', 'ice'), ('Heart~', 'ice'), ('Wood!', 'briar'), ('Water^', 'glow'), ('Hurricane', 'hurricane'), ('Shock?', 'shocked')):
            self.assertIn(mark, name(label), label)
        for field, value, mark in (('go', (1, 1), 'GO'), ('end', (1, 1), 'END'), ('skulls', {(1, 1)}, 'skull'), ('noentry', {(1, 1): 'Water'}, 'no-entry'), ('locked', {(1, 1): 'Wood'}, 'lock'), ('position', {(1, 1): 'Dark'}, 'brackets')):
            self.assertEqual(name(found=SimpleNamespace(**{**vars(none), field: value})), (mark,))
        for state, mark in (('frozen', 'frozen'), ('iced', 'iced'), ('unclear_ice', 'ice'), ('blessed', 'shield'), ('sticky', 'sticky'), ('shot', 'shot')):
            self.assertEqual((name(seen=kind(state)), name(seen=kind(state, False))), ((mark,), ('glow',)))   # not sure: no name of its own, and never `no mark`
        weathered, strange = shown(look='weathered'), shown(0.56, 'weathered')   # the smallest distance of a recorded frozen rune
        self.assertEqual((name('Heart+', rim=0.32, look=weathered), name('Heart+', rim=0.36, look=weathered), name(rim=0.58), name(rim=0.35)), ((), ('shield',), ('shield',), ()))
        self.assertEqual((name('Dark+'), name('Dark+', look=shown(look='enhanced')), name('Dark+', look=strange)), (('unclear',),) * 3)   # a `+` that nothing explains; a frozen Heart
        self.assertEqual((name(look=strange), name('Badge?Heart/Fire', look=strange), name('Fire?', look=strange), name(look=shown(0.031)), name(look=shown(0.03))), (('unclear',),) * 4 + ((),))
        self.assertEqual([name(look=shown(corner=corner, rest=rest)) for corner, rest in ((0.121, 0), (0, 0.061), (0.12, 0.06))], [('unclear',), ('unclear',), ()])
        skull, brackets = SimpleNamespace(**{**vars(none), 'skulls': {(1, 1)}}), SimpleNamespace(**{**vars(none), 'position': {(1, 1): 'Dark'}})
        self.assertEqual((name('Heart+', found=skull), name('Heart+', found=skull, look=strange), name(found=brackets, look=strange)), (('skull',), ('unclear', 'skull'), ('unclear', 'brackets')))   # no excuse for the rune itself
        around = (shown(rest=0.7), shown(corner=0.24), shown(corner=0.25), shown(0.031), shown(0.09), shown(0.091))      # only the room that a skull and the brackets need
        self.assertEqual([name(found=skull, look=look) == ('skull',) for look in around], [True, True, False, False, False, False])
        self.assertEqual([name(found=brackets, look=look) == ('brackets',) for look in around], [True, True, True, True, True, False])
        self.assertEqual((name('Water*', look=strange), name(look=strange, dim={(1, 1)}), name(seen=kind('frozen'), look=strange)), (('thorn',), ('dimmed',), ('frozen',)))   # one name is enough
        with self.assertRaises(TypeError):
            rules.named((1, 1), '', found=none, seen=quiet, rim=0.1)   # no caller can forget the picture
        self.assertEqual((name('Water^', enhanced={(1, 1)}), name('Water^', rim=0.9)), ((), ('shield',)))
        self.assertEqual((name(shocked={(1, 1)}), name('Water^', lightning={(1, 1)}), name(lightning={(1, 1)}), name(lightning={(2, 1)})), (('shocked',), ('shocked', 'glow'), ('glow',), ()))
        self.assertEqual((name('Badge?Water/Dark', badge='a grey skull look (0.17): Pandora skull'), name('Badge?Water/Light', badge='glow or overlay on the rune: saturation 87'), name('Badge?Heart/Fire', badge='best colour Heart has 0.70')),
                         (('skull',), ('glow',), ()))
        self.assertEqual((name('Badge?Water/Dark', badge='the white GO glyph (0.7): GO tag'), name('Badge?Water/Dark', badge='7 bright-red spikes around the cell: END mark')), (('GO',), ('END',)))
        self.assertEqual((name(dim={(1, 1)}), name('Light$', dim={(1, 1)}), name(dim={(2, 1)})), (('dimmed',), ('fire',), ()))
        self.assertTrue(all(len(mark) <= 12 for mark in rules.MARKS))
        both = {(1, 1): rules.Look('plain', ('skull', 'brackets'))}
        self.assertIn('owner_cell_mark:1,1 skull and brackets: ', rules.refusal({(1, 1): ('w', False)}, both))
        self.assertIsNone(rules.refusal({(1, 1): ('w', False)}, {(1, 1): rules.Look('plain', ('brackets',))}))
        self.assertIsNone(rules.refusal({(1, 1): ('w', True)}, {(1, 1): rules.Look('Badge?Heart/Fire', ())}))
        self.assertEqual(rules.RIM_PLAIN, special_cells.POSITION_SHIELD_MAX)


class Frozen(unittest.TestCase):
    """Review 161, High: a frozen Heart under the pink crystal is `Dark+` for the node reader, on a rim that is no glass, and state_kinds has no kind for it. The word `Heart` was taken, and the plan counted
    a combo that cannot come. fixtures/wo160/frozen.png: every recorded frozen rune, 32 cells of 5 boards in all six colours (24 different pictures)."""
    TOLD = json.loads((FX / 'wo160' / 'frozen.json').read_text(encoding='utf-8'))
    PINK = {0, 1, 2, 4, 5, 6, 7}   # `Dark+` for the reader: 13 of the 32 cells

    @classmethod
    def setUpClass(cls):
        strip = cv2.imread(str(FX / 'wo160' / 'frozen.png'))
        cls.picture = [strip[:, 90 * n:90 * n + 90] for n in range(strip.shape[1] // 90)]
        cls.letters = {one['picture']: one['letter'] for one in cls.TOLD}
        cls.board = frame()
        for n, picture in enumerate(cls.picture):
            put(cls.board, (n % 6, n // 6), picture)
        cls.read = special_cells.inspect(cls.board)   # one run of the node reader

    def setUp(self):
        no_answers(self)
        again = special_cells.inspect
        kept = patch.object(special_cells, 'inspect', lambda f, *a, **k: self.read if np.array_equal(f, self.board) else again(f, *a, **k))
        kept.start()
        self.addCleanup(kept.stop)

    def test_no_recorded_frozen_rune_is_taken_whatever_the_owner_says(self):
        self.assertEqual((len(self.TOLD), len(self.picture), set(self.letters.values())), (32, 24, set('wfgldh')))
        cells = {n: (n % 6, n // 6) for n in range(len(self.picture))}
        for said in (self.letters, dict.fromkeys(cells, 'w')):      # the true colour, and a wrong one
            for touch in (True, False):
                with owner({cell: (said[n], touch) for n, cell in cells.items()}), self.assertRaises(special_cells.Refused) as refused:
                    special_cells.owner_look(self.board)
                listed = str(refused.exception).removeprefix('owner_cell_mark:').split(': the readers see', 1)[0].split('; ')      # each refused cell with its names
                names = {n: name for n, name in ((int(x) + 6 * int(y), name) for x, y, name in (re.match('([0-5]),([0-4]) (.*)', one).groups() for one in listed))}
                self.assertEqual(set(names), set(cells))
                self.assertEqual({n: name for n, name in names.items() if name != 'frozen'}, {**{n: 'unclear' for n in self.PINK}, 3: 'ice', 8: 'thorn', 9: 'thorn'})
        labels = {(x, y): label for x, y, label in self.read}
        self.assertEqual({n for n in names if labels.get((n % 6, n // 6)) == 'Dark+'}, self.PINK)
        self.assertNotIn((2, 2), labels)   # the frozen Water is a sure plain Water for the node reader: no word of a reader proves that a rune is free

    def test_the_known_looks_are_far_from_every_frozen_rune(self):
        looks = cv2.imread(str(FX / 'wo160' / 'looks.png'))
        for row, look in enumerate(rules.LOOKS):
            for column, name in enumerate('wfgldh'):
                self.assertEqual(rules.look_of(looks[90 * row:90 * row + 90, 90 * column:90 * column + 90]), (0.0, look, name, 0.0, 0.0))
        shares = {name: rules.look_of(CELL[name]) for name in ('weathered-water', 'weathered-wood', 'weathered-dark', 'weathered-heart', 'skull-water', 'skull-heart', 'badge-heart', 'dragon-water')}
        self.assertLess(max(shown.core for shown in shares.values()), rules.CORE_MAX, shares)
        self.assertLess(max(shown.corner for shown in shares.values()), 2 * rules.CORNER_MAX, shares)      # (two of them with a race badge, two with a skull)
        self.assertEqual({name for name, shown in shares.items() if shown.rest > rules.REST_MAX}, {'skull-water', 'skull-heart'})
        self.assertEqual({name: (shown.look, shown.letter) for name, shown in shares.items() if shown.look == 'weathered'},
                         {'weathered-water': ('weathered', 'w'), 'weathered-wood': ('weathered', 'g'), 'weathered-dark': ('weathered', 'd'), 'weathered-heart': ('weathered', 'h')})
        self.assertGreater(min(rules.look_of(picture).core for picture in self.picture), 0.55)
        self.assertGreater(rules.look_of(CELL['glow-light']).core, 4 * rules.CORE_MAX)
        with self.assertRaises(ValueError):
            rules.look_of(looks[:45, :45])

    def test_a_mark_beside_the_core_is_seen(self):
        """The medallion of the curse lies in the corner of the badge: the core is a clean rune. The node reader knows it by the mean colour of the corner; a medallion of another colour has no name there."""
        looks = cv2.imread(str(FX / 'wo160' / 'looks.png'))
        plain = lambda letter: looks[:90, 90 * 'wfgldh'.index(letter):][:, :90].copy()   # noqa: E731
        corner, fire, green, sign = np.hypot(np.mgrid[:90, :90][0] - 22, np.mgrid[:90, :90][1] - 73) <= 23, plain('f'), plain('w'), plain('g')
        fire[corner] = CELL['curse-dark'][corner]
        green[corner] = CELL['curse-dark'][:, :, [0, 2, 1]][corner]      # the same medallion with two channels changed: nobody knows it
        cv2.circle(sign, (66, 66), 13, (240, 240, 240), -1)
        badge = plain('l')
        badge[corner] = CELL['badge-heart'][corner]                      # a race badge on any rune is harmless
        self.assertLess(max(rules.look_of(p).core for p in (fire, green, sign, badge)), 0.01)
        board = frame()
        for cell, picture in (((0, 0), fire), ((2, 0), green), ((4, 0), sign), ((0, 2), badge)):
            put(board, cell, picture)
        given = {(0, 0): 'f', (2, 0): 'w', (4, 0): 'g', (0, 2): 'l'}
        with owner({cell: (c, False) for cell, c in given.items()}), self.assertRaises(special_cells.Refused) as refused:
            special_cells.owner_look(board)
        self.assertRegex(str(refused.exception), '^owner_cell_mark:0,0 curse; 2,0 unclear; 4,0 unclear: ')

    def test_three_frozen_hearts_in_a_row_give_no_plan(self):
        board = frame()
        for x in (1, 2, 3):
            put(board, (x, 2), self.picture[0])
        for touch in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                text, events, solved = spin(tmp, [board], cells={(x, 2): ('h', touch) for x in (1, 2, 3)}, gate=board)
            self.assertRegex(str(text), '^owner_cell_mark:1,2 unclear; 2,2 unclear; 3,2 unclear: ')
            self.assertEqual((events, solved), ([], []))


class Closed(unittest.TestCase):
    """A stop about the whole board: 30 set cells do not open it. Each case names its own reason, and none of them reaches a plan."""
    EVERY = {cell: (letter(cell), True) for cell in ALL}

    def setUp(self):
        no_answers(self)

    def stop(self, f, cells=None):
        with tempfile.TemporaryDirectory() as tmp:
            code, touches, solved = spin(tmp, [f], cells=self.EVERY if cells is None else cells)
            log = Path(tmp, 'x.log').read_text(encoding='utf-8') if Path(tmp, 'x.log').is_file() else ''
        self.assertEqual(touches, [])
        self.assertNotIn('PATH=', log)
        return str(code), solved

    def test_a_selection_prompt(self):
        import make_wo118_fixtures as prompts
        text, solved = self.stop(prompts.paint(frame()))
        self.assertTrue(text.startswith('selection_prompt: '), text)
        self.assertEqual(solved, [])

    def test_fog_the_purify_mark_and_a_dark_board_stop_with_the_text_of_today(self):
        fog, purify = (cv2.imread(str(FX / 'wo116' / f'{name}-cells.png')) for name in ('fog', 'purify'))
        for picture, said in ((put(frame(), (2, 1), fog[:90, :90]), '2,1:Fog'), (put(frame(), (3, 2), purify[:90, :90]), '3,2:PurifyMark'), ((frame() * 0.35).astype(np.uint8), '0,0:Dim')):
            with self.subTest(said):
                today = self.stop(picture, {})[0]
                self.assertEqual(today, f'solver_refused:[TOS] ABORT=unknown-or-special {said}')
                self.assertEqual((self.stop(picture)[0], self.stop(picture, {(5, 4): ('h', False)})[0]), (today, today))

    def test_a_black_and_white_board(self):
        grey = cv2.cvtColor(cv2.cvtColor(frame(), cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        for cells in (self.EVERY, {cell: (c, False) for cell, (c, _) in self.EVERY.items()}, {(4, 2): ('d', True)}):
            text, solved = self.stop(grey, cells)
            self.assertRegex(text, r'^owner_cell_mark:\d,\d black-white: a black-and-white board')
            self.assertEqual(solved, [])

    def test_the_green_grid(self):
        import marks
        with patch.object(marks, 'find_overlays', lambda f: {'grid'}):   # (the recorded board: test_wo160_replay.py)
            for cells in (self.EVERY, {(4, 2): (letter((4, 2)), False)}):
                text, solved = self.stop(frame(), cells)
                self.assertRegex(text, r'^grid_with_mark: under the green grid .* runes that the owner set at \d,\d')   # with work order 164: spin_one.take_grid says it before any reader
                self.assertEqual(solved, [])
                self.assertRegex(rules.whole_board(frame(), cells), r'^owner_cell_mark:\d,\d grid: ')                   # the same rule on a picture that comes to the gate
        self.assertIsNone(rules.whole_board(frame(), self.EVERY))

    def test_a_dragon_board_with_a_rune_that_nothing_reads(self):
        read = {cell: (turn.NAMES[letter(cell)], 'both') for cell in ALL}
        with patch.object(symbol_runes, 'dragon_board', lambda f: {**read, (4, 1): (None, 'unreadable')}):
            text, solved = self.stop(frame())
        self.assertRegex(text, r'^owner_cell_mark:0,0 dragon: .* for 1 of its runes \(4,1\)')
        self.assertEqual(solved, [])
        with patch.object(symbol_runes, 'dragon_board', lambda f: read):   # a dragon board that is read: the gate compares the letters of the owner with these readings (PreTouch._symbol_boards)
            self.assertIsNone(rules.whole_board(frame(), self.EVERY))

    def test_the_outline_of_a_shape(self):
        shape = cv2.resize(cv2.imread(str(FX / 'wo90' / 'outline' / 'b3w2.png')), (540, 1170), interpolation=cv2.INTER_AREA)
        with patch.object(spin_one, 'capture_gate', lambda *_: None):   # (an arena picture: the read of the enemy is another rule)
            today = self.stop(shape, {})[0]
            self.assertRegex(today, r'^solver_refused:\[TOS\] ABORT=puzzle_outline')
            self.assertEqual(self.stop(shape)[0], today)
        with owner(self.EVERY), self.assertRaisesRegex(Stop, '^owner_cell_mark:0,0 1,0 .*4,4 5,4 outline: '):   # also when the team ignores the shape: one opened refusal on a board
            spin_one.owner_planned(shape, SimpleNamespace(flags=()))


class Others(unittest.TestCase):
    """The trap of the order: `whole_board = len(inexact) >= CELL_GLOBAL_MIN - len(exempt)`, and the same count for the softer edge line. The checks of the OTHER cells must be the ones of the board with an
    ordinary rune in the place of each set one: a set cell counts on no side of the limits."""
    LABELS = [turn.NAMES[c] for c in PLAIN]

    @classmethod
    def setUpClass(cls):
        cls.gallery = turn.atlas()
        cls.board = cv2.imread(str(FX / 'turn-plain.png'))

    def off(self, cells):
        """The plain board with a render that is a little off in CELLS (one level in one pixel: inexact, no rule minds it)."""
        out = self.board.copy()
        for x, y in cells:
            out[90 * y + 45, 90 * x + 45] ^= 1
        return out

    def questions(self, board, owner_given=None, labels=None, exempt=()):
        """What `ordinary` asks about each cell that nobody set: {cell: [(rule, arguments)]}, and the arguments of the saved answers. Every rule answers yes, so that each cell is asked."""
        asked, looked, place = {}, [], lambda cell: cell.__array_interface__['data'][0]

        def at(cell):   # by its place in the board: two plain runes can have the same pixels
            row, column = divmod((place(cell) - place(board)) // 3, 540)
            return column // 90, row // 90

        def match(cell, label, gallery, bottom=False, mask=None):
            asked.setdefault(at(cell), []).append(('pixels', label, bottom, mask is None))
            return at(cell) != (5, 4)      # the last rune asks the saved answers

        def edge(cell, label, gallery, bottom=False, shimmer=False, mask=None):
            asked.setdefault(at(cell), []).append(('edge', label, bottom, shimmer, mask is None))
            return True

        def recent(review, now, board, similar, skip, **_):   # (order 155 adds the edge form of the board)
            looked.append(('saved answers', sorted(skip)))
            return []
        import board_answers
        with patch.object(turn, 'tolerant_cell_match', match), patch.object(turn, 'edge_line_ok', edge), patch.object(turn, 'reader_flags', lambda framed, exempt, *a: set()), patch.object(board_answers, 'recent', recent), \
                patch.object(board_answers, 'match', lambda *a, **k: ('an answer',)):
            turn.ordinary(board, labels or self.LABELS, self.gallery, exempt, owner=owner_given)
        return asked, looked

    def test_the_questions_about_the_other_cells_never_change(self):
        dice = random.Random(160)
        order = sorted(ALL)
        for count in (0, 1, 11, 12, 13, 19, 20, 21, 22, 29, 30):      # around the two limits: 12 (shimmer) and 21 (the whole board is off)
            for size in (0, 1, 2, 9, 29, 30):
                off = set(dice.sample(order, count))
                board = self.off(off)
                chosen = dice.sample(order, size)
                before, answers = self.questions(self.off(off - set(chosen)))      # the set runes as ordinary ones, and nobody set them
                for right in (True, False):
                    labels = list(self.LABELS)
                    for x, y in chosen:
                        labels[y * 6 + x] = self.LABELS[y * 6 + x] if right else dice.choice([n for n in turn.NAMES.values() if n != self.LABELS[y * 6 + x]])
                    given = {(x, y): self.LABELS[y * 6 + x] for x, y in chosen}   # what the reader says there
                    after, answers_after = self.questions(board, given, labels)
                    self.assertEqual(after, {c: q for c, q in before.items() if c not in given}, (count, size, right))
                    if (5, 4) not in given:
                        self.assertEqual(answers_after, answers)   # (the set cells are not left out when a saved answer looks for its board)

    def test_a_set_rune_of_any_look_counts_on_no_side_of_the_limits(self):
        """Review 161, M1: a weathered or an enhanced rune is never pixel-identical to a saved plain one. From 20 set ones on the board counted as `off everywhere`, and no other rune was asked for an outline."""
        looks, dice = cv2.imread(str(FX / 'wo160' / 'looks.png')), random.Random(161)
        for row, look in enumerate(rules.LOOKS):
            for size in range(30):
                order = dice.sample(sorted(ALL), 30)
                chosen, rest = order[:size], order[size:]
                for count in {min(n, len(rest)) for n in (1, 12, 21)}:
                    plain = self.off(rest[:count])
                    board = self.picture(plain, chosen, looks, row)
                    self.assertEqual(self.questions(board, dict.fromkeys(chosen))[0], self.questions(plain)[0], (look, size, count))
        exempt = {(0, 0), (1, 0)}      # a skull that the owner set is an exempt cell too: it does not lower the number either
        twenty = self.off([c for c in sorted(ALL) if c not in exempt][:20])
        self.assertEqual(self.questions(twenty, dict.fromkeys(exempt), exempt=exempt)[0], self.questions(twenty)[0])
        self.assertNotEqual(self.questions(twenty, exempt=exempt)[0], self.questions(twenty)[0])      # (the twin: as exempt cells that nobody set they do)

    @staticmethod
    def picture(board, cells, looks, row):
        """BOARD with the look of ROW on CELLS, each in its own colour and never pixel-identical to a saved rune."""
        out = board.copy()
        for x, y in cells:
            column = 'wfgldh'.index(letter((x, y)))
            out[90 * y:90 * y + 90, 90 * x:90 * x + 90] = looks[90 * row:90 * row + 90, 90 * column:90 * column + 90]
            out[90 * y + 45, 90 * x + 45] ^= 1
        return out

    @staticmethod
    def outlined(board):
        """A faint outline on the rune at 0,1 that nobody set."""
        out = board.copy()
        for line in (2, 87):
            out[95:175, line] = np.clip(out[95:175, line].astype(int) + 40, 0, 255)
        return out

    def test_the_outline_of_another_rune_stops_with_any_number_of_set_runes(self):
        looks = cv2.imread(str(FX / 'wo160' / 'looks.png'))
        order = [c for c in sorted(ALL, key=lambda c: (c[1], c[0])) if c != (0, 1)]
        with patch.object(turn, 'reader_flags', lambda framed, exempt, *a: set()):
            for row, look in enumerate(rules.LOOKS):
                for size in (0, 12, 20, 21, 29):
                    board, given = self.picture(self.board, order[:size], looks, row), {c: self.LABELS[c[1] * 6 + c[0]] for c in order[:size]}
                    with self.subTest(look=look, size=size), self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,1'):
                        turn.ordinary(self.outlined(board), self.LABELS, self.gallery, answers=[], owner=given)
                    self.assertEqual(turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner=given), [])      # without the outline nothing is asked
        # the whole way: 21 set runes, weathered ones but for the Light (the node reader calls a weathered Light a burning one). Before the correction the touch went out
        chosen = order[:21]
        light = [c for c in chosen if letter(c) == 'l']
        board = self.outlined(self.picture(self.picture(self.board, [c for c in chosen if c not in light], looks, 2), light, looks, 0))
        no_answers(self)
        with tempfile.TemporaryDirectory() as tmp, patch.object(rules, 'cracked', lambda f, cells: frozenset()):   # (issue #177 keeps the route out of weathered runes, and 21 stop cells leave none; the cell check is the point here)
            text, events, _ = spin(tmp, [frame(board)], cells={c: (letter(c), True) for c in chosen}, gate=frame(board))
        self.assertEqual((text, events), ('unknown_or_special_cell:0,1', []))

    def test_the_edge_line_of_another_rune_is_still_asked_where_the_trap_was(self):
        """20 inexact runes, one of them with a faint outline (no edge line is asked from 21 on). A set cell that counted as exempt would lower the limit to 20, and the outline would pass."""
        off = sorted(ALL)[:20]
        board = self.off(off)
        x, y = 0, 1
        self.assertIn((x, y), off)
        for line in (2, 87):
            board[90 * y + 5:90 * y + 85, 90 * x + line] = np.clip(board[90 * y + 5:90 * y + 85, 90 * x + line].astype(int) + 40, 0, 255)
        flags = patch.object(turn, 'reader_flags', lambda framed, exempt, *a: set())
        with flags, self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,1'):
            turn.ordinary(board, self.LABELS, self.gallery, answers=[])
        with flags:
            turn.ordinary(board, self.LABELS, self.gallery, exempt={(5, 0)}, answers=[])   # the twin: as an exempt cell, one plain rune makes the check of the outline looser
        rest = [c for c in sorted(ALL) if c != (x, y)]
        for cells in ([(5, 0)], [(5, 0), (4, 0), (3, 4)], rest):
            with flags, self.assertRaisesRegex(Stop, 'unknown_or_special_cell:0,1'):
                turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner={c: self.LABELS[c[1] * 6 + c[0]] for c in cells})
        with flags:
            self.assertEqual(len(turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner={(x, y): 'Light'})), 19)   # the outlined rune itself: the word of the owner

    def test_a_flag_of_another_rune_is_read_when_only_the_set_cell_is_inexact(self):
        board = self.off([(2, 2)])
        seen = []
        def flags(framed, exempt, *a):   # noqa: E306
            seen.append(sorted(exempt))
            return {(4, 4)} - set(exempt)
        with patch.object(turn, 'reader_flags', flags):
            for given in ({(2, 2): None}, {(2, 2): 'Wood'}):
                with self.assertRaisesRegex(Stop, 'unknown_or_special_cell:4,4'):
                    turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner=given)
            self.assertEqual(turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner={(2, 2): None, (4, 4): None}), [])   # the flagged rune is a set cell too
            self.assertEqual(turn.ordinary(board, self.LABELS, self.gallery, answers=[], owner={c: None for c in ALL}), [])
        self.assertEqual(seen[0], [(2, 2)])
        self.assertEqual(turn.ordinary(self.board, self.LABELS, self.gallery, answers=[], owner={(2, 2): 'Wood'}), [])   # 30 exact runes: nothing is asked, as without a set cell
        wrong = next(name for name in turn.NAMES.values() if name != self.LABELS[2 * 6 + 2])      # the node reader is wrong about an exact saved rune: the flags for the others are read all the same
        with patch.object(turn, 'reader_flags', lambda framed, exempt, *a: {(4, 4)} - set(exempt)), self.assertRaisesRegex(Stop, 'unknown_or_special_cell:4,4'):
            turn.ordinary(self.board, self.LABELS, self.gallery, answers=[], owner={(2, 2): wrong})

    def test_the_reader_without_a_label_counts_a_saved_rune_of_any_colour_as_exact(self):
        self.assertEqual(self.questions(self.off([(5, 4)]), {(1, 1): None})[0], self.questions(self.off([(5, 4)]))[0])
        self.assertEqual(len(self.questions(self.off([(5, 4), (1, 1)]), {(1, 1): None})[0]), 1)


class Gate(unittest.TestCase):
    """special_cells.PreTouch with set cells: the reference capture and the capture before the touch."""
    ROUTE = [(0, 0), (1, 0), (1, 1)]

    def setUp(self):
        no_answers(self, position='normal (no special rule)')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def gate(self, cells, before=None, now=None, route=ROUTE, text=None, flagged=(), flagged_now=None, badger=None, **letters):
        before = frame() if before is None else before
        ref = Path(self.tmp.name) / 'ref.raw'
        ref.write_bytes(raw(before))
        answers = [list(flagged), list(flagged if flagged_now is None else flagged_now)]
        named = {cell: turn.NAMES[c] for cell, (c, _) in cells.items()}
        with owner(cells):
            pre = special_cells.PreTouch(ref, inspector=lambda f: answers.pop(0), badger=badger, route=route, plan_text=rows_text(put=letters.get('plays', named)) if text is None else text)
            pre.preflight()
            pre.veto(before if now is None else now)
        return pre

    def test_the_word_of_the_owner_replaces_what_the_reader_says(self):
        for flagged in ([(3, 1, 'Badge?Heart/Fire')], [(3, 1, 'Heart')], []):
            pre = self.gate({(3, 1): ('d', True)}, flagged=flagged)
            self.assertTrue(any('runes that the owner set in the app (OWNER_CELLS=3,1:d)' in note for note in pre.notes))
        with self.assertRaisesRegex(special_cells.Refused, 'without a user answer: 3,1:Badge'):   # the twin: without the set cell the gate asks for an answer
            self.gate({}, flagged=[(3, 1, 'Badge?Heart/Fire')])

    def test_the_colour_under_a_badge_and_inside_brackets_is_the_word_of_the_owner(self):
        import badge_kind
        import marks
        unsure = badge_kind.NONE._replace(refused={(3, 1): ('Heart/Fire', 'best colour Heart has 0.68 of the votes (need 0.7)')})
        for badges, today in ((unsure, 'Eye badge .race_badge. without a confident base colour .*3,1: Heart/Fire'), (badge_kind.NONE._replace(accepted={(3, 1): 'h'}), 'The plan has d at .3, 1. but the rune under the eye badge is Heart')):
            self.gate({(3, 1): ('d', True)}, badger=lambda f: badges)   # noqa: B023  called at once
            with self.assertRaisesRegex(special_cells.Refused, today):
                self.gate({}, plays={(3, 1): 'Dark'}, badger=lambda f: badges)   # noqa: B023
        with self.assertRaisesRegex(special_cells.Refused, 'Eye badge .*: 2,2: Water/Dark'):   # the badge of another cell
            self.gate({(3, 1): ('d', True)}, badger=lambda f: unsure._replace(refused={**unsure.refused, (2, 2): ('Water/Dark', 'best colour Water has 0.6 of the votes (need 0.7)')}))
        crop = cv2.resize(cv2.imread(str(ROOT / 'phone/tools/fixtures/state-kinds/position-heart-p01-54.png')), (90, 90), interpolation=cv2.INTER_AREA)
        board = put(frame(), (3, 1), crop)
        self.assertEqual(set(marks.position_cells(board)), {(3, 1)})
        self.gate({(3, 1): ('d', False)}, before=board)
        with self.assertRaisesRegex(special_cells.Refused, '^owner_cell_mark:3,1 brackets: '):
            self.gate({(3, 1): ('d', True)}, before=board)
        with self.assertRaisesRegex(special_cells.Refused, 'The plan has d at .3, 1. but the rune under the mark is Heart'):
            self.gate({}, before=board, plays={(3, 1): 'Dark'})
        self.assertEqual(turn.info_marks(board)[0], {(3, 1): 'Heart'})   # the planning side: the bracket stays (its neighbours leave out the glow), its colour is not read
        self.assertEqual([part for n, part in enumerate(turn.info_marks(board, owner={(3, 1): ('d', False)})) if n != 1], [{}, {(3, 1): 'position'}])

    def test_the_badge_of_a_set_rune_still_makes_a_badge_board(self):
        """Issue #159, N3: on a board with eye badges a rune inside yellow brackets is judged by its symbol, and the `+` of the reader there is the glow of the bracket (work order 107). When the owner had set EVERY
        badge rune, the gate forgot the badges and refused the bracket rune as another mark. Now it is judged as on the same board without a set rune, and a set rune on a board without badges changes nothing."""
        import badge_kind
        board, water = (put(frame(), (5, 4), cv2.imread(str(ROOT / f'phone/tools/fixtures/position-107/w1-{name}-bright.png'))) for name in ('dark', 'water'))
        glass = board.copy()   # another mark: the right half of a recorded glass shield over the rune, the left half of the bracket stays
        glass[980:1070, 495:540] = cv2.resize(cv2.imread(str(sorted((ROOT / 'phone/tools/fixtures/state-kinds').glob('blessed-*.png'))[0])), (90, 90), interpolation=cv2.INTER_AREA)[:, 45:]
        plus, badges = [(5, 4, 'Dark+')], badge_kind.NONE._replace(accepted={(3, 1): 'h', (1, 2): 'w'})
        every, plan = {(3, 1): ('h', True), (1, 2): ('w', True)}, {(3, 1): 'Heart', (1, 2): 'Water', (5, 4): 'Dark'}
        for cells in ({}, every):   # the same board without a set rune, and with every badge rune set
            with self.subTest(cells):
                pre = self.gate(cells, before=board, flagged=plus, badger=lambda f: badges, plays=plan)
                self.assertTrue([note for note in pre.notes if note.startswith('position bracket cell 5,4: Dark read with confidence')], pre.notes)
                with self.assertRaisesRegex(special_cells.Refused, 'The plan has w at .5, 4. but the rune inside the position brackets is Dark'):
                    self.gate(cells, before=board, flagged=plus, badger=lambda f: badges, plays={**plan, (5, 4): 'Water'})
                with self.assertRaisesRegex(special_cells.Refused, 'The plan has d at .5, 4. but the rune inside the position brackets is Water'):   # another rune in the bracket
                    self.gate(cells, before=water, flagged=[(5, 4, 'Water+')], badger=lambda f: badges, plays=plan)
                with self.assertRaisesRegex(special_cells.Refused, '5,4'):   # another mark on it
                    self.gate(cells, before=glass, flagged=plus, badger=lambda f: badges, plays=plan)
        for accepted in ({}, {(4, 3): 'w'}):   # a set rune, and no badge: `another mark`, as before. A badge that nobody set: a badge board, as before
            with self.subTest(accepted):
                look = lambda: self.gate({(3, 1): ('h', True)}, before=board, flagged=plus, badger=lambda f: badge_kind.NONE._replace(accepted=accepted), plays={**plan, (4, 3): 'Water'})   # noqa: B023, E731
                if accepted:
                    look()
                else:
                    with self.assertRaisesRegex(special_cells.Refused, 'carries another mark .the reader flags it as Dark'):
                        look()

    def test_the_red_sparks_of_the_end_mark_are_no_fire(self):
        import marks
        f = frame()
        found, seen = marks.analyse(f), SimpleNamespace(cells={})
        found.go, found.end = (0, 0), (5, 0)
        for explained, said in (({(4, 0): ('Light', 0.99)}, None), ({}, '^owner_cell_mark:4,0 fire: ')):   # special_cells.end_spill_explained: the tools play such a rune without the owner
            with owner({(4, 0): ('l', True)}), patch.object(special_cells, 'end_spill_explained', lambda *a, **k: explained):   # noqa: B023  called at once
                pre = special_cells.PreTouch(None, inspector=lambda f: [], route=self.ROUTE)
                if said:
                    with self.assertRaisesRegex(special_cells.Refused, said):
                        pre._owner(f, [(4, 0, 'Light$')], found, seen, planned=False)
                else:
                    self.assertEqual(pre._owner(f, [(4, 0, 'Light$')], found, seen, planned=False), [])
                    self.assertEqual(pre.owner_looks[4, 0], rules.Look('Light$', ()))

    def test_another_cell_keeps_its_question(self):
        with self.assertRaisesRegex(special_cells.Refused, 'without a user answer: 2,2:Fire'):
            self.gate({(3, 1): ('d', True)}, flagged=[(3, 1, 'Heart'), (2, 2, 'Fire')])

    def test_one_pixel_of_the_set_cell_that_changed_is_another_picture(self):
        now = frame()
        now[620 + 90 + 40, 3 * 90 + 40] ^= 1
        with self.assertRaisesRegex(special_cells.Refused, r'^The board changed after planning: a rune that the owner set does not show the pixels .*\(3,1: 1 of 8100 changed\)'):
            self.gate({(3, 1): ('d', True)}, now=now)
        self.gate({(3, 2): ('d', True)}, now=now)   # a change beside it is the matter of the comparison of the boards (spin_one.veto, drag.compare_boards)

    def test_the_two_comparisons_that_ask_less_do_not_see_what_the_gate_sees(self):
        """Next to GO and END 1,200 changed pixels are the same rune, and on a board with sticky or shocked cells 2,025 in each cell. The rule of the set cells closes both."""
        planning, now = frame(), frame()
        now[620 + 5:620 + 25, 90 + 5:90 + 25] = 255 - now[620 + 5:620 + 25, 90 + 5:90 + 25]   # 400 pixels of the rune at 1,0
        with patch.multiple(marked_board.marks, find_go=lambda f: (0, 0), find_end=lambda f: (5, 4)):
            self.assertIsNone(marked_board.check(planning[620:1070], now, ((0, 0), (5, 4))))
        self.assertEqual(drag.changed_cells(planning[620:1070], now[620:1070], ((3, 3),)), [])
        with self.assertRaisesRegex(special_cells.Refused, 'The board changed after planning: a rune that the owner set'):
            self.gate({(1, 0): ('w', True)}, before=planning, now=now)

    def test_a_reading_that_is_new_on_the_capture_before_the_touch(self):
        with self.assertRaisesRegex(special_cells.Refused, r'something new about a rune that the owner set: 3,1 Heart \(before: plain\)'):
            self.gate({(3, 1): ('d', True)}, flagged_now=[(3, 1, 'Heart')])
        with self.assertRaisesRegex(special_cells.Refused, '^owner_cell_mark:3,1 curse: '):
            self.gate({(3, 1): ('d', True)}, flagged_now=[(3, 1, 'Dark&')])
        import marks
        find, second = marks.analyse, frame()
        second[0, 0] = 7   # (a pixel far from the board tells the test which capture it is)

        def analyse(f, *a, **k):
            out = find(f, *a, **k)
            out.skulls = {(3, 1)} if f[0, 0, 0] == 7 else set()
            return out
        with patch.object(marks, 'analyse', analyse), self.assertRaisesRegex(special_cells.Refused, 'something new about a rune that the owner set: 3,1 plain skull'):
            self.gate({(3, 1): ('d', False)}, now=second)
        with patch.object(marks, 'analyse', analyse):
            self.gate({(3, 1): ('d', False)}, before=second)   # a skull on both captures, and the route keeps out

    def test_the_plan_plays_the_colour_of_the_owner_and_keeps_out(self):
        with self.assertRaisesRegex(special_cells.Refused, 'The plan does not play the colour that the owner set: 3,1 the plan has Heart, the owner set Dark'):
            self.gate({(3, 1): ('d', True)}, plays={(3, 1): 'Heart'})
        with self.assertRaisesRegex(special_cells.Refused, '3,1 the plan has no colour, the owner set Dark'):
            self.gate({(3, 1): ('d', True)}, text='')
        self.gate({(3, 1): ('d', True)}, plays={(3, 1): 'Dark', (0, 4): 'Water#'})   # another rune with a sign (a frozen one) takes the letters of the whole board away, not the word about this one
        for route in ([(0, 0), (1, 0)], [(1, 0), (0, 0)], [(1, 0), (0, 0), (0, 1)]):   # starts on, ends on, passes
            with self.assertRaisesRegex(special_cells.Refused, 'The owner set 0,0 as not to be touched and the plan route enters it'):
                self.gate({(0, 0): ('l', False)}, route=route)
            self.gate({(0, 0): ('l', True)}, route=route)
        with self.assertRaisesRegex(special_cells.Refused, 'the plan route is not given'):
            self.gate({(0, 0): ('l', False)}, route=None)

    def test_a_gate_without_a_planning_capture_refuses(self):
        with owner({(3, 1): ('d', True)}):
            pre = special_cells.PreTouch(None, inspector=lambda f: [], route=self.ROUTE, plan_text=rows_text())
        with self.assertRaisesRegex(special_cells.Refused, 'no planning capture to compare with'):
            pre.veto(frame())

    def test_without_a_set_cell_the_gate_does_nothing_new(self):
        pre = special_cells.PreTouch(None, inspector=lambda f: [], route=self.ROUTE)
        cells = [(1, 1, 'Fire^')]
        with patch.object(rules, 'named', side_effect=AssertionError), patch.object(rules, 'whole_board', side_effect=AssertionError):
            self.assertIs(pre._owner(None, cells, None, None), cells)
            pre._owner_pixels(None)
        self.assertIsNone(pre.owner_looks)
        self.assertEqual(special_cells.owner_look(None), {})


class Whole(unittest.TestCase):
    """spin_one.run on the fake phone: the real capture path, reader, solver, cell check, veto and gate up to the send."""
    @classmethod
    def setUpClass(cls):
        cls.board = put(frame(), (3, 1), CELL['weathered-water'])
        cls.runs = {}

    def setUp(self):
        no_answers(self)

    def run_(self, key, board, cells=None, flags=('--dry',), **more):
        """One run of the tools: dict(code, touches, search, log, actions). Kept: the same run is asked by several tests."""
        if key not in self.runs:
            with tempfile.TemporaryDirectory() as tmp:
                code, touches, solved = spin(tmp, [board], flags, cells, **more)
                read = lambda name: Path(tmp, name).read_text(encoding='utf-8') if Path(tmp, name).is_file() else ''   # noqa: E731
                self.runs[key] = SimpleNamespace(code=code, touches=touches, search=solved, log=read('x.log'), actions=read('actions.log'))
        return self.runs[key]

    @staticmethod
    def path(log):
        return re.search(r'^\[TOS\] PATH=(.*)$', log, re.M)[1]

    def test_a_weathered_rune_stops_without_the_owner_and_plays_as_the_colour_that_he_says(self):
        """And no route enters it, whatever he chose: the game stops the move at a touch (issue #177)."""
        self.assertEqual(self.run_('stop', self.board).code, 'unknown_or_special_cell:3,1')
        got = self.run_('set', self.board, {(3, 1): ('w', True)})
        self.assertEqual(got.code, 0, got.log[-600:])
        self.assertEqual(got.log.splitlines()[0], 'OWNER_CELLS=3,1:w')
        self.assertIn('--mark-cells=3,1:w', got.search[0])
        self.assertEqual([o for o in got.search[0] if o.startswith(('--stop-cell', '--no-end-cell'))], ['--stop-cell=3,1', '--no-end-cell=3,1'])
        self.assertNotIn('3,1', self.path(got.log).split())
        self.assertEqual(re.findall(r'\| x \| (OWNER_CELL .*)', got.actions), ['OWNER_CELL 3,1 Water (weathered: not touched): set by the owner in the app, for this plan only; the PC reads Water'])
        self.assertEqual(len(re.findall(r'^\[TOS\] BOARD_ROW', got.log, re.M)), 5)

    def test_do_not_touch_keeps_the_route_out(self):
        cells = {(3, 1): ('w', False), (0, 0): ('l', False), (2, 3): ('h', False)}
        got = self.run_('closed', self.board, cells)
        self.assertEqual(got.code, 0, got.log[-600:])
        self.assertIn('--stop-cell=0,0+3,1+2,3', got.search[0])
        self.assertIn('--no-end-cell=0,0+3,1+2,3', got.search[0])
        self.assertFalse({'0,0', '3,1', '2,3'} & set(self.path(got.log).split()))
        self.assertEqual(got.log.splitlines()[0], 'OWNER_CELLS=0,0:l! 3,1:w! 2,3:h!')

    def test_the_second_guard_reads_the_finished_plan(self):
        labels = [turn.NAMES[c] for c in PLAIN]
        self.assertIsNone(rules.plan_problem({(0, 0): ('l', False)}, labels, [(1, 0), (1, 1)]))
        for path in ([(0, 0), (1, 0)], [(1, 0), (0, 0)], [(1, 0), (0, 0), (0, 1)], [[1, 0], [0, 0]]):
            self.assertIn('owner_cell_board:0,0 the route enters', rules.plan_problem({(0, 0): ('l', False)}, labels, path))
            self.assertIsNone(rules.plan_problem({(0, 0): ('l', True)}, labels, path))
        self.assertIn('owner_cell_board:0,0 the plan plays Light there, the owner set Heart', rules.plan_problem({(0, 0): ('h', True)}, labels, [(1, 0), (1, 1)]))
        solved = 'OWNER_CELLS=x\n' + rows_text() + '[TOS] PATH=0,0 1,0 1,1\n[TOS] DRY_RUN=1 (no touch sent)\n'   # a solver that forgot the options
        real = sp.run

        def forgot(cmd, *a, stdout=None, **k):
            if '--spin-frame' not in cmd:
                return real(cmd, *a, stdout=stdout, **k)
            stdout.write(solved.encode())
            stdout.flush()
            return sp.CompletedProcess(cmd, 0)
        with tempfile.TemporaryDirectory() as tmp, patch.object(sp, 'run', forgot):
            self.assertRegex(str(spin(tmp, [frame()], ['--dry'], {(0, 0): ('l', False)})[0]), '^owner_cell_board:0,0 the route enters')
        with tempfile.TemporaryDirectory() as tmp, patch.object(sp, 'run', forgot):
            self.assertRegex(str(spin(tmp, [frame()], ['--dry'], {(3, 3): ('w', True)})[0]), '^owner_cell_board:3,3 the plan plays Light')
        with tempfile.TemporaryDirectory() as tmp, patch.object(sp, 'run', forgot), patch.object(special_cells, 'owner_look', lambda f: {}):   # nobody judged the set cells, and yet a plan came
            self.assertRegex(str(spin(tmp, [frame()], ['--dry'], {(0, 0): ('l', True)})[0]), '^owner_cell_board: a plan came for a board on which')

    def test_a_set_that_repeats_the_reader_changes_nothing(self):
        """The same options but for the marks, the same path, the same board, the same lines about the other cells."""
        board = frame()
        board[620 + 45, 45] ^= 1            # one inexact rune at 0,0, so that the cell check says something
        plain = self.run_('plain', board)
        same = self.run_('same', board, {cell: (letter(cell), True) for cell in ((1, 0), (3, 2), (5, 4))})
        self.assertEqual((plain.code, same.code), (0, 0))
        steady = lambda log: [re.sub(r'\bms=\d+|\d+ ms', '', line) for line in log.splitlines() if not line.startswith(('OWNER_CELLS', '[TOS] MARK_CELLS'))]   # noqa: E731
        self.assertEqual(steady(same.log), steady(plain.log))
        self.assertEqual([o for o in same.search[0] if not o.startswith('--mark-cells')], plain.search[0])
        lines = lambda run: [line.split(' | ', 1)[1] for line in run.actions.splitlines() if 'OWNER_CELL' not in line]   # noqa: E731
        self.assertEqual(lines(same), lines(plain))
        self.assertTrue(any('cell 0,0 Light: not pixel-identical, accepted by rule a' in line for line in lines(plain)))

    def test_a_set_rune_that_the_move_calls_shocked_or_sticky(self):
        """The second line behind owner_look: a series of captures, or the word of the operator, can name a cell whose glow is not on the planning capture. Such a cell has its own rules."""
        for where, given in ((patch.object(turn, 'sticky_marks', lambda *a, **k: ({(3, 1): turn.NAMES[letter((3, 1))]}, [])), {(3, 1): (letter((3, 1)), False)}),
                             (patch.object(spin_one, 'shocked_with_series', lambda options, *a, **k: (options, {(2, 2): turn.NAMES[letter((2, 2))]}, {(2, 2)}, [])), {(2, 2): (letter((2, 2)), True)})):
            (x, y), = given
            with where, tempfile.TemporaryDirectory() as tmp:
                text, events, solved = spin(tmp, [frame()], cells=given, gate=frame())
            self.assertRegex(str(text), f'^owner_cell_mark:{x},{y} glow: a rune that the owner set is a shocked or a sticky rune of this move')
            self.assertEqual((events, solved), ([], []))

    def test_a_wrong_colour_changes_the_plan_and_no_check_of_another_cell(self):
        board = put(frame(), (0, 2), CELL['weathered-wood'])   # another rune with a mark: no set cell elsewhere opens it
        for cells in ({(3, 1): ('f', True)}, {cell: ('f', True) for cell in ALL - {(0, 2)}}):
            self.assertEqual(self.run_(f'other {len(cells)}', board, cells).code, 'solver_refused:[TOS] ABORT=unknown-or-special 0,2:Wood+')
        wrong = self.run_('wrong', self.board, {(3, 1): ('f', True)})
        self.assertEqual(wrong.code, 0, wrong.log[-600:])
        self.assertIn('Fire', re.search(r'^\[TOS\] BOARD_ROW1=(.*)$', wrong.log, re.M)[1].split(',')[3])

    def test_the_move_goes_out_on_the_same_picture_and_not_on_another_one(self):
        cells = {(3, 1): ('w', True)}
        sent = self.run_('sent', self.board, cells, (), gate=self.board, post=frame(np.roll(self.board[620:1070], 90, axis=1)))
        self.assertTrue(sent.touches, sent.actions[-500:])
        self.assertIn('runes that the owner set in the app (OWNER_CELLS=3,1:w)', sent.actions)
        other = self.board.copy()
        other[620 + 90 + 30, 3 * 90 + 30] ^= 8
        held = self.run_('held', self.board, cells, (), gate=other)
        self.assertEqual((held.code, held.touches), (1, []))

    def test_without_the_argument_nothing_of_it_is_there(self):
        plain = self.run_('stop', self.board)
        self.assertNotIn('OWNER', plain.log + plain.actions)
        with patch.object(rules, 'named', side_effect=AssertionError), patch.object(special_cells, 'owner_look', side_effect=AssertionError), tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(spin(tmp, [frame()], ['--dry'])[0], 0)
        flags = ['--stop-cell=1,1', '--beam=100']
        self.assertEqual(turn.sticky_flags(flags, rules.untouched({})), flags)
        self.assertEqual(rules.colours({}), {})
        marked = dict(exempt={(1, 1): 'Fire'}, plain={(2, 2): 'Dark'}, route=None)
        self.assertIs(rules.without(marked, {}), marked)
        self.assertIsNone(rules.without(None, {(1, 1): ('w', True)}))
        self.assertEqual(rules.without(marked, {(1, 1): ('w', True), (2, 2): ('w', True)}), dict(exempt={}, plain={}, route=None))
        self.assertEqual(marked['exempt'], {(1, 1): 'Fire'})


class NoOtherWay(unittest.TestCase):
    """The colour comes by the argument of spin_one.run alone. An agent at the PC gives none by an option, a variable or a file."""
    def setUp(self):
        no_answers(self)

    def test_an_option_a_variable_and_a_file_give_no_colour(self):
        board = put(frame(), (3, 1), CELL['weathered-water'])
        flagged = put(frame(), (3, 1), CELL['weathered-wood'])
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('owner_cells.json', 'owner-cells.json', 'OWNER_CELLS', 'x.owner'):
                Path(tmp, name).write_text('{"3,1": ["w", true]}\nOWNER_CELLS=3,1:w\n', encoding='utf-8')
            words = {name: '3,1:w' for name in ('OWNER_CELLS', 'TOS_OWNER_CELLS', 'TOS_OWNER', 'owner_cells')}
            with patch.dict(os.environ, words):
                self.assertEqual(spin(tmp, [board], ['--dry'], name='env')[0], 'unknown_or_special_cell:3,1')
            for n, option in enumerate(('--owner-cells=3,1:w', '--owner-cell=3,1:w', 'OWNER_CELLS=3,1:w')):
                self.assertEqual(spin(tmp, [board], ['--dry', option], name=f'o{n}')[0], 1)
                self.assertNotIn('PATH=', Path(tmp, f'o{n}.log').read_text(encoding='utf-8'))
            # the option that the tools use between themselves: a typed one gives the solver a colour, and the cell check then stops at the cell as without it
            for n, (picture, given) in enumerate(((board, 'w'), (flagged, 'g'), (frame(), 'f'))):
                self.assertEqual(spin(tmp, [picture], ['--dry', f'--mark-cells=3,1:{given}'], name=f'm{n}')[0], 'unknown_or_special_cell:3,1')

    @unittest.skipUnless(shutil.which('bash'), 'needs bash')
    def test_spin_sh_and_turn_py_know_no_such_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            for option in ('--owner-cells=3,1:w', '--owner-cell=3,1:w', '--mark-cells=3,1:w', '--owner_cells=3,1:w'):
                done = sp.run([shutil.which('bash'), (HERE / 'spin.sh').as_posix(), Path(tmp).as_posix(), 'x', option], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
                              env=dict(os.environ, TOS_SERIAL='FAKE0001'))   # (the script reads its options before it asks any device)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn('Unsupported spin option', done.stderr + done.stdout)
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises((SystemExit, ValueError)):
                    turn.options([tmp, option])
            self.assertEqual(os.listdir(tmp), [])
        self.assertFalse([name for name in turn.FLAGS if 'owner' in name or 'mark' in name])

    def test_the_code_reads_it_from_the_argument_alone(self):
        source = lambda path: path.read_text(encoding='utf-8')   # noqa: E731
        own = source(HERE / 'owner_cells.py')
        self.assertFalse(re.findall(r'\bos\.|environ|\bopen\(|read_text|sys\.argv|json', own.split('"""', 2)[2]))
        writes = re.compile(r'OWNER_CELLS\s*=(?!=)|[\'"]OWNER_CELLS[\'"]\s*,')
        for path in sorted(HERE.glob('*.py')):
            if path.name.startswith('test_'):
                continue
            found = [line.strip() for line in source(path).splitlines() if writes.search(line) and not line.lstrip().startswith('#')]
            allowed = dict(zip(('special_cells.py', 'spin_one.py', 'owner_cells.py', 'replay160.py'), (1, 3, 9, 9))).get(path.name, 0)
            self.assertLessEqual(len(found), allowed, (path.name, found))
        main = source(HERE / 'spin_one.py').split("if __name__ == '__main__':")[1]
        self.assertIn('run(Path(sys.argv[1]), sys.argv[2], sys.argv[3:])', main)
        self.assertNotIn('owner', main)
        for name in ('spin.sh', 'turn.py', 'drag.py'):
            self.assertNotRegex(source(HERE / name), r'(?i)owner[-_]cells?=')


if __name__ == '__main__':
    unittest.main()
