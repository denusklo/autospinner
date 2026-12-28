"""Issue #177, point 2: weathered runes (風化符石, the white crack over the symbol). The text of the game: 風化符石一經觸碰，即時停止移動符石. So a weathered rune is a stop cell of the plan, as a sticky one is: no route enters
it, and it clears as its colour. turn.py plays such a board; spin.sh and the service still stop at it, and keep out of a weathered rune that the owner set. The type comes from the saved look of each colour (fixtures/wo160/looks.png); the four recorded cells of fixtures/wo160/cells.png come from other boards."""
import contextlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import scratch
import fake_device
import owner_cells
import special_cells
import spin_one
import test_wo175_light as light
import test_wo175_sticky as sticky
import turn

setUpModule, tearDownModule = scratch.module_fixtures()
FX = Path(__file__).resolve().parent / 'fixtures' / 'wo160'
PLAIN = cv2.imread(str(FX.parent / 'turn-plain.png'))   # 30 plain runes, letters turn.PLAIN
LOOKS = cv2.imread(str(FX / 'looks.png'))
CELLS = {entry['name']: (entry['letter'], picture) for entry, picture in
         ((entry, None) for entry in json.loads((FX / 'cells.json').read_text(encoding='utf-8')))}
for _i, _name in enumerate(CELLS):
    CELLS[_name] = CELLS[_name][0], cv2.imread(str(FX / 'cells.png'))[:90, 90 * _i:90 * _i + 90]
AT = {'weathered-wood': (5, 1), 'weathered-water': (0, 3), 'weathered-heart': (2, 4), 'weathered-dark': (4, 2)}
SEARCH = ['--search-ms=0', '--search-states=20000']


def frame(**cells):
    """The plain board with the pictures CELLS {name: cell}, as a frame."""
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = PLAIN
    for name, cell in cells.items():
        light.put(out, cell, CELLS[name.replace('_', '-')][1])
    return out


def cracked(*names):
    return frame(**{name: AT[name] for name in names or AT})


def colours(*names):
    return {AT[name]: owner_cells.NAMES[CELLS[name][0]] for name in names or AT}


def spotted(tile, row=74, column=40, size=(9, 11), light=100):
    """The picture of a rune with a small spot (review of the join, B-M1): `weathered` does not name it any more, and the comparison of two captures allows it."""
    out, (high, wide) = tile.copy(), size
    out[row:row + high, column:column + wide] = np.clip(out[row:row + high, column:column + wide].astype(int) + light, 0, 255)
    return out


def look(name, letter):
    """A saved look (fixtures/wo160/looks.png)."""
    row, column = owner_cells.LOOKS.index(name), 'wfgldh'.index(letter)
    return LOOKS[90 * row:90 * row + 90, 90 * column:90 * column + 90]


class Reader(unittest.TestCase):
    def test_each_recorded_weathered_rune_is_named_with_its_type(self):
        self.assertEqual(owner_cells.weathered(cracked()), colours())

    def test_the_six_types_and_no_other_look(self):
        for row, look in enumerate(owner_cells.LOOKS):
            board = np.zeros((1170, 540, 3), np.uint8)
            board[620:1070] = PLAIN
            for column in range(6):
                light.put(board, (column, 2), LOOKS[90 * row:90 * row + 90, 90 * column:90 * column + 90])
            self.assertEqual(owner_cells.weathered(board), {(x, 2): name for x, name in enumerate(owner_cells.NAMES.values())} if look == 'weathered' else {}, look)

    def test_another_mark_on_it_takes_the_name_away(self):
        """A skull or a thorn on a weathered rune (recorded: 5 cells). Nobody knows such a rune, so the board stops as before."""
        x, y = AT['weathered-wood']
        for rows, columns in ((slice(55, 80), slice(50, 75)), (slice(30, 42), slice(20, 32)), (slice(12, 26), slice(60, 74))):   # at the skull, in the middle, in the corner of a badge
            board = cracked('weathered-wood')
            board[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90][rows, columns] = (30, 20, 60)
            self.assertEqual(owner_cells.weathered(board), {}, (rows, columns))
        for name, (_, picture) in CELLS.items():
            if not name.startswith('weathered'):
                with self.subTest(name):
                    self.assertEqual(owner_cells.weathered(light.put(frame(), (1, 1), picture)), {})


class Planning(unittest.TestCase):
    def test_they_are_stop_cells(self):
        cells, lines = turn.sticky_marks(cracked(), False, cracks=True)
        self.assertEqual(cells, colours())
        self.assertEqual([re.match(r'WEATHERED (\d),(\d) (\w+) ', line).groups() for line in lines], [(str(x), str(y), colours()[x, y]) for x, y in sorted(colours(), key=lambda c: (c[1], c[0]))])
        self.assertEqual(turn.sticky_flags([], cells), ['--stop-cell=5,1+4,2+0,3+2,4', '--no-end-cell=5,1+4,2+0,3+2,4'])
        self.assertEqual([flag for flag in turn.Animated([], sticky=cells, lines=lines).solver([]) if 'lit' in flag], [])   # (issue #207: they are stop cells, and nothing on them shines)
        self.assertEqual(turn.sticky_marks(frame(), False, cracks=True), ({}, []))
        self.assertEqual(turn.sticky_marks(cracked(), False), ({}, []))   # spin.sh: as before

    def test_not_together_with_a_sticky_rune(self):
        board = light.put(light.frame('water').copy(), (1, 1), CELLS['weathered-wood'][1])
        with self.assertRaisesRegex(turn.Stop, 'sticky_with_weathered: sticky cells .4,0 4,1 4,4. and weathered ones .1,1.'):
            sticky.answered(turn.sticky_marks, board, True, cracks=True)

    def test_a_declared_sticky_board_with_a_weathered_rune_only(self):
        with self.assertRaisesRegex(turn.Stop, 'sticky_declared_not_seen'):
            turn.sticky_marks(cracked('weathered-wood'), True, must=True, cracks=True)

    def test_no_route_enters_a_weathered_rune_that_the_owner_set(self):
        """In the app he can say that the finger may touch it. The game stops the move there all the same."""
        cell, other = AT['weathered-wood'], (1, 1)
        owner = {cell: ('g', True), other: ('f', True)}
        with patch.object(owner_cells, 'CRACKED', frozenset()):
            with patch.object(special_cells, 'OWNER_CELLS', owner):
                special_cells.owner_look(cracked('weathered-wood'))
            self.assertEqual(owner_cells.untouched(owner), [cell])
            labels = [turn.NAMES[letter] for letter in turn.PLAIN]
            labels[6 * cell[1] + cell[0]], labels[6 * other[1] + other[0]] = 'Wood', 'Fire'
            self.assertIn('owner_cell_board:5,1 the route enters', owner_cells.plan_problem(owner, labels, [(4, 1), cell]))
            self.assertIsNone(owner_cells.plan_problem(owner, labels, [other, (2, 1)]))
            # issue #206, L2: a light spot of 56 pixels at its lower rim. The reader of the PC does not name such a rune, the word of the owner opens it, and it is weathered all the same
            spot = cracked('weathered-wood')
            part = spot[620 + 90 * cell[1] + 78:620 + 90 * cell[1] + 85, 90 * cell[0] + 40:90 * cell[0] + 48]
            part[:] = np.clip(part.astype(int) + 90, 0, 255)
            self.assertEqual(owner_cells.weathered(spot), {})
            with patch.object(special_cells, 'OWNER_CELLS', owner):
                self.assertEqual(set(special_cells.owner_look(spot)), set(owner))
            self.assertEqual(owner_cells.untouched(owner), [cell])
            with patch.object(special_cells, 'OWNER_CELLS', owner):   # the next board has no such rune
                special_cells.owner_look(frame())
            self.assertEqual(owner_cells.untouched(owner), [])


class Gate(unittest.TestCase):
    ROUTE = [(1, 1), (2, 1), (3, 1)]

    def gate(self, board, route=ROUTE, cells=None, letters=None):
        """The reason of the gate, or None."""
        text = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(row) for y, row in enumerate(letters or self.rows())) + '\n'
        gate = special_cells.PreTouch(None, route=route, plan_text=text, sticky=colours() if cells is None else cells)
        try:
            self.assertEqual(gate._sticky(board), set(gate.sticky))
        except special_cells.Refused as e:
            return str(e)
        return None

    def rows(self, **other):
        letters = [turn.NAMES[letter] for letter in turn.PLAIN]
        for (x, y), name in {**colours(), **{tuple(map(int, k[1:].split('_'))): v for k, v in other.items()}}.items():
            letters[6 * y + x] = name
        return [letters[6 * y:6 * y + 6] for y in range(5)]

    def test_the_same_runes_and_a_route_beside_them(self):
        self.assertIsNone(self.gate(cracked()))
        self.assertIsNone(self.gate(frame(), cells={}))

    def test_a_route_through_one_is_refused_also_when_the_plan_does_not_know_it(self):
        for cells in (None, {}):
            self.assertIn('The route enters weathered rune(s) 0,3', self.gate(cracked(), route=[(1, 3), (0, 3)], cells=cells))

    def test_one_more_one_less_or_another_type_is_refused(self):
        self.assertIn('are not the stop cells of the plan', self.gate(cracked(), cells=colours('weathered-wood', 'weathered-water')))   # the game cracked more runes after the plan
        self.assertIn('are not the stop cells of the plan', self.gate(cracked('weathered-wood', 'weathered-water')))
        self.assertIn('are not the stop cells of the plan', self.gate(cracked(), cells={**colours(), AT['weathered-wood']: 'Fire'}))
        self.assertIn('Declared sticky but no glow haze', self.gate(frame()))   # none left
        self.assertIn('the weathered rune there is Wood', self.gate(cracked(), letters=self.rows(c5_1='Fire')))


    def test_a_crack_with_a_spot_is_no_way_for_the_finger(self):
        """Review of the join, B-M1. The spot lies in the rest of the rune, as in the review, or in its core. (The whole way of both tools, with recorded captures: test_lightning.Series.)"""
        for letter in 'wfgldh':
            for row, levels in ((74, 100), (40, -100)):   # (the crack in the core is white)
                board = light.put(frame(), (2, 1), spotted(look('weathered', letter), row, light=levels))
                with self.subTest(letter, row=row):
                    self.assertEqual(owner_cells.weathered(board), {})
                    self.assertIn('The route enters weathered rune(s) 2,1', self.gate(board, cells={}))
                    self.assertIsNone(self.gate(board, route=[(0, 0), (1, 0)], cells={}))   # beside it

    def test_every_recorded_crack_is_known_on_the_route_and_no_other_look(self):
        for name, (letter, picture) in CELLS.items():   # the skull and the thorn of these cells lie on plain runes
            with self.subTest(name):
                self.assertEqual(owner_cells.crossed(light.put(frame(), (2, 1), picture), self.ROUTE), {(2, 1): owner_cells.NAMES[letter]} if name.startswith('weathered') else {})
        for name in ('plain', 'enhanced'):
            for letter in 'wfgldh':
                self.assertEqual(owner_cells.crossed(light.put(frame(), (2, 1), spotted(look(name, letter), 40, 40)), self.ROUTE), {}, (name, letter))
        hidden = light.put(frame(), (2, 1), spotted(look('weathered', 'w'), 25, 25, (30, 40)))   # hardly a crack is left: the nearest look is still the weathered one, and too far away
        self.assertEqual(owner_cells.look_of(hidden[710:800, 180:270]).look, 'weathered')
        self.assertEqual(owner_cells.crossed(hidden, self.ROUTE), {})


class Send(unittest.TestCase):
    """The real tools on the fake phone, up to the touch-down."""
    def send(self, tool, live, board):
        raw = lambda image: cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()   # noqa: E731
        phone, text = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(board)], gate=raw(live), post=None)], advance_on_drag=False), io.StringIO()
        with phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text), contextlib.suppress(fake_device.RecordingEnded):
            try:
                tool()
            except turn.Stop as stop:
                text.write(str(stop))
        return bool([event for d in phone.drags for event in d.events]), text.getvalue()

    def spin(self, live, board, owner=None):
        run = Path(tempfile.mkdtemp())
        sent, said = self.send(lambda: spin_one.run(run, 'x', SEARCH, owner_cells=owner), live, board)
        path = re.search(r'^\[TOS\] PATH=(.*)$', (run / 'x.log').read_text(encoding='utf-8-sig'), re.M)
        return sent, said, {tuple(map(int, p.split(','))) for p in path[1].split()} if path else set()

    def loop(self, live, board):
        run = Path(tempfile.mkdtemp())
        cv2.imwrite(str(run / 'ref.png'), board)
        hud = dict(hp=[120, 200], enemy_cd=[2], cd_complete=True, warnings=[], buttons=[], dialog=[], transition=False, result=False)

        def tool():
            with patch.object(turn, 'scan', lambda f, reader: dict(hud)), patch.object(turn.screen, 'engine', lambda: None), patch.object(turn, 'shadow', lambda image: None):
                turn.main([str(run), '--wave-ref', str(run / 'ref.png'), '--max-turns', '1'])
        sent, said = self.send(tool, live, board)
        log = next(iter(run.rglob('turn-001.log')), None)
        path = re.search(r'^\[TOS\] PATH=(.*)$', log.read_text(encoding='utf-8-sig'), re.M) if log else None
        return sent, said, {tuple(map(int, p.split(','))) for p in path[1].split()} if path else set()

    def test_the_fast_loop_plays_the_board_and_keeps_out_of_the_cracks(self):
        board = cracked()
        sent, said, path = self.loop(board, board)
        self.assertTrue(sent, said)
        self.assertTrue(path)
        self.assertEqual(path & set(colours()), set())
        with patch.object(owner_cells, 'weathered', lambda f: {}):   # as before: the board stops
            self.assertFalse(self.loop(board, board)[0])

    def test_spin_sh_stops_without_the_owner_and_keeps_out_of_the_rune_that_he_set(self):
        board, cell = cracked('weathered-wood'), AT['weathered-wood']
        sent, said, _ = self.spin(board, board)
        self.assertFalse(sent, said)
        for touch in (True, False):
            sent, said, path = self.spin(board, board, {cell: ('g', touch)})
            self.assertTrue(sent, said)
            self.assertNotIn(cell, path)

    def test_a_rune_that_cracks_after_the_plan_stops_the_touch(self):
        """The game cracks one or more runes before a move."""
        for board in (cracked('weathered-wood', 'weathered-water'), frame()):
            self.assertFalse(self.loop(cracked('weathered-wood', 'weathered-water', 'weathered-heart'), board)[0])
        self.assertFalse(self.spin(cracked('weathered-wood', 'weathered-heart'), cracked('weathered-wood'), {AT['weathered-wood']: ('g', False)})[0])


if __name__ == '__main__':
    unittest.main()
