"""Work order 172, issue #165: what a plan clears, by batch and rune type (`clears` of a plan answer), and the square of the line that shows it. The expected groups are written by hand, or counted here by a
second, slow count that uses no code of plan_replay.py; the plans of the class Service are real ones (the planner, the gate and the pictures of test_bridge.py). No recording, no device.
Issue #166, the switch "no Go" of the app (class NoGo): which lines of `warnings` only inform (`infos`), and what an earlier plan said that nobody has read (`unread`)."""
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (first: it sets the import path of the tools)
import board_pane  # noqa: E402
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
        self.app.start(**self.OFF)
        plan = self.app.plan(tb.raw(shown))
        plan = self.app.plan(*(tb.raw(shown) for _ in range(plan['need']['frames']))) if 'need' in plan else plan
        warnings, infos, _ = self.said(plan)
        self.assertEqual((len(warnings), 'first live use (grid)' in warnings[0], infos), (2, True, [spin_one.FIRST_BATCH_LINE]))   # the line of the grid informs, and the first live use beside it does not

    def moved(self, before=100, after=100):
        """A session without a rule, and one judged move from a bar at BEFORE to a bar at AFTER."""
        self.app.start(**self.OFF)
        self.judged(self.go(self.shot(before), self.shot(before)), self.shot(after, tb.other_board()))

    def next(self, percent=100, **more):
        """A preview plan on a new picture of the board after that move."""
        return self.app.plan(self.shot(percent, tb.other_board()), **more)

    def test_a_line_that_nobody_has_read_comes_again(self):
        """The line about the full HP bar comes one time, with the first plan after the move. The user can cut that answer with Stop. Then each later plan has it in `unread`, until the app names a plan that had it."""
        self.moved()
        self.assertEqual(self.said(self.next()), ([self.FULL], [], None))
        self.assertEqual(self.app.plan(frame='f999')['refused']['code'], 'frame_gone')   # a refused plan answers nothing
        for _ in range(2):
            plan = self.next()
            self.assertEqual(self.said(plan), ([], [], [self.FULL]))
        self.assertEqual(self.said(self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])), ([], [], None))   # Re-plan: that plan was on the screen
        self.assertEqual(self.said(self.next()), ([], [], None))
        self.moved()
        self.app.post('ticket', dict(plan=self.next()['plan']))   # Go: the same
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
