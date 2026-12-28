"""Work order 173 (issue #167, 轉化): "the first N touched runes turn into the type of the start rune" (`--convert=start:N`) in the tools around the solver.

Rule: plan_replay.moved against a slow drag of its own on random boards. Check: plan_replay.turned on logs that are written by hand: each lie is named. Cells: which runes of a picture a turning touch may enter
(made of the saved runes: plain, enhanced, with a skull, under the lock glow). After: which number of turned runes gives the board of the game, on the recorded moves of work order 131 and on made boards. Places:
spin.sh, the replay of a session, the fake phone. The searches: phone/test-turn-runes.js. Through the service: bridge/test_turned.py. No device, no recording.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import drag
import fake_session
import numpy as np
import plan_replay
import replay_session
import spin_one
import turn
import turned_runes

HERE = Path(__file__).resolve().parent
NAME = {letter: name for name, letter in plan_replay.LETTER.items()}
FIXTURE = HERE.parents[3] / 'phone' / 'fixtures' / 'convert-start' / 'recorded.json'


def cells(rows):
    return {(x, y): c for y, row in enumerate(rows.split('/')) for x, c in enumerate(row)}


def text_of(board):
    return '/'.join(''.join(board[x, y] for x in range(6)) for y in range(5))


def route(path):
    return [tuple(map(int, c.split(','))) for c in path.split()]


def slow(rows, path, number):
    """The rule in other words: the finger holds one rune. In each cell that it enters it takes the place, and the rune of that cell goes back to where the finger was: as a rune of the start type for the first NUMBER."""
    grid, (x, y) = [list(r) for r in rows.split('/')], path[0]
    held = grid[y][x]
    for step, (u, v) in enumerate(path[1:]):
        grid[y][x] = held if step < number else grid[v][u]
        x, y = u, v
        grid[y][x] = held
    return '/'.join(map(''.join, grid))


def log(rows, path, number, *more, said=None, two='', **wrong):
    """A plan log of ROWS and PATH in which NUMBER runes turn, with the numbers of a true plan. SAID: the number that the log names. MORE: further lines. WRONG: a line to replace, {name: value}."""
    start, after = cells(rows), plan_replay.moved(cells(rows.replace('#', 'w')), route(path), number)
    found = plan_replay.batches(after, two)
    names = lambda board, y: ','.join(NAME.get(board[x, y], 'Fire#') for x in range(6))   # noqa: E731
    lines = dict([(f'BOARD_ROW{y}', names(start, y)) for y in range(5)])
    said = number if said is None else said
    if said:
        lines['CONVERT_TARGET'] = f'start:{said} (the first {said} moves turn the rune)'
    if two:
        lines['TWO_MATCH'] = ','.join(NAME[c] for c in two) + ' (dissolve at a run of 2)'
    lines['SOLVE'] = f' ms=1 moves={len(route(path)) - 1} first={found[0].combos if found else 0} combos={sum(b.combos for b in found)} chains=1'
    lines['PATH'] = path
    lines.update((f'BOARD_AFTER_ROW{y}', names(after, y)) for y in range(5))
    lines['FIRST_WAVE_CLEARED'] = ' '.join(f'{x},{y}' for x, y in sorted(found[0].cells)) if found else ''
    lines.update(wrong)
    return '\n'.join(['[TOS] ' + key + ('' if key == 'SOLVE' else '=') + value for key, value in lines.items()] + ['[TOS] ' + line for line in more] + ['[TOS] DRY_RUN=1 (no touch sent)']) + '\n'


# The finger starts on the Heart at 0,4 and enters Wood, Wood, Fire: with two turned runes three Hearts lie in the bottom row, and the start rune goes up to 2,3.
BOARD, PATH = 'wflwfl/flwflw/wflfwl/dlfwlw/hggwfd', '0,4 1,4 2,4 2,3'


class Rule(unittest.TestCase):
    def test_the_board_that_the_finger_leaves(self):
        after = lambda number: text_of(plan_replay.moved(cells(BOARD), route(PATH), number))   # noqa: E731
        self.assertEqual([after(n).split('/')[3:] for n in range(4)], [['dlhwlw', 'ggfwfd'], ['dlhwlw', 'hgfwfd'], ['dlhwlw', 'hhfwfd'], ['dlhwlw', 'hhhwfd']])
        self.assertEqual(after(99), after(3))
        self.assertEqual(plan_replay.moved(cells(BOARD), route(PATH)), plan_replay.moved(cells(BOARD), route(PATH), 0))   # without the option: as ever
        again = '0,0 1,0 1,1 0,1 0,0 1,0'   # a rune that is entered again counts again: with four turning moves the fifth one turns nothing
        self.assertEqual(text_of(plan_replay.moved(cells('wfgldh/lgdhwf/wfgldh/lgdhwf/wfgldh'), route(again), 4)).split('/')[:2], ['wwgldh', 'wwdhwf'])

    def test_random_boards_and_routes_against_a_slow_drag(self):
        dice = random.Random(173)
        for _ in range(300):
            rows = '/'.join(''.join(dice.choice('wfgldh') for _ in range(6)) for _ in range(5))
            path = [(dice.randrange(6), dice.randrange(5))]
            for _ in range(dice.randrange(1, 25)):
                x, y = path[-1]
                path.append(dice.choice([c for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if 0 <= c[0] < 6 and 0 <= c[1] < 5]))
            number = dice.choice((0, 1, 3, 5, 10, 40))
            self.assertEqual(text_of(plan_replay.moved(cells(rows), path, number)), slow(rows, path, number), (rows, path, number))


class Check(unittest.TestCase):
    def says(self, text, asked, **kw):
        return plan_replay.turned(text, asked, **kw)

    def test_a_true_plan_and_each_lie(self):
        self.assertIsNone(self.says(log(BOARD, PATH, 3), 3))
        self.assertIsNone(self.says(log(BOARD, PATH, 2), 2))   # a path without a clear is no lie
        self.assertIsNone(self.says(log(BOARD, PATH, 0), 0))
        self.assertEqual([len(plan_replay.batches(plan_replay.moved(cells(BOARD), route(PATH), n))) for n in range(4)], [0, 0, 0, 1])   # only the third turned rune makes the line of Hearts
        self.assertEqual(self.says(log(BOARD, PATH, 2), 3), 'the solver counted with 2 runes that turn, and the wave has 3')
        self.assertEqual(self.says(log(BOARD, PATH, 0), 3), 'the solver counted with 0 runes that turn, and the wave has 3')
        self.assertEqual(self.says(log(BOARD, PATH, 3), 0), 'the solver counted with 3 runes that turn, and the wave has 0')
        self.assertEqual(self.says(log(BOARD, PATH, 2, said=3), 3), 'the path leaves another board than the plan says: 2,4')   # the solver turned two, and says three
        self.assertEqual(self.says(log(BOARD, PATH, 3, SOLVE=' ms=1 moves=3 first=2 combos=2 chains=1'), 3), 'the first batch: 1 combos by the second count, 2 in the plan')
        self.assertEqual(self.says(log(BOARD, PATH, 3, FIRST_WAVE_CLEARED='0,4 1,4'), 3), 'the first batch clears other cells: 2,4')
        self.assertEqual(self.says('no log', 0), 'the plan log is not complete')
        self.assertIsNotNone(plan_replay.check(log(BOARD, PATH, 2, said=3), ''))   # the other counts (2消, --keep, --prefer) play the turned runes too
        self.assertIsNone(plan_replay.keeps(log(BOARD, PATH, 3, 'KEEP=Wood (no rune of these types clears)'), 'g'))
        self.assertEqual(plan_replay.keeps(log(BOARD, PATH, 3, 'KEEP=Heart (no rune of these types clears)'), 'h'), 'batch 1 clears runes that must stay: Heart')

    def test_only_plain_runes_turn(self):
        marked = BOARD.replace('hggwfd', 'hg#wfd')
        self.assertEqual(self.says(log(marked, PATH, 3, BOARD_AFTER_ROW4='Heart,Heart,Heart,Water,Fire,Dark'), 3), 'the route starts on a rune with a mark, or turns one: 2,4')
        for cell, number, bad in (((0, 4), 3, True), ((1, 4), 3, True), ((2, 3), 3, True), ((2, 3), 2, False), ((2, 4), 1, False), ((5, 0), 3, False)):
            said = self.says(log(BOARD, PATH, number), number, no_touch=[cell])
            self.assertEqual(said, f'the route starts on a rune with a mark, or turns one: {cell[0]},{cell[1]}' if bad else None, (cell, number))
        shield = log(BOARD, PATH, 3, BOARD_ROW4='Heart,Wood+,Wood,Water,Fire,Dark')
        self.assertEqual(self.says(shield, 3), 'the route starts on a rune with a mark, or turns one: 1,4')

    def test_what_must_stay_and_what_must_clear(self):
        for kind in ('keep', 'every'):
            self.assertEqual(self.says(log(BOARD, PATH, 3), 3, **{kind: 'g'}), 'a turned rune was one that must stay or clear: Wood')
            self.assertEqual(self.says(log(BOARD, PATH, 3), 3, **{kind: 'fg'}), 'a turned rune was one that must stay or clear: Fire, Wood')
            self.assertIsNone(self.says(log(BOARD, PATH, 1), 1, **{kind: 'f'} if kind == 'keep' else {'every': ''}))
        # each Heart must clear, and the start rune is a Heart: three clear in the bottom row, and the start rune itself is left at 2,3
        self.assertEqual(self.says(log(BOARD, PATH, 3), 3, every='h'), 'a rune that must clear in the first batch stays: 2,3')
        whole = '0,4 1,4 2,4'
        self.assertIsNone(self.says(log(BOARD, whole, 2), 2, every='h'))
        self.assertIsNone(self.says(log(BOARD, whole, 0), 0, every='g'))   # without turned runes this look says nothing: the solver and the gate have their own

    def test_the_wished_runes_are_those_of_the_board_that_the_finger_leaves(self):
        """Review 173, H1: the second count of a wish (`most`) took the runes of the board of before, and the solver those of the board with the turned runes. So each right plan with both was stopped (`prefer_count`)."""
        wish = lambda number, said, types='h', **kw: plan_replay.prefers(log(BOARD, PATH, number, f'PREFER_RESULT={said} ok'), types, **kw)   # noqa: E731
        self.assertEqual([list(board.values()).count('h') for board in (cells(BOARD), plan_replay.moved(cells(BOARD), route(PATH), 3))], [1, 4])
        for first_only in (False, True):
            self.assertIsNone(wish(3, 'h 3 of 4 (first batch 3)', first_only=first_only))
            self.assertEqual(wish(3, 'h 3 of 1 (first batch 3)', first_only=first_only), '3 of 4 runes clear by the second count (3 in the first batch), 3 of 1 (3) in the plan')
        self.assertIsNone(wish(3, 'g 0 of 0 (first batch 0)', 'g'))   # the two Wood of the board turn away
        self.assertIsNone(wish(3, 'f,h 3 of 11 (first batch 3)', 'fh'))   # 8 Fire and 1 Heart lie there now; two Wood and one Fire turn into Hearts
        self.assertIsNone(wish(0, 'f,h 0 of 9 (first batch 0)', 'fh'))   # without turned runes a path only moves the runes: the number of before
        self.assertIsNotNone(wish(3, 'h 2 of 4 (first batch 2)'))
        options = ['--convert=start:3', '--prefer=h']
        spin_one.prefer_counted(options, log(BOARD, PATH, 3, 'PREFER_RESULT=h 3 of 4 (first batch 3) ok'))
        with self.assertRaisesRegex(turn.Stop, 'prefer_count: '):
            spin_one.prefer_counted(options, log(BOARD, PATH, 3, 'PREFER_RESULT=h 3 of 1 (first batch 3) ok'))

    def test_too_few_runes_on_the_board_is_no_proof_when_runes_turn(self):
        """Under the green grid a path that clears nothing is no path, and `too few` is a proof by the runes of the board. Two turned runes make three Hearts of the one on this board: then nobody has proven it."""
        keep = 'wflgd'
        for number, says in ((0, 'ABORT=keep-too-few '), (2, 'ABORT=keep nothing clears in this move')):
            with self.assertRaises(turn.Stop) as stop:
                spin_one.keep_counted(keep, [], log(BOARD, PATH, number, 'FIRST_WAVE_NO=' + ','.join(NAME[c] for c in keep)), only_first=True)
            self.assertIn(says, str(stop.exception))

    def test_the_stop_before_a_touch(self):
        wave = ['--convert=start:3', '--max-moves=40']
        turned_runes.counted(wave, log(BOARD, PATH, 3), [(5, 0)])
        turned_runes.counted(['--max-moves=40'], log(BOARD, PATH, 0), [])
        for options, text, cells_, keep, words in ((wave, log(BOARD, PATH, 2), [], '', 'counted with 2 runes'), (wave, log(BOARD, PATH, 3), [(1, 4)], '', 'turns one: 1,4'), (wave, log(BOARD, PATH, 3), [], 'g', 'must stay or clear: Wood'),
                                                   ([*wave, '--keep=wood'], log(BOARD, PATH, 3), [], '', 'must stay or clear: Wood'), ([*wave, '--clear-all=f,h'], log(BOARD, PATH, 3), [], '', 'must stay or clear: Fire'),
                                                   (['--max-moves=40'], log(BOARD, PATH, 3), [], '', 'the wave has 0')):
            with self.assertRaisesRegex(turn.Stop, 'turned_count: .*' + words):
                turned_runes.counted(options, text, cells_, keep)
        path = route(PATH)
        turned_runes.looked_at(wave, path, ['cell 5,0 Light: accepted by rule c (enhanced)', 'cell 1,4 Wood: not pixel-identical, accepted by rule a (tolerant match)', 'cell 2,4 Wood: accepted by rule d (race_badge)'])
        for rule in 'bce':
            with self.assertRaisesRegex(turn.Stop, 'turned_mark:2,4: '):
                turned_runes.looked_at(wave, path, [f'cell 2,4 Wood: accepted by rule {rule} (a mark)'])
        turned_runes.looked_at(['--convert=start:1'], path, ['cell 2,4 Wood: accepted by rule c (enhanced)'])   # the second move turns nothing any more
        for bad in (['--convert=wood:5'], ['--convert=start:0'], ['--convert=start:5', '--convert=start:6']):
            with self.assertRaises(ValueError):
                turned_runes.asked(bad)


class Cells(unittest.TestCase):
    def frame(self, **put):
        """A battle picture whose 30 cells are the saved plain runes, with a cell of PUT (`x3y1=picture`) in the place of some."""
        board = np.vstack([np.hstack([cell for _, cell in turn.atlas()[6 * y:6 * y + 6]]) for y in range(5)]).copy()
        for name, picture in put.items():
            x, y = int(name[1]), int(name[3])
            board[90 * y:90 * y + 90, 90 * x:90 * x + 90] = picture
        return turn.embed_board(board)

    def test_which_runes_a_turning_touch_may_enter(self):
        plain = turned_runes.plain(self.frame())
        self.assertEqual({cell: name for cell, name in plain.items()}, {(i % 6, i // 6): name for i, (name, _) in enumerate(turn.atlas()[:30])})
        self.assertEqual(turned_runes.still(self.frame()), [])
        self.assertEqual(turned_runes.still(self.frame(), special=[(4, 2), (0, 0)]), [(0, 0), (4, 2)])
        enhanced = dict(turn.enhanced_atlas())
        noise = np.random.default_rng(173).integers(0, 255, (90, 90, 3), np.uint8)
        marked = self.frame(x1y0=enhanced['Water'], x5y0=enhanced['Heart'], x2y3=turn.atlas()[-1][1], x3y4=turn.atlas()[-4][1], x0y2=noise)   # two enhanced runes, two with a Pandora skull, a rune that nobody knows
        self.assertEqual(turned_runes.still(marked), [(1, 0), (5, 0), (0, 2), (2, 3), (3, 4)])
        self.assertEqual(turned_runes.flag(turned_runes.still(marked)), ['--no-turn-cell=1,0+5,0+0,2+2,3+3,4'])
        self.assertEqual(turned_runes.flag([]), [])


class After(unittest.TestCase):
    def test_the_recorded_moves(self):
        """Six recorded moves with N 10 (work order 131). The board of the next picture never says another number. On two of them only the 10 gives it, so when the owner had set 9 or 11, the log names the 10."""
        said = {}
        for move in json.loads(FIXTURE.read_text(encoding='utf-8'))['moves']:
            if not move['after'] or move['expect'] != 'reproduced':
                continue
            rows = lambda some: cells('/'.join(''.join(token[0] for token in row.split()) for row in some))   # noqa: E731
            for number in (9, 10, 11):
                said[move['name'], number] = turned_runes.compare(rows(move['before']), route(move['path']), number, rows(move['after']))[1]
        self.assertEqual({name for name, number in said if number == 10 and said[name, 10].startswith('the board fits 10 turned runes, and not 9 or 11')}, {'preset-run/s2/c1', 'preset-run/s2/c3'})
        for (name, number), words in said.items():
            self.assertTrue('does NOT fit' not in words or number != 10 and words == f'the board does NOT fit {number} turned runes: it fits 10', (name, number, words))
        self.assertIn('does NOT fit', said['sun-play/a1', 11])
        for name in ('preset-run/s2/c1', 'preset-run/s2/c3'):
            for number in (9, 11):
                self.assertEqual(said[name, number], 'not decided: 10 turned runes give this board, when one new rune cleared on its way', name)
        for words in said.values():   # review 173, L1: the line says what the board fits. It is never a word about the rule: new runes clear by chance too
            self.assertRegex(words, r'^(the board (fits|does NOT fit) \d+ turned runes|not decided: )')
            self.assertNotRegex(words, r'\b(rule|held|hold)\b')

    def test_a_board_of_another_number_and_what_the_line_says(self):
        dice, told = random.Random(173), dict(right=0, wrong=0)
        path = route('2,1 1,1 1,2 2,2 3,2 3,3 2,3 1,3 1,4 2,4 3,4 4,4 4,3 5,3 5,2')
        for _ in range(60):
            before = {(x, y): dice.choice('wfgldh') for y in range(5) for x in range(6)}
            number, true = 5, dice.choice((4, 5, 5, 6))
            seen = plan_replay.moved(before, path, true)   # what a card does that turns TRUE runes. Then the game: a batch clears, the runes above fall, and new ones fall in, until nothing stands in a line
            while gone := plan_replay.in_line(seen):
                seen = plan_replay.fallen(seen, gone)
                seen.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in seen})
            result, said = turned_runes.compare(before, path, number, seen)
            here, stay, fell, board = result[true]
            self.assertTrue(fell is None or fell == 1 or here == stay, said)
            self.assertEqual([c for c in board if c not in './'].__len__(), stay)
            if said.startswith('the board fits 5 turned runes, and not 4 or 6'):
                self.assertEqual(true, number)   # (these 60 games have none of the few in which another number gives this line too)
                told['right'] += 1
            elif 'does NOT fit' in said:
                self.assertNotEqual(true, number)
                self.assertRegex(said, rf'^the board does NOT fit 5 turned runes: it fits .*\b{true}\b')
                told['wrong'] += 1
            else:
                self.assertRegex(said, '^not decided: ')
        self.assertGreater(min(told.values()), 8, told)
        text = turned_runes.line(result, said, {**seen, (5, 0): None})
        self.assertRegex(text, r'^the board .* \| read [wfgldh]{5}\?/\S+ \| 4 turned: \d+ of \d+ runes that stay are in place, \S+ \| 5 turned: .* \| 6 turned: ')
        self.assertEqual(turned_runes.compare(before, path[:3], 5, before)[1], 'not decided: the route has only 2 moves')
        self.assertIsNone(turned_runes.after_move(log(BOARD, PATH, 0), None))   # a move without turned runes: no line

    def test_a_green_grid_that_only_the_owner_named(self):
        """Issue #202: under the grid only the first batch clears. When the picture did not show the grid, the line played the later batches too, and a good move did not fit its own number."""
        dice, path, boards, fits, wrong = random.Random(202), '2,1 1,1 1,2 2,2 3,2 3,3 2,3 1,3 1,4 2,4', 0, 0, 0
        while boards < 12:
            rows = text_of({(x, y): dice.choice('wfgldh') for y in range(5) for x in range(6)})
            left = plan_replay.moved(cells(rows), route(path), 3)
            seen = plan_replay.fallen(left, plan_replay.in_line(left))   # the game under the grid: the first batch clears, and new runes fall in
            if not plan_replay.in_line(seen):
                continue   # without the grid a second batch would clear on the boards of this test
            boards += 1
            seen.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in seen})
            for shown, grid in ((None, True), ('the grid', False), (None, False)):
                with patch.object(spin_one, 'take_grid', lambda frame: (frame, shown)), patch.object(turned_runes, 'read', lambda frame: seen):   # noqa: B023  (called at once)
                    said = turned_runes.after_move(log(rows, path, 3), 'a picture', grid)
                good = re.search(r' \| 3 turned: (\d+) of \1 runes that stay are in place', said) and 'does NOT fit' not in said
                if shown or grid:
                    self.assertTrue(good, said)
                else:
                    wrong += not good
                fits += grid and said.startswith('the board fits 3 turned runes, and not 2 or 4')
        self.assertGreater(min(fits, wrong), 6)   # (WRONG: what the line said without the word of the owner)


class Cut(unittest.TestCase):
    """Issue #170: a move that the game ended early. No mark on the board says it."""
    # Recorded on 2026-12-27 on the free stage under 黏腐之軌: the board and the route of the plan, and the board at rest after the move.
    BOARD, SEEN = 'dwggdd/dwwlwf/hghlgh/wlgghh/ghlldd', 'dlhhfd/dwgldf/hhgdgh/wwlggh/gglgdd'
    PATH = '4,3 3,3 3,2 3,1 2,1 1,1 1,2 2,2 2,3 1,3 1,2 0,2 0,1 0,0 1,0 1,1 1,2 1,3 1,4 2,4 2,3 3,3 3,2 4,2 4,3 4,4 5,4'

    def test_the_recorded_move(self):
        said = turned_runes.cut_short(log(self.BOARD, self.PATH, 0), self.SEEN.split('/'))
        self.assertEqual(said, 'the board is not the one of the whole route (26 steps, 4 of 9 runes that stay are in place), it is the one of its first 9 to 11 steps (21 of 21): the move ended early. '
                               'Step 10 is the first one that entered a cell a second time: 黏腐之軌 ends a move there')
        unread = [row.replace('h', '?', 1) for row in self.SEEN.split('/')]   # runes that nobody read say nothing
        self.assertRegex(turned_runes.cut_short(log(self.BOARD, self.PATH, 0), unread), r'its first 9 to 11 steps \((1[2-9]|20) of \1\)')
        self.assertIsNone(turned_runes.cut_short(log(self.BOARD, self.PATH, 0), ['??????', '??????', *self.SEEN.split('/')[2:4], '??????']))   # too few runes for a word
        self.assertIsNone(turned_runes.cut_short(log(self.BOARD, self.PATH, 0), self.BOARD.split('/')))   # another reason: nothing moved
        self.assertIsNone(turned_runes.cut_short('no plan', self.SEEN.split('/')))

    def test_played_games(self):
        """A whole move never has the sentence; a move that ended early has it when enough runes stay, and the step at which it ended is among those that it names."""
        dice, path, told = random.Random(170), '2,1 1,1 1,2 2,2 3,2 3,3 2,3 1,3 1,4 2,4 3,4 4,4 4,3 5,3 5,2 4,2', 0
        for turn_ in range(120):
            before, grid = {(x, y): dice.choice('wfgldh') for y in range(5) for x in range(6)}, turn_ % 4 == 0
            steps = 15 if turn_ % 3 == 0 else dice.randrange(3, 14)
            seen = plan_replay.moved(before, route(path)[:steps + 1])
            while gone := plan_replay.in_line(seen):
                seen = plan_replay.fallen(seen, gone)
                seen.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in seen})
                if grid:
                    break
            said = turned_runes.cut_short(log(text_of(before), path, 0), text_of(seen).split('/'), grid)
            if steps == 15:
                self.assertIsNone(said)
            elif said:
                first, last = map(int, re.search(r'its first (\d+)(?: to (\d+))? steps', said).groups(default=re.search(r'its first (\d+)', said)[1]))
                self.assertTrue(first <= steps <= last, (steps, said))
                self.assertNotIn('second time', said)   # this route enters no cell two times
                told += 1
        self.assertGreater(told, 25)

    def test_under_the_green_grid(self):
        """Only the first batch clears there. Without that word the later batches are played too, and the board of a shorter route is not known again."""
        dice, path, boards, told = random.Random(171), '2,1 1,1 1,2 2,2 3,2 3,3 2,3 1,3 1,4 2,4 3,4 4,4 4,3 5,3 5,2 4,2', 0, 0
        while boards < 15:
            before = {(x, y): dice.choice('wfgldh') for y in range(5) for x in range(6)}
            left = plan_replay.moved(before, route(path)[:9])   # 8 of 15 steps
            seen = plan_replay.fallen(left, plan_replay.in_line(left))
            if not plan_replay.in_line(seen):
                continue   # (a second batch would clear without the grid)
            boards += 1
            seen.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in seen})
            with_grid, without = (turned_runes.cut_short(log(text_of(before), path, 0), text_of(seen).split('/'), grid) for grid in (True, False))
            told += with_grid is not None and without is None
        self.assertGreater(told, 7)


class OneTouch(unittest.TestCase):
    """Issue #170 (黏腐之軌): `--one-touch` from the operator, or a stage plan, to the solver. The searches: phone/test-one-touch-170.js."""
    def once(self, text):
        path = route(re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1])
        self.assertRegex(text, r'(?m)^\[TOS\] ONE_TOUCH=on ')
        self.assertRegex(text, rf'(?m)^\[TOS\] ONE_TOUCH_RESULT={len(path) - 1} moves, no cell two times ok$')
        self.assertEqual(len(set(path)), len(path), text)

    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def said(*args):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'once', *args, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        self.assertNotRegex(said('--one-touch', '--first-combos=4+'), 'Unsupported spin option|Invalid value|solved alone')
        self.assertIn('Unsupported spin option: --one-touch=yes', said('--one-touch=yes'))
        self.assertIn('A mechanic target is solved alone: remove --one-touch', said('--l-groups=1', '--one-touch'))
        self.assertIn('`--one-touch`', (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8'))

    def test_spin_one(self):
        import test_wo175_lock as lock   # (its recorded pair of two captures, on the fake phone, up to the touch-down)
        touches, said, text = lock.Send().spin(lock.frame('wood6-live'), more=['--one-touch'])
        self.assertTrue(touches, said)
        self.once(text)

    def test_turn_py_and_a_stage_plan(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        frame, ref = Cells().frame(), tmp / 'ref.png'
        cv2.imwrite(str(ref), frame)
        typed = turn.options([str(tmp), '--wave-ref', str(ref), '--one-touch', '--first-combos=3+']).flags
        self.assertEqual(typed, ['--first-combos=3+', '--one-touch=yes'])
        plan, file = json.loads((turn.stage_plan.PLANS / 'momoyama.json').read_bytes()), tmp / 'plan.json'
        wave = next(w for w in plan['waves'] if w['mode'] == 'ordinary')
        for value in ('yes', 'no'):
            wave['solver']['one-touch'] = value
            file.write_text(json.dumps(plan), encoding='utf-8')
            if value == 'yes':
                self.assertIn('--one-touch=yes', turn.options([str(tmp), '--plan', str(file), '--wave', str(wave['wave']), '--wave-ref', str(ref)]).flags)
            else:
                self.assertRaises(ValueError, turn.stage_plan.load, file)
        for name, flags in (('once', typed), ('plain', typed[:1])):
            path, _ = turn.dry(frame, turn.solver_flags(flags, 57, 57, False, {}) + ['--search-ms=0', '--search-states=60000'], 60, tmp / name)
            if name == 'once':
                self.once((tmp / name).read_text(encoding='utf-8'))
            else:
                self.assertLess(len(set(path)), len(path))   # an ordinary route enters a cell again: the game would cut it there


class Places(unittest.TestCase):
    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)

        def said(*args):
            done = subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'turned', *args, '--dry'], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TOS_SERIAL='none'), timeout=60)
            return done.stdout + done.stderr
        for bad in ('--convert=start:0', '--convert=start:100', '--convert=wood:5', '--convert=start', '--convert=start:5,turn'):
            self.assertIn('Invalid value for --convert', said(bad), bad)
        self.assertNotRegex(said('--convert=start:5'), 'Unsupported spin option|Invalid value|solved alone')
        self.assertIn('--convert=start:', (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8'))
        self.assertIn('A mechanic target is solved alone: remove --convert', said('--l-groups=1', '--convert=start:5'))

    def test_the_replay_of_a_session_and_the_fake_phone(self):
        text = log(BOARD, PATH, 3, 'CONVERT_RESULT=start:3 Heart from 0,4: 3 of 3 moves turn a rune ok')
        facts = replay_session.plan_facts(text)
        self.assertEqual(facts['turns'], 3)
        self.assertEqual(replay_session.simulate_first_batch(facts), (1, {(0, 4), (1, 4), (2, 4)}))
        self.assertEqual(replay_session.simulate_first_batch(dict(facts, turns=0)), (0, set()))
        self.assertEqual([b for b in replay_session.constraints(['--convert=start:3'], facts) if 'convert' in b], [])
        self.assertTrue(any('--convert=start:4 but the plan turns 3' in b for b in replay_session.constraints(['--convert=start:4'], facts)))
        self.assertTrue(any('--convert=None but the plan turns 3' in b for b in replay_session.constraints([], facts)))
        rows = [[NAME[c] for c in row] for row in BOARD.split('/')]
        grid, found = fake_session.first_batch(rows, route(PATH), turns=3)
        self.assertEqual((grid[4][:3], found[0]), (['h', 'h', 'h'], 1))

    def test_the_board_that_the_finger_leaves_in_the_aids_for_a_recording(self):
        """Review 173, L2: `drag.py --route-timing --observed-board` and the score of a release picture played the route without the turned runes, so a right move was a wrong one there."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        plan, rows, path = tmp / 'plan.log', tmp / 'rows.txt', route(PATH)
        for number in (0, 1, 2, 3, 9):
            with self.subTest(number):
                plan.write_text(log(BOARD, PATH, number), encoding='utf-8')
                after = slow(BOARD, path, number)
                self.assertEqual('/'.join(drag.release_rows(plan.read_text(encoding='utf-8'), path)), after)
                for seen, code in ((after, 0), (slow(BOARD, path, 0 if number else 2), 2)):
                    rows.write_text(seen.replace('/', '\n') + '\n', encoding='utf-8')
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(drag.main(['--route-timing', plan, '--observed-board', rows]), code)
        # three pictures of the release, each cell in the mean colour of the saved rune that lies there: 30 of 30 with the turned runes, and fewer without them
        frame = Cells().frame()
        board, before = drag.board(frame), text_of({(i % 6, i // 6): turn.LETTER[name] for i, (name, _) in enumerate(turn.atlas()[:30])})
        colour = {c: np.median([board[90 * y + 30:90 * y + 60, 90 * x + 30:90 * x + 60].reshape(-1, 3).mean(axis=0) for (x, y), one in cells(before).items() if one == c], axis=0) for c in set(before) - {'/'}}
        long = '0,4 1,4 2,4 2,3 3,3 3,2 4,2'
        picture = np.zeros((387, 1080, 3), np.uint8)
        for (x, y), c in cells(slow(before, route(long), 4)).items():
            for k in range(3):
                picture[67 + 60 * y:127 + 60 * y, 360 * k + 60 * x:360 * k + 60 * x + 60] = colour[c]
        cv2.imwrite(str(tmp / 'rel.png'), picture)
        score = lambda facts: replay_session.release_score(tmp / 'rel.png', frame, facts, facts['path'])[:2]   # noqa: E731
        facts = replay_session.plan_facts(log(before, long, 4))
        self.assertEqual(score(facts), (30, 30))
        self.assertLess(score(dict(facts, turns=0))[0], 30)

    def test_what_the_review_tools_take_from_such_a_plan(self):
        """Point 6 of the order: the log of a plan is no label for a picture (shadow_board.independent_detected). Its first board is the one of the planning picture. Its second one has the turned runes, and the tools that
        compare it with a later picture (feedback.outcome, session_look) count with them and label nothing."""
        root = HERE.parents[3]
        sys.path.insert(0, str(root / 'phone' / 'tools'))
        self.addCleanup(sys.path.remove, str(root / 'phone' / 'tools'))
        import feedback
        import session_look
        import shadow_board
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / 'board.txt').write_text('\n'.join(' '.join(row) for row in BOARD.split('/')) + '\n', encoding='ascii')
        solved = subprocess.run(['node', str(root / 'phone' / 'autospin.js'), '--board', str(tmp / 'board.txt'), '--dry', '--convert=start:5', '--search-states=20000', '--workers=1'], capture_output=True, encoding='utf-8',
                                timeout=60).stdout
        path, flat = route(re.search(r'^\[TOS\] PATH=(.*)$', solved, re.M)[1]), lambda board: [NAME[board[x, y]].lower() for y in range(5) for x in range(6)]
        turned = plan_replay.moved(cells(BOARD), path, 5)
        self.assertNotEqual(turned, plan_replay.moved(cells(BOARD), path))
        with self.assertRaisesRegex(ValueError, 'not an independent recognizer reading'):
            shadow_board.independent_detected(solved)
        self.assertEqual([base for _, base, _ in shadow_board.detected(solved.split('[TOS] SOLVE ')[0])], flat(cells(BOARD)))
        found = feedback.outcome(solved, [], flat(turned))
        self.assertEqual((found['flags'], found['post_base_differences']), (['combo-unreadable', 'post-layout-review'], []))   # the board at the release is the one with the turned runes
        self.assertEqual(session_look.release_board(log(BOARD, PATH, 3))[4], ['Heart', 'Heart', 'Heart', 'Water', 'Fire', 'Dark'])

    def test_an_outline_beside_it_is_refused(self):
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        self.assertIn("raise turn.Stop('turned_with_outline: ", source)   # (a board with an outline that the team ignores: no evidence for a second special thing on it)
        order = [source.index(word) for word in ('unturned = turned_runes.still(', 'turned_runes.counted(options, plan', 'turned_runes.looked_at(options, path, accepted)', 'code = drag.execute_plan(')]
        self.assertEqual(order, sorted(order))   # each look stands before the touch
        self.assertTrue(callable(drag.execute_plan) and callable(spin_one.run))


if __name__ == '__main__':
    unittest.main()
