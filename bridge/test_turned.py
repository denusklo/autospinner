"""Work order 173 (issue #167, 轉化): "the first N touched runes turn into the type of the start rune" through the HTTP interface of the bridge (PROTOCOL.md, "The first runes that the finger touches turn"). The frames
are made of the saved runes of test_bridge.py; the solver, the cell check, the second count and the gate are the real ones. No recording, no device, no adb. The searches: phone/test-turn-runes.js, the tools around
them: test_wo173_turned.py."""
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the service, the app and the frames of the bridge tests)
import test_board_service as boards  # noqa: E402  (boards with a mark, and the pool that asks a search once)
import first_live  # noqa: E402
import numpy as np  # noqa: E402
import plan_replay  # noqa: E402
import session_look  # noqa: E402
import test_editor_table as te  # noqa: E402
import turn  # noqa: E402
import turned_runes  # noqa: E402

CONVERT = '--convert'
ONE, TWO, THREE = 'hddfwd/wllwhg/gdwlhg/hldwdd/hghggl', 'gwlfgf/fdlffw/fldhld/wfwwgh/lwdhgw', 'lghdwf/lfddff/fdggfg/dwgwhd/glwwgh'   # boards of the owner's battles of 2026-12-25


def picture(rows):
    """The picture of a board of saved plain runes. ROWS: `hddfwd/...`, or {(x, y): letter}."""
    cells = {letter: te.cell_of(tb.PLAIN, i % 6, i // 6).copy() for i, letter in enumerate(turn.PLAIN[:24])}
    rows = rows if isinstance(rows, str) else '/'.join(''.join(rows[x, y] for x in range(6)) for y in range(5))
    return np.vstack([np.hstack([cells[c] for c in row]) for row in rows.split('/')])


def route(answer):
    return [tuple(map(int, cell.split(','))) for cell in answer['path']]


def cells(rows):
    return {(x, y): c for y, row in enumerate(rows.split('/')) for x, c in enumerate(row)}


def game(board, path, number, dice):
    """What the game shows after a move of a card that turns NUMBER runes: the batches, and new runes that fall in."""
    board = plan_replay.moved(board, path, number)
    while gone := plan_replay.in_line(board):
        board = plan_replay.fallen(board, gone)
        board.update({(x, y): dice.choice('wfgldh') for x in range(6) for y in range(5) if (x, y) not in board})
    return board


class Turned(tb.Http):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['full'] = (('--search-ms=0', '--search-states=40000'), None)
        cls.service.bridge.seam.pool.close()
        cls.service.bridge.seam.pool = boards.Pool()

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def text(self, n=-1):
        """The log of the solver of the last plan."""
        return sorted(self.session.folder.glob('t*.log'))[n].read_text(encoding='utf-8-sig')

    def planned(self, rows=ONE, number=5, board=None, **more):
        self.app.start(flags={CONVERT: f'start:{number}', **more.pop('flags', {})})
        answer = self.app.plan(tb.frame(picture(rows) if board is None else board), **more)
        self.assertIn('plan', answer, answer)
        self.assertEqual(plan_replay.turns(self.text()), number)
        return answer


class Plans(Turned):
    def test_a_plan_says_what_was_never_played(self):
        for number in (5, 10):
            answer = self.planned(number=number)
            path = route(answer)
            after = plan_replay.moved(cells(ONE), path, number)
            found = plan_replay.batches(after)
            self.assertEqual((answer['first_batch']['combos'], answer['combos']), (found[0].combos, sum(b.combos for b in found)))   # the numbers on the phone are those of the board after the turned runes
            names = ['turned_runes'] + ['turned_number'] * (number != 10) + ['turned_start'] * (cells(ONE)[path[0]] in 'wfh')
            self.assertEqual(answer['first_live_kind'].split('+'), names)
            self.assertIn(first_live.warning(names), answer['warnings'])
        self.assertNotIn('NO_TURN_CELLS', self.text())   # thirty plain runes

    def test_the_names_of_what_was_never_played(self):
        log = '[TOS] CONVERT_RESULT=start:{0} {1} from 2,3: 5 of 30 moves turn a rune, and the turned runes lie on 1,1 when the finger lifts ok'
        kinds = lambda number, start: first_live.kinds({}, ['--combo-policy=auto', f'--convert=start:{number}'], log.format(number, start))   # noqa: E731
        for start in ('Wood', 'Light', 'Dark'):
            self.assertEqual(kinds(10, start), ['turned_runes'])   # recorded, and still no path of the PC was played
            self.assertEqual(kinds(5, start), ['turned_runes', 'turned_number'])
        for start in ('Water', 'Fire', 'Heart'):
            self.assertEqual(kinds(10, start), ['turned_runes', 'turned_start'])
            self.assertEqual(kinds(9, start), ['turned_runes', 'turned_number', 'turned_start'])
        self.assertEqual(first_live.kinds({}, ['--convert=start:10'], 'a log without the line'), ['turned_runes', 'turned_start'])   # nobody knows the start rune
        self.assertEqual(first_live.kinds({}, ['--combo-policy=auto'], log.format(5, 'Heart')), [])

    def test_auto_holds(self):
        self.app.start(mode='auto-wave', flags={CONVERT: 'start:5'})
        self.app.post('session/wave', dict(step='same', icon_read=tb.defender.read(tb.drag.raw_frame(tb.frame(picture(ONE)))).label))
        answer = self.app.plan(tb.frame(picture(ONE)))
        self.assertIn('plan', answer, answer)
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code']), (False, 'first_live_kind'))
        self.assertEqual(self.app.confirm(answer['plan'], lambda: tb.again(tb.frame(picture(ONE))))['refused']['code'], 'auto_stopped')

    def test_go_judges_the_board_of_before(self):
        """The picture before the touch shows the runes of now: the check before the touch is the one of every plan."""
        answer = self.planned()
        turned = plan_replay.moved(cells(ONE), route(answer), 5)
        self.assertEqual(self.app.confirm(answer['plan'], lambda: tb.frame(picture(turned)))['refused']['code'], 'board_changed')
        answer = self.planned()
        self.assertTrue(self.app.confirm(answer['plan'], lambda: tb.again(tb.frame(picture(ONE)))).get('go'))

    def test_a_rune_with_a_mark_does_not_turn(self):
        skull = picture(ONE)
        te.cell_of(skull, 4, 1)[:] = te.cell_of(boards.SKULL, 4, 1)
        for number in (5, 10):
            answer = self.planned(board=skull, number=number)
            self.assertRegex(self.text(), r'(?m)^\[TOS\] NO_TURN_CELLS=4,1 \(')
            self.assertNotIn((4, 1), route(answer)[:number + 1])
        answer = self.planned(board=boards.GLOW, number=10)   # a glowing rune: the tools read its colour, and it does not turn
        self.assertRegex(self.text(), r'(?m)^\[TOS\] NO_TURN_CELLS=3,0 \(')
        self.assertNotIn((3, 0), route(answer)[:11])
        self.app.start(flags={CONVERT: 'start:10'})   # a rune with a mark that no reader names: the owner sets it. It plays as his colour, and it does not turn
        asked = self.app.plan(tb.frame(boards.SPOT))
        self.assertEqual(asked['refused']['code'], 'unknown_rune', asked)
        answer = self.app.plan(frame=asked['frame_ids'][0], cells=[boards.cell('2,2', boards.LETTERS[2][2])])
        self.assertIn('plan', answer, answer)
        self.assertRegex(self.text(), r'(?m)^\[TOS\] NO_TURN_CELLS=2,2 \(')
        self.assertNotIn((2, 2), route(answer)[:11])

    def test_the_second_look_before_the_touch(self):
        """A solver that turns another number of runes than it says, or a rune with a mark, is stopped: no plan comes to the phone."""
        real = plan_replay.turned
        for lie, words in ((lambda text, *a, **kw: real(text.replace('CONVERT_TARGET=start:5', 'CONVERT_TARGET=start:4'), *a, **kw), 'the solver counted with 4 runes'),
                           (lambda text, *a, **kw: real(text, *a, **dict(kw, no_touch=[(x, y) for x in range(6) for y in range(5)])), 'a rune with a mark')):
            self.app.start(flags={CONVERT: 'start:5'})
            with patch.object(plan_replay, 'turned', lie):
                answer = self.app.plan(tb.frame(picture(ONE)))
            self.assertEqual(answer['refused']['code'], 'turned_count', answer)
            self.assertIn(words, answer['refused']['text'])
            self.assertEqual(answer['refused']['phone'], 'The PC counted the runes that turn two times, and the counts differ. Plan again.')

    def test_with_the_other_rules_of_a_wave(self):
        for flags, true in (({'--first-combos': '4+'}, lambda b: b[0].combos >= 4), ({'--keep': 'd'}, lambda b: not any('d' in x.colours for x in b)), ({'--clear-all': 'l'}, None), ({'--first-wave-have': 'w,h'}, lambda b: {'w', 'h'} <= set(b[0].colours)),
                            ({'--2-match': 'h,l'}, None), ({'--move-time-ms': '1500'}, None)):
            answer = self.planned(flags=flags)
            path, two = route(answer), flags.get('--2-match', '').replace(',', '')
            after = plan_replay.moved(cells(ONE), path, 5)
            found = plan_replay.batches(after, two)
            self.assertEqual(answer['first_batch']['combos'], found[0].combos, flags)
            self.assertTrue(true is None or true(found), flags)
            count = lambda board, letter: list(board.values()).count(letter)   # noqa: E731
            for letter in flags.get('--keep', '') + flags.get('--clear-all', ''):
                self.assertGreaterEqual(count(after, letter), count(cells(ONE), letter), flags)   # no rune of it turned into another one
            for letter in flags.get('--clear-all', ''):
                self.assertFalse([c for c, rune in after.items() if rune == letter and c not in found[0].cells])
            if '--move-time-ms' in flags:
                self.assertLessEqual(len(path) - 1, 32)

    def test_under_the_green_grid(self):
        """Only the first batch clears there. A kept type stays out of it, and no rune of it turns into another type: the solver is asked for the first batch only, so the tools name these cells to it."""
        for flags in ({}, {'--keep': 'd'}):
            self.app.start(flags={CONVERT: 'start:5', **flags})
            answer = self.app.plan(boards.under_grid())
            self.assertIn('plan', answer, answer)
            self.assertIn(boards.spin_one.FIRST_BATCH_LINE, answer['warnings'])
            self.assertNotIn('grid', answer['first_live_kind'].split('+'))   # (work order 174: the grid has its live proof, the runes that turn have none)
            path, before = route(answer), cells('/'.join(boards.LETTERS))
            after = plan_replay.moved(before, path, 5)
            first = plan_replay.batches(after)[0]
            self.assertEqual(answer['first_batch']['combos'], first.combos)
            if flags:
                self.assertNotIn('d', first.colours)
                self.assertGreaterEqual(list(after.values()).count('d'), list(before.values()).count('d'))
                self.assertNotIn('d', {before[c] for c in path[:6]})

    def test_the_wish_for_many_runes_of_a_type(self):
        """Review 173, H1: `most` of the row `Clear a colour` beside turned runes gave no path at all (`prefer_count`, 4 of 4). The numbers on the phone (`\u706b 11/12`) are those of the board that the finger leaves."""
        grid = '/'.join(boards.LETTERS)
        for rows, wish, number in ((ONE, 'f', 5), (ONE, 'w,h', 10), (TWO, 'f', 10), (grid, 'f', 5), (grid, 'w,h', 10)):
            with self.subTest(wish, number=number, grid=rows is grid):
                self.app.start(flags={CONVERT: f'start:{number}', '--clear-all': f'{wish},most'})
                answer = self.app.plan(boards.under_grid() if rows is grid else tb.frame(picture(rows)))
                self.assertIn('plan', answer, answer)
                letters, after = wish.replace(',', ''), plan_replay.moved(cells(rows), route(answer), number)
                count = lambda some: sum(rune in letters for rune in some)   # noqa: E731
                there, clears = count(after.values()), []
                for batch in plan_replay.batches(after)[:1 if rows is grid else None]:   # (under the grid only the first batch clears)
                    clears.append(count(after[cell] for cell in batch.cells))
                    after = plan_replay.fallen(after, batch.cells)
                self.assertEqual(answer['preferred'], dict(types=letters, cleared=sum(clears), of=there, first_batch=clears[0] if clears else 0), answer)
                self.assertIn(f'{tb.core.options.signs(letters)} {sum(clears)}/{there}', answer['warnings'])

    def test_no_path_says_why(self):
        self.app.start(flags={CONVERT: 'start:1', '--first-combos': '10+'})
        answer = self.app.plan(tb.frame(picture(ONE)))
        self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('no_plan', 'With 1 turned rune this board can make 9 combos in the 1st batch at most. Tap Rules.'), answer)

    def test_a_number_that_the_service_does_not_take(self):
        for bad in ('start:0', 'start:100', 'wood:5', 'start', 'start:5,'):
            with self.assertRaisesRegex(ValueError, '400 .*the value of --convert is not valid'):
                self.app.start(flags={CONVERT: bad})


class After(Turned):
    def played(self, true, dice, rows=ONE):
        """One move of a card that turns TRUE runes, where the owner set 5. Returns the line of the log about it."""
        shot = tb.raw(tb.filled(80, board=picture(rows)))
        self.app.start(flags={CONVERT: 'start:5'})
        plan = self.app.plan(shot)
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.again(shot)).get('go'))
        seen = game(cells(rows), route(plan), true, dice)
        self.judged(plan['plan'], tb.raw(tb.filled(60, board=picture(seen))))
        self.app.post('session/rules', dict(options='a request'))   # what waited for the end of the answer is done before the next request
        lines = [line for line in self.log().splitlines() if '| turned runes |' in line]
        self.assertEqual(len(lines), 1, self.log())
        return lines[0], seen

    def test_the_log_says_which_number_the_board_fits(self):
        dice, words = random.Random(173), []
        for true in (5, 4, 6):
            for rows in (ONE, TWO, THREE):
                line, seen = self.played(true, dice, rows)
                self.assertIn('| read ' + '/'.join(''.join(seen[x, y] for x in range(6)) for y in range(5)) + ' |', line)
                self.assertRegex(line, r'\| 4 turned: .* \| 5 turned: .* \| 6 turned: ')
                words.append((true, 'fits' if 'the board fits 5 turned runes, and not 4 or 6' in line else 'not' if 'the board does NOT fit 5 turned runes' in line else 'open'))
        self.assertIn((5, 'fits'), words)
        self.assertIn((4, 'not'), words)
        self.assertFalse({(5, 'not'), (4, 'fits'), (6, 'fits')} & set(words), words)

    def test_the_line_knows_a_green_grid_that_he_named(self):
        """Issue #202: `Green grid` in his rules, and no grid on the picture: only the first batch of the plan clears."""
        for more, grid in (({}, False), ({'--overlay': 'grid'}, True)):
            shot, asked = tb.raw(tb.filled(80, board=picture(ONE))), []
            self.app.start(flags={CONVERT: 'start:5', **more})
            plan = self.app.plan(shot)
            plan = self.app.plan(*(tb.again(shot, n + 2) for n in range(plan['need']['frames']))) if 'need' in plan else plan   # (it asks for more pictures: the grid can be hidden for a moment)
            self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.again(shot, 5)).get('go'), plan)   # noqa: B023  (called at once)
            with patch.object(turned_runes, 'after_move', lambda *given: asked.append(given[2:])):
                self.judged(plan['plan'], tb.raw(tb.filled(60, board=picture(game(cells(ONE), route(plan), 5, random.Random(4))))))
                self.app.post('session/rules', dict(options='a request'))
            self.assertEqual(asked, [(grid,)], more)

    def test_a_board_that_nobody_can_read_and_a_move_without_turned_runes(self):
        with patch.object(turned_runes, 'after_move', lambda *_: None):
            line, _ = self.played(5, random.Random(1))
        self.assertIn('not decided: the board after the move could not be read', line)
        self.app.start()
        plan = self.go(shot := tb.raw(tb.filled(80)), tb.again(shot))
        self.judged(plan, tb.raw(tb.filled(60, board=tb.other_board())))
        self.app.post('session/rules', dict(options='a request'))
        self.assertNotIn('turned runes', self.log())

    def test_a_move_that_the_game_ended_early(self):
        """Issue #170 (黏腐之軌): the second touch of a rune ends the move, and no mark says it. The next plan reads the board after the move anyway, and the log then says that it is the one of a shorter route."""
        for end, says in ((None, None), (6, r't\d+ \| route \| the board is not the one of the whole route \(\d+ steps, .* it is the one of its first ')):
            self.app.start()
            shot = tb.raw(tb.filled(80, board=picture(ONE)))
            plan = self.app.plan(shot)
            self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.again(shot)).get('go'), plan)   # noqa: B023  (called at once)
            answer = self.judged(plan['plan'], tb.raw(tb.filled(60, board=picture(game(cells(ONE), route(plan)[:end], 0, random.Random(5))))))
            self.assertIn('plan', self.app.plan(frame=answer['frame_ids'][-1]))
            lines = [line for line in self.log().splitlines() if '| route |' in line]
            self.assertEqual(len(lines), 1 if says else 0, lines)
            if says:
                self.assertRegex(lines[0], says)


class Ordinary(Turned):
    """Point 6 of the order: the board after such a move is an ordinary board. Each reader takes the runes from the picture that it has, and what a plan says about its turned runes is a label for nothing."""
    def test_the_next_plan_reads_the_board_of_the_game(self):
        """Also when the card turned another number than the owner set."""
        dice, shot = random.Random(6), tb.raw(tb.filled(80, board=picture(ONE)))
        for true in (5, 3):
            self.app.start(flags={CONVERT: 'start:5'})
            plan = self.app.plan(shot)
            self.assertEqual(plan['board'], ONE.split('/'))   # the runes of the picture, and not the ones that will turn
            self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.again(shot)).get('go'))
            seen = game(cells(ONE), route(plan), true, dice)
            answer = self.judged(plan['plan'], tb.raw(tb.filled(60, board=picture(seen))))
            self.assertTrue(answer['board_changed'], answer)
            after = self.app.plan(frame=answer['frame_ids'][-1])
            self.assertEqual(after['board'], [''.join(seen[x, y] for x in range(6)) for y in range(5)], after)
            self.assertEqual(after['reading']['rows'], after['board'])

    def test_the_log_of_the_plan_has_the_two_boards(self):
        """The runes of the picture, and the board that the finger leaves: with the turned runes. session_look compares the second one with a later picture and labels nothing."""
        turned = plan_replay.moved(cells(ONE), route(self.planned()), 5)
        name = {letter: name for name, letter in plan_replay.LETTER.items()}
        self.assertEqual(session_look.release_board(self.text()), [[name[turned[x, y]] for x in range(6)] for y in range(5)])


if __name__ == '__main__':
    unittest.main()
