"""Work order 175, part 2 (issue #169): sticky runes (黏腐之地) in every phase of their glow. The recorded cells are laid on two recorded boards (make_wo175_fixtures.py); no recording of the main folder is needed.

  Reader    the cells and the colours of all recorded phases; the colours that were never recorded
  Planning  turn.sticky_marks: no sticky rune is dropped because it also looks enhanced, and none is taken for an enhanced one
  Gate      the plan and the live picture in different phases; a typed plan through a sticky rune
  Send      spin_one.py up to the touch-down on the fake phone
"""
import contextlib
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import fake_device
import make_wo175_fixtures as made
import marks
import rune_light
import special_cells
import spin_one
import test_wo175_light as light
import turn
from test_wo127 import DO_NOT_TOUCH, Rules
from turn import Stop

sys.path.insert(0, str(turn.PHONE / 'tools'))
import enhanced
import state_kinds

setUpModule, tearDownModule = scratch.module_fixtures()
frame, put, tile, plain, recorded = light.frame, light.put, light.tile, light.plain, light.recorded
WATER = {(4, 0): 'Water', (4, 1): 'Water', (4, 4): 'Water'}
LIGHT = {(1, 3): 'Light'}
SEARCH = ['--search-ms=0', '--search-states=20000']
ANSWERED = Rules({('water', 'sticky'): DO_NOT_TOUCH})


def phases():
    """[(name, frame, {cell: colour})]: the two boards with each recorded phase of their sticky runes."""
    out = [('light', frame('light'), LIGHT), ('water', frame('water'), WATER)]
    together = {}
    for (_, colour, _, _), (what, _, name, x, y), (_, _, picture, _) in zip(made.saved_cells(), made.CELLS, made.saved_cells(), strict=True):
        if what == 'splash' and name.startswith((made.LIGHT, made.WATER)):
            board = together.setdefault(name, (frame('light' if colour == 'Light' else 'water'), LIGHT if colour == 'Light' else WATER))[0]
            put(board, (x, y), picture)
    return out + [(name, *at) for name, at in together.items()]


PHASES = phases()


def answered(call, *args, **kw):
    with patch.object(special_cells.PreTouch, '_rules', lambda self: ANSWERED):
        return call(*args, **kw)


def everything_is_enhanced(full, cells, *args, **kw):
    """A stand-in for enhanced.resolve (its cell classifier is no part of the repository): the mean colour of a sticky rune sits on the colour of an enhanced one."""
    return {tuple(cell): dict(letter='l', name='Light', rgb=(223, 211, 59), classifier=('light', 'enhanced', 0.7), by='classifier') for cell in cells}


class Reader(unittest.TestCase):
    def test_every_phase_names_every_sticky_rune_and_its_colour(self):
        self.assertEqual(len(PHASES), 20)
        for name, board, cells in PHASES:
            with self.subTest(name):
                self.assertEqual(set(marks.sticky_look(board)), set(cells))
                self.assertEqual({cell: marks.sticky_colour(board, *cell)[0] for cell in cells}, cells)

    def test_the_haze_alone_does_not(self):
        """What the tools asked before: the haze is on 1 of the 12 Light pictures here, and on none of the three Water runes in the picture on which a new splash begins."""
        hazy = {name: {cell for cell in cells if state_kinds.hazy(tile(board, cell))} for name, board, cells in PHASES}
        self.assertEqual([name for name, board, cells in PHASES if cells is LIGHT and hazy[name]], [made.LIGHT + 'k7.ref.raw'])
        self.assertEqual(hazy[made.WATER + 'phase/p03.png'], set())

    def test_no_colour_is_new_but_water_and_light(self):
        """A splash on Fire, Wood or Dark was never recorded, one on Heart only with the haze: no colour, so the move stops (`sticky_colour_unreadable`). With the haze the ring of the gem reads the colour, as
        before this work order, or says nothing."""
        for of in ('Water', 'Light'):
            picture = next(p for colour, p, _, _ in recorded('splash') if colour == of)
            for colour in ('Fire', 'Wood', 'Dark', 'Heart'):
                laid = np.clip(rune_light.saved()[colour].middle + light.slime(of, picture), 0, 255).round().astype(np.uint8)
                board = put(frame('light'), (3, 1), laid)
                with self.subTest(f'{of} on {colour}'):
                    self.assertEqual(marks.splashed(board)[3, 1].colour, colour)
                    name, why = marks.sticky_colour(board, 3, 1)
                    if state_kinds.hazy(laid):
                        self.assertRegex(why, '^(the )?ring ')
                        continue
                    self.assertIsNone(name)
                    self.assertIn(f'a splash on a {colour} rune without the haze', why)
                    with self.assertRaisesRegex(Stop, 'sticky_colour_unreadable:3,1'):
                        answered(turn.sticky_marks, board, True)

    def test_a_heart_reads_from_its_ring_as_before(self):
        picture = next(p for colour, p, _, _ in recorded('splash') if colour == 'Heart')
        board = put(frame('light'), (3, 1), picture)
        self.assertTrue(state_kinds.hazy(picture))
        self.assertIn('the ring is pink', marks.sticky_colour(board, 3, 1)[1])   # this one had no answer before: a confident Heart symbol is asked for


class Planning(unittest.TestCase):
    def test_declared_every_phase_gives_every_cell(self):
        def never(*args, **kw):
            raise AssertionError('the cell reader is not asked about a declared sticky rune')
        with patch.object(special_cells, 'inspect', never):
            for name, board, cells in PHASES:
                with self.subTest(name):
                    got, lines = answered(turn.sticky_marks, board, True, must=True)
                    self.assertEqual(got, cells)
                    self.assertEqual(sum('the route never enters it' in line for line in lines), len(cells))

    def test_not_declared_every_phase_stops_and_names_every_cell(self):
        for name, board, cells in PHASES:
            with self.subTest(name), self.assertRaisesRegex(Stop, 'sticky_look_unnamed:') as stop:
                answered(turn.sticky_marks, board, False)
            text = str(stop.exception)
            self.assertEqual({tuple(map(int, cell.split(','))) for cell in re.findall(r'\b\d,\d\b', text)}, set(cells), text)

    def test_a_sticky_rune_that_looks_enhanced_is_not_dropped(self):
        """Issue #169: 1 of 3 sticky Water runes was named and the route crossed the two others."""
        with patch.object(turn, 'enhanced_marks', lambda f: ({(4, 0): 'w', (4, 1): 'w', (4, 4): 'w', (1, 3): 'l'}, [])), patch.object(special_cells, 'inspect', lambda f, *a, **kw: None):
            for name, board, cells in PHASES[::4]:
                self.assertEqual(answered(turn.sticky_marks, board, True)[0], cells, name)
                with self.assertRaisesRegex(Stop, 'sticky_look_unnamed'):
                    answered(turn.sticky_marks, board, False)

    def test_the_ordinary_plan_takes_no_sticky_rune_for_an_enhanced_one(self):
        """A plan without an option went through the sticky Light rune of k8.ref.raw (rule c of the cell check). The enhanced runes themselves stay."""
        real = {colour: picture for colour, picture in turn.enhanced_atlas()}
        with patch.object(enhanced, 'resolve', everything_is_enhanced):
            for name, board, cells in PHASES:
                put(put(board := board.copy(), (0, 0), real['Light']), (3, 2), real['Water'])
                for call in (lambda cells: turn.enhanced_letters(board, cells), lambda cells: special_cells.PreTouch(None, sticky={})._enhanced_notes(board, cells)):
                    self.assertEqual(set(call([*cells, (0, 0), (3, 2)])), {(0, 0), (3, 2)}, name)

    def test_each_enhanced_rune_stays_an_enhanced_one(self):
        """The other side of the pair: the six saved enhanced runes, also with the sparkles of a locked neighbour on them (5/w3 of 2026-12-27)."""
        board = frame('light')
        for i, (_, picture) in enumerate(turn.enhanced_atlas()):
            put(board, (i, 0), picture)
        self.assertEqual(rune_light.lit(board), {(1, 3)})
        self.assertEqual(set(marks.sticky_look(board)), {(1, 3)})
        for name in ('wood6', 'wood6-live', 'wood6-phone', 'wood6-phone-live'):
            self.assertEqual(rune_light.lit(frame(name)), light.WOOD6, name)

    def test_a_locked_rune_on_the_same_board_stops(self):
        board = frame('water')
        for cell in ((1, 0), (3, 0), (2, 2)):
            put(board, cell, next(picture for colour, picture, y, _ in recorded('lock') if colour == 'Wood' and y < 4))
        with self.assertRaisesRegex(Stop, r'sticky_under_mark: sticky cells \(4,0 4,1 4,4\) and locked runes \(1,0 3,0 2,2\) on one board'):
            answered(turn.sticky_without_locks, turn.sticky_marks(board, True)[0], turn.mark_info(board))
        self.assertIsNone(turn.sticky_without_locks(WATER, None))
        self.assertIsNone(turn.sticky_without_locks({}, dict(locked=[(1, 0)])))
        run = Path(tempfile.mkdtemp())
        raw = cv2.cvtColor(board, cv2.COLOR_BGR2RGB).tobytes()
        phone = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw], gate=raw, post=None)], advance_on_drag=False)
        with phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(Stop, 'sticky_under_mark'):
            answered(spin_one.run, run, 'x', ['--sticky', *SEARCH])


class Gate(unittest.TestCase):
    AWAY = [(0, 0), (1, 0)]

    def test_the_plan_and_the_live_picture_in_different_phases(self):
        for name, board, cells in PHASES:
            with self.subTest(name):
                answered(special_cells.sticky_gate, board, self.AWAY, '', cells)

    def test_a_sticky_cell_that_is_another_one_is_refused(self):
        board = frame('water')
        cases = ((put(board.copy(), (4, 1), plain('Water')), WATER, 'Declared sticky but no glow haze on this capture: 4,1'),
                 (put(board.copy(), (0, 0), tile(frame('light'), (1, 3))), WATER, 'glow haze that the plan does not treat as sticky: 0,0'),
                 (put(board.copy(), (4, 1), tile(frame('light'), (1, 3))), WATER, 'The sticky cell 4,1 was planned as Water but on this capture its ring reads Light'))
        for live, cells, words in cases:
            with self.assertRaisesRegex(special_cells.Refused, words):
                answered(special_cells.sticky_gate, live, self.AWAY, '', cells)
        for route in ([(4, 0), (3, 0)], [(3, 0), (4, 0), (5, 0)], [(3, 4), (4, 4)]):
            with self.assertRaisesRegex(special_cells.Refused, 'The route enters sticky cell'):
                answered(special_cells.sticky_gate, board, route, '', WATER)

    def test_a_typed_plan_through_a_sticky_rune_is_refused_in_every_phase(self):
        """Also when the node reader flags nothing. The splash explains no cell: a flagged one still needs what it needed."""
        nothing = marks.Marks(None, None, set())

        def kinds(board, route, flagged=(), sticky=None):
            pre = special_cells.PreTouch(None, route=route, plan_text='', sticky=sticky or {})
            pre._flagged = [(x, y, 'Water^') for x, y in flagged]
            return pre._kinds(board, nothing, set(flagged), set(), state_kinds.Recognised({}, {}))
        for name, board, cells in PHASES:
            for x, y in cells:
                with self.subTest(f'{name} {x},{y}'), self.assertRaisesRegex(special_cells.Refused, rf'The plan route passes through the sticky \(a splash of slime over the rune\) cell {x},{y}'):
                    kinds(board, [(x - 1, y), (x, y), (x + 1, y)])
            self.assertEqual(kinds(board, self.AWAY, flagged=cells), set(), name)
            self.assertEqual(kinds(board, [next(iter(cells))], sticky=cells), set(), name)   # the declared ones have their own rule (_sticky)


class Send(unittest.TestCase):
    def send(self, planning, live, *options):
        """(the touch packets, the printed text, the route) of spin.sh with these two captures."""
        run, text = Path(tempfile.mkdtemp()), io.StringIO()
        raw = lambda image: cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()   # noqa: E731
        phone = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(planning)], gate=raw(live), post=None)], advance_on_drag=False)
        with phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            with contextlib.suppress(fake_device.RecordingEnded):
                try:
                    answered(spin_one.run, run, 'x', [*options, *SEARCH])
                except Stop as stop:
                    text.write(str(stop))
        log = (run / 'x.log').read_text(encoding='utf-8-sig')
        path = re.search(r'^\[TOS\] PATH=(.*)$', log, re.M)
        return [event for d in phone.drags for event in d.events], text.getvalue(), {tuple(map(int, p.split(','))) for p in path[1].split()} if path else set()

    def test_the_route_keeps_out_and_the_touch_goes_down_in_another_phase(self):
        named = {name: (board, cells) for name, board, cells in PHASES}
        for planning, live in ((made.LIGHT + 'k8.ref.raw', made.LIGHT + 'phase/p26.png'), (made.WATER + 'phase/p03.png', 'water')):
            touches, said, path = self.send(named[planning][0], named[live][0], '--sticky')
            self.assertTrue(touches, said)
            self.assertTrue(path)
            self.assertEqual(path & set(named[planning][1]), set())

    def test_without_the_option_nothing_is_sent(self):
        for name, board, _ in PHASES[:2]:
            touches, said, path = self.send(board, board)
            self.assertEqual((touches, path), ([], set()), name)
            self.assertIn('sticky_look_unnamed', said, name)

    def test_a_sticky_rune_that_is_gone_before_the_touch_is_refused(self):
        touches, said, _ = self.send(frame('water'), put(frame('water'), (4, 1), plain('Water')), '--sticky')
        self.assertEqual(touches, [], said)
        self.assertIn('Declared sticky but no glow haze on the capture before the touch (send again): 4,1', said)


if __name__ == '__main__':
    unittest.main()
