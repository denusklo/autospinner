"""Issue #179: which rune types clear in twos, by the boards after the moves (twos_fit.py). No recording and no device: golden/twos-moves.json has the boards and the routes of the recorded moves as letters.

  Moves    the owner's battle of 2026-12-27 with each set that he tried, 80 battles without 2消, and the same battles with a set that nobody has there
  Count    the replay against one that has no code of the tools
  Memory   which moves count
  Service  over HTTP with the real planner: a team that clears other types in twos than the user set
"""
import itertools
import json
from pathlib import Path
import random
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_turned as turned  # noqa: E402  (boards of saved runes, and the service that asks a search once)
import test_bridge as tb  # noqa: E402
import phone_texts  # noqa: E402
import plan_replay  # noqa: E402
import twos_fit  # noqa: E402

DATA = json.loads((HERE / 'golden' / 'twos-moves.json').read_text(encoding='utf-8'))
NAMES = {letter: name for name, letter in plan_replay.LETTER.items()} | {plan_replay.FROZEN: 'Frozen'}
TWO = '--2-match'


def log(start, route, more=None):
    """The lines of a plan log that say the move of a row of golden/twos-moves.json."""
    lines = [f'BOARD_ROW{y}=' + ','.join(NAMES[c] for c in start[6 * y:6 * y + 6]) for y in range(5)] + ['PATH=' + ' '.join(f'{x},{y}' for x, y in itertools.batched(route, 2))]
    say = dict(turns=lambda n: f'CONVERT_TARGET=start:{n}', still=lambda columns: f'SEALED_COLS=[{",".join(map(str, columns))}]', dead=lambda types: 'NO_SOLVABLE=' + ','.join(types), grid=lambda _: 'the green grid')
    return '\n'.join('[TOS] ' + line for line in lines + [say[key](value) for key, value in (more or {}).items()])


def found(start, route, seen, more=None):
    return twos_fit.fits(log(start, route, more), [seen[6 * y:6 * y + 6] for y in range(5)], bool(more and more.get('grid')))


def by_hand(start, route, two, kind, turns=0, still=(), dead='', grid=False):
    """The board at rest after the move, as 30 letters (`.`: a rune that fell in). No code of the tools."""
    board, cells = list(start), [(int(x), int(y)) for x, y in zip(route[::2], route[1::2])]
    first = board[cells[0][0] + 6 * cells[0][1]]
    for n, ((x, y), (u, v)) in enumerate(zip(cells, cells[1:])):
        if n < turns:
            board[u + 6 * v] = first
        board[x + 6 * y], board[u + 6 * v] = board[u + 6 * v], board[x + 6 * y]
    for batch in itertools.count(1):
        gone = set()
        for x, y, (dx, dy) in itertools.product(range(6), range(5), ((1, 0), (0, 1))):
            rune = board[x + 6 * y]
            length = 2 if rune in two and {'all': True, 'first': batch == 1, 'later': batch > 1}[kind] else 3
            line = [(x + n * dx, y + n * dy) for n in range(length)]
            if rune not in '.#' + dead and all(u < 6 and v < 5 and u not in still and board[u + 6 * v] == rune for u, v in line):
                gone.update(u + 6 * v for u, v in line)
        if not gone or grid and batch > 1:
            return ''.join(board)
        for x in range(6):
            left = [board[x + 6 * y] for y in range(5) if x + 6 * y not in gone]
            for y, rune in enumerate(['.'] * (5 - len(left)) + left):
                board[x + 6 * y] = rune


class Moves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain = {name: [found(*move) for move in moves] for name, moves in DATA['plain'].items()}
        cls.owner = {name: found(*move) for name, _, *move in DATA['owner']}

    def lines(self, moves, value):
        """What is said after each of the MOVES that were all played with the 2消 VALUE."""
        fit, out = twos_fit.Fit(), []
        for move in moves:
            fit.add(value, move)
            out.append(fit.says(value))
        return out

    def test_the_battle_of_the_owner(self):
        """He began with 水 木, and found 木 心 and then 火 木 心 by trying. From t009 on another ally was in the team."""
        first, later = ([move for name, move in self.owner.items() if (name < 't009') == early] for early in (True, False))
        self.assertEqual((len(first), len(later)), (4, 5))
        for value in ('w,g', 'w,g,later'):
            self.assertEqual(self.lines(first, value), [None] + [('gh', 'w')] * 3)   # after the second move
        self.assertEqual(self.lines(first, None), [None] + [('gh', '')] * 3)
        self.assertEqual(self.lines(first, 'g,h'), [None] * 4)
        self.assertEqual(self.lines(later, None), [None, None, ('gh', ''), ('fgh', ''), ('fgh', '')])
        self.assertEqual(self.lines(later, 'f,g,h'), [None] * 5)
        fit = twos_fit.Fit()   # as he played it: each new set of his is judged by the moves that were played with it
        said = [(fit.add(','.join(types), self.owner[name]), fit.says(','.join(types)))[1] for name, types, *_ in DATA['owner']]
        self.assertEqual(said, [None, ('gh', 'w')] + [None] * 7)

    def test_battles_without_twos(self):
        self.assertGreaterEqual(len(self.plain), 60)
        self.assertGreater(sum(len(moves) for moves in self.plain.values()), 500)
        for name, moves in self.plain.items():
            self.assertEqual(self.lines(moves, None), [None] * len(moves), name)

    def test_a_set_that_nobody_has(self):
        """The same 80 battles, as if the user had set these types. A line says that they do not clear in twos, and of all these lines one names a type that does (it does not)."""
        said = [line for value in ('w,g', 'f,g,h', 'l,d', 'w,f,g,l,d,h') for moves in self.plain.values() for line in self.lines(moves, value) if line]
        self.assertGreater(len(said), 80)
        self.assertLessEqual(sum(bool(clear) for clear, _ in said), 1)


class Count(unittest.TestCase):
    def test_each_set_against_a_replay_by_hand(self):
        """The sets are played in groups that clear the same runes. A replay of each one by itself says the same: also under the green grid, with turned runes, with columns that are sealed and with a type that never clears."""
        rows = [move for moves in DATA['plain'].values() for move in moves]
        rows = [move for move in rows if len(move) > 3][:4] + rows[::100] + [move[2:] for move in DATA['owner']] + [[*rows[n][:3], more] for n, more in ((10, dict(turns=5)), (20, dict(still=[0, 3])), (30, dict(dead='wd')))]
        self.assertGreater(len(rows), 20)
        for start, route, seen, *more in rows:
            more = more[0] if more else {}
            points = found(start, route, seen, more)
            self.assertEqual(len(points), 190)
            for (kind, two), said in points.items():
                stay = [(a, b) for a, b in zip(by_hand(start, route, two, kind, **more), seen) if a not in '.#' and b != '?']
                self.assertEqual(said, (sum(a == b for a, b in stay), len(stay)), (kind, sorted(two)))

    def test_a_log_that_nobody_can_read(self):
        start, route, seen = DATA['owner'][0][2:]
        self.assertIsNone(twos_fit.fits('', [seen[6 * y:6 * y + 6] for y in range(5)]))
        self.assertIsNone(twos_fit.fits(log(start, route).replace('Water', 'Water*'), [seen[6 * y:6 * y + 6] for y in range(5)]))


class Memory(unittest.TestCase):
    def setUp(self):
        self.owner = [found(*move) for _, _, *move in DATA['owner'][:4]]
        self.fit = twos_fit.Fit()

    def test_only_the_moves_with_the_set_of_now(self):
        for move in self.owner[:2]:
            self.fit.add('w,g', move)
        self.assertEqual(self.fit.says('w,g'), ('gh', 'w'))
        self.assertEqual(self.fit.says('g,w'), ('gh', 'w'))   # the same set
        for value in ('w,g,first', 'g,h', None, 'w'):   # another one: nothing was played with it
            self.assertIsNone(self.fit.says(value), value)
        self.fit.add(None, self.owner[2])
        self.assertIsNone(self.fit.says('w,g'))   # he set it again: what was before another set does not count

    def test_one_turn_is_never_judged(self):
        for move in self.owner[:3]:
            self.fit.add('w,g,turn', move)
        for value in ('w,g,turn', 'w,g', None):
            self.assertIsNone(self.fit.says(value), value)

    def test_a_move_that_nobody_could_read_and_old_moves(self):
        self.fit.add('w,g', None)
        self.assertEqual(len(self.fit.moves), 0)
        for move in self.owner[:2] + [found(*DATA['plain']['dmg-1218 n1'][0])] * 5:
            self.fit.add('w,g', move)
        self.assertEqual(len(self.fit.moves), 6)
        self.assertIsNone(self.fit.says('w,g'))   # only one of the two is left


class Service(turned.Turned):
    TRUE = 'gh'   # the types that this team clears in twos

    def game(self, board, path, dice):
        board = plan_replay.moved(board, path)
        while gone := plan_replay.in_line(board, self.TRUE):
            board = plan_replay.fallen(board, gone)
            board.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in board})
        return board

    def shown(self, board):
        return tb.raw(tb.filled(60, board=turned.picture(board)))

    def played(self, answer, board, dice):
        """The board at rest after the move of the plan ANSWER, and the ID of its picture."""
        self.assertTrue(self.app.confirm(answer['plan'], lambda: self.shown(board)).get('go'))
        seen = self.game(board, turned.route(answer), dice)
        said = self.judged(answer['plan'], self.shown(seen))
        self.assertTrue(said['board_changed'], said)
        return seen, said['frame_ids'][-1]

    def test_a_wrong_set(self):
        """The line comes with the plan after the third move. It is no line that only informs: with the switch "no Go" the app waits for his Go. It goes when he sets the right types, and it changes no rule by itself."""
        dice, board = random.Random(2), turned.cells(turned.ONE)
        self.app.start(flags={TWO: 'w,g'}, twos_stay=True)
        text = phone_texts.pairs_fit('\u5fc3', '\u6c34')   # (the boards have not shown yet that Wood does)
        answer = self.app.plan(self.shown(board))
        for move in (1, 2, 3):
            self.assertNotIn(text, answer['warnings'])
            board, frame = self.played(answer, board, dice)
            answer = self.app.plan(frame=frame)
            self.assertEqual(len(self.session.fit.moves), move)
        self.assertIn(text, answer['warnings'])
        self.assertNotIn(text, answer['infos'])
        self.assertNotIn('did not clear', ' '.join(answer['warnings']))   # one line about the pairs
        self.assertEqual((self.session.flags, answer['rules_now']['flags']), ({TWO: 'w,g'}, {TWO: 'w,g'}))
        again = self.app.plan(self.shown(board))   # the same board once more says nothing new
        self.assertEqual((len(self.session.fit.moves), text in again['warnings']), (3, True))
        self.app.post('session/rules', dict(options=self.app.get('options?twos_stay')['options']['version'], flags={TWO: 'g,h'}))
        self.assertNotIn('The board fits', ' '.join(self.app.plan(self.shown(board))['warnings']))

    def test_what_does_not_count(self):
        """A board that a card changed after the move, the first board of another battle, and what the boards of a battle said when it is over."""
        dice, board = random.Random(5), turned.cells(turned.TWO)
        self.app.start(flags={TWO: 'w,g'}, twos_stay=True)
        seen, _ = self.played(self.app.plan(self.shown(board)), board, dice)
        self.assertIsNotNone(self.session.fell)
        other = {**seen, (0, 0): 'w' if seen[0, 0] != 'w' else 'f'}
        answer = self.app.plan(self.shown(other))
        self.assertEqual((len(self.session.fit.moves), self.session.fell), (0, None))
        seen, _ = self.played(answer, other, dice)
        self.app.plan(self.shown(seen))
        self.assertEqual(len(self.session.fit.moves), 1)
        self.app.post('session/wave', dict(step='next', mode='preview'))
        self.assertEqual(len(self.session.fit.moves), 1)   # the next wave of the same battle
        self.session.need_step = tb.core.Why('battle_over', 'the battle is over')
        self.app.post('session/wave', dict(step='next', mode='preview'))
        self.assertEqual(len(self.session.fit.moves), 0)


if __name__ == '__main__':
    unittest.main()
