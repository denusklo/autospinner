"""Work order 72: the reader of the arena defender's skill icon (defender.py) and its use in turn.py and status.py.

The pictures are strips of saved native captures (fixtures/defender/frames/, cut by `defender_eval.py frames`): each kind from another
moment than its template was cut from, some from another tower. The templates are fixtures/defender/*.png (library.json says which recorded
frame and which live play each one was cut from). Needs no recording and no device.
"""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import defender

HERE = Path(__file__).resolve().parent
FRAMES = defender.FIXTURES / 'frames'
LABELS = json.loads((FRAMES / 'labels.json').read_text(encoding='utf-8'))


def frame(name):
    return cv2.imread(str(FRAMES / f'{name}.png'))


def slot_box(image):
    """(x0, left, top, right, bottom) of the icon slot of a test frame, in the 540x1170 frame."""
    x, _ = defender.locate_cd(image)
    return x, x + defender.SLOT_LEFT, defender.SLOT_TOP, x + defender.SLOT_LEFT + defender.SLOT_W, defender.SLOT_TOP + defender.SLOT_H


class Kinds(unittest.TestCase):
    def test_every_kind_is_read_from_a_picture_that_is_not_the_template(self):
        for name, info in LABELS.items():
            r = defender.read(frame(name))
            self.assertEqual(r.label, info['label'].replace(' ', '-'), (name, info['source'], r.line()))

    def test_flags_and_stops_of_each_kind(self):
        want = {'hourglass': ((), True), 'combo5': (('--total-combos=5+',), False), 'puzzle': ((), True),
                'shield_dl': (('--first-wave-have=d,l',), False), 'shield3': (('--first-wave-have=w,f,g,l,d',), False),   # work order 86 round 3: the superset again (the dots are information only)
                'shield4': (('--first-wave-have=w,f,g,l,d',), False), 'flame': (('--clear-all=f',), False),
                'swap_w': (('--clear-all=w', '--total-combos=6+'), False), 'crest_f': (('--first-wave-no=f',), False), 'crest_g': (('--first-wave-no=g',), False),
                'whirl': ((), False), 'six': (('--first-combos=6',), False), 'lock': ((), False), 'orb': ((), False), 'backdrop': ((), False),
                'star': (('--clear-all=w',), False),
                # work order 80: the 25 waves of sat-1212
                'sat_com6': (('--total-combos=6+',), False), 'sat_leaf': (('--clear-all=g',), False), 'sat_plate_dim': ((), True),
                'sat_shield_fx': (('--first-wave-have=w,f,g,l,d',), False), 'sat_cross': ((), True),   # work order 114: the gold cross is a stop (light_cross)
                 'sat_star_l': (('--clear-all=l',), False),
                'sat_arms': ((), False), 'sat_side_only': ((), True), 'sat_burst_side': (('--clear-all=f', '--total-combos=6+'), False),
                'sat_flame_side': (('--clear-all=f', '--total-combos=6+'), False), 'sat_blank_fx': ((), True),
                'sat_shield_white': (('--first-wave-have=w,f,g,l,d',), False), 'sat_arms_fx': ((), False), 'sat_ring5': (('--first-combos=5',), False),
                'sat_burst_h': (('--clear-all=h',), False), 'sat_crest_d': (('--first-wave-no=d',), False), 'sat_whirl': ((), False), 'sat_whirl_side': (('--total-combos=6+',), False), 'hourglass_side': (('--total-combos=5+',), True), 'sat_number': ((), True)}
        for name, (flags, stop) in want.items():
            r = defender.read(frame(name))
            self.assertEqual((r.flags, r.stop), (flags, stop), (name, r.line()))

    def test_a_native_capture_and_a_screenrecord_frame_read_alike(self):
        """The live capture is the 540x1170 screenrecord frame; a native 1080x2340 capture is reduced by 2. Both are accepted."""
        small = frame('shield_dl')
        native = cv2.resize(small, (1080, 2340), interpolation=cv2.INTER_CUBIC)
        self.assertEqual(defender.read(native).label, defender.read(small).label)
        with self.assertRaises(ValueError):
            defender.read(np.zeros((100, 100, 3), np.uint8))

    def test_none_needs_positive_evidence_a_missing_label_is_unknown(self):
        blank = np.zeros((1170, 540, 3), np.uint8)
        r = defender.read(blank)
        self.assertEqual((r.kind, r.stop), ('unknown', True), r.line())
        self.assertIn('CD', r.why)
        covered = frame('backdrop')
        x, *_ = slot_box(covered)
        covered[225:250, x - 5:x + 60] = 90    # the CD label is hidden (an effect or a number over it)
        self.assertEqual(defender.read(covered).kind, 'unknown')


class NotSure(unittest.TestCase):
    """What must NOT be read as a kind: a look-alike, an icon that an effect half hides, a number nobody has seen, a flash."""

    def test_a_shield_with_other_colour_dots_is_not_the_shield_of_the_template(self):
        img = frame('shield_dl')
        x, l, t, r, b = slot_box(img)
        patch_ = img[t:b, l:r].copy()
        hsv = cv2.cvtColor(patch_, cv2.COLOR_BGR2HSV)
        hsv[..., 0] = (hsv[..., 0].astype(int) + 60) % 180      # every colour rotated: purple + orange dots become green + blue-ish
        img[t:b, l:r] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def recolour(self, img, lo, hi, to):
        x, l, t, r, b = slot_box(img)
        piece = img[t:b, l:r]
        hsv = cv2.cvtColor(piece, cv2.COLOR_BGR2HSV)
        mask = (hsv[..., 0] >= lo) & (hsv[..., 0] <= hi) & (hsv[..., 1] > 100)
        hsv[..., 0][mask] = to
        img[t:b, l:r] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        return int(mask.sum())

    def test_a_shield_with_ONE_other_dot_is_unknown(self):
        """Review 72 H1: the frame of a shield is the same whatever its dots are. Each dot is recoloured alone (purple, orange, blue, green, red dots)."""
        cases = (('shield_dl', 125, 165, (60, 105, 0)), ('shield_dl', 10, 22, (105, 60, 150)), ('shield3', 100, 125, (60, 0, 150)),
                 ('shield3', 45, 75, (0, 105, 150)), ('shield3', 0, 8, (60, 105, 150)), ('shield4', 100, 125, (60, 0, 150)), ('shield4', 45, 75, (0, 105, 150)))
        for name, lo, hi, targets in cases:
            for to in targets:
                img = frame(name)
                self.assertGreater(self.recolour(img, lo, hi, to), 5, (name, lo))
                got = defender.read(img)
                self.assertEqual((got.kind, got.stop), ('unknown', True), (name, lo, to, got.line()))

    def test_a_clear_all_plate_with_another_symbol_is_unknown(self):
        """Review 72 H2: the plate frame matches whatever is painted inside it. A leaf, a cross, a disc and a bar in five colours over the swirl and the flame."""
        for name in ('swap_w', 'flame'):
            for colour in ((0, 200, 0), (0, 220, 220), (255, 255, 255), (30, 30, 230), (200, 60, 200)):
                for shape in ('leaf', 'cross', 'disc', 'bar'):
                    img = frame(name)
                    x, l, t, r, b = slot_box(img)
                    cv2.rectangle(img, (l + 10, t + 11), (l + 28, t + 29), (35, 35, 35), -1)
                    if shape == 'disc':
                        cv2.circle(img, (l + 19, t + 20), 6, colour, -1)
                    elif shape == 'cross':
                        cv2.line(img, (l + 12, t + 20), (l + 26, t + 20), colour, 3)
                        cv2.line(img, (l + 19, t + 13), (l + 19, t + 27), colour, 3)
                    elif shape == 'bar':
                        cv2.rectangle(img, (l + 12, t + 18), (l + 26, t + 22), colour, -1)
                    else:
                        cv2.ellipse(img, (l + 19, t + 20), (8, 4), 45, 0, 360, colour, -1)
                    got = defender.read(img)
                    self.assertEqual((got.kind, got.stop), ('unknown', True), (name, colour, shape, got.line()))

    def test_a_blob_in_the_hue_of_the_symbol_is_not_the_symbol(self):
        """Review 72 r2 M1: a filled leaf, disc, bar, cross or blob in the swirl's own blue (and in four other blues) has the hue of the glyph pixels
        it covers; the frame's vivid pixels must lie on the template's glyph and cover it."""
        for colour in ((255, 150, 30), (255, 200, 0), (255, 255, 0), (230, 120, 20), (200, 200, 255)):
            for shape in ('leaf', 'disc', 'bar', 'cross', 'blob'):
                img = frame('swap_w')
                x, l, t, r, b = slot_box(img)
                cv2.rectangle(img, (l + 10, t + 11), (l + 28, t + 29), (35, 35, 35), -1)
                if shape == 'disc':
                    cv2.circle(img, (l + 19, t + 20), 6, colour, -1)
                elif shape == 'cross':
                    cv2.line(img, (l + 12, t + 20), (l + 26, t + 20), colour, 3)
                    cv2.line(img, (l + 19, t + 13), (l + 19, t + 27), colour, 3)
                elif shape == 'bar':
                    cv2.rectangle(img, (l + 12, t + 18), (l + 26, t + 22), colour, -1)
                elif shape == 'blob':
                    cv2.rectangle(img, (l + 12, t + 13), (l + 26, t + 27), colour, -1)
                else:
                    cv2.ellipse(img, (l + 19, t + 20), (8, 4), 45, 0, 360, colour, -1)
                got = defender.read(img)
                self.assertEqual((got.kind, got.stop), ('unknown', True), (colour, shape, got.line()))

    def test_the_unchanged_shields_and_plates_keep_their_glyph_score(self):
        for name in ('shield_dl', 'shield3', 'shield4', 'flame', 'swap_w'):
            img = frame(name)
            x, *_ = slot_box(img)
            self.assertGreaterEqual(defender.scores(img, x)[0][5], defender.GLYPH_MIN, name)
        data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
        for e in data['entries']:
            if e['kind'] in ('colour_shield', 'five_colour', 'clear_all'):
                self.assertEqual(len(e['glyph_box']), 4, e['id'])

    def test_a_flipped_icon_is_a_look_alike(self):
        for name in ('hourglass', 'flame', 'swap_w', 'whirl'):
            img = frame(name)
            x, l, t, r, b = slot_box(img)
            img[t:b, l:r] = img[t:b, l:r][::-1]               # upside down: the same colours and about the same shape
            got = defender.read(img)
            self.assertNotEqual(got.label, defender.read(frame(name)).label, (name, got.line()))
            self.assertEqual(got.kind, 'unknown', (name, got.line()))

    def test_the_same_icon_with_an_effect_over_half_of_it_is_unknown(self):
        for name in ('hourglass', 'shield3', 'flame', 'combo5', 'crest_f', 'six', 'backdrop'):
            img = frame(name)
            x, l, t, r, b = slot_box(img)
            img[t:b, l + (r - l) // 2 - 4:r] = (230, 200, 255)   # a pink-white flash over the right half
            got = defender.read(img)
            self.assertEqual((got.kind, got.stop), ('unknown', True), (name, got.line()))

    def test_a_damage_number_over_the_icon_is_unknown(self):
        for name in ('shield_dl', 'puzzle', 'backdrop'):
            img = frame(name)
            x, l, t, r, b = slot_box(img)
            cv2.putText(img, '3027', (l - 4, t + 34), cv2.FONT_HERSHEY_DUPLEX, 0.9, (200, 60, 230), 3)
            got = defender.read(img)
            self.assertEqual(got.kind, 'unknown', (name, got.line()))

    def test_a_white_flash_is_never_none(self):
        img = frame('backdrop')
        x, l, t, r, b = slot_box(img)
        img[t - 12:b + 12, l - 12:r + 12] = 250
        got = defender.read(img)
        self.assertEqual(got.kind, 'unknown', got.line())

    def test_a_combo_marker_with_another_number_is_not_read_as_5(self):
        img = frame('combo5')
        x, l, t, r, b = slot_box(img)
        digit = img[t + 5:t + 26, l + 16:l + 30].copy()
        img[t + 5:t + 26, l + 16:l + 30] = cv2.flip(digit, 1)      # the 5 mirrored is no 5 (a 7 or a 3 would also differ)
        got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def test_another_digit_on_the_same_marker_fails_the_digit_check_even_when_the_rest_matches(self):
        """The digit is most of the picture, so another number already lowers the score below ACCEPT. The digit check is the second defence: with ACCEPT
        lowered to 0.3 (the rest of the marker or ring matches) a 7, 3 or 9 over the 5, and a 5 or 8 in the ring of 6, are still not read."""
        for name, box, text, colour in (('combo5', (16, 5, 30, 26), '7', (255, 255, 255)), ('combo5', (16, 5, 30, 26), '3', (255, 255, 255)),
                                        ('combo5', (16, 5, 30, 26), '9', (255, 255, 255)), ('six', (12, 8, 25, 29), '5', (0, 170, 255)),
                                        ('six', (12, 8, 25, 29), '8', (0, 170, 255))):
            img = frame(name)
            x, l, t, r, b = slot_box(img)
            x0, y0, x1, y1 = box
            region = img[t + y0:t + y1, l + x0:l + x1]
            region[:] = np.median(region.reshape(-1, 3), axis=0)
            cv2.putText(img, text, (l + x0, t + y1 - 1), cv2.FONT_HERSHEY_DUPLEX, 0.9, (0, 0, 0), 3)
            cv2.putText(img, text, (l + x0, t + y1 - 1), cv2.FONT_HERSHEY_DUPLEX, 0.9, colour, 1)
            with patch.multiple(defender, ACCEPT=0.30, RIVAL=0.0):
                got = defender.read(img)
            self.assertEqual((got.kind, got.stop), ('unknown', True), (name, text, got.line()))
            self.assertIn('number', got.why, (name, text, got.line()))

    def test_a_ring_with_another_number_is_not_read_as_6(self):
        img = frame('six')
        x, l, t, r, b = slot_box(img)
        digit = img[t + 8:t + 29, l + 12:l + 25].copy()
        img[t + 8:t + 29, l + 12:l + 25] = cv2.flip(digit, 0)
        got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def test_two_enemies_are_not_read(self):
        img = frame('shield_dl')
        x, *_ = slot_box(img)
        cd = defender.redness(img)[226:246, x:x + 28]
        other = img.copy()
        far = min(520 - 30, x + 150)
        other[226:246, far:far + 28] = img[226:246, x:x + 28]
        got = defender.read(other)
        self.assertEqual(got.kind, 'unknown')
        self.assertIn('two CD', got.why)
        self.assertGreater(cd.max(), 0)

    def test_a_star_with_a_number_is_an_accumulating_shield_of_its_colour(self):
        """Work order 80: the blue star of arena-t1 (the live operator played --clear-all=w) and the gold star, the red burst and the pink burst of sat-1212
        (the user: that many runes of the colour over all moves). The number goes down every turn, so the template is the burst alone."""
        for name, flags in (('star', ('--clear-all=w',)), ('sat_star_l', ('--clear-all=l',)), ('sat_burst_h', ('--clear-all=h',))):
            got = defender.read(frame(name))
            self.assertEqual((got.kind, got.flags, got.stop), ('accumulate', flags, False), (name, got.line()))


class WorkOrder80(unittest.TestCase):
    """Work order 80 (what failed on the phone in the arena of 2026-12-12/13): none only on evidence, the digit reader, side marks, the second capture."""

    def test_none_is_returned_only_for_a_known_no_shield_icon_or_a_proved_empty_slot(self):
        data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
        notes = {e['note'] for e in data['entries'] if e['kind'] == 'none'}
        self.assertEqual(notes, {'backdrop', 'orange orb', 'arms up'}, notes)       # the user said so for each icon; the gold cross is NOT here any more
        self.assertEqual(next(e for e in data['entries'] if e['id'] == 'cross')['kind'], 'light_cross')   # work order 114: was clear_all
        for name in LABELS:
            r = defender.read(frame(name))
            if r.kind == 'none':
                self.assertTrue(r.why.startswith(('known no-shield icon', 'empty slot')), (name, r.line()))
            else:
                self.assertNotEqual(r.kind, 'none', name)

    def test_an_icon_that_no_template_has_is_unknown_never_none(self):
        """A plate with a symbol nobody recorded, drawn on the quiet backdrop of a `none` frame: gold, green, red, purple, white; a ring, a bar, a triangle."""
        for colour in ((0, 215, 255), (60, 200, 60), (40, 40, 220), (200, 60, 160), (245, 245, 245)):
            for shape in ('ring', 'bar', 'triangle', 'dots'):
                img = frame('backdrop')
                x, l, t, r, b = slot_box(img)
                cv2.rectangle(img, (l + 7, t + 9), (l + 30, t + 31), (40, 40, 40), -1)
                if shape == 'ring':
                    cv2.circle(img, (l + 19, t + 20), 7, colour, 2)
                elif shape == 'bar':
                    cv2.rectangle(img, (l + 11, t + 17), (l + 27, t + 23), colour, -1)
                elif shape == 'triangle':
                    cv2.fillPoly(img, [np.array([[l + 19, t + 12], [l + 12, t + 28], [l + 26, t + 28]])], colour)
                else:
                    for dx, dy in ((12, 14), (24, 14), (18, 26)):
                        cv2.circle(img, (l + dx, t + dy), 3, colour, -1)
                got = defender.read(img)
                self.assertEqual((got.kind, got.stop), ('unknown', True), (colour, shape, got.line()))

    def test_the_gold_cross_is_a_stop_because_two_rules_show_it(self):
        """Work order 114: the gold cross was `clear_all:l` (the user's words for 全消光盾 on sat-1212). 毛倡妓 (a move-time rule, arena-1215 battles 6 to 10) shows the SAME picture, and
        a wrong clear-all passes --clear-all=l into a move that must not clear Light: no picture feature separates them, so the icon is a stop that names both (the dialog decides)."""
        for name in ('sat_cross',):
            got = defender.read(frame(name))
            self.assertEqual((got.kind, got.detail, got.flags, got.stop), ('light_cross', '', (), True), got.line())
            self.assertIn('毛倡妓', got.why)

    def test_an_empty_slot_needs_a_second_capture(self):
        self.assertTrue(defender.read(frame('backdrop')).confirm)
        self.assertFalse(defender.read(frame('orb')).confirm)          # a known icon that is no shield
        self.assertFalse(defender.read(frame('sat_arms')).confirm)
        import turn
        later = defender.read(frame('sat_plate_dim'))
        first = defender.read(frame('backdrop'))
        with patch.object(turn.time, 'sleep') as sleep, patch.object(turn.drag, 'capture_raw', return_value=b'x'), patch.object(turn.drag, 'raw_frame', return_value=frame('sat_plate_dim')):
            record = {}
            got = turn.confirm_empty(['adb'], first, record)
        sleep.assert_called_once_with(turn.CONFIRM_EMPTY_S)
        self.assertEqual((got.kind, got.stop), ('puzzle', True), got.line())          # the plate that was still fading in
        self.assertEqual(record['defender_first']['kind'], 'none')
        with patch.object(turn.time, 'sleep'), patch.object(turn.drag, 'capture_raw', return_value=b'x'), patch.object(turn.drag, 'raw_frame', return_value=frame('backdrop')):
            got = turn.confirm_empty(['adb'], first, {})
        self.assertEqual(got.kind, 'none')
        self.assertFalse(got.confirm)
        self.assertIn('second capture', got.why)
        self.assertEqual(later.kind, 'puzzle')

    def test_a_ring_with_a_5_is_not_a_ring_with_a_6(self):
        """The reading that was wrong on the phone (status.py: combo_exact:6 for the ring 5). The digit reader decides by the glyph pixels of the digit."""
        self.assertEqual(defender.read(frame('sat_ring5')).label, 'combo_exact:5')
        self.assertEqual(defender.read(frame('six')).label, 'combo_exact:6')
        import defender_eval
        with defender_eval.without({'ring5'}):      # only the ring of 6 is known: the 5 must not be read as 6
            got = defender.read(frame('sat_ring5'))
            self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())
            self.assertIn('number', got.why)
        with defender_eval.without({'six'}):
            got = defender.read(frame('six'))
            self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def test_a_combo_marker_is_read_with_its_own_number(self):
        self.assertEqual(defender.read(frame('sat_com6')).flags, ('--total-combos=6+',))
        self.assertEqual(defender.read(frame('combo5')).flags, ('--total-combos=5+',))
        import defender_eval
        with defender_eval.without({'combo6'}):      # without a template of 6: the 6 is not read as 5
            got = defender.read(frame('sat_com6'))
            self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())
        with defender_eval.without({'combo5', 'combo5_glow', 'combo5_purple'}):
            got = defender.read(frame('combo5'))
            self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def test_a_side_mark_adds_its_combo_floor_and_an_unexplained_strip_stops(self):
        got = defender.read(frame('sat_burst_side'))
        self.assertEqual((got.kind, got.detail, got.marks, got.flags), ('accumulate', 'f', ('combo_floor:6@side',), ('--clear-all=f', '--total-combos=6+')))
        self.assertEqual(got.label, 'accumulate:f+combo_floor:6@side')
        self.assertEqual(defender.label_of(got.as_dict()), got.label)
        quiet_strip = frame('sat_arms')
        marks, issue = defender.read_side(quiet_strip)
        self.assertEqual((marks, issue), ([], None))
        img = frame('sat_arms')
        cv2.circle(img, (30, 340), 9, (255, 255, 255), 3)         # a mark that no template has
        got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())
        self.assertIn('strip', got.why)
        img = frame('sat_burst_side')
        x0, y0, x1, y1 = 20, 321, 36, 345                        # the 6 of the side mark replaced by a 8
        img[y0:y1, x0:x1] = np.median(img[y0:y1, x0:x1].reshape(-1, 3), axis=0)
        cv2.putText(img, '8', (x0, y1 - 1), cv2.FONT_HERSHEY_DUPLEX, 0.9, (0, 0, 0), 3)
        cv2.putText(img, '8', (x0, y1 - 1), cv2.FONT_HERSHEY_DUPLEX, 0.9, (255, 255, 255), 1)
        got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True), got.line())

    def test_an_hourglass_at_the_left_edge_is_a_time_cut_and_keeps_the_other_flags(self):
        """arena-1209 wave 2 of three battles: `>=5 COM` under the label and an hourglass with `1` turn left at the left edge. The kind is time_cut (a stop unless
        the run types --time-cut-ms), and when it goes on the flags of the other skill are still asked for."""
        got = defender.read(frame('hourglass_side'))
        self.assertEqual((got.kind, got.stop, got.flags), ('time_cut', True, ('--total-combos=5+',)), got.line())
        self.assertIn('combo_floor:5', got.marks)
        self.assertEqual(defender.label_of(got.as_dict()), got.label)
        import turn
        a = type('A', (), {})()
        a.wave, a.move_time, a.time_cut_ms, a.flags, a.stage = 1, 5000, 3000, [], dict(waves=[1] * 5)
        record = {}
        with patch.object(turn.defender, 'read', return_value=got):
            flags = turn.defender_flags(a, np.zeros((1170, 540, 3), np.uint8), record, {})
        self.assertEqual((flags, a.wave_move_time), (['--total-combos=5+'], 3000))      # typed for this icon: it goes on, with the combo floor
        a.time_cut_ms = None
        with patch.object(turn.defender, 'read', return_value=got):
            with self.assertRaises(turn.Stop) as stopped:
                turn.defender_flags(a, np.zeros((1170, 540, 3), np.uint8), {}, {})
        self.assertTrue(str(stopped.exception).startswith('plan_handoff:defender_skill:time_cut'))

    def test_a_side_mark_is_read_beside_an_hourglass_and_a_puzzle_plate(self):
        """Review 80 round 1 (M1): the recorded hourglass and puzzle plate with the recorded side mark `>=6 COM` (sat-1212 battle 3 strip)."""
        side = frame('sat_burst_side')
        for name, kind in (('hourglass', 'time_cut'), ('puzzle', 'puzzle')):
            img = frame(name)
            self.assertEqual(defender.read(img).kind, kind)
            img[270:430, 0:90] = side[270:430, 0:90]
            got = defender.read(img)
            self.assertEqual((got.kind, got.stop, got.flags), (kind, True, ('--total-combos=6+',)), (name, got.line()))
            self.assertIn('combo_floor:6@side', got.marks, name)
            self.assertIn('combo_floor:6@side', got.label)
            self.assertEqual(defender.label_of(got.as_dict()), got.label)
        import turn
        a = type('A', (), {})()
        a.wave, a.move_time, a.time_cut_ms, a.flags, a.stage = 1, 5000, 3000, [], dict(waves=[1] * 5)
        img = frame('hourglass')
        img[270:430, 0:90] = side[270:430, 0:90]
        with patch.object(turn.defender, 'read', return_value=defender.read(img)):
            flags = turn.defender_flags(a, np.zeros((1170, 540, 3), np.uint8), {}, {})
        self.assertEqual(flags, ['--total-combos=6+'])       # typed --time-cut-ms: the wave goes on WITH the combo floor of the mark
        # review 80 round 2 (N1): the hourglass as a SIDE mark must not hide the icon under the label: the recorded plate stays a stop, also with --time-cut-ms
        hourglass_strip = frame('hourglass_side')
        for plate in ('puzzle', 'sat_plate_dim'):
            img = frame(plate)
            img[270:430, 0:90] = hourglass_strip[270:430, 0:90]
            got = defender.read(img)
            self.assertEqual((got.kind, got.stop), ('puzzle', True), (plate, got.line()))
            self.assertIn('time_cut@side', got.label)
            a.time_cut_ms = 3000
            with patch.object(turn.defender, 'read', return_value=got):
                with self.assertRaises(turn.Stop) as stopped:
                    turn.defender_flags(a, np.zeros((1170, 540, 3), np.uint8), {}, {})
            self.assertTrue(str(stopped.exception).startswith('plan_handoff:defender_skill:puzzle'), str(stopped.exception))
        for icon in ('whirl', 'lock'):                       # start/end and lock are tested on the kind by turn.py: refused beside an hourglass mark
            img = frame(icon)
            img[270:430, 0:90] = hourglass_strip[270:430, 0:90]
            got = defender.read(img)
            self.assertEqual((got.kind, got.stop), ('unknown', True), (icon, got.line()))
        self.assertEqual(defender.read(hourglass_strip).label.count('time_cut'), 2)   # hourglass in both places: one icon label and the mark, not three
        for name in ('hourglass', 'puzzle'):                 # an unexplained strip beside them: unknown (also with --time-cut-ms)
            img = frame(name)
            cv2.circle(img, (30, 340), 9, (255, 255, 255), 3)
            got = defender.read(img)
            self.assertEqual((got.kind, got.stop), ('unknown', True), (name, got.line()))

    def test_an_empty_slot_with_a_side_mark_is_the_mark(self):
        img = frame('backdrop')
        side = frame('sat_burst_side')
        img[270:430, 0:90] = side[270:430, 0:90]
        got = defender.read(img)
        self.assertEqual((got.kind, got.detail, got.flags, got.stop), ('combo_floor', '6', ('--total-combos=6+',), False), got.line())
        self.assertEqual(defender.read(frame('sat_side_only')).kind, 'unknown')      # the slot is not proved empty (a horn is in it): stop, read the picture
        self.assertEqual(defender.read(frame('backdrop')).kind, 'none')              # no mark and an empty slot: none

    def test_a_mark_that_cannot_hold_with_the_icon_is_unknown(self):
        img = frame('sat_burst_side')
        with patch.object(defender, 'merge_flags', side_effect=defender.Conflict('x')):
            got = defender.read(img)
        self.assertEqual((got.kind, got.stop), ('unknown', True))
        self.assertIn('cannot both hold', got.why)


class MergeWithThePlan(unittest.TestCase):
    def reading(self, name):
        return defender.read(frame(name))

    def test_a_plan_without_flags_gets_the_flags_of_the_icon(self):
        self.assertEqual(defender.merge_flags([], self.reading('shield3')), ['--first-wave-have=w,f,g,l,d'])
        self.assertEqual(defender.merge_flags(['--beam=800'], self.reading('flame')), ['--beam=800', '--clear-all=f'])
        self.assertEqual(defender.merge_flags(['--beam=800'], self.reading('backdrop')), ['--beam=800'])

    def test_colours_are_united_and_the_higher_floor_wins(self):
        self.assertEqual(defender.merge_flags(['--first-wave-have=w'], self.reading('shield_dl')), ['--first-wave-have=d,l,w'])
        self.assertEqual(defender.merge_flags(['--first-combos=7+'], self.reading('combo5')), ['--first-combos=7+'])   # a first batch with 7 combos has 5 in all batches
        self.assertEqual(defender.merge_flags(['--first-combos=3+'], self.reading('combo5')), ['--first-combos=3+', '--total-combos=5+'])
        self.assertEqual(defender.merge_flags(['--total-combos=8+'], self.reading('combo5')), ['--total-combos=8+'])
        self.assertEqual(defender.merge_flags(['--total-combos=3+'], self.reading('sat_com6')), ['--total-combos=6+'])
        self.assertEqual(defender.merge_flags(['--first-combos=6'], self.reading('six')), ['--first-combos=6'])

    def test_two_targets_of_the_first_batch_are_a_conflict(self):
        for flag in ('--first-runes=12', '--first-attr-combos=3+'):
            with self.assertRaises(defender.Conflict, msg=flag):
                defender.merge_flags([flag], self.reading('six'))
            self.assertEqual(defender.merge_flags([flag], self.reading('combo5')), [flag, '--total-combos=5+'])   # a total count is no target of the first batch
        self.assertEqual(defender.merge_flags(['--first-runes=12'], self.reading('shield_dl')), ['--first-runes=12', '--first-wave-have=d,l'])

    def test_what_cannot_both_hold_is_a_conflict(self):
        for plan, name in ((['--first-combos=max'], 'combo5'), (['--total-combos=max'], 'combo5'), (['--first-combos=7'], 'six'),
                           (['--first-wave-no=d'], 'shield_dl'), (['--first-wave-no=f'], 'flame'), (['--clear-all=g', '--first-wave-no=f'], 'flame')):
            with self.assertRaises(defender.Conflict, msg=(plan, name)):
                defender.merge_flags(plan, self.reading(name))


class Library(unittest.TestCase):
    def test_every_template_is_labelled_with_its_source_and_the_live_play(self):
        data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
        kinds = {e['kind'] for e in data['entries']}
        self.assertTrue({'none', 'combo_floor', 'combo_exact', 'colour_shield', 'five_colour', 'clear_all', 'first_no', 'lock', 'puzzle', 'start_end', 'time_cut',
                         'accumulate', 'unknown'} <= kinds, kinds)
        for e in data['entries']:
            self.assertTrue(e['source'] and e['why'], e['id'])
            self.assertTrue((defender.FIXTURES / e['file']).is_file(), e['id'])
        for e in data['entries']:
            if e['kind'] in ('combo_floor', 'combo_exact'):
                self.assertEqual(len(e['digit_box']), 4, e['id'])
                self.assertIn(e['family'], defender.DIGIT_STYLE, e['id'])
                self.assertEqual(str(e['digit']), e['param'], e['id'])

    def test_no_template_file_has_the_name_of_a_windows_device(self):
        """Work order 80: `com6.png` could not be written or committed on Windows (COM1 to COM9, LPT1 to LPT9, CON, PRN, AUX, NUL are devices)."""
        import re
        data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
        for e in data['entries']:
            self.assertIsNone(re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', e['file']), e['file'])
        for path in defender.FIXTURES.rglob('*'):
            self.assertIsNone(re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', path.name), path)

    def test_each_template_is_read_as_itself(self):
        for ident, entry, _, _ in defender.library():
            image = cv2.imread(str(defender.FIXTURES / entry['file']))
            m = defender.MARGIN
            # the template window, put back into a frame at the place of the label that the build used
            canvas = np.zeros((1170, 540, 3), np.uint8)
            x0 = 100
            canvas[defender.SLOT_TOP - m:defender.SLOT_TOP + defender.SLOT_H + m, x0 + defender.SLOT_LEFT - m:x0 + defender.SLOT_LEFT + defender.SLOT_W + m] = image
            self.assertGreater(defender.scores(canvas, x0)[0][0], 0.95, ident)


class Comparison(unittest.TestCase):
    """defender_eval.agree: the reading against what the live operator asked for on the wave (the table of the report)."""

    def verdict(self, name, options, played=True):
        import defender_eval
        return defender_eval.agree(defender.read(frame(name)), options, played)[0]

    def test_agree_looser_and_stricter(self):
        self.assertEqual(self.verdict('shield_dl', ['--first-wave-have=d,l', '--first-combos=5+']), 'agree')
        self.assertEqual(self.verdict('shield_dl', ['--first-combos=5+']), 'LOOSER')          # the reading would let it be played plain
        self.assertEqual(self.verdict('shield3', ['--first-wave-have=w,f,g,l,d']), 'agree')
        self.assertEqual(self.verdict('shield3', ['--first-wave-have=w,f,g']), 'LOOSER')
        self.assertEqual(self.verdict('combo5', ['--first-combos=7+']), 'agree')
        self.assertEqual(self.verdict('combo5', ['--first-combos=3+']), 'LOOSER')
        self.assertEqual(self.verdict('combo5', ['--total-combos=5+']), 'agree')
        self.assertEqual(self.verdict('combo5', ['--total-combos=4+']), 'LOOSER')
        self.assertEqual(self.verdict('combo5', ['--total-combos=max']), 'LOOSER')           # max says nothing about the floor ... (and no found count is known)
        import defender_eval
        self.assertEqual(defender_eval.agree(defender.read(frame('combo5')), ['--total-combos=max'], True, 8)[0], 'agree')   # ... unless the move found enough
        self.assertEqual(defender_eval.agree(defender.read(frame('combo5')), ['--total-combos=max'], True, 4)[0], 'LOOSER')
        self.assertEqual(self.verdict('sat_burst_side', ['--clear-all=f']), 'LOOSER')          # the side mark asks for combos too
        self.assertEqual(self.verdict('sat_burst_side', ['--clear-all=f', '--total-combos=6+']), 'agree')
        self.assertEqual(self.verdict('sat_cross', ['--first-combos=5+']), 'stricter')          # work order 114: a gold cross is a stop (it was a clear-all Light shield: never "no shield")
        self.assertEqual(self.verdict('six', ['--first-combos=6']), 'agree')
        self.assertEqual(self.verdict('flame', ['--clear-all=f', '--first-combos=4+']), 'agree')
        self.assertEqual(self.verdict('flame', ['--first-wave-have=f']), 'LOOSER')
        self.assertEqual(self.verdict('crest_f', ['--first-wave-no=f']), 'agree')
        self.assertEqual(self.verdict('backdrop', ['--first-combos=7+']), 'agree')            # a floor is the user's wish on a plain wave
        self.assertEqual(self.verdict('backdrop', ['--first-wave-have=d,l']), 'LOOSER')        # a colour rule was played, the reading saw nothing
        self.assertEqual(self.verdict('whirl', ['--first-combos=5+']), 'LOOSER')              # a start/end wave played with no --start/--end
        self.assertEqual(self.verdict('whirl', ['--start=5,4', '--end=3,2']), 'agree')
        for name in ('hourglass', 'puzzle', 'sat_side_only'):
            self.assertEqual(self.verdict(name, ['--first-combos=5+']), 'stricter', name)
        self.assertEqual(self.verdict('star', ['--first-combos=5+']), 'LOOSER')              # a counter shield played plain
        self.assertEqual(self.verdict('star', ['--clear-all=w', '--first-combos=5+']), 'agree')
        self.assertEqual(self.verdict('puzzle', [], played=False), 'agree')                    # a puzzle wave played by hand
        self.assertEqual(self.verdict('shield_dl', [], played=False), 'n/a')


class Status(unittest.TestCase):
    def test_status_line_has_the_defender_on_a_battle_screen_only(self):
        import status
        data = dict(hp=(100, 200), enemy_cd=[1], cd_complete=True, warnings=[], buttons=[], dialog=[], transition=False, result=False)
        self.assertTrue(status.line(data, state='battle', defender='combo_floor:5').endswith(' defender=combo_floor:5'))
        self.assertNotIn('defender', status.line(data, state='battle'))
        self.assertNotIn('defender', status.line(data, state='other', defender='none'))

    def test_defender_text_reads_a_frame_and_never_raises(self):
        import status
        self.assertEqual(status.defender_text(frame('flame')), 'clear_all:f')
        self.assertEqual(status.defender_text(np.zeros((3, 3, 3), np.uint8)), '?')


if __name__ == '__main__':
    unittest.main()
