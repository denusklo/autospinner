"""Work order 155 (issue #135): THE SUBSET for the board state. For every made store, device class and board state, the cells that a provisional answer opens at rule b are

  (1) a part of the cells that the mark tests of rule a do not stop on a board of that state (`allowed`: the real functions of turn.py, with the clean runes of the user as
      the gallery, for the picture of the question and for the live cell; the reader flags nothing on the made board), and
  (2) a part of what opens with the guard taken out (review 148, M2: the witness rules), and
  (3) with the state `strict` exactly what opens with no state (the code before this order), and never fewer with a looser state.
And every decision that has no board state (rule b with no state, the 10-minute window, the cover, the kinds, the lookups) is the decision of the code before this order: the
proof script of the report reads the same stores with the REAL modules of master 0aa0bd8 (the text of test_mark_guard_subset.decisions runs there unchanged).

`make_store` here is the generator of test_mark_guard_subset with records of the source `app` too (review 148 round 2, R2-L4; the entry of the app is open in a temp copy of
the policy, as in test_mark_guard_ask.AppRecord). Temp review folders only: no phone, no model call, no service, no recordings.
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

import judge_policy
import judge_store
import mark_guard
import review_queue as q
from test_judge import env, ORDINARY
from test_mark_guard import Board, MARKED, OUTLINED, PLAIN, board_answers, turn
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


def make_store(board, seed, now):
    """The store of test_mark_guard_subset.make_store for SEED, and for two seeds of three also one or two records of the source `app` (an answer of the user in the phone
    app for one cell of one capture: normal or enhanced, with the true colour or another one). Returns the list of what was made."""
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
    return made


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
    """The cells of the live BOARD that the mark tests of RULE A do not stop on a board of STATE, for some provisional record of the store about that cell: with the real
    functions of turn.py (tolerant_cell_match; edge_line_ok unless STATE is none, in the shimmer form for shimmer; on a strict board BOTH forms, the stricter option of the
    guard), (a) the picture of the question (the crop of the item, reduced) against the clean runes that the user confirmed for the answered colour and state, and (b) the
    live cell against the cell of the frame of the question. The reader flags nothing on the made boards."""
    forms = () if state == 'none' else (True,) if state == 'shimmer' else (False, True)
    clean = mark_guard.Clean(review)
    out = set()
    for key, record in judge_store.load(review).items():
        what = mark_guard.state_of(record)
        if what is None:
            continue
        meta = q.item(Path(review), key)
        col, row = meta['col'], meta['row']
        label = str(record['base']).capitalize()
        gallery = [(str(colour).capitalize(), cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)) for colour, crop in clean(what)]
        crop = cv2.resize(cv2.imread(str(Path(review) / 'items' / key / 'crop.png')), (90, 90), interpolation=cv2.INTER_AREA)
        question, live = mark_guard.question_cell(meta['files']['pre'], col, row), board[6 * row + col]
        if all((turn.tolerant_cell_match(cell, label, examples, bottom=row == 4) and all(turn.edge_line_ok(cell, label, examples, bottom=row == 4, shimmer=shimmer) for shimmer in forms))
               for cell, examples in ((crop, gallery), (live, [(label, question)]))) and any(name == label for name, _ in gallery):
            out.add((col, row))
    return out
# --- by state: end


class Subset155(Board):
    SEEDS = (0, 1, 2, 5, 10)    # a quiet store (0), a store without a clean Fire (1), an answer of the user (10), records of the app (1, 2, 5, 10)

    def setUp(self):
        super().setUp()
        opened = open_policy(self.tmp)
        opened.start()
        self.addCleanup(opened.stop)

    def fresh(self, seed):
        self.review = self.tmp / f'review-{seed}'
        shutil.copytree(self.TEMPLATE[0], self.review)
        self.keys = dict(self.TEMPLATE[1])

    def test_what_a_provisional_answer_opens_is_a_part_of_what_rule_a_does_not_stop_on_that_board(self):
        now = datetime.now(timezone.utc)
        count = dict.fromkeys(STATES + ('more with a looser state', 'app', 'allowed and not opened'), 0)
        for seed in self.SEEDS:
            self.fresh(seed)
            made = make_store(self, seed, now)
            count['app'] += any(': app ' in line for line in made)
            for name, environment in base.DEVICES if seed == 2 else base.DEVICES[:2]:   # the fake phone has the policy of the emulator: one store is read with it
                with self.subTest(seed=seed, device=name), env(**environment):
                    here = by_state(self.review, self.SMALL, now)
                    with base.without_the_guard():
                        master = base.decisions(self.review, self.SMALL, now)['rule b, the live board']
                    without_guard = {(col, row) for col, row, _, who in master if who == 'judge'}
                    cells_ = {state: {(col, row) for col, row, _, _ in here[state]} for state in here}
                    self.assertEqual(here['strict'], here['no state'], made)                       # (3) strict = no state = the code before this order
                    self.assertLessEqual(cells_['strict'], cells_['shimmer'], made)
                    self.assertLessEqual(cells_['shimmer'], cells_['none'], made)
                    for state in STATES:
                        may = allowed(self.review, self.SMALL, state)
                        self.assertLessEqual(cells_[state], may, (state, made))                    # (1) the mark tests of rule a for that board
                        self.assertLessEqual(cells_[state], without_guard, (state, made))          # (2) never more than with the guard out
                        count[state] += len(cells_[state])
                        count['allowed and not opened'] += len(may - cells_[state])
                    count['more with a looser state'] += len(cells_['none'] - cells_['strict'])
        # no empty proof: cells opened on each board, a looser state opened more somewhere, stores with records of the app, and the witness rules closed a cell that the pixels allow
        self.assertGreaterEqual(count['strict'], 3, count)
        self.assertGreater(count['none'], count['strict'], count)
        self.assertGreaterEqual(count['more with a looser state'], 2, count)
        self.assertGreaterEqual(count['app'], 4, count)
        self.assertGreaterEqual(count['allowed and not opened'], 1, count)

    def test_with_no_provisional_record_every_board_state_decides_the_same(self):
        now = datetime.now(timezone.utc)
        self.fresh(3)
        make_store(self, 3, now)
        (self.review / judge_store.STORE).unlink()                                                  # the answers of the user stay (seed 3: one more answer of the user)
        with patch.object(mark_guard, 'verdict', side_effect=AssertionError('the guard was asked')), patch.object(mark_guard, 'live', side_effect=AssertionError('the guard was asked')):
            for name, environment in base.DEVICES:
                with env(**environment):
                    found = [silent_recent(self.review, now, self.SMALL, state) for state in (None,) + STATES]
                    self.assertTrue(all(rows == found[0] for rows in found), name)
                    self.assertGreaterEqual(len(found[0]), 6)
                    self.assertEqual(by_state(self.review, self.SMALL, now), {state: [] for state in ('no state',) + STATES})


def silent_recent(review, now, board, state):
    with contextlib.redirect_stderr(io.StringIO()):
        return [(a['col'], a['row'], a['colour'], a['state']) for a in board_answers.recent(review, now, board=board, similar=turn.answer_pixels, edge=state)]


if __name__ == '__main__':
    unittest.main()
