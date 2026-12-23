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


def slot_rows(image, dy=0):
    """(top, bottom, left, right) of the slot window WITH its context (what the matcher looks at), below the red `CD` label: the label is not in it. DY: the second icon."""
    x, _ = defender.locate_cd(image)
    pad = defender.MARGIN + defender.SHIFT
    left = max(0, x + defender.SLOT_LEFT - pad)
    top = defender.SLOT_TOP if not dy else defender.SLOT_TOP + dy - pad
    return top, defender.SLOT_TOP + dy + defender.SLOT_H + pad, left, left + defender.SLOT_W + 2 * pad


def in_slot(image, change, part=None, dy=0):
    """A copy of IMAGE in which ONLY the slot window changed (review 114 round 2: a change of the whole strip also hit the red `CD` label, so the label was not found and every negative test
    said `no single CD label`, whatever the checks did). PART = (row0, row1, col0, col1) relative to the slot cuts the change down to a part of the icon (one dot of a shield)."""
    out = image.copy()
    top, bottom, left, right = slot_rows(image, dy)
    x, _ = defender.locate_cd(image)
    if part:
        top, bottom, left, right = defender.SLOT_TOP + part[0], defender.SLOT_TOP + part[1], x + defender.SLOT_LEFT + part[2], x + defender.SLOT_LEFT + part[3]
    out[top:bottom, left:right] = change(out[top:bottom, left:right])
    assert defender.locate_cd(out)[0] == x and np.array_equal(out[:defender.SLOT_TOP], image[:defender.SLOT_TOP]), 'the label must stay as it was'
    return out


def hue_shift(shift):
    def change(piece):
        hsv = cv2.cvtColor(piece, cv2.COLOR_BGR2HSV)
        hsv[..., 0] = (hsv[..., 0].astype(int) + shift) % 180
        return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    return change


def gain(factor):
    return lambda piece: np.clip(piece.astype(np.float32) * factor, 0, 255).astype(np.uint8)


def blur(sigma):
    return lambda piece: cv2.GaussianBlur(piece, (0, 0), sigma)


class NewIcons(unittest.TestCase):
    def test_there_are_twelve_or_more_new_strips_and_each_reads_its_label(self):
        self.assertGreaterEqual(len(NEW), 13)
        for name, info in NEW.items():
            r = defender.read(frame(name))
            self.assertEqual(r.label, info['label'].replace(' ', '-'), (name, info['source'], r.line()))
            self.assertEqual(list(r.ignored), info.get('ignored', []), (name, r.line()))

    def test_every_new_template_has_its_picture_its_source_and_its_why(self):
        lib = library()
        for ident in ('disguise', 'shape_grey_b', 'cross_c', 'convert_orbs_a', 'crest_l', 'leaf_b', 'burst_g_b', 'star_l_c', 'combo8', 'ring6_grey_c'):
            e = lib[ident]
            self.assertTrue((defender.FIXTURES / e['file']).is_file(), ident)
            self.assertTrue(e['source'].startswith(('arena-1215/', 'arena-1214b/')), (ident, e['source']))
            self.assertGreater(len(e['why']), 40, ident)

    def test_the_greyed_strict_plate_of_木法沙_is_the_greyed_shape_plate_with_the_proven_sign(self):
        r = defender.read(frame('w114_shape_grey_b'))
        self.assertEqual((r.kind, r.ignored, r.stop), ('puzzle', ('puzzle:proven',), True))   # still a stop: the profile relaxes it only with --use-team-ignores (team_profile.relax)

    def test_a_bright_plate_of_the_same_shape_is_not_the_greyed_one(self):
        """Negative (the grey check): the greyed template needs a DIM icon box (the game says that the team ignores the skill). ONLY the slot of the same strip is made bright (the label stays): it
        must not carry the proven sign. With the grey check off the same picture is named `puzzle:proven` (so the check, nothing else, is what refuses it)."""
        image = frame('w114_shape_grey_b')
        for factor in (1.3, 1.6, 2.2):
            bright = in_slot(image, gain(factor))
            r = defender.read(bright)
            self.assertNotEqual(r.ignored, ('puzzle:proven',), (factor, r.line()))
            self.assertEqual(r.kind, 'unknown', (factor, r.line()))
            self.assertNotIn('no single CD label', r.why)
            with unittest.mock.patch.object(defender, 'GREY_V', 255), unittest.mock.patch.object(defender, 'GREY_VIVID', 1.0):
                self.assertEqual(defender.read(bright).ignored, ('puzzle:proven',), factor)   # mutation: the grey check off names it
        self.assertEqual(defender.read(in_slot(image, gain(1.0))).ignored, ('puzzle:proven',))    # the untouched slot is still the greyed plate

    def test_a_look_alike_with_other_colours_is_not_named(self):
        """Negative (the colour check): ONLY the slot gets other hues. The templates without a glyph box (the digit marker, the swords, the disguise orb) are refused by the colour check alone;
        with COLOUR_MIN = 0 the same pictures are named."""
        for name, shift, label in (('w114_combo8', 60, 'combo_floor:8'), ('w114_swords_dark', 60, 'first_no_colour'), ('w114_swords_light', 90, 'first_no_colour'), ('w114_disguise', 20, 'disguise')):
            image = in_slot(frame(name), hue_shift(shift))
            r = defender.read(image)
            self.assertEqual(r.kind, 'unknown', (name, r.line()))
            self.assertNotIn('no single CD label', r.why, (name, r.line()))   # the label was found: it is the icon that was refused
            self.assertIn('not its colours', r.why, (name, r.line()))
            with unittest.mock.patch.object(defender, 'COLOUR_MIN', 0.0):
                self.assertEqual(defender.read(image).label, label, name)   # mutation: the colour check off

    def test_a_shield_or_plate_with_one_part_of_another_colour_is_not_named(self):
        """Negative (the glyph check): the upper left part of the icon (one dot, a leaf, a ray) gets another hue, the rest stays. The colour share is still high, so ONLY the glyph check
        refuses it; with GLYPH_MIN = 0 the same pictures are named."""
        part = (6, 20, 6, 20)
        for name, label in (('w86_shield5', 'five_colour'), ('w114_leaf', 'clear_all:g'), ('w114_burst_g', 'accumulate:g'), ('w114_star_l', 'accumulate:l')):   # not the gold cross: its older template `cross` stands in (StandIn) and the kind is a stop with no flag anyway
            image = in_slot(frame(name), hue_shift(60), part)
            r = defender.read(image)
            self.assertEqual(r.kind, 'unknown', (name, r.line()))
            self.assertIn('not its glyph', r.why, (name, r.line()))
            with unittest.mock.patch.object(defender, 'COLOUR_MIN', 0.0):
                self.assertEqual(defender.read(image).kind, 'unknown', name)       # the colour check alone does not catch it
            with unittest.mock.patch.object(defender, 'GLYPH_MIN', 0.0):
                self.assertEqual(defender.read(image).label, label, name)           # mutation: the glyph check off

    def test_a_blurred_icon_below_the_accept_score_is_not_named(self):
        """Negative (ACCEPT): ONLY the slot is blurred; the shape score falls between 0.40 and 0.60. With ACCEPT = 0.40 the pictures are named."""
        for name, sigma, label in (('w114_swords_fire', 1.0, 'first_no_colour'), ('w114_star_l', 2.0, 'accumulate:l')):
            image = in_slot(frame(name), blur(sigma))
            r = defender.read(image)
            self.assertEqual(r.kind, 'unknown', (name, r.line()))
            self.assertTrue(defender.ACCEPT - 0.2 <= r.score < defender.ACCEPT, (name, r.line()))
            with unittest.mock.patch.object(defender, 'ACCEPT', 0.40):
                self.assertEqual(defender.read(image).label, label, name)   # mutation: ACCEPT lowered

    def test_two_templates_of_different_kinds_that_both_fit_are_too_close_to_name(self):
        """Negative (RIVAL): a second template of ANOTHER kind that is the same picture. The reading is `unknown`; with RIVAL = 0 the first one is named."""
        lib = defender.library()
        source = next(t for t in lib if t[0] == 'disguise')
        clone = dict(source[1], kind='sticky', id='clone')
        extra = ('clone', clone, source[2], source[3])
        image = frame('w114_disguise')
        with unittest.mock.patch.object(defender, '_LIBRARY', lib + [extra]):
            r = defender.read(image)
            self.assertEqual(r.kind, 'unknown', r.line())
            self.assertIn('too close', r.why)
            with unittest.mock.patch.object(defender, 'RIVAL', 0.0):
                self.assertIn(defender.read(image).kind, ('disguise', 'sticky'))   # mutation: the rival check off names one of them

    def test_an_unknown_icon_is_not_named(self):
        """Negative: the strips of icons that no template names stay unknown (the swords of 鐵拐李's wave under an effect), and a strip with the slot erased is no icon at all."""
        r = defender.read(frame('w114_swords_unknown_dark'))
        self.assertEqual((r.kind, r.stop), ('unknown', True), r.line())
        blank = frame('w114_disguise').copy()
        x = defender.locate_cd(blank)[0]
        left, top = x + defender.SLOT_LEFT, defender.SLOT_TOP
        blank[top:top + defender.SLOT_H + 30, left:left + defender.SLOT_W] = 45
        self.assertNotEqual(defender.read(blank).kind, 'disguise')


class StandIn(unittest.TestCase):
    """Review 114 round 2 (Low): when the best SHAPE fails the colour or glyph check, a template of the same kind and parameter that passes may stand in; a template of another kind never does."""

    def rows(self, other_kind):
        lib = library()
        best = dict(lib['cross_c'], glyph_mask=None)
        same = dict(lib['cross'])
        other = dict(lib['flame'])
        return [(0.80, 1.0, 'cross_c', best, None, 0.5, 0.80), (0.70, 1.0, 'flame' if other_kind else 'cross', other if other_kind else same, None, 1.0, 0.70)]

    def test_the_same_kind_stands_in_and_another_kind_does_not(self):
        image = frame('w114_cross_move_time')
        with unittest.mock.patch.object(defender, 'scores', return_value=self.rows(False)):
            r = defender.read_slot(image)
        self.assertEqual((r.kind, r.template), ('light_cross', 'cross'), r.line())
        with unittest.mock.patch.object(defender, 'scores', return_value=self.rows(True)):
            r = defender.read_slot(image)
        self.assertEqual(r.kind, 'unknown', r.line())   # a clear-all flame must never be read because the cross failed its glyph check
        self.assertNotEqual(r.template, 'flame')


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


def turn_args(time_cut_ms=None):
    return SimpleNamespace(wave=1, team=None, use_team_ignores=False, defender_pending=None, flags=[], move_time=None, time_cut_ms=time_cut_ms, wave_move_time=None,
                           stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})


def beside_hourglass(image):
    """IMAGE with the recorded hourglass side mark (1 turn left) at the left edge. Only columns 0 to 60: the icon slot and its context start at column 66, they stay as they were."""
    out = image.copy()
    out[270:430, 0:60] = cv2.imread(str(FRAMES / 'hourglass_side.png'))[270:430, 0:60]
    return out


class StopKinds(unittest.TestCase):
    """Review 114 round 2 (Medium 1): the crossed swords beside an hourglass side mark became `time_cut`, and --time-cut-ms then went on with no ban and no stop (sticky and shock too). The rule
    comes from ONE list, defender.KINDS_STOP: every kind of it except the time cut keeps its stop and its reason beside any mark. A new stop kind without a strip here fails the first test."""

    # stop kind -> (strip, templates taken out of the library)
    STRIPS = {'puzzle': ('puzzle', ()), 'sticky': ('w86_splash_grey', ()), 'shock': ('w86_shock_crest', ()), 'disguise': ('w114_disguise', ()), 'light_cross': ('w114_cross_light_shield', ()),
              'first_no_colour': ('w114_swords_dark', ()), 'convert_unread': ('w114_convert_dark', ('crest_d', 'crest_d_b')), 'unknown': ('w114_swords_unknown_dark', ())}

    def test_the_strips_cover_the_whole_list_of_stop_kinds(self):
        self.assertEqual(set(self.STRIPS) | {'time_cut'}, set(defender.KINDS_STOP))
        self.assertEqual(set(defender.KINDS_FIRM), set(defender.KINDS_STOP) - {'time_cut'})   # the time cut is the only stop that an option opens

    def test_every_stop_kind_stops_with_its_own_reason_alone_and_beside_the_hourglass(self):
        import turn
        for kind, (name, out) in self.STRIPS.items():
            for image, marked in ((frame(name), False), (beside_hourglass(frame(name)), True)):
                with defender_eval.without(set(out)):
                    r = defender.read(image)
                    self.assertEqual((r.kind, r.stop), (kind, True), (name, marked, r.line()))
                    self.assertEqual('time_cut@side' in r.label or 'time_cut@side' in r.why, marked, (name, r.line()))
                    for ms in (None, 3000):   # 3000: the option that opens an hourglass
                        with self.assertRaisesRegex(turn.Stop, f'^plan_handoff:defender_skill:{kind}(:|$)', msg=(name, marked, ms)):
                            turn.defender_flags(turn_args(ms), image, {}, {}, None)

    def test_the_swords_of_all_three_colours_stop_beside_the_hourglass(self):
        for name in ('w114_swords_dark', 'w114_swords_fire', 'w114_swords_light'):
            r = defender.read(beside_hourglass(frame(name)))
            self.assertEqual((r.label, r.flags, r.stop), ('first_no_colour+time_cut@side', (), True), (name, r.line()))
            self.assertIn('crossed swords', r.why)

    def test_the_other_marks_of_the_reading_stay_beside_the_hourglass(self):
        r = defender.read(beside_hourglass(frame('w86_shock_crest')))
        self.assertEqual(r.label, 'shock+first_no:d+time_cut@side')

    def test_only_the_time_cut_is_opened_by_its_option(self):
        """Positive: a skill that does not stop still becomes a time cut beside the mark, keeps its flags, and --time-cut-ms opens it (and nothing else does)."""
        import turn
        image = beside_hourglass(frame('w114_convert_dark'))
        r = defender.read(image)
        self.assertEqual((r.kind, r.flags), ('time_cut', ('--first-wave-no=d',)), r.line())
        with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_skill:time_cut'):
            turn.defender_flags(turn_args(), image, {}, {}, None)
        self.assertEqual(turn.defender_flags(turn_args(3000), image, {}, {}, None), ['--first-wave-no=d'])

    def test_a_second_icon_of_a_firm_stop_takes_the_place_of_a_time_cut_and_never_the_other_way(self):
        image = frame('w114_disguise')   # the readings are mocked: only the label is needed
        for kind in defender.KINDS_FIRM:
            if kind == 'unknown':
                continue   # an unknown second icon is not read (read_second gives None)
            for first, second in ((kind, 'time_cut'), ('time_cut', kind), ('combo_floor', kind)):
                with unittest.mock.patch.object(defender, 'read_second', return_value=defender.Reading(second, '', (), why=second)):
                    r = defender.add_second_icon(image, defender.Reading(first, '', (), why=first))
                self.assertEqual((r.kind, r.stop), (kind, True), (first, second, r.line()))


class GoldCross(unittest.TestCase):
    """The two gold-cross defenders show the SAME picture (全消光盾 and 毛倡妓): a picture rule cannot separate them, so the icon is a stop and the dialog decides."""

    def test_both_defenders_read_as_the_same_stop_with_no_flag(self):
        a, b = defender.read(frame('w114_cross_light_shield')), defender.read(frame('w114_cross_move_time'))
        c = defender.read(frame('w114_cross_light_shield_b'))   # 全消光盾 of a second day: the newer template cross_c wins on shape and fails its glyph check; the older `cross` passes (review 114, Low)
        for r in (a, b, c):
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


class CrossedSwords(unittest.TestCase):
    """Review 114 round 2 (High): the yellow crossed swords are ONE picture for three colours. The colour is in the dialog text (志村新八 Dark, 庸子 Fire, 真崎杏子 Light), not in the icon:
    the icon names the KIND (`first_no_colour`), gives no flag and the tools stop. Before this round the picture read `first_no:l` with `--first-wave-no=l` on all three."""

    STRIPS = (('w114_swords_dark', 'Dark'), ('w114_swords_fire', 'Fire'), ('w114_swords_light', 'Light'), ('w86_swords_l', 'Light'))

    def test_the_same_picture_of_three_colours_reads_as_the_kind_with_no_colour_and_no_flag(self):
        for name, colour in self.STRIPS:
            r = defender.read(frame(name))
            self.assertEqual((r.label, r.flags, r.stop), ('first_no_colour', (), True), (name, colour, r.line()))
            self.assertNotIn('--first-wave-no', r.line().split(' flags:')[1].split('[')[0])
            self.assertIn('dialog text', r.why)
            self.assertEqual(defender.merge_flags([], r), [])   # nothing is added to a plan

    def test_no_library_template_names_a_colour_for_the_swords(self):
        swords = [e for e in library().values() if e['id'].startswith('swords')]
        self.assertTrue(swords)
        for e in swords:
            self.assertEqual((e['kind'], e['param']), ('first_no_colour', ''), e['id'])
        self.assertIn('first_no_colour', defender.KINDS_STOP)

    def test_the_tool_stops_before_any_touch_and_names_the_dialog_as_the_way_on(self):
        import turn
        for name, colour in self.STRIPS:
            a = SimpleNamespace(wave=1, team=None, use_team_ignores=False, defender_pending=None, flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                                stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})
            with self.assertRaisesRegex(turn.Stop, r'plan_handoff:defender_skill:first_no_colour: .*colour is in the dialog text'):
                turn.defender_flags(a, frame(name), {}, {}, None)
            self.assertEqual(a.flags, [], name)

    def test_the_list_points_the_icon_to_the_first_no_rule_and_the_text_gives_the_colour(self):
        self.assertEqual([e['key'] for e in dl.by_icon('first_no_colour')], ['first-no-colour'])
        # the three dialogs of the three defenders (the OCR text of the recorded dialogs, the colour glyph of each): the colour comes from the text
        for colour, letter in (('暗', 'd'), ('火', 'f'), ('光', 'l')):
            body = f'首批消除{colour}屬性的連擊(Combo)及對敵人發動攻擊，敵人會回復相等於該回合召喚師所造成傷害的血量及反擊自身100%攻擊傷害。'
            self.assertEqual(dl.DialogReading(True, 'unlisted', '某某', body).colours, letter)

    HUES = {'f': 15, 'l': 25, 'g': 63, 'w': 110, 'd': 146}   # the hue of the disc of each crest template (OpenCV, 0 to 179)

    def test_a_crest_is_named_with_the_colour_of_its_disc_or_not_at_all(self):
        """The crests (the colour IS in the picture: a coloured disc): ONLY the slot is turned to other hues. The label never keeps the old colour, and a colour that it names is the colour that the
        disc shows now (a red disc turned to blue IS the blue crest: the templates are cut to the disc since round 3, so the backdrop does not hide that)."""
        named = 0
        for name, dy in (('crest_f', 0), ('crest_g', 0), ('sat_crest_d', 0), ('w86_convert_crest', defender.SLOT2_DY), ('w114_convert_light', defender.SLOT2_DY), ('w114_convert_dark', defender.SLOT2_DY), ('w86_shock_crest', 0)):
            image = cv2.imread(str(FRAMES / f'{name}.png'))
            base = [p for p in defender.read(image).label.split('+') if p.startswith('first_no:')]
            self.assertEqual(len(base), 1, name)
            old = base[0][len('first_no:')]
            for shift in range(30, 151, 10):
                got = [p[len('first_no:')] for p in defender.read(in_slot(image, hue_shift(shift), dy=dy)).label.split('+') if p.startswith('first_no:')]
                hue = (self.HUES[old] + shift) % 180
                for letter in got:
                    named += 1
                    self.assertNotEqual(letter, old, (name, shift))
                    away = abs(self.HUES[letter] - hue)
                    self.assertLessEqual(min(away, 180 - away), 14, (name, shift, letter, hue))
        self.assertGreater(named, 0)   # the check above has cases


class WhatTheIconShows(unittest.TestCase):
    """The audit of review 114 round 2 (High): a flag may carry a colour or a number only when the icon SHOWS it in the part that the reader checks."""

    COLOUR_KINDS = ('first_no', 'clear_all', 'accumulate', 'colour_shield')
    SHOWS = {'first_no': 'the colour of the crest disc (hue check of the whole template)', 'clear_all': 'the flame, swirl or leaf (glyph box)', 'accumulate': 'the symbol of the burst or star (glyph box)',
             'colour_shield': 'the dots (glyph box)'}

    def test_every_template_with_a_colour_flag_checks_the_hue_of_what_shows_it(self):
        for ident, e in library().items():
            if e['kind'] not in self.COLOUR_KINDS or e.get('where') == 'side':
                continue
            self.assertTrue(e['param'], ident)
            if e['kind'] in ('clear_all', 'accumulate', 'colour_shield'):
                self.assertTrue(e.get('glyph_box'), (ident, self.SHOWS[e['kind']]))   # every part of the symbol must have the hue of the template
            else:
                self.assertIn(e['kind'], ('first_no',), ident)

    def test_a_kind_whose_colour_is_not_in_the_icon_has_no_colour_parameter(self):
        for ident, e in library().items():
            if e['kind'] in ('first_no_colour', 'convert', 'convert_unread', 'light_cross', 'disguise', 'five_colour', 'sticky', 'shock', 'puzzle', 'start_end', 'time_cut'):
                self.assertEqual(e['param'] if e['kind'] != 'puzzle' else '', '', (ident, e['kind']))
        # a reading of such a kind carries no colour flag, whatever template made it
        for name in ('w114_swords_dark', 'w114_cross_move_time', 'w114_disguise', 'w114_shield3_text', 'w114_convert_light'):
            r = defender.read(frame(name))
            self.assertFalse([f for f in r.flags if f.partition('=')[0] in ('--clear-all', '--first-wave-no') and r.kind != 'convert'], (name, r.line()))

    def test_a_number_flag_is_read_by_the_digit_reader_from_the_marker(self):
        for ident, e in library().items():
            if e['kind'] in ('combo_floor', 'combo_exact'):
                self.assertTrue(e.get('digit_box') and e.get('family'), ident)   # the number of the flag is the digit in the digit box, checked against the other digits of its family

    def test_the_turn_counter_of_a_side_mark_and_the_counter_of_a_burst_carry_no_flag(self):
        """The turn number of a side mark (`>=6 COM`, 5 turns left) and the counter of a burst or star (10 runes left) are NOT read; no flag uses them."""
        for ident, e in library().items():
            if e['kind'] == 'accumulate':
                self.assertTrue(e.get('match_box'), ident)   # the counter is cut off the compared part
        r = defender.read(frame('w114_star_l'))
        self.assertEqual(r.flags, ('--clear-all=l',))


class ConvertUnread(unittest.TestCase):
    """Review 114 round 2 (Medium 2): a conversion went on with NO ban when its crest was not read (艾爾文‧史密斯 and 睡魔, Dark). No crest = a stop with its own reason."""

    def test_a_conversion_without_its_crest_stops_with_its_own_reason_and_no_flag(self):
        import turn
        for name, crests in (('w114_convert_dark', {'crest_d', 'crest_d_b'}), ('w114_convert_light', {'crest_l'}), ('w86_convert_crest', {'crest_w'})):
            with defender_eval.without(crests):   # no template names the crest: what every recorded Dark conversion was before
                r = defender.read(frame(name))
                self.assertEqual((r.label, r.flags, r.stop), ('convert_unread', (), True), (name, r.line()))
                a = turn_args()
                with self.assertRaisesRegex(turn.Stop, '^plan_handoff:defender_skill:convert_unread: .*crest under the orb stack was not read.*read the dialog'):
                    turn.defender_flags(a, frame(name), {}, {}, None)
                self.assertEqual(a.flags, [])

    def test_the_operator_is_told_to_open_the_dialog(self):
        lines, entry, ask = dl.next_lines('convert_unread')
        self.assertEqual((entry, ask), (None, True))
        self.assertTrue(lines[0].startswith(dl.READ), lines)

    def test_a_crest_that_is_covered_or_has_another_hue_is_a_stop_and_no_wrong_colour(self):
        image = frame('w114_convert_dark')
        below = (defender.SLOT2_DY + 6, defender.SLOT2_DY + 38, 0, 38)   # the rows of the crest, under the orb stack
        for change in (lambda piece: np.full_like(piece, 45), blur(4.0), hue_shift(30), hue_shift(120)):   # the turned hues (177 and 87) are the hue of no crest
            r = defender.read(in_slot(image, change, part=below))
            self.assertEqual((r.kind, r.flags, r.stop), ('convert_unread', (), True), r.line())

    def test_only_a_crest_lets_a_conversion_go_on(self):
        image = frame('w114_convert_dark')
        stack = defender.Reading('convert', '', ())
        for second, flags in (('combo_floor', ('--total-combos=6+',)), ('five_colour', ('--first-wave-have=w,f,g,l,d',)), ('lock', ())):
            with unittest.mock.patch.object(defender, 'read_second', return_value=defender.Reading(second, '', flags)):
                self.assertEqual(defender.add_second_icon(image, stack).kind, 'convert_unread', second)
        with unittest.mock.patch.object(defender, 'read_second', return_value=defender.Reading('convert', '', ())):   # a conversion as the second icon: its crest has no place
            r = defender.add_second_icon(image, defender.Reading('five_colour', '', ()))
        self.assertEqual((r.kind, r.stop, r.marks), ('convert_unread', True, ('five_colour',)))


class Crests(unittest.TestCase):
    """Round 3: the crests are compared on their disc only. The colour score of a crest of another colour is far below the limit (before: 0.46 for the gold template on a purple crest)."""

    STRIPS = {'w114_convert_dark': 'd', 'w114_convert_light': 'l', 'w86_convert_crest': 'w'}

    def test_the_dark_crest_is_read_on_another_wave_than_its_template(self):
        r = defender.read(frame('w114_convert_dark'))
        self.assertEqual((r.label, r.flags, r.stop), ('convert+first_no:d@slot2', ('--first-wave-no=d',), False))
        self.assertNotEqual(LABELS['w114_convert_dark']['source'].split('/')[1], library()['crest_d_b']['source'].split('/')[1])

    def test_a_crest_template_of_another_colour_is_far_below_the_colour_limit(self):
        for name, colour in self.STRIPS.items():
            image = frame(name)
            rows = {t[2]: t for t in defender.scores(image, defender.locate_cd(image)[0], defender.SLOT2_DY) if t[3]['kind'] == 'first_no'}
            self.assertGreaterEqual(len(rows), 6)
            for ident, t in rows.items():
                if t[3]['param'] != colour:
                    self.assertLess(t[1], defender.COLOUR_MIN / 2, (name, ident, t[:2]))
            self.assertGreater(max(t[1] for t in rows.values() if t[3]['param'] == colour), 0.9, name)

    def test_a_white_crest_is_not_named_by_its_faint_tint(self):
        """Recorded (relic stage): a WHITE round crest with a blue tint. By hue alone the blue crest scored 0.49 on it, over COLOUR_MIN; only the rival margin refused the name."""
        image = frame('w114_crest_white')
        r = defender.read(image)
        self.assertEqual((r.kind, r.flags, r.stop), ('unknown', (), True), r.line())
        others = {i for i, e in library().items() if e['kind'] == 'first_no' and e['param'] != 'w'}
        with defender_eval.without(others):   # no rival crest: the colour check alone must refuse it
            self.assertEqual(defender.read(image).kind, 'unknown')
            with unittest.mock.patch.object(defender, 'CREST_SAT', -1):   # the check off: the wrong name is there
                self.assertEqual(defender.read(image).flags, ('--first-wave-no=w',))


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
