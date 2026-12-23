"""Work order 86 (B): the icons of the arena battles of 2026-12-14 (team 1-28) in defender.py: the crossed swords, the green burst and the gold star with a counter,
the shields by their dots (three, four, five), the round blue crest as the SECOND icon, the stone with a lightning bolt, and the GREYED icons (the skill is ignored
by the team) with `ignored` as a field of its own.

The pictures are strips of the real native captures (fixtures/defender/frames/w86_*.png, cut by `defender_eval.py frames` from arena-1214b: another capture of the
wave than the template where there is one). No device. With TOS_SHOTS (or the main folder) the whole native frames of the 20 waves are read too.
"""
import json
import os
from pathlib import Path
import unittest

import cv2
import numpy as np

import defender

HERE = Path(__file__).resolve().parent
FRAMES = defender.FIXTURES / 'frames'
LABELS = json.loads((FRAMES / 'labels.json').read_text(encoding='utf-8'))
NEW = {n: v for n, v in LABELS.items() if n.startswith('w86_')}
SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
if not (SHOTS / 'arena-1214b').is_dir() and (Path('C:/Projects/autospinner/phone/screenshots') / 'arena-1214b').is_dir():
    SHOTS = Path('C:/Projects/autospinner/phone/screenshots')


def frame(name):
    return cv2.imread(str(FRAMES / f'{name}.png'))


class Readings(unittest.TestCase):
    def test_every_new_strip_reads_its_label_and_its_ignored_field(self):
        self.assertGreaterEqual(len(NEW), 13)
        for name, info in NEW.items():
            r = defender.read(frame(name))
            self.assertEqual((r.label, list(r.ignored)), (info['label'], info.get('ignored', [])), (name, info['source'], r.line()))

    def test_flags_and_stops(self):
        want = {
            'w86_swords_l': ((), True),                                      # the crossed swords: a combo of ONE colour in the first batch heals and counters; the colour is in the dialog text, so no flag and a stop (work order 114 round 2)
            'w86_burst_g': (('--clear-all=g',), False),                      # 木符石護盾 10 粒: a counter rule, every move clears the colour
            'w86_star_l': (('--clear-all=l',), False),                       # 光符石護盾 10 粒
            'w86_shield5': (('--first-wave-have=w,f,g,l,d',), False),        # 五屬盾: five dots
            'w86_shield4': (('--first-wave-have=w,f,g,l,d',), False),        # 四屬盾: four dots, but the demand is the proven superset (round 3)
            'w86_convert_crest': (('--first-wave-no=w',), False),            # the first icon converts runes (no flag), the SECOND icon is the blue crest: no Water in the first batch
            'w86_shock_crest': (('--first-wave-no=d',), True),               # the second icon is a shock: stop (the cell is read by the operator: --dissolve-later)
            'w86_ring6_grey': (('--first-combos=6',), False),                # greyed 固定 6 連擊盾: the rule is kept
            'w86_shape_grey': ((), True),                                    # greyed 指定形狀盾: still a stop (the rule is not dropped)
            'w86_whirl_grey': ((), False),                                   # greyed 起結有序: the GO and END marks decide
            'w86_splash_grey': ((), True),                                   # greyed 黏腐: still a stop, the sticky cells are not read here
        }
        for name, (flags, stop) in want.items():
            r = defender.read(frame(name))
            self.assertEqual((r.flags, r.stop), (flags, stop), (name, r.line()))

    def test_the_blue_crest_is_no_clear_all_water(self):
        """The tower preview showed a water swirl for 亞絲娜: it is the round crest (first_no), not the clear-all plate (`swap_w`)."""
        r = defender.read(frame('w86_convert_crest'))
        self.assertIn('--first-wave-no=w', r.flags)
        self.assertNotIn('--clear-all=w', r.flags)
        self.assertIn('first_no:w@slot2', r.marks)
        plate = defender.read(frame('swap_w'))
        self.assertEqual(plate.flags[0], '--clear-all=w')

    def test_the_dots_are_information_and_the_demand_is_the_proven_superset(self):
        """Review 86 round 2 (High): a three-, four- or five-dot shield asks for ALL five colours (the play that is proven); the dots are read as information."""
        three, four, five = (defender.read(frame(n)) for n in ('shield3', 'w86_shield4', 'w86_shield5'))
        self.assertEqual([r.flags for r in (three, four, five)], [('--first-wave-have=w,f,g,l,d',)] * 3)
        self.assertEqual([r.dots for r in (three, four, five)], ['', 'w,f,g,l', 'w,f,g,l,d'])   # work order 114: the dots of the three-dot icon are NOT named (arena-1215 b5 w1: its text says Water, Wood and enhanced Light, no Fire)
        self.assertEqual([r.kind for r in (three, four, five)], ['five_colour'] * 3)
        for r in (three, four, five):
            self.assertEqual(r.ignored, (), 'the icon of a shield with dots is NOT greyed in these frames')
            self.assertIn('dots', r.as_dict())
        for r in (four, five):
            self.assertIn('NOT proven as the demand', r.line())
        self.assertNotIn('dots:', three.line())   # work order 114: no dots are named for the three-dot icon
        self.assertEqual(defender.note_of(three.as_dict()), '')
        self.assertEqual(defender.note_of(four.as_dict()), 'dots:w,f,g,l')
        self.assertEqual(defender.note_of(defender.read(frame('w86_shape_grey')).as_dict()), 'ignored:puzzle:proven')
        self.assertEqual(defender.note_of(None), '')
        # no shield of the library asks for fewer colours than the superset, except the two-dot shield that was played with exactly its dots
        entries = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))['entries']
        self.assertEqual({(e['kind'], e['param']) for e in entries if e['kind'] in ('colour_shield', 'five_colour')}, {('colour_shield', 'd,l'), ('five_colour', '')})

    def test_the_status_line_carries_the_dots_and_the_greyed_sign(self):
        """Review 86 round 2 (Low): `defender=` is the kind alone; `defender_info=` says what the label does not."""
        import status
        self.assertEqual(status.defender_info(frame('w86_shield4')), 'dots:w,f,g,l')
        self.assertEqual(status.defender_info(frame('w86_shape_grey')), 'ignored:puzzle:proven')
        self.assertEqual(status.defender_info(frame('flame')), '')
        self.assertEqual(status.defender_info(np.zeros((3, 3, 3), np.uint8)), '')
        data = dict(status.UNKNOWN, screen='battle') if hasattr(status, 'UNKNOWN') else {}
        text = status.line(data, state='battle', defender='five_colour', defender_note='dots:w,f,g,l')
        self.assertIn('defender=five_colour defender_info=dots:w,f,g,l', text)
        self.assertNotIn('defender_info', status.line(data, state='battle', defender='five_colour'))

    def test_a_second_icon_that_is_a_stop_makes_the_reading_that_stop(self):
        r = defender.read(frame('w86_shock_crest'))
        self.assertEqual((r.kind, r.stop), ('shock', True))
        self.assertIn('first_no:d', r.marks)          # the first icon stays visible in the label
        self.assertEqual(r.label, 'shock+first_no:d')
        self.assertIn('--dissolve-later', r.why)

    def test_merge_with_a_plan_keeps_the_flags_of_both_icons(self):
        r = defender.read(frame('w86_convert_crest'))
        self.assertEqual(defender.merge_flags(['--beam=800'], r), ['--beam=800', '--first-wave-no=w'])
        with self.assertRaises(defender.Conflict):
            defender.merge_flags(['--first-wave-have=w,f'], r)       # Water must and must not be in the first batch


class Greyed(unittest.TestCase):
    def test_ignored_is_a_separate_field_and_the_rule_is_never_dropped(self):
        for name, flags, stop, ignored in (('w86_ring6_grey', ('--first-combos=6',), False, ('combo_exact:6:sign',)),
                                            ('w86_ring6_grey_b', ('--first-combos=6',), False, ('combo_exact:6:sign',)),
                                            ('w86_shape_grey', (), True, ('puzzle:proven',)),
                                            ('w86_whirl_grey', (), False, ('start_end:sign',)),
                                            ('w86_whirl_grey_b', (), False, ('start_end:sign',)),
                                            ('w86_splash_grey', (), True, ('sticky:sign',))):
            r = defender.read(frame(name))
            self.assertEqual((r.flags, r.stop, r.ignored), (flags, stop, ignored), (name, r.line()))
            self.assertNotIn('none', r.label)
            d = r.as_dict()
            self.assertEqual(d['ignored'], list(ignored))
            self.assertIn('ignored?:', r.line())
            self.assertIn(ignored[0], r.line())
            self.assertNotIn('ignored', r.label)                      # the label of the STATUS line is the kind alone

    def test_a_bright_icon_has_an_empty_ignored_field(self):
        for name in ('six', 'whirl', 'puzzle', 'sat_ring5', 'crest_f', 'w86_swords_l', 'w86_shield4', 'w86_burst_g'):
            r = defender.read(frame(name))
            self.assertEqual(r.ignored, (), (name, r.line()))
            self.assertEqual(r.as_dict()['ignored'], [])
            self.assertNotIn('ignored?', r.line())

    def test_what_is_proven_and_what_is_a_sign_is_recorded_exactly(self):
        entries = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))['entries']
        greyed = {e['kind']: e['ignored'] for e in entries if e.get('greyed')}
        self.assertEqual(greyed, {'puzzle': 'proven', 'combo_exact': 'sign', 'start_end': 'sign', 'sticky': 'sign'})
        # 四屬盾 and 五屬盾 are NOT greyed in the frames: no greyed template of a shield exists (the reader never calls them ignored)
        self.assertFalse([e for e in entries if e.get('greyed') and e['kind'] in ('colour_shield', 'five_colour')])

    def test_a_bright_icon_of_a_greyed_shape_is_not_read_as_greyed(self):
        """The greyed template wants a DIM icon box: the same picture with its colours and brightness raised is not it."""
        img = frame('w86_splash_grey')
        x, _ = defender.locate_cd(img)
        top, left = defender.SLOT_TOP, x + defender.SLOT_LEFT
        piece = img[top:top + defender.SLOT_H, left:left + defender.SLOT_W].astype(np.float32)
        hsv = cv2.cvtColor(piece.astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[..., 1] = np.clip(hsv[..., 1] * 2.2, 0, 255)
        hsv[..., 2] = np.clip(hsv[..., 2] * 2.2, 0, 255)
        img[top:top + defender.SLOT_H, left:left + defender.SLOT_W] = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        r = defender.read(img)
        self.assertEqual(r.ignored, (), r.line())
        self.assertNotEqual(r.kind, 'none', r.line())

    def test_a_greyed_ring_with_another_number_is_not_the_ring_6(self):
        """The digit reader of the greyed ring: a 5 (the bright ring 5 pasted dim) never reads as the ring 6."""
        img = frame('w86_ring6_grey')
        x, _ = defender.locate_cd(img)
        top, left = defender.SLOT_TOP, x + defender.SLOT_LEFT
        five = frame('sat_ring5')
        x5, _ = defender.locate_cd(five)
        src = five[defender.SLOT_TOP:defender.SLOT_TOP + defender.SLOT_H, x5 + defender.SLOT_LEFT:x5 + defender.SLOT_LEFT + defender.SLOT_W]
        dim = (cv2.cvtColor(cv2.cvtColor(src, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR) * 0.55).astype(np.uint8)   # dim and grey: no gold digit
        img[top:top + defender.SLOT_H, left:left + defender.SLOT_W] = dim
        r = defender.read(img)
        self.assertNotEqual((r.kind, r.detail), ('combo_exact', '6'), r.line())

    def test_an_empty_slot_is_not_read_as_a_greyed_icon_and_a_greyed_icon_is_not_none(self):
        for name in ('backdrop', 'sat_arms', 'orb'):
            r = defender.read(frame(name))
            self.assertEqual(r.ignored, (), (name, r.line()))
            self.assertEqual(r.kind, 'none', (name, r.line()))
        for name in ('w86_splash_grey', 'w86_whirl_grey', 'w86_shape_grey', 'w86_ring6_grey'):
            self.assertNotEqual(defender.read(frame(name)).kind, 'none', name)


@unittest.skipUnless((SHOTS / 'arena-1214b').is_dir(), 'arena-1214b frames not found (set TOS_SHOTS)')
class WholeFrames(unittest.TestCase):
    """The 20 waves of the five battles read on the whole native captures (the first capture of each wave, `wNa.png`)."""

    WANT = {
        'b2/w1a': 'accumulate:g', 'b2/w2a': 'shock+first_no:d', 'b2/w3a': 'clear_all:g', 'b2/w4a': 'five_colour', 'b2/w5a': 'start_end',
        'b3/w1a': 'first_no_colour', 'b3/w2a': 'accumulate:l', 'b3/w3a': 'convert+first_no:w@slot2', 'b3/w4a': 'five_colour', 'b3/w5a': 'combo_exact:6',
        'b4/w1a': 'puzzle', 'b4/w2a': 'start_end', 'b4/w3a': 'five_colour', 'b4/w4a': 'combo_exact:6', 'b4/w5a': 'sticky',
        'b5/w1a': 'puzzle', 'b5/w2a': 'start_end', 'b5/w3a': 'five_colour', 'b5/w4a': 'combo_exact:6', 'b5/w5a': 'sticky',
    }

    def test_twenty_waves(self):
        for rel, label in self.WANT.items():
            r = defender.read(cv2.imread(str(SHOTS / 'arena-1214b' / (rel + '.png'))))
            self.assertEqual(r.label, label, (rel, r.line()))
        # no wave of the five battles reads as `none`, and the greyed ones carry their sign
        for rel in ('b2/w5a', 'b3/w5a', 'b4/w1a', 'b4/w2a', 'b4/w4a', 'b4/w5a', 'b5/w1a', 'b5/w2a', 'b5/w4a', 'b5/w5a'):
            self.assertTrue(defender.read(cv2.imread(str(SHOTS / 'arena-1214b' / (rel + '.png')))).ignored, rel)


if __name__ == '__main__':
    unittest.main()
