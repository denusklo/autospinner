"""Work order 155 (issue #135): THE SUBSET for the board state. For every made store, device class and board state, the cells that a provisional answer opens at rule b are

  (1) a part of the cells that the mark tests of rule a take on a board of that state (`allowed`: the real functions of turn.py, for the LIVE cell, with the clean runes of
      the user as the gallery; the reader flags nothing on the made board), and
  (2) a part of what opens with the guard taken out (review 148, M2: the witness rules), and
  (3) with the state `strict` exactly what opens with no state, and never fewer with a looser state.
Round 2 (review 155, H1): `allowed` asks rule a about the live cell and the CLEAN RUNES. In round 1 it compared the live cell with the question, as the guard did then, so the
proof could not see the finding. And the made outlines have every contrast from 8 to 150; the live board shows the outline of the question, a brighter one or a weaker one.
Round 3 (review 155 round 2, M1): `allowed` also asks the strict edge line of rule a between the live cell and the picture of the question of that record, on every board: a
saved answer opens only a rune that looks like the one that was answered.
The proof script of the report reads many such stores, also with the REAL modules of master (the text of test_mark_guard_subset.decisions runs there unchanged): what opens at
rule b with no board state is a part of what master opens, and the cover, the kinds and the lookups decide as master does.

`make_store` here is the generator of test_mark_guard_subset with records of the source `app` too (review 148 round 2, R2-L4; the entry of the app is open in a temp copy of
the policy, as in test_mark_guard_ask.AppRecord), and with the outlines. Temp review folders only: no phone, no model call, no service, no recordings.
"""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import random
import shutil
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import judge_policy
import judge_store
import mark_guard
import review_queue as q
from test_judge import env, ORDINARY
from test_mark_guard import Board, INFO, MARKED, OUTLINED, PLAIN, board_answers, read_once, turn
import test_mark_guard_subset as base

STATES = ('strict', 'shimmer', 'none')
SESSION = 'bridge-runs/20261226-s1'     # a made-up session folder, as in test_mark_guard_ask.AppRecord


def open_policy(folder):
    """A patch: the policy of today with the entry of the source `app` open, in a file under FOLDER."""
    data = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
    data['sources']['app']['open'] = True
    data['sources']['app'].pop('closed', None)
    path = Path(folder) / 'policy-open.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    return patch.object(judge_policy, 'POLICY_FILE', path)


SHAPES = ('dots in two columns', 'dots on four sides', 'a line round the cell', 'dashes round the cell', 'a line on one side', 'a patch')


def outlined(cell, shape, contrast):
    """CELL with a made mark of SHAPE, brighter by CONTRAST (darker when it is negative)."""
    where, out = np.zeros((90, 90), bool), cell.astype(np.int16)
    steps = np.arange(90) // 5 % 2 == 0
    if shape == 'a patch':
        where[36:52, 36:52] = True
    elif shape == 'a line on one side':
        where[2:88, 2] = True
    else:
        rows = slice(4, 90, 5) if shape.startswith('dots') else steps if shape.startswith('dashes') else slice(2, 88)
        where[rows, 2] = where[rows, 87] = True
        if shape != 'dots in two columns':
            where[2, rows] = where[87, rows] = True
    out[where] += contrast
    return np.clip(out, 0, 255).astype(np.uint8)


def add_outlines(board, seed, now):
    """Round 2: 2 to 4 plain cells of the board get an outline: on two captures (each one with a contrast from 0 or 8 to 150) and on the live board (the contrast of the first
    capture, a brighter one, or a weaker one), with a judge record `normal` for the first capture or for both. Returns (what was made, the 30 cells of the live board)."""
    rng = random.Random(7000 + seed)
    plain = PLAIN + [(n % 6, n // 6, INFO[board.NAMES[n]]['colour']) for n in range(21, 30)]      # 9 clean runes in the rows 3 and 4 that the user did not answer there
    first, second, live, made = {}, {}, list(board.SMALL), []
    cells_ = rng.sample(plain, rng.randint(2, 4))
    for col, row, colour in cells_:
        cell, shape, sign = board.SMALL[6 * row + col], rng.choice(SHAPES), rng.choice((1, 1, 1, -1))
        asked = rng.choice((0, rng.randint(8, 79), rng.randint(15, 30), rng.randint(80, 120), rng.randint(80, 150)))      # more of them near the two floors of rule a (16 and 80)
        other = asked if rng.random() < 0.5 else rng.randint(8, 150)
        now_ = asked if rng.random() < 0.5 else min(150, asked + rng.randint(5, 78)) if rng.random() < 0.8 else rng.randint(0, asked)
        first[(col, row)], second[(col, row)] = outlined(cell, shape, sign * asked), outlined(cell, shape, sign * other)
        live[6 * row + col] = outlined(cell, shape, sign * now_)
        made.append(f'{col},{row} {shape} {sign * asked} / {sign * other}, live {sign * now_}')
    runs = [board.second_capture(f'd{seed}', change=first, mark=1), board.second_capture(f'e{seed}', change=second, mark=2)]
    for n, (col, row, colour) in enumerate(cells_):
        for run in runs[:rng.choice((1, 1, 2))]:
            try:
                board.judged_on(run, col, row, colour if rng.random() < 0.9 else rng.choice(base.COLOURS), when=(now - timedelta(seconds=100 - n)).isoformat(timespec='seconds'))
            except judge_store.StoreError as error:
                made.append(f'{col},{row}: not stored ({str(error)[:60]})')
    return made, live


def make_store(board, seed, now):
    """The store of test_mark_guard_subset.make_store for SEED, for two seeds of three also one or two records of the source `app` (an answer of the user in the phone app for
    one cell of one capture: normal or enhanced, with the true colour or another one), and the outlines of add_outlines. Returns (the list of what was made, the 30 cells of
    the live board)."""
    made = base.make_store(board, seed, now)
    rng = random.Random(1000 + seed)
    if seed % 3:
        runs = [board.RUN] + [board.tmp / name for name in (f'b{seed}', f'c{seed}')]
        for n in range(rng.randint(1, 2)):
            run = rng.randrange(3)
            col, row, colour = rng.choice(PLAIN + OUTLINED + MARKED if seed % 4 else PLAIN)
            said = colour if rng.random() < 0.8 else rng.choice(base.COLOURS)
            states = ['normal'] if rng.random() < 0.8 else ['enhanced']
            try:
                import ask_user
                _, (key,) = ask_user.ask(runs[run], [f'{col},{row}'], review=board.review)
                judge_store.put(board.review, judge_store.make_app_record(key, dict(base=said, states=states, handling=ORDINARY), SESSION, f'f{n}', (col, row),
                                                                          when=(now - timedelta(seconds=120 - 10 * n)).isoformat(timespec='seconds')))
                made.append(f'capture {run} cell {col},{row}: app {said} {";".join(states)}')
            except (judge_store.StoreError, ValueError) as error:
                made.append(f'capture {run} cell {col},{row}: app record not stored ({str(error)[:60]})')
    more, live = add_outlines(board, seed, now)
    return made + more, live


# --- by state: begin (the proof script runs this text too)
def by_state(review, board, now):
    """{state: [[col, row, colour, who]]}: the cells that rule b opens by a PROVISIONAL answer on the live BOARD for each board state, and for no state (`no state`), with
    the real pixel test of rule b; the reader flags no cell of the live board. No use is logged."""
    out = {}
    with patch.object(judge_store, 'log_use', lambda *a, **k: ''), contextlib.redirect_stderr(io.StringIO()):
        for state in (None, 'strict', 'shimmer', 'none'):
            found = board_answers.recent(review, now, board=board, similar=turn.answer_pixels, edge=state)
            opened = []
            for n in range(30):
                said = board_answers.match(found, board[n], n % 6, n // 6, None, lambda cell, small, row=n // 6: turn.answer_pixels(cell, small, row == 4), flagged=lambda: False, edge=state)
                if said and said[0].startswith('PROVISIONAL'):
                    opened.append([n % 6, n // 6, said[1], 'provisional'])
            out[state or 'no state'] = opened
    return out


def allowed(review, board, state):
    """{(col, row, colour)}: the cells of the live BOARD that the mark tests of RULE A take on a board of STATE, with the clean runes of the user for some provisional record
    about that cell (its colour and state) as the gallery: the real functions of turn.py for the LIVE cell (tolerant_cell_match; edge_line_ok unless STATE is none, in the
    shimmer form for shimmer; on a strict board BOTH forms, the stricter option of the guard). And (round 3) the live cell must look like the picture of the question of that
    record: the strict edge line of rule a against that one picture, whatever STATE is. The reader flags nothing here."""
    forms = () if state == 'none' else (True,) if state == 'shimmer' else (False, True)
    clean = mark_guard.Clean(review)
    out = set()
    for key, record in judge_store.load(review).items():
        what = mark_guard.state_of(record)
        if what is None:
            continue
        meta = q.item(Path(review), key)
        col, row, label = meta['col'], meta['row'], str(record['base']).capitalize()
        gallery = [(str(colour).capitalize(), picture) for colour, pictures in clean.live(what) for picture in pictures]
        live, question = board[6 * row + col], [(label, mark_guard.question_cell(meta['files']['pre'], col, row))]
        if any(name == label for name, _ in gallery) and turn.tolerant_cell_match(live, label, gallery, bottom=row == 4) and all(
                turn.edge_line_ok(live, label, gallery, bottom=row == 4, shimmer=shimmer) for shimmer in forms) and turn.edge_line_ok(live, label, question, bottom=row == 4):
            out.add((col, row, label))
    return out
# --- by state: end


def live_before(clean_rune):
    """mark_guard.live as it was before round 3: the live cell against the picture of the question in the edge form of the BOARD, and with CLEAN_RUNE (round 2) also against the clean runes."""
    def live(cell, question, bottom=False, flagged=None, edge=None, rune=None, mask=None):
        ok = mark_guard.numbers(cell, question, bottom, None, edge)[3] and (edge != 'shimmer' or turn.edge_line_ok(cell, 'x', [('x', question)], bottom=bottom, shimmer=True))
        if ok and clean_rune:
            colour, state, clean = rune
            return mark_guard.judge_cell(cell, colour, state, clean, bottom, mask, edge)
        return ok, '' if ok else 'the live cell is not the picture of the question'
    return live


class Subset155(Board):
    # Each store has records of the app and 2 to 4 outlines; 88 has no other record that the guard has a reason to refuse, and 46 has no clean Fire. Without the comparison of round
    # 2 a mark opens on a board that differs as a whole (46, 49), on a shimmering board (49, 88) and on every board (25: a patch that gets brighter).
    SEEDS = (25, 46, 49, 88)
    # the guard with one test less, or an older one: each opens cells that `allowed` does not have
    WEAKER = {'without the clean rune': ('judge_cell', lambda *_: (True, '')), 'round 1': ('live', live_before(clean_rune=False)), 'round 2': ('live', live_before(clean_rune=True))}

    def setUp(self):
        super().setUp()
        opened = open_policy(self.tmp)
        opened.start()
        self.addCleanup(opened.stop)

        read_once(self)

    def fresh(self, seed):
        self.review = self.tmp / f'review-{seed}'
        shutil.copytree(self.TEMPLATE[0], self.review)
        self.keys = dict(self.TEMPLATE[1])

    def test_what_a_provisional_answer_opens_is_a_part_of_what_rule_a_takes_on_that_board_with_the_clean_runes(self):
        now = datetime.now(timezone.utc)
        count = dict.fromkeys(STATES + ('more with a looser state', 'app', 'allowed and not opened', *self.WEAKER), 0)
        for seed in self.SEEDS:
            self.fresh(seed)
            made, live = make_store(self, seed, now)
            count['app'] += any(': app ' in line for line in made)
            for name, environment in base.DEVICES if seed == 49 else base.DEVICES[:1]:      # the emulator lets every colour and state count; the fake phone has its policy
                with self.subTest(seed=seed, device=name), env(**environment):
                    here = by_state(self.review, live, now)
                    with base.without_the_guard():
                        without = by_state(self.review, live, now)
                    self.assertEqual(here['strict'], here['no state'], made)                       # (3)
                    cells_ = {state: {(col, row, colour) for col, row, colour, _ in here[state]} for state in here}
                    self.assertLessEqual(cells_['strict'], cells_['shimmer'], made)
                    self.assertLessEqual(cells_['shimmer'], cells_['none'], made)
                    for state in STATES:
                        may = allowed(self.review, live, state)
                        self.assertLessEqual(cells_[state], may, (state, made))                    # (1) the mark tests of rule a for that board, the live cell, the clean runes
                        self.assertLessEqual(cells_[state], {(col, row, colour) for col, row, colour, _ in without[state]}, (state, made))     # (2) never more than with the guard out
                        count[state] += len(cells_[state])
                        count['allowed and not opened'] += len(may - cells_[state])
                    count['more with a looser state'] += len(cells_['none'] - cells_['strict'])
                    if name == 'phone':
                        may = {state: allowed(self.review, live, state) for state in STATES}
                        for weaker, (function, stand_in) in self.WEAKER.items():
                            with patch.object(mark_guard, function, stand_in):
                                before = by_state(self.review, live, now)
                            count[weaker] += sum((col, row, colour) not in may[state] for state in STATES for col, row, colour, _ in before[state])
        # no empty proof: cells opened on each board, a looser state opened more somewhere, stores with records of the app, the witness rules closed a cell that the pixels allow,
        # and the proof fails with one of the two comparisons of the live cell less (the clean runes: round 2; the strict line against the question: round 3)
        self.assertGreaterEqual(count['strict'], 3, count)
        self.assertGreater(count['none'], count['strict'], count)
        self.assertGreaterEqual(count['more with a looser state'], 2, count)
        self.assertGreaterEqual(count['app'], 4, count)
        self.assertGreaterEqual(count['allowed and not opened'], 1, count)
        self.assertGreaterEqual(count['round 1'], 6, count)
        self.assertGreaterEqual(count['without the clean rune'], 1, count)
        self.assertGreaterEqual(count['round 2'], 1, count)

    def test_with_no_provisional_record_every_board_state_decides_the_same(self):
        now = datetime.now(timezone.utc)
        self.fresh(3)
        _, live = make_store(self, 3, now)
        (self.review / judge_store.STORE).unlink()                                                  # the answers of the user stay (seed 3: one more answer of the user)
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('the guard was asked')), patch.object(mark_guard, 'live', side_effect=AssertionError('the guard was asked')):
            for name, environment in base.DEVICES:
                with env(**environment):
                    found = [silent_recent(self.review, now, live, state) for state in (None,) + STATES]
                    self.assertTrue(all(rows == found[0] for rows in found), name)
                    self.assertGreaterEqual(len(found[0]), 6)
                    self.assertEqual(by_state(self.review, live, now), {state: [] for state in ('no state',) + STATES})


def silent_recent(review, now, board, state):
    with contextlib.redirect_stderr(io.StringIO()):
        return [(a['col'], a['row'], a['colour'], a['state']) for a in board_answers.recent(review, now, board=board, similar=turn.answer_pixels, edge=state)]


if __name__ == '__main__':
    unittest.main()
