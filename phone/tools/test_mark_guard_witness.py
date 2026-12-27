"""Work order 148 round 2 (issue #125; review 148, M2): a record that the mark guard refuses is never an answer and stays a WITNESS.

The cases of the review (S1, S1c at rule b; S3 / S4 at the cover) and the stricter options, each on the emulator and on the fake phone (and on the phone where the case can
be reached there), each beside master as this code gives it (the guard taken out in memory). The subset proof on made stores is in test_mark_guard_subset.py.
The board `Board` and the fixtures come from test_mark_guard.py. No phone, no model call, no recordings.
"""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import judge_store
import known_states as ks
import mark_guard
import review_queue as q
from test_judge import env, silent, EMULATOR, FAKE, PHONE, ORDINARY
from test_mark_guard import Board, MARKED, NO_FLAG, OPEN, OUTLINED, dotted, board_answers, turn


class Witness(Board):
    """Review 148, M2 (the decision of the commander, as for order 145: a stop never removes a witness). A record that the guard refuses is never an answer, but it still
    speaks against another provisional record, as on master: rule b (two answers for one cell that disagree give no answer) and the cover (the clash rule). Round 1 took the
    refused record out first, so the other one counted: on the emulator and the fake phone a cell opened that master refuses."""

    WHEN = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    def at(self, minutes):
        return (self.WHEN + timedelta(minutes=minutes)).isoformat(timespec='seconds')

    def provisional(self, found):
        return sorted((a['col'], a['row'], a['colour'], a['state']) for a in found if a['provisional'])

    def test_rule_b_two_judge_answers_for_one_cell_that_disagree_give_no_answer(self):
        """S1 and S1c of the review: the plain Water 2,0 asked on two captures of the unchanged board."""
        for first in (dict(base='water', states=['enhanced']), dict(base='fire', states=['normal'])):      # each one is refused by the guard (no clean enhanced Water; no Fire)
            with self.subTest(first=first):
                run = self.second_capture(f"run-{first['base']}")
                self.judged_on(run, 2, 0, **first)
                self.judged(2, 0, 'water', ['normal'], confidence=0.95)                                   # the second answer: true, and the picture is clean
                for environment in (EMULATOR, FAKE):
                    found, _ = self.recent(**environment)
                    self.assertEqual(self.provisional(found), [], environment)                             # as on master: no answer for the cell
                    self.assertIn((2, 0), found.guard)
                    self.assertIsNone(board_answers.match(found, self.SMALL[2], 2, 0, 'Water', turn.answer_pixels, flagged=NO_FLAG))
                    with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):      # master (the guard out): the two answers disagree, no answer
                        self.assertEqual(self.provisional(self.recent(**environment)[0]), [])
                self.user_says(MARKED, OUTLINED)
                with self.assertRaises(turn.Stop) as stop:
                    self.ordinary(unknown=[(2, 0)], **EMULATOR)
                self.assertTrue(str(stop.exception).startswith('unknown_or_special_cell:2,0: a provisional answer was refused: mark guard'), str(stop.exception))

    def test_rule_b_a_cell_with_a_refused_record_takes_no_provisional_answer_also_when_the_other_one_agrees(self):
        """The stricter option. Two captures of one rune, both answers say Water / normal (so both pass the policy of the PHONE). On the second capture the rune has a faint
        outline: that record is refused. Master takes the cell (two answers that agree). Here the cell takes no provisional answer: the user decides."""
        run = self.second_capture(change={(2, 0): dotted(self.SMALL[2], 32)})
        self.judged_on(run, 2, 0, 'water')
        self.judged(2, 0, 'water', ['normal'], confidence=0.95)
        for environment in (PHONE, EMULATOR, FAKE):
            found, _ = self.recent(**environment)
            self.assertEqual(self.provisional(found), [], environment)
            self.assertIn('weak pixels in one edge line', found.guard[(2, 0)])
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):
                self.assertEqual(self.provisional(self.recent(**environment)[0]), [(2, 0, 'Water', 'normal')] * 2)   # master
        self.user(2, 0, 'water', 'normal')                                                                # the answer of the user still wins
        found, _ = self.recent()
        self.assertEqual([(a['col'], a['row']) for a in found if not a['provisional'] and (a['col'], a['row']) == (2, 0)], [(2, 0)])

    def test_the_cover_a_refused_record_still_drops_a_later_record_for_the_same_pixels(self):
        """S3 / S4 of the review: an earlier record for the pixels of 2,0 that the guard refuses (Water / enhanced: the user confirmed no enhanced Water), a later record
        Water / position for the same pixels on another capture. Master keeps the older one and drops the later one: the kind `position` has no answer."""
        self.judged_on(self.RUN, 2, 0, 'water', ['enhanced'], when=self.at(0))
        self.judged_on(self.second_capture(), 2, 0, 'water', ['position'], when=self.at(1))
        for environment in (EMULATOR, FAKE):
            rules, err = self.rules(**environment)
            self.assertEqual(rules.kind_handling('position'), (None, 'no user answer for the state position'), environment)
            self.assertEqual(rules.lookup('water', 'position').token, None)
            self.assertEqual(rules.lookup('water', 'enhanced').token, None)                               # the refused record itself names nothing
            self.assertFalse(rules.covered(self.png(2, 0))[0])
            self.assertEqual(len(rules.guard_refused), 1)
            self.assertIn('dropped: it disagrees with a saved answer for the same pixels', err)
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):              # master (the guard out): the same answer for `position`
                self.assertEqual(self.rules(**environment)[0].kind_handling('position')[0], None)
        with env(**PHONE):                                                                                # on the phone no such state counts: nothing to drop, nothing opens
            self.assertEqual(judge_store.current(self.review)[0], [])

    def test_the_cover_pixels_with_a_refused_record_take_no_provisional_answer(self):
        """The stricter option, as at rule b: the same pixels on two captures; the earlier record is refused (the reader flags the cell on that frame), the later one agrees
        with it. Master covers the pixels. Here they are not covered: the user decides."""
        self.judged_on(self.RUN, 2, 0, 'water', when=self.at(0))
        run = self.second_capture()
        self.judged_on(run, 2, 0, 'water', when=self.at(1))
        frames = {str((self.RUN / 'ref.png').resolve()): {(2, 0): 'Water+'}}      # the item of a question names its frame by the resolved path
        with patch.object(mark_guard, 'frame_flags', lambda path: frames.get(str(path), {})):
            for environment in (PHONE, EMULATOR, FAKE):
                rules, _ = self.rules(**environment)
                self.assertEqual(rules.covered(self.png(2, 0)), (False, 'a provisional answer for these pixels was refused: mark guard: the reader flags the cell on the frame of the '
                                                                        'question (Water+); a provisional answer never stands in for the reader'), environment)
                self.assertEqual(rules._prov_crops, {})
        rules, _ = self.rules()                                                                           # the reader flags nothing: both records count, the pixels are covered
        self.assertEqual(silent(rules.covered, self.png(2, 0))[0], OPEN)
        self.assertIn(rules._prov_crops[ks.crop_hash(self.png(2, 0))]['key'], judge_store.load(self.review))

    def test_the_cover_a_refused_record_still_votes_on_the_handling_of_its_state(self):
        """The kind `normal` has no clash rule on master. A provisional Fire / normal with the handling `do not touch` (the user has no Fire / normal answer) makes the
        handlings of the state normal differ on master: no rule. The guard refuses the record (no clean Fire); its vote stays."""
        q.human_label(self.review, self.keys[(3, 0)], dict(base='fire', state=['enhanced'], handling=ORDINARY))   # the user changes his only Fire / normal answer
        self.judged(5, 0, 'fire', ['normal'], handling='do not touch', confidence=0.95)
        for environment in (EMULATOR, FAKE):
            rules, _ = self.rules(**environment)
            self.assertEqual(len(rules.guard_refused), 1)
            handling, why = rules.kind_handling('normal')
            self.assertIsNone(handling, environment)
            self.assertIn('give different handling', why)
            self.assertEqual(rules.lookup('fire', 'normal').token, None)
            self.assertEqual(rules.lookup('water', 'normal').token, 'w')                                  # the answers of the user are as before
            with patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: OPEN):
                self.assertIsNone(self.rules(**environment)[0].kind_handling('normal')[0])                # master
        with env(**PHONE):
            rules = silent(ks.KnownStates, self.review)[0]
        self.assertEqual(rules.kind_handling('normal'), (ORDINARY, ''))                                   # on the phone the record does not pass the policy: no witness


if __name__ == '__main__':
    unittest.main()
