"""Work order 114 (issues #21 and #15): the defender ICON templates of the arena day 2026-12-15, and the 黑嘉嘉 (虛偽符石) stop. No device, no recording needed.

The core tests read the small strips of fixtures/defender/frames/w114_*.png (the label and the icon slot of a frame, the rest black; cut by make_wo114_fixtures.py from a frame of ANOTHER
moment than the template: the dialog was open). The replay of every recorded frame of the day (replay114.py) runs only where the recordings are (a skipped class says so).
"""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import unittest.mock

import cv2
import numpy as np

import defender
import defender_eval
import defender_list as dl

HERE = Path(__file__).resolve().parent
FRAMES = defender.FIXTURES / 'frames'
LABELS = json.loads((FRAMES / 'labels.json').read_text(encoding='utf-8'))
NEW = {n: i for n, i in LABELS.items() if n.startswith('w114_')}


def frame(name):
    return cv2.imread(str(FRAMES / f'{name}.png'))


def library():
    return {e['id']: e for e in json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))['entries']}


def recolour(image, shift):
    """The slot strip with every hue turned by SHIFT (a look-alike with other colours)."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    hsv[..., 0] = (hsv[..., 0].astype(int) + shift) % 180
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


class NewIcons(unittest.TestCase):
    def test_there_are_twelve_or_more_new_strips_and_each_reads_its_label(self):
        self.assertGreaterEqual(len(NEW), 13)
        for name, info in NEW.items():
            r = defender.read(frame(name))
            self.assertEqual(r.label, info['label'].replace(' ', '-'), (name, info['source'], r.line()))
            self.assertEqual(list(r.ignored), info.get('ignored', []), (name, r.line()))

    def test_every_new_template_has_its_picture_its_source_and_its_why(self):
        lib = library()
        for ident in ('disguise', 'shape_grey_b', 'cross_c', 'convert_orbs', 'convert_orbs_a', 'crest_l', 'leaf_b', 'burst_g_b', 'star_l_c', 'combo8', 'ring6_grey_c'):
            e = lib[ident]
            self.assertTrue((defender.FIXTURES / e['file']).is_file(), ident)
            self.assertTrue(e['source'].startswith(('arena-1215/', 'arena-1214b/')), (ident, e['source']))
            self.assertGreater(len(e['why']), 40, ident)

    def test_the_greyed_strict_plate_of_木法沙_is_the_greyed_shape_plate_with_the_proven_sign(self):
        r = defender.read(frame('w114_shape_grey_b'))
        self.assertEqual((r.kind, r.ignored, r.stop), ('puzzle', ('puzzle:proven',), True))   # still a stop: the profile relaxes it only with --use-team-ignores (team_profile.relax)

    def test_a_bright_plate_of_the_same_shape_is_not_the_greyed_one(self):
        """Negative: the greyed template needs a DIM icon box (the game says that the team ignores the skill). The same strip made bright must not carry the proven sign."""
        image = frame('w114_shape_grey_b').astype(np.float32)
        bright = np.clip(image * 2.2 + 40, 0, 255).astype(np.uint8)
        r = defender.read(bright)
        self.assertNotEqual(r.ignored, ('puzzle:proven',), r.line())

    def test_a_look_alike_with_other_colours_is_not_named(self):
        for name in ('w114_disguise', 'w114_leaf', 'w114_burst_g', 'w114_star_l', 'w114_cross_move_time'):
            r = defender.read(recolour(frame(name), 60))
            self.assertEqual(r.kind, 'unknown', (name, r.line()))

    def test_an_unknown_icon_is_not_named(self):
        """Negative: the strips of icons that no template names stay unknown (the swords of 鐵拐李's wave under an effect), and a strip with the slot erased is no icon at all."""
        r = defender.read(frame('w114_swords_unknown_dark'))
        self.assertEqual((r.kind, r.stop), ('unknown', True), r.line())
        blank = frame('w114_disguise').copy()
        x = defender.locate_cd(blank)[0]
        left, top = x + defender.SLOT_LEFT, defender.SLOT_TOP
        blank[top:top + defender.SLOT_H + 30, left:left + defender.SLOT_W] = 45
        self.assertNotEqual(defender.read(blank).kind, 'disguise')


class FaintTemplate(unittest.TestCase):
    def test_a_greyed_template_below_its_limit_is_unknown_and_does_not_crash(self):
        """The sweep over the recordings found a crash: a GREYED template with a shape score between ACCEPT (0.60) and GREY_ACCEPT (0.75) is lowered to DEMOTED, has no digit overlap, and the branch
        for `the marker but not its number` formatted `None`. It says `unknown` now, with the reason."""
        image = frame('w114_shape_grey_b')
        entry = dict(library()['shape_grey_b'], grey_stats=(100.0, 0.0))
        rows = [(defender.DEMOTED, 1.0, 'shape_grey_b', entry, None, 1.0, 0.68)]
        with unittest.mock.patch.object(defender, 'scores', return_value=rows):
            r = defender.read_slot(image)
        self.assertEqual((r.kind, r.stop), ('unknown', True))
        self.assertIn('faint template shape_grey_b', r.why)


class Disguise(unittest.TestCase):
    """Issue #15: 黑嘉嘉's first icon (the rainbow orb with a red cross) is 虛偽符石. The tools stop with their own reason, before any touch."""

    def test_the_icon_is_read_and_is_a_stop_with_no_flag(self):
        r = defender.read(frame('w114_disguise'))
        self.assertEqual((r.kind, r.label, r.flags, r.stop), ('disguise', 'disguise', (), True))
        self.assertIn('LOOK of the runes is false', r.why)
        self.assertIn('disguise', defender.KINDS_STOP)

    def test_turn_stops_with_its_own_reason_and_never_plans(self):
        import turn
        a = SimpleNamespace(wave=3, team=None, use_team_ignores=False, defender_pending=None, flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                            stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})
        with self.assertRaisesRegex(turn.Stop, r'plan_handoff:defender_skill:disguise: .*LOOK of the runes is false.*a cast .*not a plan'):
            turn.defender_flags(a, frame('w114_disguise'), {}, {}, None)
        self.assertEqual(a.flags, [])   # no flag was added
        # with the name of the defender the entry of the list stops first, with its own hand-off reason (the cast is paid)
        a.defender_pending = '黑嘉嘉'
        with self.assertRaisesRegex(turn.Stop, r'plan_handoff:defender_list:disguise-runes: the route of this defender is `stop`.*cast is paid'):
            turn.defender_flags(a, frame('w114_disguise'), {}, {}, None)

    def test_the_icon_points_to_the_list_entry_with_the_route_stop(self):
        entries = dl.by_icon('disguise')
        self.assertEqual([e['key'] for e in entries], ['disguise-runes'])
        self.assertTrue(dl.stops(entries[0]))
        self.assertIn('disguise-runes', [e['key'] for e in dl.by_icon('disguise+clear_all:d@slot2')])   # the second icon (the dark plate) points to its own rule too
        lines, entry, ask = dl.next_lines('disguise')
        self.assertEqual((entry['key'], ask), ('disguise-runes', False))

    def test_a_side_mark_or_a_second_icon_keeps_the_reason(self):
        """The reason `disguise` stays when a side mark is read next to it (the other stop kinds would have replaced it)."""
        image = frame('w114_disguise').copy()
        hourglass = cv2.imread(str(FRAMES / 'hourglass_side.png'))   # the strip of an old test with the hourglass as a timed mark at the left edge
        image[270:430, 0:90] = hourglass[270:430, 0:90]
        r = defender.read(image)
        self.assertEqual(r.kind, 'disguise', r.line())
        self.assertIn('time_cut@side', r.label)


class GoldCross(unittest.TestCase):
    """The two gold-cross defenders show the SAME picture (全消光盾 and 毛倡妓): a picture rule cannot separate them, so the icon is a stop and the dialog decides."""

    def test_both_defenders_read_as_the_same_stop_with_no_flag(self):
        a, b = defender.read(frame('w114_cross_light_shield')), defender.read(frame('w114_cross_move_time'))
        for r in (a, b):
            self.assertEqual((r.label, r.flags, r.stop), ('light_cross', (), True), r.line())
            self.assertIn('毛倡妓', r.why)
            self.assertIn('全消光盾', r.why)

    def test_the_two_windows_show_the_same_gold_cross(self):
        """The evidence of the decision: the vivid gold pixels of the cross (the arms) lie on the same pixels in both windows, and the plates have the same size; only the backdrop differs."""
        def cross(name):
            img = frame(name)
            x, _ = defender.locate_cd(img)
            window = defender.crop(img, x, 0)
            hsv = cv2.cvtColor(window, cv2.COLOR_BGR2HSV)
            mask = ((hsv[..., 0] >= 18) & (hsv[..., 0] <= 35) & (hsv[..., 1] > 150) & (hsv[..., 2] > 170)).astype(np.uint8)
            mask[:, 30:] = 0   # the plate is inside the first 30 columns of the slot: the yellow backdrop beyond it is not the cross
            ys, xs = np.nonzero(mask)
            return (int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())), int(mask.sum())
        (box_a, n_a), (box_b, n_b) = cross('w114_cross_light_shield'), cross('w114_cross_move_time')
        self.assertLessEqual(abs((box_a[1] - box_a[0]) - (box_b[1] - box_b[0])), 1, (box_a, box_b))
        self.assertLessEqual(abs((box_a[3] - box_a[2]) - (box_b[3] - box_b[2])), 1, (box_a, box_b))
        self.assertLessEqual(abs(n_a - n_b), 6, (n_a, n_b))

    def test_the_list_names_both_rules_for_the_icon_and_the_name_decides(self):
        keys = [e['key'] for e in dl.by_icon('light_cross')]
        self.assertEqual(sorted(keys), ['clear-all-shield', 'move-time-light'])
        lines, entry, ask = dl.next_lines('light_cross', '毛倡妓')
        self.assertEqual((entry['key'], entry['move']['flags']), ('move-time-light', ['--first-wave-no=l']))
        self.assertEqual(dl.contradicts(entry, list(defender.read(frame('w114_cross_move_time')).flags)), [])   # no icon flag asks the opposite any more

    def test_turn_stops_on_the_gold_cross_and_never_adds_clear_all(self):
        import turn
        a = SimpleNamespace(wave=2, team=None, use_team_ignores=False, defender_pending=None, flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                            stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})
        with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_skill:light_cross: the gold cross is the icon of'):
            turn.defender_flags(a, frame('w114_cross_move_time'), {}, {}, None)


class Convert(unittest.TestCase):
    def test_the_orb_stack_names_no_colour_and_the_second_icon_names_the_rule(self):
        r = defender.read(frame('w114_convert_light'))
        self.assertEqual((r.label, r.flags, r.stop), ('convert+first_no:l@slot2', ('--first-wave-no=l',), False))
        for ident, e in library().items():
            if e['kind'] == 'convert':
                self.assertEqual(e['param'], '', ident)   # before: convert_w for the conversion to Light and to Dark too (a wrong name)

    def test_the_shield_with_three_dots_names_no_dots(self):
        r = defender.read(frame('w114_shield3_text'))
        self.assertEqual((r.kind, r.dots, r.flags), ('five_colour', '', ('--first-wave-have=w,f,g,l,d',)))
        self.assertNotIn('dots:', r.line())

    def test_the_orange_orb_of_the_weathering_wave_is_none_a_known_no_shield_icon(self):
        r = defender.read(frame('w114_orb_weathering'))
        self.assertEqual((r.kind, r.stop), ('none', False))


class ComboEight(unittest.TestCase):
    def test_the_marker_8_is_read_and_5_and_6_are_not_confused_with_it(self):
        self.assertEqual(defender.read(frame('w114_combo8')).flags, ('--total-combos=8+',))
        for name, flags in (('combo5', ('--total-combos=5+',)), ('sat_com6', ('--total-combos=6+',))):
            r = defender.read(cv2.imread(str(FRAMES / f'{name}.png')))
            self.assertEqual(r.flags, flags, (name, r.line()))
        with defender_eval.without({'combo8'}):
            self.assertEqual(defender.read(frame('w114_combo8')).kind, 'unknown')   # without a template of 8 the 8 is not read as 5 or 6


@unittest.skipUnless((Path(os.environ.get('TOS_SHOTS') or 'C:/Projects/autospinner/phone/screenshots') / 'arena-1215' / 'b6' / 'w1-e.png').is_file(),
                     'the recording arena-1215 is not on this machine (set TOS_SHOTS)')
class Replay(unittest.TestCase):
    """The recorded frames of the dialog pairs of 2026-12-15 (replay114.py): no wrong name. This class reads the pairs of battles 1, 2, 3, 5, 6 and 10 (56 frames: every defender of the day;
    battles 7 to 9 repeat battle 6 and 10); `python replay114.py` reads all 88: before work order 114 20 were wrong, 54 unknown, 14 right; after: 82 right, 6 unknown (no template names them), 0 wrong."""

    def test_no_recorded_icon_is_named_wrong_and_the_defenders_of_the_day_are_named(self):
        os.environ.setdefault('TOS_SHOTS', 'C:/Projects/autospinner/phone/screenshots')
        import replay114
        rows = replay114.icon_rows(('b1', 'b2', 'b3', 'b5', 'b6', 'b10'))
        self.assertEqual(len(rows), 56)
        count = {v: sum(1 for r in rows if r[6] == v) for v in ('right', 'unknown', 'WRONG')}
        self.assertEqual(count['WRONG'], 0, [r for r in rows if r[6] == 'WRONG'])
        self.assertEqual(count, {'right': 50, 'unknown': 6, 'WRONG': 0}, [r for r in rows if r[6] == 'unknown'])
        no_dots = [r for r in rows if r[2] == '莫比烏斯' and defender.read(replay114.frame_of(replay114.shots() / r[0] / f'{r[1]}-{r[3]}.png')).dots]
        self.assertEqual(no_dots, [])


if __name__ == '__main__':
    unittest.main()
