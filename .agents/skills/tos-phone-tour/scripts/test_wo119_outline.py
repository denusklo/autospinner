"""Work order 119, issue #11: the seven outline sends of 2026-12-14 (six waves, team 1-28), replayed: the reader, the route, the decision, the gate and the plan of each send.
The evidence is new in the profile, but it opens nothing: every decision is the same with and without it. Small crops only, no device."""
import copy
import json
import re
import subprocess as sp
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import defender
import freeze_probe
import outline_play as op
import special_cells
import team_profile
from make_wo119_fixtures import BOARD, ICON

HERE = Path(__file__).resolve().parent
FX = HERE / 'fixtures' / 'wo119' / 'outline'
NODE = HERE.parents[3] / 'phone' / 'autospin.js'
SENDS = json.loads((FX / 'manifest.json').read_text(encoding='utf-8'))
LETTER = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
PROFILE = team_profile.load(team_profile.path_of('1-28'))
# the decision with the defender named; None = refused, with the reason
# c3w3: the real send of 2026-12-14 on this board went through before order 118; since order 118 the washed-out icon is refused and the wave is a stop until the icon is read
# with confidence (issue #11)
WASHED_OUT = 'the icon is unknown and the place of a second icon is not quiet (structure 18.8, share 0.27)'
DECISION = dict(b1w1=(None, 'names no entry'), b4w1=('loose', ''), b5w1=('loose', ''), c3w3=(None, WASHED_OUT),
                c1w5b=(None, 'side mark'), c1w5c=(None, 'side mark'), c5w5=(None, 'side mark'))


def frame(name):
    """The two crops at their places in a black 540x1170 frame."""
    image = np.zeros((1170, 540, 3), np.uint8)
    image[BOARD[0]:BOARD[1]] = cv2.imread(str(FX / f'{name}.png'))
    image[ICON[0]:ICON[1], ICON[2]:ICON[3]] = cv2.imread(str(FX / f'{name}-icon.png'))
    return image


def cells(name):
    return [LETTER[c] for row in SENDS[name]['board'] for c in row]


def path_of(text):
    return [tuple(map(int, c.split(','))) for c in text.split()]


def node(*flags, image=None):
    data = None if image is None else cv2.cvtColor(cv2.resize(image, (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
    return sp.run(['node', str(NODE), *flags], input=data, stdout=sp.PIPE, stderr=sp.STDOUT, check=False).stdout.decode('utf-8', 'replace')


def plan_text(name):
    s = SENDS[name]
    rows = [','.join(LETTER[c] for c in row) for row in s['board']]
    return '\n'.join([*(f'[TOS] BOARD_ROW{y}={r}' for y, r in enumerate(rows)), f'[TOS] SOLVE ms=1 engine=DoraSolver first={s["first"]} combos={s["combos"]} weight=1',
                      f'[TOS] PATH={s["path"]}', f'[TOS] FIRST_WAVE_CLEARED={s["first_wave_cleared"]}', '[TOS] DRY_RUN=1 (no touch sent)', ''])


def decide(name, profile=PROFILE, named=True):
    image = frame(name)
    try:
        return op.decide(profile, True, defender.read(image), SENDS[name]['defender'] if named else None, image)
    except ValueError as exc:   # a name that no entry of the defender list has
        return None, str(exc)


class Replay(unittest.TestCase):
    def test_the_reader_stops_without_the_flag_and_reads_the_typed_board_with_it(self):
        for name, s in SENDS.items():
            with self.subTest(name):
                # issue #132: a gold border reads whole here too (the word of the profile below stays). c1w5b: its shape touches the top of the board, and this crop has no pixels above the board
                stop = 'puzzle_outline_uncertain:' if name == 'c1w5b' else 'puzzle_outline cells='
                self.assertIn(f'[TOS] ABORT={stop}', node('--turn-frame', '--dry', '--inspect-cells', image=frame(name)))
                text = node('--turn-frame', '--dry', '--inspect-cells', '--outline-ignored', image=frame(name))
                self.assertIn(f'[TOS] OUTLINE_SEEN={s["seen"]}', text)
                if name == 'c1w5c':   # one cell under the border has 0.69 of the votes, the limit is 0.7: the reader still refuses the board
                    self.assertIn('BADGE_REFUSED=1,2:Heart/Fire (best colour Heart has 0.69 of the votes (need 0.7))', text)
                    self.assertIn('ABORT=unknown-or-special 1,2:Badge?Heart/Fire', text)
                    self.assertNotIn('ORDINARY_CELLS', text)
                else:
                    self.assertNotIn('ABORT', text)
                    self.assertEqual(re.search(r'^\[TOS\] ORDINARY_CELLS=(\S+)$', text, re.M)[1].split(','), cells(name))

    def test_the_route_gives_the_logged_board_and_does_not_fill_the_shape(self):
        shape = dict(b1w1=[7, 12, 13, 18, 19, 24], b4w1=[1, 2, 3, 4, 9, 15], b5w1=[0, 1, 2, 7, 8, 9], c3w3=[4, 8, 9, 10, 14, 15, 16],
                     c1w5b=[4, 8, 9, 10, 16], c1w5c=[13, 19, 20, 21, 25], c5w5=[15, 21, 25, 26, 27])   # the uncertain borders: read by eye from the frame
        for name, s in SENDS.items():
            with self.subTest(name):
                board, route = cells(name), path_of(s['path'])
                for (x, y), (u, v) in zip(route, route[1:]):
                    self.assertEqual(abs(x - u) + abs(y - v), 1)
                    board[6 * y + x], board[6 * v + u] = board[6 * v + u], board[6 * y + x]
                self.assertEqual([','.join(board[6 * y:6 * y + 6]) for y in range(5)], s['after'])
                self.assertEqual(freeze_probe.first_batch(s['board'], route), s['first'])
                self.assertNotEqual({board[i] for i in shape[name]}, {s['shape_colour']})

    def test_the_six_combo_move_did_nothing_under_the_side_mark_of_seven(self):
        """c1w5b had 6 combos under a mark of at least 7 and did no damage; c1w5c had 7 and killed. The shape was not the reason: neither move filled it."""
        self.assertEqual({n: (s['combos'], s['result']) for n, s in SENDS.items() if n.startswith('c1w5')}, dict(c1w5b=(6, 'no damage'), c1w5c=(7, 'dead')))
        self.assertTrue(all(s['result'] == 'dead' for n, s in SENDS.items() if n != 'c1w5b'))

    def test_the_solver_gives_the_route_that_was_sent(self):
        for name, s in SENDS.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                typed = Path(tmp) / 'board.txt'
                typed.write_text('\n'.join(' '.join(r) for r in s['board']) + '\n', encoding='utf-8')
                text = node('--board', str(typed), '--dry', '--raw-board-log', *s['options'])
                self.assertEqual(re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1].strip(), s['path'])


class Decision(unittest.TestCase):
    def test_the_decision_of_each_send(self):
        for name, (variant, reason) in DECISION.items():
            with self.subTest(name):
                d, why = decide(name)
                if variant is None:
                    self.assertIsNone(d)
                    self.assertIn(reason, why)
                else:
                    self.assertIsNotNone(d, why)
                    self.assertEqual([v['id'] for v in d.variants], [variant])
                    d.check('complete')
                    with self.assertRaisesRegex(op.Refusal, 'no partial case'):
                        d.check('uncertain')

    def test_the_icon_of_c3w3_is_washed_out(self):
        reading = defender.read(frame('c3w3'))
        self.assertEqual(reading.kind, 'unknown')
        self.assertIn('washed out', reading.why)

    def test_only_the_greyed_plate_of_洛基_decides_without_a_name(self):
        self.assertEqual([n for n in SENDS if decide(n, named=False)[0]], ['b4w1', 'b5w1'])

    def test_the_new_evidence_opens_nothing(self):
        old = copy.deepcopy(PROFILE)
        for v in old['outline_play']['variants']:
            v['evidence'] = [c for c in v['evidence'] if c['date'] != '2026-12-14']
        for name in SENDS:
            for named in (True, False):
                (a, why_a), (b, why_b) = decide(name, old, named), decide(name, PROFILE, named)
                self.assertEqual((a is None, why_a, a and a.partial_ok), (b is None, why_b, b and b.partial_ok), name)

    def test_the_gate_passes_the_sent_plan_and_refuses_a_wrong_letter(self):
        for name in ('b4w1', 'b5w1'):   # c3w3 has no decision since order 118 (see DECISION): no gate to pass
            d, _ = decide(name)
            text = plan_text(name)
            first = cells(name)[0]
            wrong = text.replace(f'BOARD_ROW0={first}', 'BOARD_ROW0=' + ('Light' if first != 'Light' else 'Dark'), 1)
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as empty, special_cells.outline_scope(d):
                ref = Path(tmp) / 'ref.png'
                cv2.imwrite(str(ref), frame(name))
                gate = lambda t: special_cells.PreTouch(ref, route=path_of(SENDS[name]['path']), plan_text=t, review=Path(empty)).preflight()   # noqa: E731
                gate(text)
                with self.assertRaisesRegex(special_cells.Refused, r'at \(0, 0\)'):
                    gate(wrong)


class Profile(unittest.TestCase):
    def test_the_evidence_names_the_six_waves(self):
        got = {v['id']: [(c['where'].split(' (')[0], c['outline'], c['frames'][0].split('/')[-1].split('.')[0]) for c in v['evidence'] if c['date'] == '2026-12-14']
               for v in PROFILE['outline_play']['variants']}
        self.assertEqual(got, dict(
            loose=[('arena night battle 1 wave 1', 'complete', 'b1w1'), ('arena night battle 4 wave 1', 'complete', 'b4w1'), ('arena night battle 5 wave 1', 'complete', 'b5w1'),
                   ('arena afternoon battle 3 wave 3', 'complete', 'c3w3')],
            strict=[('arena afternoon battle 1 wave 5', 'partial', 'c1w5c'), ('arena afternoon battle 5 wave 5', 'partial', 'c5w5')]))


if __name__ == '__main__':
    unittest.main()
