"""Work order 86 (C): helper.py must not name a card by portrait alone when it is only NEAR the scan crop (another form of the same character).

Evidence: arena 2026-12-14 (arena-1214). The guild helper 染香仙韻 ‧ 妲己 (No. 2962, the other form of 染香綺狐 ‧ 妲己 No. 2770) was read as card 2770 (list score 0.86,
dialog 0.88); a known card scores 0.93 or more in the list. The frames are the recorded ones (arena-1214/helper-01-01-list.png and 32-after.png, 33-after.png); the gallery
is fixtures/helper-gallery-86 (the scan crop of 2770 from cards-export-20261209, 2860 and 10078). A test is skipped when its frames are missing (set TOS_SHOTS). OCR runs
through the OCR cache (ocr_cache.py).
"""
import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

import ocr_cache
ocr_cache.install()
import helper  # noqa: E402
import test_helper as th  # noqa: E402

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
GALLERY = str(HERE / 'fixtures/helper-gallery-86')
ARENA = SHOTS / 'arena-1214'
LIST, DIALOG, PREP = ARENA / 'helper-01-01-list.png', ARENA / '32-after.png', ARENA / '33-after.png'
HAVE = all(p.is_file() for p in (LIST, DIALOG, PREP))


def png(path):
    return Path(path).read_bytes()


def arena_phone():
    rows = th.rows_of('first')
    rules = {'list': [('tap', rows[0], 'dialog')], 'dialog': [('tap', th.select_rect(1613), 'prep')]}
    return th.FakePhone({'list': png(LIST), 'dialog': png(DIALOG), 'prep': png(PREP)}, 'list', rules)


def run_select(phone, *args):
    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, phone.install():
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = helper.main(['select', tmp, '--gallery', GALLERY, *args])
    return code, out.getvalue(), err.getvalue()


def synthetic_gallery():
    """Two cards of ONE character (names end in the same text) with crops that look alike, and one other card."""
    rng = np.random.RandomState(7)
    base = (rng.rand(116, 116, 3) * 255).astype(np.uint8)
    base = cv2.GaussianBlur(base, (0, 0), 3)
    other = cv2.GaussianBlur((rng.rand(116, 116, 3) * 255).astype(np.uint8), (0, 0), 3)
    tpl = lambda img: np.ascontiguousarray(img[helper.FACE])
    near_form = np.clip(base.astype(np.int16) + (np.random.RandomState(9).rand(116, 116, 3) * 14 - 7), 0, 255).astype(np.uint8)   # correlates about 0.85 with base
    entries = [('1', 'AAAA ‧ 妲己', tpl(base)), ('2', 'BBBB ‧ 妲己', tpl(near_form)), ('3', 'CCCC ‧ 蘇妲己', tpl(other))]
    return helper.Gallery(entries, 'synthetic'), base, near_form, other


class Identity(unittest.TestCase):
    def window(self, img):
        canvas = np.zeros((300, 300, 3), np.uint8)
        canvas[20:136, 20:136] = img
        return canvas[20 - helper.MARGIN:20 + 62 + helper.MARGIN, 20 + helper.FACE[1].start - helper.MARGIN:20 + helper.FACE[1].stop + helper.MARGIN]

    def test_an_exact_copy_is_named_a_near_portrait_names_nothing(self):
        gallery, base, near_form, other = synthetic_gallery()
        # an exact copy of an UNRELATED card: named
        ident = gallery.identify_ext(self.window(other))
        self.assertEqual((ident.kind, ident.card), ('exact', '3'))
        # a portrait that is close to 1 and 2 (the same character): the family rule makes it near, candidates are listed, no card is named
        ident = gallery.identify_ext(self.window(base))
        self.assertEqual((ident.kind, ident.card), ('near', None), (ident.score, ident.second))
        self.assertGreaterEqual(ident.score - ident.second, helper.MATCH_GAP, 'the lead alone would have named it: the family rule is what makes it near')
        self.assertEqual({c for c, _, _ in ident.near}, {'1', '2'}, ident.near)
        self.assertEqual(gallery.identify(self.window(base))[0], None)          # the old three-value call names nothing either
        # the control: the same pictures, but the second card is ANOTHER character (蘇妲己): the lead is enough and the card is named
        other_character = helper.Gallery([gallery.entries[0], ('2', 'BBBB ‧ 蘇妲己', gallery.entries[1][2]), gallery.entries[2]], 'other')
        ident = other_character.identify_ext(self.window(base))
        self.assertEqual((ident.kind, ident.card), ('exact', '1'))

    def test_a_score_between_match_and_exact_is_near_even_with_one_candidate(self):
        gallery, base, _, _ = synthetic_gallery()
        only = helper.Gallery([e for e in gallery.entries if e[0] == '1'], 'one')
        scaled = cv2.resize(base, None, fx=1.0, fy=1.0)
        noisy = np.clip(scaled.astype(np.int16) + np.random.RandomState(3).randint(-45, 46, scaled.shape), 0, 255).astype(np.uint8)
        ident = only.identify_ext(self.window(noisy))
        if helper.MATCH_MIN <= ident.score < helper.EXACT_MIN:
            self.assertEqual((ident.kind, ident.card), ('near', None))
            self.assertEqual([c for c, _, _ in ident.near], ['1'])
        else:   # the noise made it an exact copy or no match: the rule is about the band in between, check the band directly
            exact = only.identify_ext(self.window(base))
            self.assertEqual((exact.kind, exact.card), ('exact', '1'))

    def test_character_of_and_title_exact(self):
        self.assertEqual(helper.character_of('染香綺狐 ‧ 妲己'), helper.character_of('染香仙韻 · 妲己'))
        self.assertNotEqual(helper.character_of('情深狐思 ‧ 蘇妲己'), helper.character_of('染香綺狐 ‧ 妲己'))
        self.assertEqual(helper.character_of('闇遊戲＆三幻神'), '')
        self.assertTrue(helper.title_exact('染香綺狐 · 妲己', '染香綺狐 ‧ 妲己'))        # the dot differs, the name is the same
        self.assertFalse(helper.title_exact('染香仙韻 ‧ 妲己', '染香綺狐 ‧ 妲己'))      # the other form
        self.assertFalse(helper.title_exact('染香仙·妲己', '染香綺狐 ‧ 妲己'))          # OCR dropped a character: not exact
        self.assertFalse(helper.title_exact('', '染香綺狐 ‧ 妲己'))


@unittest.skipUnless(HAVE, 'the arena-1214 helper frames are not found (set TOS_SHOTS)')
class RealFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gallery = helper.Gallery.load(GALLERY)
        cls.reader = helper.Reader(cls.gallery)

    def test_the_list_row_of_the_guild_helper_is_not_named(self):
        view = helper.read_view(helper.load_png(LIST), self.reader)
        row = view.rows[0]
        self.assertEqual((view.kind, row.mark), ('list', 'guild'))
        self.assertIsNone(row.card)
        self.assertEqual(row.via, 'portrait~')
        self.assertEqual([c for c, _, _ in row.near], ['2770'])
        self.assertTrue(helper.MATCH_MIN <= row.score < helper.EXACT_MIN, row.score)     # 0.86: close, not an exact copy (known cards 0.93 or more)
        self.assertIn('NOT NAMED by portrait alone', row.line())
        self.assertIn('2770', row.line())
        self.assertFalse(row.eligible('2770'))
        self.assertTrue(row.near_to('2770'))
        self.assertIn('near', row.as_dict())

    def test_the_dialog_does_not_name_a_card_its_title_does_not_read(self):
        view = helper.read_view(helper.load_png(DIALOG), self.reader)
        d = view.dialog
        self.assertEqual(view.kind, 'helper-dialog')
        self.assertIsNone(d.card)
        self.assertEqual([c for c, _, _ in d.near], ['2770'])
        self.assertEqual(d.title_cards, [])                  # no card of the gallery reads the title
        self.assertIn('染香', d.title)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            helper.describe(view, self.gallery)
        text = out.getvalue()
        self.assertIn('card=unknown', text)
        self.assertIn('DIALOG_NEAR=2770', text)
        self.assertIn('no card is named', text)
        self.assertIn('another form of the character?', text)

    def test_read_json_has_the_candidates(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = helper.main(['read', str(LIST), '--json', '--gallery', GALLERY])
        self.assertEqual(code, 0)
        import json
        row = json.loads(out.getvalue())['rows'][0]
        self.assertIsNone(row['card'])
        self.assertEqual(row['via'], 'portrait~')
        self.assertEqual([x['card'] for x in row['near']], ['2770'])

    def test_a_known_card_is_still_named(self):
        """The control: an exact copy in the list is named as before (the official Pandora rows of relic-run, mini gallery of work order 71)."""
        frame = th.SHOTS / th.FILES['first']
        if not frame.is_file():
            self.skipTest('relic-run frame not found')
        gallery = helper.Gallery.load(th.GALLERY)
        view = helper.read_view(helper.load_png(frame), helper.Reader(gallery))
        self.assertEqual([(r.card, r.via) for r in view.rows[:3]], [('2860', 'portrait'), ('2860', 'portrait+name'), ('2860', 'portrait+name')])

    def test_the_strip_of_the_preparation_screen_names_no_card(self):
        """Review 86 round 2 (Medium): after the 2962 helper was chosen the strip printed 2770 (0.89 for both slots, the leader slot is a real 2770). Now: candidates only."""
        prep = PREP
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = helper.main(['preset', str(prep), '--gallery', GALLERY])
        self.assertEqual(code, helper.OK)
        text = out.getvalue()
        self.assertIn('SLOT 5 (helper): NOT NAMED by portrait alone, near [2770 染香綺狐 ‧ 妲己]: the dialog decides', text)
        self.assertIn('SLOT 0: NOT NAMED by portrait alone', text)
        self.assertNotRegex(text, r'SLOT \d[^\n]*: 2770')
        view = helper.read_view(helper.load_png(prep), self.reader)
        self.assertEqual([s['card'] for s in view.prep.slots], [None, None])
        self.assertEqual([x['card'] for x in view.prep.helper['near']], ['2770'])

    def test_select_never_taps_a_near_row_without_the_flag(self):
        phone = arena_phone()
        code, out, err = run_select(phone, '--card', '2770', '--max-scrolls', '0')
        self.assertEqual(code, helper.NOT_FOUND, out + err)
        self.assertEqual(phone.taps, [], 'nothing was tapped')
        self.assertIn('NEAR card 2770', out)
        self.assertIn('not tapped (add --allow-near', out)
        self.assertIn('a NEAR row was seen', err)

    def test_select_with_the_flag_opens_the_dialog_and_stops_there_when_the_name_differs(self):
        phone = arena_phone()
        code, out, err = run_select(phone, '--card', '2770', '--max-scrolls', '0', '--allow-near')
        self.assertEqual(code, helper.UNCERTAIN, out + err)
        self.assertEqual([s for _, _, s in phone.taps], ['list'], 'only the row was tapped, never 選擇')
        self.assertIn('does not read', err)
        self.assertIn('exactly', err)
        self.assertIn('another form of the character', err)
        self.assertNotIn('HELPER_SELECTED', out)

    def test_select_accepts_a_near_row_only_when_the_dialog_name_reads_exactly(self):
        """The same frames with the dialog title patched to the exact name of the card: the flow goes on to 選擇 and confirms the strip."""
        real = helper.read_dialog

        def exact_title(boxes, frame, gallery):
            d = real(boxes, frame, gallery)
            d.title = '染香綺狐 ‧ 妲己'
            return d
        phone = arena_phone()
        from unittest.mock import patch
        with patch.object(helper, 'read_dialog', exact_title):
            code, out, err = run_select(phone, '--card', '2770', '--max-scrolls', '0', '--allow-near')
        self.assertEqual(code, helper.OK, out + err)
        self.assertEqual([s for _, _, s in phone.taps], ['list', 'dialog'])
        self.assertIn('HELPER_SELECTED card=2770', out)


if __name__ == '__main__':
    unittest.main()
