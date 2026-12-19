"""Work order 90, item 4: a --dissolve-later move on a real frame with a shocked rune (米基利, arena 12-15 battle 1 wave 3 at 4,4 and battle 2 wave 3 at 4,2).

Before this work order the planner refused the frame (`ABORT=unknown-or-special 4,4:Water^`: the reader calls a shocked rune Water^), so the commander planned by hand and sent
`a15b1w3` and `a15b2w3` with the exception tool. Now spin.sh takes the cell (--dissolve-later) and the colour (--first-wave-no, ONE colour): the planner plays the shocked rune as that
colour, the search keeps the route out of the cell, and the gate (PreTouch.shocked) needs the PICTURE to show the cell shocked on every capture.
Honest limit, measured here: the sparks have phases. On the two reference frames of the sends the look is white 0.22 and 0.25 (limit 0.26: the limit was raised in work order 89 because
the beam of an outline reaches 0.22 to 0.25 on ordinary cells), on the gate captures of the same sends 0.31 and 0.26. So the tool refuses a capture in a dim phase ("capture again", no move
sent) and plays one in a bright phase. Replay-proven for the planner; the gate is proven on the gate captures only; not phone-proven. No device."""
import re
import subprocess as sp
import tempfile
import unittest
from pathlib import Path

import cv2

import drag
import marks
import special_cells
import spin_one
import turn

HERE = Path(__file__).resolve().parent
FX = HERE / 'fixtures' / 'wo90' / 'shocked'
PHONE = HERE.parents[3] / 'phone'
CASES = {'a15b1w3': (4, 4), 'a15b2w3': (4, 2)}


def frame(name):
    return cv2.imread(str(FX / f'{name}.png'))


def node(image, *flags):
    rgba = cv2.cvtColor(cv2.resize(image, (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
    run = sp.run(['node', str(PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', *flags], input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT, check=False)
    return run.stdout.decode('utf-8', 'replace')


def path_of(text):
    return [tuple(map(int, p.split(','))) for p in re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1].split()]


class Planner(unittest.TestCase):
    def test_the_frame_was_refused_before_and_is_planned_with_the_named_cell(self):
        for name, (x, y) in CASES.items():
            options = [f'--dissolve-later={x},{y}', '--first-wave-no=d', '--max-moves=32']
            self.assertIn(f'ABORT=unknown-or-special {x},{y}:Water^', node(frame(name), *options), name)   # the refusal of the sends
            text = node(frame(name), *options, f'--mark-cells={x},{y}:d')
            self.assertNotIn('ABORT', text, name)
            self.assertRegex(text, rf'DISSOLVE_LATER_RESULT={x},{y}:batch[23] .* ok', name)
            self.assertNotIn((x, y), path_of(text), name)   # the route never enters the shocked cell

    def test_the_solver_finds_a_route_so_the_cascade_search_is_not_needed(self):
        """The hand routes had 3 and 4 combos (a15b1w3, a15b2w3); the solver finds 4 and 5."""
        for name, (x, y), want in (('a15b1w3', (4, 4), 4), ('a15b2w3', (4, 2), 5)):
            text = node(frame(name), f'--dissolve-later={x},{y}', '--first-wave-no=d', '--max-moves=32', f'--mark-cells={x},{y}:d')
            self.assertGreaterEqual(int(re.search(r'SOLVE .* combos=(\d+)', text)[1]), want, name)


class Marks(unittest.TestCase):
    def test_a_capture_proves_the_cell_and_a_blank_phase_asks_to_capture_again(self):
        for name, (x, y) in CASES.items():
            options = [f'--dissolve-later={x},{y}', '--first-wave-no=d']
            self.assertEqual(spin_one.shocked_marks(options, frame(f'{name}-gate')), ({(x, y): 'Dark'}, [(x, y)]), name)   # the gate capture of the send: 0.31 and 0.26
            # the reference frame of the same send: white 0.22 and blue 0.25 (a15b2w3) or 0.18 (a15b1w3), below the white limit 0.26: refused before work order 96 ("capture again").
            # Now the lightning of a15b2w3 names the cell; a15b1w3 (lightning under 0.20 in 3 corners) still asks to capture again.
            if name == 'a15b2w3':
                self.assertEqual(spin_one.shocked_marks(options, frame(name)), ({(x, y): 'Dark'}, [(x, y)]), name)
            else:
                with self.assertRaisesRegex(turn.Stop, rf'shocked_not_seen: {x},{y} .*capture again'):
                    spin_one.shocked_marks(options, frame(name))
            dim = frame(name).copy()   # a phase in which neither the white wash nor the lightning shows: the cell is a plain dark patch
            dim[620 + 90 * y:620 + 90 * y + 90, 90 * x:90 * x + 90] = 30
            with self.assertRaisesRegex(turn.Stop, rf'shocked_not_seen: {x},{y} .*capture again'):
                spin_one.shocked_marks(options, dim)

    def test_a_cell_that_does_not_look_shocked_is_refused(self):
        with self.assertRaisesRegex(turn.Stop, 'shocked_not_seen: 1,1'):
            spin_one.shocked_marks(['--dissolve-later=1,1', '--first-wave-no=d'], frame('a15b1w3-gate'))
        with self.assertRaisesRegex(turn.Stop, 'shocked_not_seen: 4,4'):
            spin_one.shocked_marks(['--dissolve-later=4,4', '--first-wave-no=d'], frame('a15b2w3-gate'))   # the cell of the other frame

    def test_one_colour_is_needed(self):
        for flags in ([], ['--first-wave-no=d,l']):
            with self.assertRaisesRegex(turn.Stop, 'shocked_colour'):
                spin_one.shocked_marks(['--dissolve-later=4,4', *flags], frame('a15b1w3-gate'))

    def test_a_shocked_rune_that_is_not_named_is_refused(self):
        image = frame('a15b2w3-gate').copy()
        top = drag.BOARD_TOP // 2
        bright = frame('a15b1w3-gate')
        image[top:top + 90, 0:90] = bright[top + 90 * 4:top + 90 * 5, 90 * 4:90 * 5]   # a second shocked rune at 0,0 (the shocked cell of the other send, bright phase)
        self.assertEqual(marks.find_shocked(image), {(4, 2), (0, 0)})
        with self.assertRaisesRegex(turn.Stop, 'shocked_unnamed: 0,0'):
            spin_one.shocked_marks(['--dissolve-later=4,2', '--first-wave-no=d'], image)
        self.assertEqual(spin_one.shocked_marks(['--dissolve-later=4,2+0,0', '--first-wave-no=d'], image)[1], [(4, 2), (0, 0)])

    def test_without_dissolve_later_nothing_is_marked(self):
        self.assertEqual(spin_one.shocked_marks(['--first-combos=5+'], frame('a15b1w3-gate')), ({}, []))


class Gate(unittest.TestCase):
    def pre(self, name, shocked, route=None, image=None):
        x, y = CASES[name]
        image = frame(f'{name}-gate') if image is None else image
        text = node(image, f'--dissolve-later={x},{y}', '--first-wave-no=d', '--max-moves=32', f'--mark-cells={x},{y}:d')
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as empty:
            ref = Path(tmp) / 'ref.png'
            cv2.imwrite(str(ref), image)
            pre = special_cells.PreTouch(ref, route=route or path_of(text), plan_text=text, shocked=shocked, review=Path(empty))
            pre.preflight()
            pre.veto(image)
            return pre

    def test_the_named_shocked_cell_passes_the_gate_on_a_bright_capture(self):
        for name, cell in CASES.items():
            pre = self.pre(name, (cell,))
            self.assertTrue(any('shocked cells' in n and 'the route enters none' in n for n in pre.notes), (name, pre.notes))

    def test_a_dim_capture_is_refused_by_the_gate_too(self):
        """The gate does not trust the name alone: on the reference frame (white 0.22) it says so and sends nothing."""
        x, y = CASES['a15b1w3']
        with self.assertRaisesRegex(special_cells.Refused, rf'Named as shocked but not recognised as shocked on this frame: {x},{y}'):
            self.pre('a15b1w3', ((x, y),), image=frame('a15b1w3'))

    def test_without_the_name_the_gate_asks_for_an_answer_as_before(self):
        for name in CASES:
            with self.assertRaisesRegex(special_cells.Refused, r'Unknown or special rune without a user answer'):
                self.pre(name, ())

    def test_a_route_that_enters_the_shocked_cell_is_refused(self):
        x, y = CASES['a15b1w3']
        with self.assertRaisesRegex(special_cells.Refused, 'The route enters shocked cell'):
            self.pre('a15b1w3', ((x, y),), route=[(x, y - 1), (x, y)])


if __name__ == '__main__':
    unittest.main()
