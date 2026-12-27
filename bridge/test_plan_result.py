"""Work order 172, issue #165: what a plan clears, by batch and rune type (`clears` of a plan answer), and the square of the line that shows it. The expected groups are written by hand, or counted here by a
second, slow count that uses no code of plan_replay.py; the plans of the class Service are real ones (the planner, the gate and the pictures of test_bridge.py). No recording, no device.
Issue #166, the switch "no Go" of the app (class NoGo): which lines of `warnings` only inform (`infos`), and what an earlier plan said that nobody has read (`unread`)."""
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (first: it sets the import path of the tools)
import board_pane  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import first_live  # noqa: E402
import phone_texts  # noqa: E402
import plan_replay  # noqa: E402
import plan_result  # noqa: E402
import spin_one  # noqa: E402

UI = HERE.parent / 'android' / 'app' / 'src' / 'main' / 'kotlin' / 'dev' / 'autospinner' / 'client' / 'ui'
NAME = {letter: name for name, letter in plan_replay.LETTER.items()}

# The board after the drag. Batch 1: the four Wood of the lowest row and the three Fire of column 4. Columns 0 to 3 then fall by one row and column 4 by three: the Dark of 2,3 and 3,3 and the one of 4,1 come into one line.
# With 2消 for Heart in the later batches: after batch 1 the pairs of Heart at 1,2 2,2 and at 3,3 4,3 stand side by side (two groups), and nothing is left that clears.
AFTER = ('wlwlhw',
         'lhhwdh',
         'hwlhfw',
         'wlddfl',
         'ggggfl')
PATH = [(5, 0), (4, 0)]   # one step: before it the two runes had each other's place


def text(two='', when='all', combos=None, first=None):
    """The lines of a solver log for this path. COMBOS, FIRST: other numbers than the true ones."""
    board = {(x, y): letter for y, row in enumerate(AFTER) for x, letter in enumerate(row)}
    batches = plan_replay.batches(board, two, when=when)
    rows = lambda name, cells: [f'[TOS] {name}{y}=' + ','.join(NAME[cells[x, y]] for x in range(6)) for y in range(5)]   # noqa: E731
    lines = rows('BOARD_ROW', plan_replay.moved(board, PATH[::-1])) + rows('BOARD_AFTER_ROW', board)
    lines += ([f'[TOS] TWO_MATCH={",".join(NAME[c] for c in two)} (x)'] + ([] if when == 'all' else [f'[TOS] TWO_MATCH_WHEN={when}'])) if two else []
    lines += [f'[TOS] SOLVE ms=1 first={first or batches[0].combos} combos={combos or sum(b.combos for b in batches)}', '[TOS] PATH=' + ' '.join(f'{x},{y}' for x, y in PATH)]
    return '\n'.join(lines + ['[TOS] FIRST_WAVE_CLEARED=' + ' '.join(f'{x},{y}' for x, y in sorted(batches[0].cells))]) + '\n'


def said(answer):
    """The line of the owner: `木4 火3 | 暗3 心2+5`."""
    signs = dict(zip('wfgldh', '水火木光暗心'))
    return ' | '.join(' '.join(signs[one['base']] + '+'.join(map(str, one['groups'])) for one in answer[part]) or '-' for part in ('first', 'later'))


def slow(board, path, two='', first_only=False, turns=0):
    """[[(letter, runes), ...] of each batch], counted here and not by plan_replay.py. BOARD: five texts; TWO: the letters that clear in twos; TURNS: so many runes that the finger enters turn (work order 173)."""
    grid = [list(row) for row in board]
    start = grid[path[0][1]][path[0][0]]
    for step, ((x, y), (u, v)) in enumerate(zip(path, path[1:])):
        if step < turns:
            grid[v][u] = start
        grid[y][x], grid[v][u] = grid[v][u], grid[y][x]
    out = []
    while True:
        hit = set()
        for y in range(5):
            for x in range(6):
                for dx, dy in ((1, 0), (0, 1)):
                    n = 0
                    while x + n * dx < 6 and y + n * dy < 5 and grid[y][x] and grid[y + n * dy][x + n * dx] == grid[y][x]:
                        n += 1
                    if n >= (2 if grid[y][x] and grid[y][x] in two else 3):
                        hit |= {(x + i * dx, y + i * dy) for i in range(n)}
        if not hit or first_only and out:
            return out
        mark = {cell: n for n, cell in enumerate(sorted(hit))}   # each cell has a number; touching cells of one colour take the lowest one until nothing changes
        while True:
            new = {(x, y): min([mark[x, y]] + [mark[c] for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if c in mark and grid[c[1]][c[0]] == grid[y][x]]) for x, y in mark}
            if new == mark:
                break
            mark = new
        out.append([(grid[y][x], list(mark.values()).count(n)) for (x, y), n in mark.items() if n == sorted(hit).index((x, y))])
        for x in range(6):
            stay = [grid[y][x] for y in range(5) if (x, y) not in hit and grid[y][x]]
            for y in range(5):
                grid[y][x] = ([None] * (5 - len(stay)) + stay)[y]


class Groups(unittest.TestCase):
    def field(self, *args, **more):
        self.log = []
        return plan_result.field(*args, **{'first_only': False, 'log': self.log.append, **more})

    def test_by_batch_and_rune_type(self):
        answer = self.field(text())['clears']
        self.assertEqual(answer, dict(first=[dict(base='g', groups=[4]), dict(base='f', groups=[3])], later=[dict(base='d', groups=[3])]))
        self.assertEqual((said(answer), self.log), ('木4 火3 | 暗3', []))

    def test_runes_that_clear_in_twos(self):
        self.assertEqual(said(self.field(text('h', 'later'))['clears']), '木4 火3 | 暗3 心2+2')   # two groups of one type
        self.assertTrue(said(self.field(text('h', 'first'))['clears']).startswith('木4 火3 心2 | '))   # the pair 1,1 2,1 stands there before anything falls

    def test_the_order(self):
        """The batches in their order; in one batch the largest group first, then the order of the panel. A type has one place: the one of its first group."""
        batches = [[('f', 3), ('h', 3), ('w', 3), ('h', 5)], [('d', 3), ('h', 2)], [('w', 6), ('h', 5), ('d', 4)]]
        self.assertEqual(said(plan_result.clears(batches)), '心5+3 水3 火3 | 暗3+4 心2+5 水6')
        self.assertEqual(plan_result.clears([]), dict(first=[], later=[]))
        self.assertEqual(plan_result.ORDER, ''.join(letter for letter, _ in tb.options.COLOURS))

    def test_only_the_first_batch_under_the_green_grid(self):
        self.assertEqual(said(self.field(text(), first_only=True)['clears']), '木4 火3 | -')

    def test_a_count_that_differs_or_a_fault_gives_no_line_and_no_loss_of_the_plan(self):
        for log, why in ((text(combos=4), 'all batches: 3 combos by the second count, 4 in the plan'), (text(first=1), 'the first batch: 2 combos by the second count, 1 in the plan'),
                         (text().replace('BOARD_AFTER_ROW4=Wood', 'BOARD_AFTER_ROW4=Fire'), 'the path leaves another board'), (text().replace('=Water,Light,Water', '=Water!,Light,Water'), 'runes that the second count does not know'),
                         ('', 'the plan log is not complete')):
            self.assertEqual(self.field(log), {}, why)
            self.assertEqual(len(self.log), 1)
            self.assertIn(why, self.log[0])
        with patch.object(plan_replay, 'groups', side_effect=KeyError('x')):
            self.assertEqual((self.field(text()), self.log), ({}, ["no line about what the plan clears: KeyError: 'x'"]))

    def test_the_groups_are_those_that_the_check_counts(self):
        board = {(x, y): letter for y, row in enumerate(AFTER) for x, letter in enumerate(row)}
        for two, when in (('', 'all'), ('h', 'all'), ('h', 'first'), ('h', 'later'), ('wl', 'all')):
            problem, found = plan_replay.groups(text(two, when))
            self.assertIsNone(problem)
            self.assertEqual([(len(groups), sum(n for _, n in groups)) for groups in found], [(b.combos, len(b.cells)) for b in plan_replay.batches(board, two, when=when)])
            if when == 'all':
                self.assertEqual([sorted(groups) for groups in found], [sorted(groups) for groups in slow(AFTER, [(5, 0), (5, 0)], two)])


class Service(tb.Http):
    def shot(self):
        return tb.raw(tb.filled(80))

    def counted(self, plan, two='', first_only=False, turns=0):
        """The answer against the slow count on the board and the route that the app gets."""
        want = slow(plan['board'], [tuple(map(int, c.split(','))) for c in plan['path']], two, first_only, turns)
        for part, batches in (('first', want[:1]), ('later', want[1:])):
            self.assertEqual(sorted((one['base'], n) for one in plan['clears'][part] for n in one['groups']), sorted(group for batch in batches for group in batch), plan)
        self.assertEqual(sum(len(one['groups']) for one in plan['clears']['first']), plan['first_batch']['combos'], plan)

    def test_real_plans(self):
        for flags, two in (({}, ''), ({'--2-match': 'h'}, 'h'), ({'--keep': 'l'}, ''), ({'--clear-all': 'w,d,most'}, '')):
            with self.subTest(flags):
                self.app.start()
                self.assertEqual(self.app.rules(flags)['flags'], flags)
                plan = self.app.plan(self.shot())
                self.counted(plan, two)
                self.assertEqual(sum(len(one['groups']) for part in plan['clears'].values() for one in part), plan['combos'], plan)
                if '--keep' in flags:
                    self.assertNotIn('l', [one['base'] for part in plan['clears'].values() for one in part])
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # the answer has one field more, and nothing else changes
        self.auto()
        self.counted(self.app.plan(self.shot()))   # in auto-wave too: the app shows the line while the finger moves

    def test_runes_that_turn(self):
        """Orders 172 and 173 together: the line has the groups of the board that the finger LEAVES, after its first runes turned."""
        for flags, two, turns in (({'--convert': 'start:5'}, '', 5), ({'--convert': 'start:12', '--2-match': 'h'}, 'h', 12)):
            with self.subTest(flags):
                self.app.start(flags=flags)
                plan = self.app.plan(self.shot())
                self.counted(plan, two, turns=turns)
                self.assertEqual(sum(len(one['groups']) for part in plan['clears'].values() for one in part), plan['combos'], plan)
                with self.assertRaises(AssertionError):   # without the turn it is another count, so this test sees the turn
                    self.counted(plan, two)

    def test_the_green_grid(self):
        shown = drag.raw_frame(self.shot())
        for picture, flags in ((spin_one.grid_board.lay(shown, 0.1), {}), (shown, {'--overlay': 'grid'})):   # the PC sees the grid; or only the user says that it is there
            with self.subTest(flags):
                self.app.start()
                self.app.rules(flags)
                shot = lambda: tb.raw(picture)   # noqa: E731, B023
                plan = self.app.plan(shot())
                plan = self.app.plan(*(shot() for _ in range(plan['need']['frames']))) if 'need' in plan else plan
                self.counted(plan, first_only=True)
                self.assertEqual(plan['clears']['later'], [])

    def test_a_plan_that_nobody_can_count_again(self):
        self.app.start()
        with patch.object(plan_replay, 'groups', return_value=('all batches: 6 combos by the second count, 7 in the plan', None)):
            plan = self.app.plan(self.shot())
        self.assertNotIn('clears', plan)
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        self.assertIn('no line about what the plan clears: all batches: 6 combos', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))


class NoGo(tb.Http):
    FULL, OFF = phone_texts.STILL_FULL, dict(enemy_read=False)   # maybe a new enemy; OFF: no question about the icon

    def shot(self, percent=80, board=None):
        return tb.raw(tb.filled(percent), board)

    def said(self, plan):
        """(`warnings`, `infos`, `unread`) of the answer PLAN; None: the field is not there."""
        self.assertIn('plan', plan, plan)
        return plan['warnings'], plan.get('infos'), plan.get('unread')

    def test_each_line_that_the_service_says(self):
        """The verdict of each line of today. What nobody has put into the list needs the eye of the user, also a line that is not written yet."""
        runes = ['\u6c34\u706b 10/11', '\u706b stays 93%']
        turn = lambda *words: [phone_texts.TURN[word] for word in words]   # noqa: E731  (behind a `+`: the word of 轉化, work order 173)
        informs = [spin_one.FIRST_BATCH_LINE, *turn('over', 'back', '+over', '+back', 'over+over', 'over+back', 'back+over', 'back+back'), *runes]
        needs = ['rules to check (total 5+): the enemy may have changed', 'rules to check (2\u6d88: \u6c34): another battle has begun: check 2\u6d88', *turn('kept', '+kept', 'kept+kept', 'kept+over', 'back+kept'), *(first_live.warning([kind]) for kind in first_live.HELD),
                 spin_one.TWOS_LATER_LINE, spin_one.GRID_UNSEEN_LINE, 'Your runes: 3,1 Heart.', 'wave no: the same bars and the same picture; HP bar unknown: an enemy HP bar was full before and after the move',
                 'the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags', 'after the last move: the team HP is below 35 percent', self.FULL,
                 'A line of a later order.', spin_one.FIRST_BATCH_LINE + ' ', '\u706b stays 92%', '']
        self.assertEqual(plan_result.infos(needs + informs, runes), informs)
        self.assertEqual(plan_result.infos(informs, []), informs[:-2])   # the lines about rune types: only those that THIS plan made
        self.assertEqual(plan_result.infos([], runes), [])

    def test_real_plans(self):
        self.app.start(**self.OFF)
        self.assertEqual(self.said(self.app.plan(self.shot())), ([], [], None))
        for flags, count in (({'--clear-all': 'w,f,most'}, 1), ({'--clear-all': 'w,f,most', '--keep': 'l'}, 2)):
            self.app.rules(flags)
            warnings, infos, unread = self.said(self.app.plan(self.shot()))
            self.assertEqual((len(warnings), infos, unread), (count, warnings, None))   # his own wish and his own chance
        self.app.rules({'--2-match': 'h'})
        warnings, infos, _ = self.said(self.app.plan(self.shot()))
        self.assertEqual((len(warnings), 'first live use (two_match)' in warnings[0], infos), (1, True, []))
        self.app.start()   # with Enemy read ON the PC asks about the icon
        warnings, infos, _ = self.said(self.app.plan(self.shot()))
        self.assertEqual((['the enemy icon reads' in line for line in warnings], infos), ([True], []))
        shown = spin_one.grid_board.lay(drag.raw_frame(self.shot()), 0.1)
        for flags, caution in (({}, None), ({'--2-match': 'h'}, 'first live use (two_match)')):   # the line of the grid informs (work order 174: the grid has its live proof), and a first live use beside it does not
            self.app.start(flags=flags, **self.OFF)
            plan = self.app.plan(tb.raw(shown))
            plan = self.app.plan(*(tb.raw(shown) for _ in range(plan['need']['frames']))) if 'need' in plan else plan
            warnings, infos, _ = self.said(plan)
            self.assertEqual(([caution in line for line in warnings if line not in infos], infos), ([True] if caution else [], [spin_one.FIRST_BATCH_LINE]), warnings)

    def moved(self, before=100, after=100):
        """A session without a rule, and one judged move from a bar at BEFORE to a bar at AFTER."""
        self.app.start(**self.OFF)
        self.judged(self.go(self.shot(before), self.shot(before)), self.shot(after, tb.other_board()))

    def next(self, percent=100, **more):
        """A preview plan on a new picture of the board after that move."""
        return self.app.plan(self.shot(percent, tb.other_board()), **more)

    def test_a_line_that_nobody_has_read_comes_again(self):
        """The line about the full HP bar comes one time, with the first plan after the move. The user can cut that answer with Stop. Then each later plan has it in `unread`, until his Go for a plan that had it."""
        self.moved()
        self.assertEqual(self.said(self.next()), ([self.FULL], [], None))
        self.assertEqual(self.app.plan(frame='f999')['refused']['code'], 'frame_gone')   # a refused plan answers nothing
        for _ in range(2):
            plan = self.next()
            self.assertEqual(self.said(plan), ([], [], [self.FULL]))
        again = self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])   # Re-plan: another path, and the same enemy
        self.assertEqual(self.said(again), ([], [], [self.FULL]))
        self.app.post('ticket', dict(plan=again['plan']))   # Go
        self.assertEqual(self.said(self.next()), ([], [], None))
        self.moved()
        self.next()
        self.app.post('session/wave', dict(step='same'))   # `the same enemy` is no word about this line, as for the first plan
        self.assertEqual(self.said(self.next()), ([], [], [self.FULL]))
        self.assertEqual(self.said(self.next(60)), ([], [], None))   # each bar is surely lower: the line is not true any more
        self.moved()
        self.next()
        self.app.post('session/wave', dict(step='next'))
        self.assertEqual(self.said(self.next()), ([], [], None))
        self.moved()
        self.next()
        self.app.start(**self.OFF)
        self.assertEqual(self.said(self.next()), ([], [], None))

    def test_the_line_about_a_bar_that_was_full(self):
        """Issue #137 beside this switch: he played by hand after that move, so the bar is lower on the next picture, and the line has its own words. It needs his eye as the other one does, and it comes again until his Go:
        a new enemy can stand there too."""
        was = phone_texts.WAS_FULL
        self.moved()
        self.assertEqual(self.said(self.next(60)), ([was], [], None))
        plan = self.next(60, nobody_looks=True)   # nobody has read that answer: one tap on Plan does not play
        self.assertEqual((self.said(plan), self.session.plan['looks']), (([], [], [was]), True))
        self.app.post('ticket', dict(plan=plan['plan']))   # Go
        self.assertEqual(self.said(self.next(60)), ([], [], None))

    def test_the_text_of_the_screen_after_the_last_move(self):
        """The reading of the text runs beside the next plan, and its word comes one time too."""
        type(self).screen = dict(hp=(300, 1000))
        self.moved(80, 60)
        warnings, infos, unread = self.said(self.next(60))
        self.assertEqual((len(warnings), 'after the last move: the team HP is below 35 percent' in warnings[0], infos, unread), (1, True, [], None))
        type(self).screen = {}
        plan = self.next(60)
        self.assertEqual(self.said(plan), ([], [], warnings))
        self.judged(self.go(self.shot(60, tb.other_board()), self.shot(60, tb.other_board())), self.shot(50, tb.other_board(2)))   # he played (its plan had the line too): it is about an older move now
        self.assertEqual(self.said(self.app.plan(self.shot(50, tb.other_board(2)))), ([], [], None))

    def test_another_enemy(self):
        """Enemy read OFF and no rule: auto-wave asks `another enemy?`, and preview says nothing, because the user sees the path and taps Go. For an app without Go the line is in `unread`, one time for each other enemy."""
        line = [phone_texts.OTHER_ENEMY]
        new = lambda art=200, board=1: tb.raw(tb.filled(100, art=art), tb.other_board(board))   # noqa: E731
        self.moved(80, 60)
        self.assertEqual(self.said(self.next(60)), ([], [], None))   # the same enemy
        self.assertEqual(self.said(self.app.plan(new())), ([], [], line))   # the last move was played by hand, and nobody made the wave step
        self.assertEqual(self.said(self.app.plan(new())), ([], [], line))   # nobody has read that answer
        plan = self.app.plan(new())
        self.assertTrue(self.app.confirm(plan['plan'], new)['go'])   # he looked, and he tapped Go: nothing is refused, as before
        self.judged(plan['plan'], tb.raw(tb.filled(70, art=200), tb.other_board(2)))
        self.assertEqual(self.said(self.app.plan(tb.raw(tb.filled(70, art=200), tb.other_board(2)))), ([], [], None))   # that enemy is not told again
        self.assertEqual(self.said(self.app.plan(new(120, 3))), ([], [], line))   # and a third one is
        self.app.post('session/wave', dict(step='next'))
        self.assertEqual(self.said(self.app.plan(new(120, 3))), ([], [], None))   # the answer: it is the enemy of the new wave
        self.assertEqual(self.said(self.app.plan(new(200, 3))), ([], [], line))
        self.assertEqual(self.said(self.app.plan(new(120, 3))), ([], [], None))   # the enemy of the wave stands there after all
        for flags in ({}, {'--total-combos': '5+'}):   # Strategy, Use: for the enemy that stands there now, also with a rule about him
            self.assertEqual(self.said(self.app.plan(new(200, 3))), ([], [], line))
            self.app.rules(flags)
            self.assertEqual(self.said(self.app.plan(new(200, 3))), ([], [], None))
            self.app.post('session/wave', dict(step='next'))
            self.assertEqual(self.said(self.app.plan(new(120, 3))), ([], [], None))

    def test_the_same_other_enemy_is_told_one_time(self):
        """Issue #174, B-L1: his picture changes a little from one picture to the next (here the art moves on). Each one is compared with the newest one before it, also after a move on him, so the line does not come
        again for him; compared with the first one it did."""
        line, new = [phone_texts.OTHER_ENEMY], lambda art, percent=100, board=1: tb.raw(tb.filled(percent, art=art), tb.other_board(board))
        same = lambda one, two: core.wave_look.another_enemy(*(core.drag.raw_frame(new(art)) for art in (one, two)))[0]   # noqa: E731
        self.assertEqual([same(*two) for two in ((200, 184), (184, 168), (168, 152), (200, 168), (152, 120))], [False, False, False, True, True])
        for played in (False, True):
            with self.subTest(played=played):
                self.moved(80, 60)
                self.assertEqual(self.said(self.next(60)), ([], [], None))
                plan = self.app.plan(new(200))
                self.assertEqual(self.said(plan), ([], [], line))
                self.assertTrue(self.app.confirm(plan['plan'], lambda: new(200))['go'])   # his Go: he has read it
                if played:
                    self.assertEqual(self.judged(plan['plan'], new(184, 70, 2))['wave'], 'same')
                else:
                    self.app.result(plan['plan'], None, touch='not_sent')
                    self.assertEqual(self.said(self.app.plan(new(184, 70, 2))), ([], [], None))
                for art in (168, 152):
                    self.assertEqual(self.said(self.app.plan(new(art, 70, 2))), ([], [], None), art)
                self.assertEqual(self.said(self.app.plan(new(120, 100, 3))), ([], [], line))   # and a third one is told
        # Issue #195, L5: also a third one whose picture is not clear beside the second one. Nobody knows if it is the same, so he is told
        third = tb.filled(100, art=200)
        third[150:212] = 90   # 3 of the 14 rows of the enemy picture: a share between the two limits
        self.assertEqual([core.wave_look.another_enemy(core.drag.raw_frame(one), third)[0] for one in (new(45, 60), new(200))], [True, None])
        self.moved(80, 60)
        self.next(60)
        plan = self.app.plan(new(200))
        self.assertTrue(self.app.confirm(plan['plan'], lambda: new(200))['go'])
        self.app.result(plan['plan'], None, touch='not_sent')
        self.assertEqual(self.said(self.app.plan(new(200, board=2))), ([], [], None))
        self.assertEqual(self.said(self.app.plan(tb.raw(third, tb.other_board(3)))), ([], [], line))

    def test_in_auto_wave_nothing_changes(self):
        type(self).screen = dict(hp=(300, 1000))
        self.moved(80, 60)
        self.assertEqual(len(self.next(60)['warnings']), 1)   # nobody has read it, and then he starts auto-wave
        type(self).screen = {}
        self.app.post('session/wave', dict(step='same', mode='auto-wave'))
        plan = self.next(60)
        self.assertEqual((self.said(plan), plan['auto']['may_continue']), (([], None, None), True))
        self.assertTrue(self.app.confirm(plan['plan'], lambda: self.shot(60, tb.other_board()))['go'])
        self.judged(plan['plan'], self.shot(50, tb.other_board(2)))
        self.app.post('session/wave', dict(step='same', mode='preview'))
        self.assertEqual(self.said(self.app.plan(self.shot(50, tb.other_board(2)))), ([], [], None))   # auto-wave has played since then: the line is about an older move


class NobodyLooks(tb.Http):
    """H1 of the joined version (p17): with the switch "no Go" ONE tap on Plan plans and plays, and nobody sees the path before its move. The app says so (`nobody_looks` in `plan` and in `confirm`), and such a move is as
    strict as a move of auto-wave. Beside each case stands the same scene without the field (Go, the switch OFF, the installed app): nothing changes there, because he looked."""
    OFF, RULE = dict(enemy_read=False), {'--total-combos': '5+'}
    WAVES = (RULE, False), ({}, True)   # a rule about the enemy; and no rule, with Enemy read ON after `No rule`: the two kinds in which nothing compared the enemy (order 172 compares him in the third one: OFF, no rule)

    @staticmethod
    def old(percent=80, board=None):
        return tb.raw(tb.filled(percent), board)

    @staticmethod
    def new(percent=100, board=None):
        """Another enemy (another picture, a full bar) above the same board."""
        return tb.raw(tb.filled(percent, art=200), board)

    @staticmethod
    def none():
        """No enemy HP bar: the pause between two waves, or an effect."""
        return tb.frame(bars=None)

    def wave(self, flags, reads):
        """A session whose wave has FLAGS. READS: Enemy read is ON, and he has said that the icon has no rule."""
        self.app.start(flags=flags, **({} if reads else self.OFF))
        if reads:
            self.app.post('session/wave', dict(step='same', icon_read='unknown'))

    def alone(self, picture, later=None):
        """The plan of one tap on Plan at rest with the switch on: PICTURE, and LATER when the service asks for more of them."""
        plan = self.app.plan(picture(), nobody_looks=True)
        self.needs = plan.get('need', {}).get('code')
        return self.app.plan(*((later or picture)() for _ in range(plan['need']['frames'])), nobody_looks=True) if self.needs else plan

    def waits(self, plan, line, live):
        """PLAN has LINE for the eye of the user, no move without a look comes of it, and his Go plays it as before."""
        self.assertIn(line, plan.get('unread', []), plan)
        self.assertNotIn(line, plan['infos'])
        refused = self.app.confirm(plan['plan'], live, nobody_looks=True)
        self.assertEqual((refused['go'], refused['refused']['code'], refused['refused']['phone']), (False, 'look_first', phone_texts.LATER['look_first']), refused)
        self.assertIsNone(self.session.move)
        self.assertTrue(self.app.confirm(plan['plan'], live)['go'])

    def clean(self, plan):
        self.assertEqual((plan.get('unread'), plan.get('first_live_kind'), plan['rules_now']['open'], [line for line in plan['warnings'] if line not in plan['infos']]), (None, None, False, []), plan)

    def test_no_enemy_bar_on_the_planning_picture(self):
        """The first way of p17: the plan had no line at all, so the app played on the new enemy."""
        for flags, reads in self.WAVES:
            with self.subTest(flags, reads=reads):
                self.wave(flags, reads)
                self.clean(self.app.plan(self.old()))
                plan = self.alone(self.none)
                self.assertEqual(self.needs, 'bar_hidden')   # as auto-wave: first some more pictures
                self.waits(plan, phone_texts.NO_BAR, self.none)
                self.wave(flags, reads)
                self.app.plan(self.old())
                self.clean(self.app.plan(self.none()))   # without the field: the answer of before
        self.wave(self.RULE, False)
        self.app.plan(self.old())
        plan = self.alone(self.none, self.old)   # the bar is there again on the next pictures
        self.clean(plan)
        self.assertTrue(self.app.confirm(plan['plan'], self.old, nobody_looks=True)['go'])
        self.wave(self.RULE, False)
        self.app.plan(self.old())
        self.waits(self.alone(self.none, self.new), phone_texts.OTHER_ENEMY, self.new)   # and here the new enemy is

    def test_the_live_picture_shows_another_enemy(self):
        """The second way of p17: the plan is one for the old enemy, and the picture before the touch shows the new one."""
        for flags, reads in self.WAVES:
            with self.subTest(flags, reads=reads):
                self.wave(flags, reads)
                plan = self.alone(self.old)
                self.clean(plan)
                refused = self.app.confirm(plan['plan'], self.new, nobody_looks=True)
                self.assertEqual((refused['go'], refused['refused']['code'], refused['refused']['phone'], refused['refused']['again']), (False, 'wave_not_same', phone_texts.SAME_PLAN, 'look'), refused)
                self.assertEqual((self.session.move, self.session.plan, refused['rules_now']['open']), (None, None, bool(flags)))
                for _ in range(2):   # and the next tap does not play either, as often as he does not look
                    plan = self.alone(self.new)
                    self.assertIn(phone_texts.OTHER_ENEMY, plan['unread'], plan)
                self.waits(plan, phone_texts.OTHER_ENEMY, self.new)
                self.wave(flags, reads)
                self.assertTrue(self.app.confirm(self.app.plan(self.old())['plan'], self.new)['go'])   # without the field: he saw the path and tapped Go

    def test_an_empty_bar_on_the_live_picture(self):
        self.wave({}, False)
        plan = self.alone(self.old)
        refused = self.app.confirm(plan['plan'], lambda: self.old(0), nobody_looks=True)
        self.assertEqual((refused['refused']['code'], refused['refused']['phone']), ('last_hit', phone_texts.LATER['last_hit']), refused)
        self.assertIsNone(self.session.move)

    # ---- the looks: when a picture does not surely show the enemy, the service asks for another one as in auto-wave, with the same limits. The word of the tap waits, and one sure picture is necessary
    def live(self, plan, picture):
        """The answer to one live picture of the tap, with its own ticket."""
        return self.app.confirm(plan['plan'], picture, nobody_looks=True)

    def unclear(self, answer, n, code='bar_hidden'):
        """ANSWER, to live picture number N: no GO, and the wish of auto-wave for another one. Nothing is said about the enemy yet."""
        self.assertFalse(answer['go'], answer)
        self.assertIn('again', answer, answer)
        said, wish = answer['refused'], answer['again']
        self.assertEqual((answer['go'], said['code'], said['phone'], said['again'], answer['auto'], answer['rules_now']['open'], self.session.move), (False, 'wave_not_same', phone_texts.SAME_GO, 'fresh_frame', None, False, None), answer)
        self.assertEqual(wish, dict(code=code, phone=tb.wave_look.AGAIN[code][2], after_ms=400, of=tb.core.TRIES, **{'try': n}), answer)

    def test_the_looks_at_the_plan_are_those_of_auto_wave(self):
        """After a move that was judged. S: the enemy of this wave. M: another picture behind the same damaged bar (his picture moves, or another enemy stands there: not sure). H: no HP bar. N: surely another enemy.
        The same pictures in auto-wave and for one tap on Plan: the same wish for three more, and a path without a line for his eye exactly where auto-wave has a plan. Where the path must wait, in each of the three kinds
        of waves: only the last one (Enemy read OFF, no rule) has a second guard, the line about another enemy of order 172."""
        board, plain = tb.other_board(), ({}, False)
        show = dict(S=lambda: self.old(60, board), M=lambda: self.new(60, board), H=lambda: tb.frame(board, bars=None), N=lambda: self.new(100, board))
        for first, more, wish, plays, waves in (('N', '', None, False, (plain,)), ('M', 'MSM', 'picture_moves', True, self.WAVES[:1]), ('M', 'MMM', 'picture_moves', False, (*self.WAVES, plain)),
                                                ('M', 'MNS', 'picture_moves', False, self.WAVES), ('H', 'MHS', 'bar_hidden', True, (plain,))):
            for wave in (None, *waves):   # None: auto-wave
                with self.subTest(first + more, wave=wave):
                    if wave:
                        self.wave(*wave)
                    else:
                        self.auto()
                    self.judged(self.go(self.old(), self.old()), show['S']())
                    word = dict(nobody_looks=True) if wave else {}
                    answer = self.app.plan(show[first](), **word)
                    need = answer.get('need')
                    self.assertEqual(need and (need['code'], need['frames'], need['gap_ms'], need['phone']), wish and (wish, 3, 400, tb.wave_look.AGAIN[wish][2]), answer)
                    answer = self.app.plan(*(show[kind]() for kind in more), **word) if need else answer
                    self.assertEqual('plan' in answer and 'unread' not in answer, plays, answer)
                    if wave and plays:
                        self.clean(answer)
                        self.assertEqual(answer['enemy_hp'], '60%')
                        self.assertTrue(self.live(answer, show['S'])['go'])
                    elif wave:
                        self.waits(answer, phone_texts.OTHER_ENEMY, show[(more or first)[0]])

    def test_each_tap_on_plan_has_its_own_looks(self):
        """A Stop between the wish and the three pictures: the next tap looks again too (a tap on Auto does, by its wave step), and the picture of the tap before it is never planned."""
        self.app.start(**self.OFF)
        for picture in (self.none, self.none, tb.heart):
            self.assertEqual(self.app.plan(picture(), nobody_looks=True)['need']['code'], 'bar_hidden')
        plan = self.app.plan(self.old(70), nobody_looks=True)
        self.assertEqual(plan['enemy_hp'], '70%')
        self.clean(plan)
        self.app.start(**self.OFF)   # without the field: one round for each plan, as before
        self.assertIn('plan', self.app.plan(self.none()))

    def test_the_looks_at_the_live_picture(self):
        """The enemy is not clear on one live picture, or on four: the next one that surely shows him gets the GO, and nothing is left to ask."""
        after = lambda: self.old(60, tb.other_board())   # noqa: E731
        for (flags, reads), code, picture, times in zip(self.WAVES * 2, ('bar_hidden', 'picture_moves') * 2, (self.none, lambda: self.new(80)) * 2, (4, 1, 1, 4)):
            with self.subTest(flags, reads=reads, code=code, times=times):
                self.wave(flags, reads)
                plan = self.alone(self.old)
                for n in range(1, times + 1):
                    self.unclear(self.live(plan, picture), n, code)
                self.assertTrue(self.live(plan, self.old)['go'])
                self.assertEqual(self.judged(plan['plan'], after())['wave'], 'same')
                self.clean(self.alone(after))   # also the word about the icon counts, and the rules
        self.wave(self.RULE, False)
        self.assertTrue(self.app.confirm(self.app.plan(self.old())['plan'], self.none)['go'])   # without the field: he saw the path and tapped Go

    def test_a_second_look_never_plays_on_another_enemy(self):
        """Each live picture is compared with the planning picture, from zero. HIT: the new enemy has lost HP already, so no picture of him is `surely another`, and two pictures of him show one enemy."""
        full, hit, rose = self.new, lambda: self.new(80), lambda: self.old(95)
        for (flags, reads), lives in zip(self.WAVES * 3, ((self.none, full), (hit,) * tb.core.TRIES, (hit, full), (self.none, rose), (self.none, hit, self.none, hit, hit), (hit, hit, full))):
            with self.subTest(flags, reads=reads, lives=len(lives)):
                self.wave(flags, reads)
                plan = self.alone(self.old)
                self.clean(plan)
                for n, live in enumerate(lives, 1):
                    answer = self.live(plan, live)
                    self.assertFalse(answer['go'], 'a GO on another enemy')
                    self.assertEqual((answer['refused']['code'], self.session.move, 'again' in answer), ('wave_not_same', None, n < len(lives)), answer)
                self.assertEqual(answer['rules_now']['open'], bool(flags))
                sure = len(lives) < tb.core.TRIES
                self.assertEqual((answer['refused']['phone'], answer['refused']['again']), (phone_texts.SAME_PLAN, 'look') if sure else (phone_texts.SAME_GO, 'fresh_frame'), answer)
                for live in (lives[-1], self.old):   # and no later picture opens it
                    self.assertEqual(self.live(plan, live)['refused']['code'], 'plan_gone' if sure else 'look_first')
                plan = self.alone(lives[-1])   # nor does the next tap
                self.assertIn(phone_texts.OTHER_ENEMY, plan['unread'], plan)
                self.assertEqual(self.live(plan, lives[-1])['refused']['code'], 'look_first')

    def test_after_the_last_live_picture_only_his_go_plays_the_path(self):
        """Five live pictures, as in auto-wave. Then the plan is still open for his Go, and the looks count as ONE of its live frames: Go has the four others, as before."""
        def late():
            self.clock.forward(3.01)
            return self.old()
        for flags, reads in self.WAVES:
            with self.subTest(flags, reads=reads):
                self.wave(flags, reads)
                plan = self.alone(self.old)
                for n in range(1, tb.core.TRIES):
                    self.unclear(self.live(plan, self.none), n)
                last = self.live(plan, self.none)
                self.assertFalse(last['go'], last)
                self.assertEqual((last['go'], last['refused']['phone'], last['refused']['again'], last.get('again'), last['rules_now']['open']), (False, phone_texts.SAME_GO, 'fresh_frame', None, bool(flags)), last)
                self.assertEqual(self.live(plan, self.old)['refused']['code'], 'look_first')   # also in a wave without a rule
                for n in range(2, tb.core.TRIES):
                    answer = self.app.confirm(plan['plan'], late)
                    self.assertEqual((answer['refused']['code'], answer['refused']['phone'], answer['again']['try']), ('capture_too_old', phone_texts.LATER['too_old_go'], n), answer)
                if flags:
                    self.assertTrue(self.app.confirm(plan['plan'], self.old)['go'])
                else:
                    self.assertEqual(self.app.confirm(plan['plan'], late)['refused']['again'], 'new_plan')

    def test_each_live_picture_has_its_own_three_seconds(self):
        """The 3.0 s run from the ticket of the newest picture. A picture that was only too late is asked for again too; one from before its ticket is not: something is wrong with the capture."""
        def late():
            self.clock.forward(3.01)
            return self.old()
        self.wave({}, False)
        plan = self.alone(self.old)
        self.unclear(self.live(plan, self.none), 1)
        self.clock.forward(5)
        answer = self.live(plan, late)
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['phone'], answer['refused']['again'], answer['again']['code'], answer['again']['try']), (False, 'capture_too_old', phone_texts.LATER['too_old_go'], 'fresh_frame', 'too_old', 2), answer)
        answer = self.live(plan, self.old)
        self.assertEqual((answer['go'], answer['age_ms']), (True, 0), answer)
        self.app.result(plan['plan'], None, touch='not_sent')
        plan = self.alone(self.old)
        self.unclear(self.live(plan, self.none), 1)
        old = tb.replay_client.taken(self.old(), self.clock.stamp())
        self.clock.forward(0.9)
        answer = self.live(plan, lambda: old)
        self.assertEqual((answer['refused']['code'], answer.get('again')), ('capture_too_old', None), answer)
        self.assertEqual(self.live(plan, self.old)['refused']['code'], 'look_first')

    def test_what_comes_between_two_live_pictures(self):
        """A wave step, the rules, another tap on Plan, a call that is refused, a ticket that is not the newest: the live picture after it gets no GO, also with the same enemy on it."""
        acts = dict(same=lambda: self.app.post('session/wave', dict(step='same')), next=lambda: self.app.post('session/wave', dict(step='next')), rules=lambda: self.app.rules({'--total-combos': '6+'}),
                    tap=lambda: self.app.plan(self.old(), nobody_looks=True), refused=lambda: self.app.post('result', dict(plan='0' * 16, touch='not_sent')))
        for name, act in (*acts.items(), ('ticket', None)):
            with self.subTest(name):
                self.wave({}, False)
                plan = self.alone(self.old)
                self.unclear(self.live(plan, self.none), 1)
                if act:
                    act()
                else:
                    self.assertEqual(self.app.confirm(plan['plan'], self.old, nobody_looks=True, ticket='0' * 16)['refused']['code'], 'ticket')
                self.assertEqual(self.live(plan, self.old)['refused']['code'], 'look_first' if name in ('refused', 'ticket') else 'plan_gone')
                self.assertIsNone(self.session.move)

    def test_a_look_without_a_sure_picture_is_a_sign(self):
        """The rules about the enemy are to check, and his word about the icon is gone, as soon as no sure picture can come any more: another tap comes, his Go comes, or the last live pictures were only too late."""
        def late():
            self.clock.forward(3.01)
            return self.old()
        self.wave(self.RULE, False)
        plan = self.alone(self.old)
        self.unclear(self.live(plan, self.none), 1)
        self.assertTrue(self.alone(self.old)['rules_now']['open'])
        self.wave(self.RULE, False)
        plan = self.alone(self.old)
        self.unclear(self.live(plan, self.none), 1)
        self.assertTrue(self.app.confirm(plan['plan'], self.old)['go'])
        self.assertTrue(self.judged(plan['plan'], self.old(60, tb.other_board()))['rules_now']['open'])
        for first in (self.none, late):
            self.wave(self.RULE, False)
            plan = self.alone(self.old)
            for live in (first, *(late,) * (tb.core.TRIES - 1)):
                answer = self.live(plan, live)
            self.assertEqual((answer['refused']['code'], answer['refused']['phone'], answer.get('again'), answer['rules_now']['open']), ('capture_too_old', phone_texts.LATER['too_old_go'], None, first is self.none), answer)
        self.wave({}, True)
        plan = self.alone(self.old)
        self.unclear(self.live(plan, self.none), 1)
        self.assertTrue([line for line in self.alone(self.old)['warnings'] if 'enemy icon' in line])

    def test_another_enemy_on_the_planning_picture(self):
        """Also one whose bar is not full: a wave with a rule read `unsure` there and said nothing (p19, row 5). And with Enemy read ON, after `No rule`, nothing compared the enemy at all (row 6)."""
        for flags, reads, percent in ((self.RULE, False, 60), ({}, True, 100), ({}, False, 60)):
            with self.subTest(flags, reads=reads, percent=percent):
                self.wave(flags, reads)
                self.app.plan(self.old())
                plan = self.alone(lambda: self.new(percent))
                live = lambda: self.new(percent)   # noqa: E731
                self.assertIn(phone_texts.OTHER_ENEMY, plan['unread'], plan)
                again = self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])   # Re-plan: another path is no answer
                self.waits(again if 'plan' in again else plan, phone_texts.OTHER_ENEMY, live)
                self.judged(self.session.move['id'], self.new(40, tb.other_board()))
                self.assertNotIn('unread', self.alone(lambda: self.new(40, tb.other_board())))   # he looked and tapped Go: it is the enemy of this wave now
        self.app.start(**self.OFF)
        self.app.plan(self.old())
        self.app.post('session/wave', dict(step='next'))
        self.clean(self.alone(self.new))   # Next wave: the first picture of that wave shows its enemy

    def test_a_bar_that_rose(self):
        """The same picture and a fuller bar: the next bar of the enemy, or a new one with the same picture (p19, row 4)."""
        after, rose = lambda: self.old(60, tb.other_board()), lambda: self.old(90, tb.other_board())   # noqa: E731
        for flags, reads in self.WAVES:
            with self.subTest(flags, reads=reads):
                self.wave(flags, reads)
                self.judged(self.go(self.old(), self.old()), after())
                self.clean(self.alone(after))
                self.waits(self.alone(rose), phone_texts.OTHER_ENEMY, rose)

    def test_the_last_hit(self):
        self.app.start(**self.OFF)
        self.app.plan(self.old())
        empty = lambda: self.old(0)   # noqa: E731
        self.waits(self.alone(empty), phone_texts.LATER['last_hit'], empty)
        self.app.start(**self.OFF)
        self.clean(self.app.plan(empty()))

    def test_what_stops_auto_wave_after_a_move(self):
        """The app is not sure of its touch, or the time is wrong (p19, row 8a). Auto-wave stops there and says it; the next plan of preview did not say it. (The same board again is `same_move` in both modes.)"""
        after = lambda: self.old(60, tb.other_board())   # noqa: E731
        for name, line, touch, picture, late in (('the touch', 'the app is not sure of its touch', 'uncertain', after, 0), ('the time', 'the move took', 'sent', after, 9000)):
            with self.subTest(name):
                self.app.start(**self.OFF)
                plan = self.go(self.old(), self.old())
                self.app.touch_ms += late
                while 'again_ms' in (answer := self.app.result(plan, picture(), touch=touch)):
                    self.clock.forward(1.5)
                self.assertEqual((answer['wave'], answer['settled']), ('same', True), answer)
                self.clean(self.app.plan(picture()))   # without the field: as before
                plan = self.alone(picture)
                said = next(text for text in plan['unread'] if text.startswith(f'after the last move: {line}'))
                self.waits(plan, said, picture)
                self.app.result(plan['plan'], None, touch='not_sent')
                self.clean(self.alone(picture))   # he has read it, and he tapped Go

    def test_a_move_without_a_result(self):
        self.app.start(**self.OFF)
        self.go(self.old(), self.old())
        after = lambda: self.old(60, tb.other_board())   # noqa: E731
        self.waits(self.alone(after), 'after the last move: no result came, and only this picture was judged', after)

    def test_a_bar_with_one_hidden_end(self):
        """Issue #130, for a wave without a rule too: another picture is planned, else the live picture would show another place of the bar."""
        self.app.start(**self.OFF)
        self.clean(self.app.plan(tb.heart()))
        self.app.start(**self.OFF)
        plan = self.alone(tb.heart, lambda: tb.heart(False))
        self.assertEqual(self.needs, 'bar_hidden')
        self.clean(plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.heart(False), nobody_looks=True)['go'])
        veiled = lambda: tb.raw(tb.veil(tb.filled(100), 300, 520, strength=0.7))   # noqa: E731  (an effect over the end of the bar: p19, row 2)
        self.app.start(**self.OFF)
        self.waits(self.alone(veiled), phone_texts.NO_BAR, veiled)

    def test_the_picture_that_was_checked_is_the_one_that_is_planned(self):
        self.app.start(**self.OFF)
        bridge, shots = self.service.bridge, [SimpleNamespace(frame=n) for n in range(3)]
        for unlooked, first in ((False, 1), (True, 0)):
            with patch.object(type(bridge), '_grid_fault', side_effect=lambda frame, merged: ('grid_hidden', 'x') if frame == 0 else None):
                bridge.unlooked = unlooked
                self.assertEqual(bridge._grid_first(self.session, shots, {})[0][0].frame, first)
        bridge.unlooked = False

    def test_a_kind_with_a_live_proof_plays_at_one_tap_and_waits_beside_another_reason(self):
        """Orders 172 and 174 together: a board with the no-entry sign is no first live kind any more (first_live.PROVEN), so with the switch on a tap on Plan plays it, as Auto does. Every other reason counts as
        before: beside a rule for 2消, which no live wave has proven, the same board waits for Go."""
        import test_first_live
        board = test_first_live.board('no_entry_sign')
        shot = lambda: tb.frame(board)   # noqa: E731
        for flags, kind in (({}, None), ({'--2-match': 'h'}, 'two_match')):
            with self.subTest(flags):
                self.app.start(flags=flags, **self.OFF)
                plan = self.alone(shot)
                self.assertEqual((plan.get('first_live_kind'), [r['value'] for r in plan['rules'] if r['rule'] == '--no-solvable']), (kind, ['w']), plan)
                if kind is None:
                    self.clean(plan)
                answer = self.app.confirm(plan['plan'], shot, nobody_looks=True)
                self.assertEqual((answer['go'], (answer.get('refused') or {}).get('code')), (kind is None, kind and 'look_first'), answer)
                if kind:
                    self.assertTrue(self.app.confirm(plan['plan'], shot)['go'])   # his Go plays it as before

    def test_what_needs_his_eye_gets_no_go_without_it(self):
        """The app keeps such a path on the screen. If it ever does not: no GO, as `auto_stopped` in auto-wave."""
        for name, flags, before in (('a first live use', {'--2-match': 'h'}, None), ('rules that are to check', self.RULE, self.new)):
            with self.subTest(name):
                self.app.start(flags=flags, **self.OFF)
                for picture in (self.old, before) if before else ():
                    self.app.plan(picture())
                live = before or self.old
                plan = self.alone(live)
                self.assertTrue(plan.get('first_live_kind') or plan['rules_now']['open'], plan)
                self.assertEqual(self.app.confirm(plan['plan'], live, nobody_looks=True)['refused']['code'], 'look_first')
                self.assertTrue(self.app.confirm(plan['plan'], live)['go'])
        plan = self.app.plan(self.old(70))
        self.app.start(**self.OFF)
        plan = self.app.plan(self.old())   # a plan that was not asked for such a move: its questions were not asked
        self.assertEqual(self.app.confirm(plan['plan'], self.old, nobody_looks=True)['refused']['code'], 'look_first')

    def test_the_same_enemy_plays_turn_after_turn(self):
        """No question for nothing: two moves, each one of one tap."""
        for flags, reads in self.WAVES:
            with self.subTest(flags, reads=reads):
                self.wave(flags, reads)
                for n in range(2):
                    here, then = (lambda n=n: self.old(80 - 15 * n, tb.other_board(n))), (lambda n=n: self.old(65 - 15 * n, tb.other_board(n + 1)))
                    plan = self.alone(here)
                    self.clean(plan)
                    self.assertTrue(self.app.confirm(plan['plan'], here, nobody_looks=True)['go'])
                    self.assertEqual(self.judged(plan['plan'], then())['wave'], 'same')

    def test_the_field(self):
        self.app.start(**self.OFF)
        seen = self.app.plan(self.old())
        for more in (dict(nobody_looks=1), dict(nobody_looks='true'), dict(nobody_looks=True, exclude=[seen['plan']]), dict(nobody_looks=True, cells=[])):
            with self.subTest(more), self.assertRaisesRegex(ValueError, '^400.*nobody_looks'):
                self.app.plan(*(() if 'exclude' in more or 'cells' in more else (self.old(),)), **more, **(dict(frame=seen['frame_ids'][0]) if 'exclude' in more or 'cells' in more else {}))
        self.app.post('session/wave', dict(step='same', mode='auto-wave'))
        with self.assertRaisesRegex(ValueError, '^400.*only in preview'):
            self.app.plan(self.old(), nobody_looks=True)
        for text in (phone_texts.NO_BAR, phone_texts.SAME_GO, phone_texts.SAME_PLAN):
            self.assertLessEqual(len(text), 90)
            self.assertRegex(text, r'^[A-Z].*\.$')


class Square(tb.Http):
    @staticmethod
    def with_line(data, left_out=()):
        """The picture DATA with the square of the line at the top. LEFT_OUT: points that show the game."""
        frame = drag.raw_frame(data).copy()
        x, y = (n // 2 for n in plan_result.SQUARE)
        keep = [(at, frame[at].copy()) for n, at in enumerate(plan_result.POINTS) if n in left_out]
        frame[y:y + 12, x:x + 12] = (255, 0, 255)
        for at, colour in keep:
            frame[at] = colour
        return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes()

    def refused(self, answer):
        refused = answer['refused']
        self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('overlay_on_frame', phone_texts.LATER['line_on_frame'], 'fresh_frame', []), answer)

    def test_the_numbers_are_those_of_the_app(self):
        place, lamp = ((UI / f'{name}.kt').read_text(encoding='utf-8') for name in ('ResultLine', 'HiddenFrames'))
        left, top = (int(re.search(rf'const val {name} = (\d+)', place)[1]) for name in ('LEFT', 'TOP'))
        self.assertIn('val RESULT = Mark(ResultPlace.LEFT + 8, ResultPlace.TOP + 8)', lamp)
        self.assertEqual((plan_result.SQUARE, plan_result.POINTS), ((left + 8, top + 8), ((15, 37), (15, 43), (21, 37), (21, 43))))
        self.assertEqual(board_pane.POINTS, ((605, 7), (605, 13), (611, 7), (611, 13)))   # the square of the pane stands where it stood

    def test_each_call_with_a_picture_refuses_it(self):
        self.app.start()
        self.refused(self.app.plan(self.with_line(tb.raw(tb.filled(80)))))
        plan = self.app.plan(tb.raw(tb.filled(80)))
        self.refused(self.app.confirm(plan['plan'], lambda: self.with_line(tb.raw(tb.filled(80)))))
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.raw(tb.filled(80)))['go'])   # the plan is still open for a picture without it
        after = lambda: tb.raw(tb.filled(60), tb.other_board())   # noqa: E731
        self.refused(self.app.result(plan['plan'], self.with_line(after())))
        self.assertTrue(self.judged(plan['plan'], after())['board_changed'])   # the move is still open, and the next picture judges it
        self.app.start(arena=True)
        self.refused(self.app.read(self.with_line(tb.frame(arena=True))))

    def test_all_four_points(self):
        self.app.start()
        for n in range(4):
            self.assertIn('plan', self.app.plan(self.with_line(tb.raw(tb.filled(80)), left_out=[n])))


if __name__ == '__main__':
    unittest.main()
