"""Work order 145 round 3 (issue #123; review 145 round 2, N1): THE SUBSET. A stop never removes a witness, so for every store the cells that open are a
part of the cells that opened before review 145 (head e2561de), and a store with no record of the app is decided exactly as before.

`Maker` makes review stores (judge records and records of the app, agreeing and not, withdraws, verdicts on the PC, answers of the user, a status
written past the rules). `decisions` reads what the gate has for a store: the list of judge_store.current, rule b (board_answers.recent, the real function:
with the real pixel test of turn.py for each live board, with a test that every capture passes, and with the 10-minute window), KnownStates (covered,
lookup, kind_handling) and the verdict of decide, for each policy file and each device. `opens_more` lists what one reading opens and another does not.
The proof of the report uses these three with the REAL judge modules of e2561de: a scratch script makes 144 stores and reads each one with the modules
of each version, in a process of its own. The tests here do the same for a few stores in one process, against the list of e2561de as THIS code gives it
(judge_store.listed and base_decide: `list_of_e2561de`); the proof script also checks, store by store, that this list is the list of the real e2561de.
Temp review folders only: no phone, no model call, no service. The cases of the review are in test_judge_145_r3.py, the group in test_judge_145_group.py.
"""
import contextlib
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import random
import unittest
from unittest.mock import patch

import cv2

import ask_user
import judge_policy
import judge_store
import known_states as ks
import review_queue as q
from rune_data import cells, frame
from test_judge import env, silent, EMULATOR, FAKE, PHONE, MODEL, ORDINARY
from test_judge_79_phone import SecondCapture, MOVABLE
from test_judge_145_app import SHIPPED, SESSION, board_answers
from test_judge_145_r3 import Board, open_policy, ALWAYS, REAL, ORDER

ENVS = (('phone', PHONE), ('no serial', {}), ('emulator', EMULATOR), ('fake', FAKE))
ASKED_STATES = ('normal', 'enhanced', 'sticky', 'frozen')


# ------------------------------------------------------------------------------------------------ what the gate has for a store
def live_board(path):
    """The 30 cells of the frame at PATH as rule b gets them (90 x 90)."""
    return [cv2.resize(c, (90, 90), interpolation=cv2.INTER_AREA) for c in cells(frame(Path(path), True))]


def read(review, boards, now):
    """What the two readers give for the store REVIEW with the list of judge_store.current of this moment. BOARDS: {name: 30 cells} of the live boards.
    Rule b (board_answers.recent, the real function): for each live board with the REAL pixel test, for the first board with a test that every capture
    passes, and for the 10-minute window (no board). KnownStates (the real class): the items whose crop pixels are covered, lookup, kind_handling."""
    answers = lambda found: sorted([a['col'], a['row'], a['colour'], a['state'], (a['provisional'] or {}).get('key', 'user')] for a in found)
    out = {f'rule b, live board {name}': answers(board_answers.recent(review, now, board=board, similar=REAL)) for name, board in boards.items()}
    out['rule b, every capture passes'] = answers(board_answers.recent(review, now, board=next(iter(boards.values())), similar=ALWAYS))
    out['rule b, the 10-minute window'] = answers(board_answers.recent(review, now))
    rules = ks.KnownStates(review)
    items = sorted(path.name for path in (review / 'items').iterdir())
    out['covered'] = [key for key in items if rules.covered((review / 'items' / key / 'crop.png').read_bytes())[0]]
    out['lookup'] = {}
    for base in ORDER[:4]:
        for state in ASKED_STATES:
            rule = rules.lookup(base, state)
            out['lookup'][f'{base} {state}'] = [rule.token, rule.handling or None]
    out['kind'] = {state: rules.kind_handling(state)[0] for state in ASKED_STATES}
    return out


def decisions(review, boards, now, policies, seen=None):
    """{'policy / device': what the gate has}: read() and the list of judge_store.current (`keys`) and the records for which decide says "counts" (`verdict`),
    for each policy file of POLICIES ((name, path), ...) and each device of ENVS. It uses only what the judge modules had at e2561de, so the proof script
    of the report runs it with the modules of each version. No use is logged (the store is read only).
    SEEN ({list of keys: read()}): the readers are functions of the store and of the list, so one reading serves each device with the same list; a caller
    that reads ONE store two times in one process (the tests below) gives the same dict to both calls."""
    out, seen = {}, {} if seen is None else seen
    review = Path(review)
    for policy_name, policy_file in policies:
        for env_name, environment in ENVS:
            with env(**environment), patch.object(judge_policy, 'POLICY_FILE', Path(policy_file)), patch.object(judge_store, 'log_use', lambda *a, **k: ''), \
                    contextlib.redirect_stderr(io.StringIO()):
                pairs, klass = judge_store.current(review)
                keys = tuple(sorted(record['key'] for record, _ in pairs))
                if keys not in seen:
                    seen[keys] = read(review, boards, now)
                policy = judge_policy.effective()[0]
                verdict = sorted(key for key, record in judge_store.load(review).items()
                                 if policy is not None and record['status'] == 'provisional' and judge_store.decide(review, record, policy, klass)[0])
            out[f'{policy_name} / {env_name}'] = dict(seen[keys], keys=list(keys), verdict=verdict)
    return out


NO_CALLER = ('kind', 'normal')   # KnownStates.kind_handling('normal'): see opens_more


def opens_more(new, old, no_caller=False):
    """[(policy / device, reader, what)]: everything that the decisions NEW open and the decisions OLD do not. [] = NEW is a subset of OLD.
    ONE reading is left out unless NO_CALLER is true: kind_handling('normal'). No caller asks it (special_cells asks the kinds sticky, shot, frozen, iced,
    position, blessed, thorn and race_badge), and it is the one place where a provisional answer changed what a USER answer says: the reader has no
    disagreement check for the state `normal`, so before review 145 a judge answer `<type> normal` with another handling made the kind that a user
    answer gave ambiguous. When such a judge answer is stopped, the kind is the handling of the user answer again (the test
    `Group.test_the_kind_normal_of_a_user_answer...` of test_judge_145_group.py pins it; the store cannot keep this effect, it has no say about a user
    answer)."""
    more = []
    for config, mine in new.items():
        for name, value in mine.items():
            before = old[config][name]
            if isinstance(value, dict):   # lookup, kind: a rule that NEW gives must be the rule of OLD
                more += [(config, name, f'{k}: {v} (before: {before[k]})') for k, v in value.items()
                         if v not in (None, [None, None]) and v != before[k] and (no_caller or (name, k) != NO_CALLER)]
            else:
                more += [(config, name, entry) for entry in value if entry not in before]
    return more


# ------------------------------------------------------------------------------------------------ the generator
class Maker:
    """Makes review stores under ROOT for the subset proof. One board A of `Coloured` and five more captures (the frames are made once and shared):
      a1      the board A;                       a1copy  the same file in another folder (the same frame: another item of the same capture and cell);
      a2      the board A again, cell 0,0 with other pixels (the same rune on another capture; rule b does not take it for the live board A);
      a3      the board A again, another cell changed a little (the same rune AND the same pixels; rule b takes it for the live board A);
      n1      a NEW board on which cell 0,0 has EXACTLY the pixels of a1 (equal pixels, another rune);
      n2      a NEW board on which cell 0,0 has other pixels (the same cell position, another rune).
    Nine items: cell 0,0 on each of the six frames, cell 1,0 on a1 and a2 (the same rune AND the same pixels), cell 2,0 on a1.
    A store gets 5 to 14 acts in a random order: a judge answer, an answer of the app (often the answer of a judge record of that cell position: "agrees"),
    a withdraw in the app, a `wrong` on the PC, an answer of the user, a status written past the rules. An act that the store refuses is left out."""

    ITEMS = (('a1', (0, 0)), ('a2', (0, 0)), ('a3', (0, 0)), ('a1copy', (0, 0)), ('n1', (0, 0)), ('n2', (0, 0)), ('a1', (1, 0)), ('a2', (1, 0)), ('a1', (2, 0)))
    JUDGE = (('normal',) * 3 + ('enhanced',) * 2 + ('sticky', 'frozen'), (ORDINARY,) * 3 + ('do not touch', MOVABLE))
    APP = (('normal',) * 2 + ('enhanced', 'sticky'), (ORDINARY,) * 3 + ('do not touch',))

    def __init__(self, root, png):
        self.root = Path(root)
        self.PNG = png   # SecondCapture.capture reads it
        self.frames = {}
        for name, board, cell, delta in (('a1', '', None, 0), ('a1copy', '', None, 0), ('a2', 'same', (0, 0), 40), ('a3', 'same', (5, 3), 6),
                                         ('n1', 'new', (0, 0), 0), ('n2', 'new2', (5, 4), 0)):
            path = self.root / 'frames' / name / 'ref.png'
            path.parent.mkdir(parents=True, exist_ok=True)
            if not board:
                path.write_bytes(png)
            else:
                SecondCapture.capture(self, 'ref.png', path.parent, board, cell, delta)
            self.frames[name] = path

    def boards(self):
        """{name: 30 cells} of the three boards that a turn can see: A, and the two new boards."""
        return {name: live_board(self.frames[name]) for name in ('a1', 'n1', 'n2')}

    def answer(self, rng, cell, says):
        return dict(base=ORDER[cell[0]] if rng.random() < 0.7 else rng.choice(ORDER), states=[rng.choice(says[0])], handling=rng.choice(says[1]))

    def ask(self, number):
        """(review folder, [item key] in the order of ITEMS) of the new store NUMBER: the nine questions, no answer yet."""
        review = self.root / f'store-{number:03d}' / 'review'
        return review, [ask_user.ask(self.frames[name].parent, [f'{cell[0]},{cell[1]}'], image='ref.png', review=review)[1][0] for name, cell in self.ITEMS]

    def store(self, number, seed, app=True):
        """(review folder, the acts that the store took) of the store NUMBER, made from SEED. APP false: no act of the app."""
        rng = random.Random(seed)
        review, keys = self.ask(number)
        done = []
        for _ in range(rng.randint(5, 14)):
            n = rng.randrange(len(keys))
            key, cell = keys[n], self.ITEMS[n][1]
            act = rng.choices(('judge', 'app', 'withdraw', 'wrong', 'user', 'past'), (40, 32 if app else 0, 6 if app else 0, 8, 5, 3))[0]
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    if act == 'judge':
                        said = dict(self.answer(rng, cell, self.JUDGE), confidence=rng.choice((0.95, 0.95, 0.95, 0.9, 0.5)), reason='made')
                        judge_store.put(review, judge_store.make_record(key, MODEL, said))
                    elif act == 'app':
                        said = self.answer(rng, cell, self.APP)
                        there = [r for k, r in judge_store.load(review).items() if not judge_store.is_app(r) and self.ITEMS[keys.index(k)][1] == cell]
                        if there and rng.random() < 0.4:   # "agrees": the answer of a judge record for this cell position
                            one = rng.choice(there)
                            said = dict(base=one['base'], states=list(one['states']), handling=one['handling'])
                        judge_store.put(review, judge_store.make_app_record(key, said, SESSION, f'f{n}', cell))
                    elif act == 'withdraw':
                        judge_store.withdraw_app(review, key, SESSION)
                    elif act == 'wrong':
                        if (judge_store.load(review).get(key) or {}).get('status') != 'provisional':
                            continue
                        judge_store.mark_wrong(review, key)
                    elif act == 'user':
                        said = self.answer(rng, cell, self.JUDGE)
                        q.human_label(review, key, dict(base=said['base'], state=said['states'], handling=said['handling']))
                    else:
                        if judge_store.set_status(review, key, rng.choice(('provisional', 'superseded', 'confirmed'))) is None:
                            continue
            except (ValueError, OSError):
                continue
            done.append((act, self.ITEMS[n][0], cell))
        return review, done


def list_of_e2561de(review, env=None, path=None, serial=None):
    """judge_store.current as it was before review 145 (head e2561de): the list of judge_store.listed, with no stop and no filter. The proof script of the
    report compares the real code of e2561de with this list on each of its stores."""
    policy, klass, _ = judge_policy.effective(None, path, env, serial)
    if policy is None or not judge_store.paths(review)[0].is_file():
        return [], klass
    return [(record, row) for record, row, _ in judge_store.listed(review, policy, klass)], klass


# ------------------------------------------------------------------------------------------------ the tests
class NoApp(Board):
    def test_with_no_record_of_the_app_the_list_is_the_list_of_e2561de(self):
        """The shapes of T1, T2 and of the group test with NO record of the app: nothing is stopped, the list is listed(), and the readers decide alone."""
        self.judge_on(self.ask(0, 0), 'fire')
        self.judge_on(self.again(), 'fire', ['enhanced'])
        self.judge_on(self.again((0, 0), 'new'), 'water', ['frozen'], 'do not touch')
        self.judge_on(self.ask(1, 0), 'light', ['frozen'], MOVABLE)
        self.judge_on(self.ask(2, 0), 'wood', ['sticky'], 'do not touch')
        self.judge_on(self.again((2, 0)), 'wood', ['sticky'], MOVABLE)
        self.judge_on(self.ask(3, 0), 'water', confidence=0.5)                                           # below the threshold: in no list
        for policy_file in (SHIPPED, self.opened):
            policy = judge_policy.load(policy_file)
            for klass, count in (('emulator', 6), ('fake', 6), ('phone', 1)):
                listed = [row['id'] for _, row, _ in judge_store.listed(self.review, policy, klass)]
                self.assertEqual(len(listed), count, klass)
                self.assertEqual(judge_store.stopped(self.review, policy, klass), {})
                self.assertEqual(judge_store.stopped(self.review, policy, klass, app_known=False), {})
                (pairs, err) = silent(judge_store.usable, self.review, policy, klass)
                self.assertEqual(([r['key'] for r, _ in pairs], err), (listed, ''))
                for key in listed:
                    self.assertEqual(judge_store.decide(self.review, judge_store.load(self.review)[key], policy, klass), (True, ''))
        boards = {'a1': self.board()}
        now = datetime.now(timezone.utc) + timedelta(seconds=1)
        policies = (('closed', SHIPPED), ('open', self.opened))
        seen = {}
        with patch.object(judge_store, 'current', list_of_e2561de), patch.object(judge_store, 'decide', judge_store.base_decide):
            before = decisions(self.review, boards, now, policies, seen)
        self.assertEqual(len(seen), 2)                                                                    # the list of the phone, and the list of the emulator and the fake phone
        with patch.object(ks, 'KnownStates', side_effect=AssertionError('the same list: nothing is read again')):
            self.assertEqual(decisions(self.review, boards, now, policies, seen), before)


class Subset(Board):
    STORES = (0, 3, 50)   # of the 144 stores of the proof: one with no act of the app, and two in which the head of round 2 opened more than e2561de

    def test_for_made_stores_the_cells_that_open_are_a_part_of_the_cells_that_open_with_the_list_of_e2561de(self):
        """`Maker` stores (the generator of the proof in the report; there: 144 stores against the real code of e2561de). Here: three of them against the list
        of e2561de as this code gives it (judge_store.listed, base_decide), through the real readers. A store with no record of the app: equal.
        In store 3 a stopped judge answer held a kind and a pixel hash in KnownStates, in store 50 it held a cell at rule b: with a stop that removes
        the witness this test fails on each of the two."""
        maker = Maker(self.tmp / 'made', self.PNG)
        boards = dict(a1=maker.boards()['a1'])
        policies = (('closed', SHIPPED), ('open, phone with two states', open_policy(self.tmp / 'open-two.json', ('normal', 'enhanced'))))
        more, changed = {}, 0
        for number in self.STORES:
            review, acts = maker.store(number, 14500 + number, app=number % 6 != 0)   # the seed and the switch of the proof script
            now = datetime.now(timezone.utc) + timedelta(seconds=1)
            seen = {}
            new = decisions(review, boards, now, policies, seen)
            with patch.object(judge_store, 'current', list_of_e2561de), patch.object(judge_store, 'decide', judge_store.base_decide):
                old = decisions(review, boards, now, policies, seen)
            more[number] = opens_more(new, old)[:4]
            if not any(judge_store.is_app(r) for r in judge_store.load(review).values()):
                self.assertEqual(new, old, (number, acts))
            changed += new != old
        self.assertEqual(more, {number: [] for number in self.STORES})
        self.assertEqual(changed, 2)                                                                      # in each store with records of the app a stop changed a decision


if __name__ == '__main__':
    unittest.main()
