"""Work order 148 round 2 (issue #125; review 148, M2): THE SUBSET. A record that the mark guard refuses is never an answer and stays a witness, so for every store the
things that open with the guard are a part of the things that open on master 494f686 (no guard), and a store with no refused record is decided exactly as on master.

`make_store` makes a review store from a seed: judge records for marked and for clean cells of the board of test_mark_guard.Board, on three captures of the board, with
answers that agree and that do not (colours, states, handlings), in a given order of time; sometimes the user changes or adds an answer. `decisions` reads what the gate has
for a store on the device of the environment: rule b with the real pixel test for the live board, rule b with the 10-minute window, and KnownStates (covered, the kinds, the
lookups). `opens_more` lists what one reading opens and another does not.
The proof of the report uses these three with the REAL modules of master 494f686: a scratch script makes the stores once and reads each one with the modules of each version,
in a process of its own (the text of `decisions` between its two marker lines runs there unchanged: it uses only what master has). The tests here do the same for a few stores
in one process, against master as THIS code gives it: the guard taken out in memory (mark_guard.verdict and mark_guard.live say yes). The proof script also checks, store by
store, that this stand-in reads as the real master does.
Temp review folders only: no phone, no model call, no service, no recordings.
"""
import contextlib
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import random
import shutil
import unittest
from unittest.mock import patch

import judge_store
import known_states as ks
import mark_guard
import review_queue as q
from test_judge import env, EMULATOR, FAKE, PHONE, ORDINARY
from test_mark_guard import Board, MARKED, OPEN, OUTLINED, PLAIN, dotted, board_answers, turn

DEVICES = (('phone', PHONE), ('emulator', EMULATOR), ('fake', FAKE))
OTHERS = [(3, 1, 'light'), (4, 1, 'light'), (5, 1, 'fire'), (4, 2, 'heart')]       # the Light under the no-entry sign, the glowing Light, the burning Fire, the grid overlay
COLOURS = ('water', 'fire', 'wood', 'light', 'dark', 'heart')
SAID = [['normal']] * 6 + [['enhanced']] * 2 + [['position'], ['sticky'], ['weathered'], ['enhanced', 'race_mark']]
HANDLINGS = [ORDINARY] * 5 + ['do not touch', 'unknown']


def make_store(board, seed, now):
    """Judge records in the store of BOARD (a test of test_mark_guard.Board: the user confirmed six clean runes), drawn from SEED; their times end before NOW. Each fourth
    seed makes a QUIET store: only answers that the guard has no reason to refuse (a plain rune with its true colour and the state normal, on a capture where it is plain).
    Returns the list of what was made (for the message of a failing test)."""
    rng = random.Random(seed)
    quiet = seed % 4 == 0
    runs = [board.RUN, board.second_capture(f'b{seed}', mark=1), board.second_capture(f'c{seed}', change={(2, 0): dotted(board.SMALL[2], 32)}, mark=2)]
    made = []
    if not quiet and seed % 5 == 1:      # the user has no clean Fire any more: a provisional Fire / normal has nothing to be compared with
        q.human_label(board.review, board.keys[(3, 0)], dict(base='fire', state=['enhanced'], handling=ORDINARY))
        made.append('the user calls his Fire enhanced')
    places = [(run, cell) for run in range(2 if quiet else 3) for cell in (PLAIN if quiet else MARKED + PLAIN + OUTLINED + OTHERS)]
    rng.shuffle(places)
    count = rng.randint(1, 6)
    if rng.random() < 0.6:               # two answers about ONE rune on two captures: the pairs that rule b and the clash rule of the cover decide
        other = next(place for place in places[1:] if place[1] == places[0][1])
        places.remove(other)
        places.insert(1, other)
        count = max(count, 2)
    for n, (run, (col, row, colour)) in enumerate(places[:count]):
        if quiet:
            base, states, handling = colour, ['normal'], ORDINARY
        else:
            base = colour if rng.random() < 0.7 else rng.choice(COLOURS)
            states, handling = rng.choice(SAID), rng.choice(HANDLINGS)
        when = (now - timedelta(seconds=300 - 10 * n)).isoformat(timespec='seconds')
        try:
            board.judged_on(runs[run], col, row, base, states, handling, when=when)
            made.append(f'capture {run} cell {col},{row}: {base} {";".join(states)} / {handling}')
        except judge_store.StoreError as error:
            made.append(f'capture {run} cell {col},{row}: not stored ({str(error)[:60]})')
    if not quiet and seed % 7 == 3:      # the user answers one of the asked cells himself
        col, row, colour = rng.choice(MARKED + PLAIN)
        board.user(col, row, colour, 'normal')
        made.append(f'the user answers {col},{row}')
    return made


# --- decisions: begin (the proof script runs this text with the modules of master 494f686: it uses nothing that master does not have)
def decisions(review, board, now):
    """What the gate has for the store REVIEW on the device of the environment, as plain data. BOARD: the 30 cells of the live board (90 x 90). NOW: the time of the reading.
    Rule b: board_answers.recent and match for each cell, with the real pixel test for the live board, and with the 10-minute window. KnownStates: the items whose crop pixels
    are covered, the handling of each kind, the token of each lookup. No use is logged: the store is read only."""
    import inspect
    more = dict(flagged=lambda: False) if 'flagged' in inspect.signature(board_answers.match).parameters else {}   # the reader flags no cell of the live board
    out = {}
    with patch.object(judge_store, 'log_use', lambda *a, **k: ''), contextlib.redirect_stderr(io.StringIO()):
        readings = (('rule b, the live board', board_answers.recent(review, now, board=board, similar=turn.answer_pixels), lambda row: lambda cell, small: turn.answer_pixels(cell, small, row == 4)),
                    ('rule b, the 10-minute window', board_answers.recent(review, now), lambda row: lambda cell, small: turn.answer_pixels(cell, small, row == 4)))
        refused = sum(len(getattr(found, 'guard', {})) for _, found, _ in readings)
        for name, found, similar in readings:
            out[name] = []
            for n in range(30):
                said = board_answers.match(found, board[n], n % 6, n // 6, None, similar(n // 6), **more)
                if said:
                    out[name].append([n % 6, n // 6, said[1], 'judge' if said[0].startswith('PROVISIONAL') else 'user'])
        rules = ks.KnownStates(review)
        refused += len(getattr(rules, 'guard_refused', {}))
        items = sorted(path.name for path in (Path(review) / 'items').iterdir())
        out['covered'] = [key for key in items if rules.covered((Path(review) / 'items' / key / 'crop.png').read_bytes())[0]]
        out['kind'] = {state: rules.kind_handling(state)[0] for state in ('normal', 'enhanced', 'position', 'sticky', 'weathered', 'race_mark')}
        out['lookup'] = {f'{base} {state}': rules.lookup(base, state).token for base in ('water', 'fire', 'wood', 'light', 'dark', 'heart')
                         for state in ('normal', 'enhanced', 'position', 'sticky', 'weathered')}
    out['refused by the guard'] = refused
    return out


def opens_more(one, other):
    """What the reading ONE opens and the reading OTHER does not (both from decisions): [] when ONE is a part of OTHER."""
    more = []
    for name in ('rule b, the live board', 'rule b, the 10-minute window', 'covered'):
        more += [f'{name}: {entry}' for entry in one[name] if entry not in other[name]]
    for name in ('kind', 'lookup'):
        more += [f'{name} {key}: {value}' for key, value in one[name].items() if value is not None and value != other[name][key]]
    return more


def same(one, other):
    """True when the two readings decide the same (the count of refusals is not a decision)."""
    return all(one[name] == other[name] for name in one if name != 'refused by the guard')
# --- decisions: end


def without_the_guard():
    """Master as this code gives it: the two functions of the guard that can refuse say yes."""
    stack = contextlib.ExitStack()
    stack.enter_context(patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN))
    stack.enter_context(patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None, edge=None, **_: OPEN))
    return stack


class Subset(Board):
    SEEDS = (0, 1, 2, 3, 5, 10)    # two quiet stores (0, 4 would be the next), one without a clean Fire (1), one with an answer of the user (3, 10), the rest mixed

    def fresh(self, seed):
        """A new copy of the store of the user's answers for one made store."""
        self.review = self.tmp / f'review-{seed}'
        shutil.copytree(self.TEMPLATE[0], self.review)
        self.keys = dict(self.TEMPLATE[1])

    def test_what_opens_with_the_guard_is_a_part_of_what_opens_on_master_and_a_quiet_store_is_equal(self):
        now = datetime.now(timezone.utc)
        refused = quiet = closed = opened = 0
        for seed in self.SEEDS:
            self.fresh(seed)
            made = make_store(self, seed, now)
            for name, environment in DEVICES[:2] if seed else DEVICES:      # the fake phone has the policy of the emulator: one store is read with it
                with self.subTest(seed=seed, device=name), env(**environment):
                    here = decisions(self.review, self.SMALL, now)
                    with without_the_guard():
                        master = decisions(self.review, self.SMALL, now)
                    self.assertEqual(master['refused by the guard'], 0)
                    self.assertEqual(opens_more(here, master), [], made)
                    if here['refused by the guard']:
                        refused += 1
                        closed += bool(opens_more(master, here))
                    else:
                        quiet += 1
                        self.assertTrue(same(here, master), made)
                    opened += any(entry[3] == 'judge' for entry in here['rule b, the live board'])
        # no empty proof: the guard refused in some readings and not in others, it closed something that master opens, and a judge answer still opened a cell
        self.assertGreaterEqual(refused, 3)
        self.assertGreaterEqual(quiet, 3)
        self.assertGreaterEqual(closed, 2)
        self.assertGreaterEqual(opened, 2)

    def test_opens_more_and_same_see_a_difference(self):
        one = {'rule b, the live board': [[2, 0, 'Water', 'judge']], 'rule b, the 10-minute window': [], 'covered': ['k1'], 'kind': {'position': ORDINARY}, 'lookup': {'water normal': 'w'},
               'refused by the guard': 0}
        other = {'rule b, the live board': [], 'rule b, the 10-minute window': [], 'covered': [], 'kind': {'position': None}, 'lookup': {'water normal': None}, 'refused by the guard': 2}
        self.assertEqual(opens_more(other, one), [])
        self.assertEqual(len(opens_more(one, other)), 4)
        self.assertFalse(same(one, other))
        self.assertTrue(same(one, dict(one, **{'refused by the guard': 5})))
        self.assertEqual(opens_more(dict(one, kind={'position': 'do not touch'}), one), ['kind position: do not touch'])   # another handling is not "a part"


if __name__ == '__main__':
    unittest.main()
