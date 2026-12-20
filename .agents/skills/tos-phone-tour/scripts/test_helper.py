"""Work order 71: helper.py (read, select, preset) on the saved helper screens. No phone, no real adb, no input.

A fake phone (a subclass of the fake device of work order 65) shows recorded screens and moves from one screen to the next only when a
tap lands in the rectangle that the script names for it. Every tap that lands elsewhere is kept in `ignored`: each test asserts that
there is none, that no tap lies at the 確定 / entry button, and that nothing but list rows and the 選擇 button of the helper dialog was
tapped. The frames are the recorded ones (TOS_SHOTS, the main folder's phone/screenshots in a builder worktree); a test is skipped when
its frames are missing. The portrait gallery is fixtures/helper-gallery (make_helper_gallery.py). OCR runs through the OCR cache.

Scripted pages (stated, not hidden): the scroll tests chain pages of two recorded sessions (arena-run-20261203-183350: three real
consecutive pages after two real swipes; arena-run-20261203-184447: the list in which Playerb8e was chosen) because no session
recorded one helper that was found only after a scroll with its dialog.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import ocr_cache
ocr_cache.install()
import fake_device as fd  # noqa: E402
import helper  # noqa: E402

HERE = Path(__file__).resolve().parent
SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone/screenshots')
GALLERY = str(HERE / 'fixtures/helper-gallery')
SERIAL = 'FAKE0001'

FILES = {
    'first': 'relic-run/129-before.png',                 # list: Player7fc (guild) and two official 希望吞蝕 ‧ 潘朵拉 in rows 0 to 2
    'dlg_guild': 'relic-run/129-after.png',              # helper dialog of row 0 (Player7fc)
    'dlg_official': 'relics-20261204-1121/18-before.png',   # helper dialog of an official 希望吞蝕 ‧ 潘朵拉
    'prep_pandora': 'relic-run/130-after.png',           # 戰鬥準備 with the helper slot filled
    'prep_empty': 'relic-run/127-after.png',             # 戰鬥準備, helper slot empty
    'p0': 'arena-run-20261203-183350/09-after.png',      # three real consecutive list pages (two real swipes), no Pandora
    'p1': 'arena-run-20261203-183350/10-after.png',
    'p2': 'arena-run-20261203-183350/11-after.png',
    'arena_list': 'arena-1209/8-before.png',             # list of an arena entry: Player7fc (Pandora) first, then other players
    'friends': 'arena-run-20261203-184447/05-after.png',   # list with Playerb8e in row 6
    'dlg_mimi': 'arena-run-20261203-184447/06-after.png',
    'prep_mimi': 'arena-run-20261203-184447/07-after.png',
}
ROW_PITCH = helper.PITCH


MISSING = [n for n, f in FILES.items() if not (SHOTS / f).is_file()]


class FramesPresent(unittest.TestCase):
    """Review 71 L6: without the recorded frames most tests skip and the file looks green. Say so; fail when TOS_REQUIRE_FRAMES=1."""

    def test_recorded_frames_are_present(self):
        if MISSING:
            print(f'WARNING: test_helper: {len(MISSING)} of {len(FILES)} recorded frames not found under {SHOTS}: most tests are SKIPPED (set TOS_SHOTS)', file=sys.stderr)
        if os.environ.get('TOS_REQUIRE_FRAMES') == '1':
            self.assertEqual(MISSING, [])


def have(*names):
    return all((SHOTS / FILES[n]).is_file() for n in names)


def row_rect(badge_y):
    """The name line of a row only (x 250 to 800, y badge + 30 to + 70): a tap on the portrait or the badge is not a hit."""
    return (250, int(badge_y) + 30, 800, int(badge_y) + 70)


def png_of(name):
    return (SHOTS / FILES[name]).read_bytes()


class FakePhone(fd.FakeDevice):
    """Shows recorded screens. rules: screen -> list of (kind, rect, next screen); kind 'tap' (rect) or 'swipe' (rect None)."""

    def __init__(self, frames, start, rules):
        super().__init__([], serial=SERIAL)
        self.frames, self.screen, self.rules = frames, start, rules
        self.taps, self.swipes, self.ignored, self.shown = [], [], [], []

    def png(self):
        source = self.frames[self.screen]
        return source if isinstance(source, bytes) else (SHOTS / FILES[source]).read_bytes()

    def adb(self, cmd, **kw):
        rest = list(cmd[1:])
        inner = rest[2:] if rest[:1] == ['-s'] and rest[1] == SERIAL else None
        if inner == ['exec-out', 'screencap', '-p']:
            self.clock.sleep(fd.CAPTURE_S)
            self.shown.append(self.screen)
            return self.png()
        if inner and inner[:3] == ['shell', 'input', 'tap']:
            x, y = int(inner[3]), int(inner[4])
            for kind, rect, nxt in self.rules.get(self.screen, []):
                if kind == 'tap' and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]:
                    self.taps.append((x, y, self.screen))
                    self.screen = nxt
                    return b''
            self.ignored.append((x, y, self.screen))
            self.taps.append((x, y, self.screen))
            return b''
        if inner and inner[:3] == ['shell', 'input', 'swipe']:
            self.swipes.append(tuple(inner[3:]))
            for kind, rect, nxt in self.rules.get(self.screen, []):
                if kind == 'swipe':
                    self.screen = nxt
                    break
            return b''
        if inner and inner[:2] == ['shell', 'input']:
            raise fd.RecordingEnded(f'RECORDING ENDS: unexpected input command {inner!r}')
        return super().adb(cmd, **kw)

    @contextlib.contextmanager
    def install(self):
        real_output, real_popen = subprocess.check_output, subprocess.Popen

        def check_output(cmd, *args, **kw):
            if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == 'adb':
                return self.adb(cmd, **kw)
            return real_output(cmd, *args, **kw)

        def popen(cmd, *args, **kw):
            if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == 'adb':
                raise fd.RecordingEnded(f'RECORDING ENDS: a real adb process was started: {list(cmd)[:5]}')
            return real_popen(cmd, *args, **kw)

        with patch.object(subprocess, 'check_output', check_output), patch.object(subprocess, 'Popen', popen), patch.object(helper, 'time', self.clock), \
                patch.dict(os.environ, {'TOS_SERIAL': SERIAL}):
            yield self

    def only_expected_taps(self, test, allowed_screens=None):
        """Every tap hit a rectangle of the script; none is at the entry button; and the screens that were tapped are named."""
        test.assertEqual(self.ignored, [], 'a tap landed where the script has no button')
        test.assertTrue(all(y < 2100 for _, y, _ in self.taps), f'a tap near the 確定 / entry button: {self.taps}')
        if allowed_screens is not None:
            test.assertEqual([s for _, _, s in self.taps], allowed_screens)


def rows_of(base, n_rows=9):
    return [row_rect(214 + ROW_PITCH * k) for k in range(n_rows)]


def select_rect(label_y):
    return (560, label_y - 250, 800, label_y + 50)


def run_select(test, phone, *args, run_dir=None):
    """helper.py select RUN ... in this process with the fake phone; returns (exit code, stdout, stderr, run folder)."""
    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, phone.install():
        folder = run_dir or tmp
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = helper.main(['select', folder, '--gallery', GALLERY, *args])
        log = (Path(folder) / 'actions.log').read_text(encoding='utf-8') if (Path(folder) / 'actions.log').exists() else ''
        names = sorted(p.name for p in Path(folder).glob('helper-*.png'))
    return code, out.getvalue(), err.getvalue(), log, names


def dimmed(name, popup=False, factor=0.55):
    """PNG bytes of a recorded frame darkened to `factor` (a modal layer), optionally with a drawn popup box and an OK button."""
    frame = cv2.imread(str(SHOTS / name))
    frame = (frame.astype(np.float32) * factor).astype(np.uint8)
    if popup:
        cv2.rectangle(frame, (150, 800), (930, 1400), (200, 200, 200), -1)
        cv2.putText(frame, 'OK', (480, 1150), cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 0, 0), 8)
    return cv2.imencode('.png', frame)[1].tobytes()


def pandora_phone(official=False, prep='prep_pandora'):
    """Recorded chain of relic-run (the tool picks row 0 for the guild owner, row 1 for the official helper)."""
    frames = {'list': 'first', 'dialog': 'dlg_official' if official else 'dlg_guild', 'prep': prep}
    rows = rows_of('first')
    rules = {'list': [('tap', rows[1 if official else 0], 'dialog')],
             'dialog': [('tap', select_rect(1513 if official else 1613), 'prep')]}
    return FakePhone(frames, 'list', rules)


@unittest.skipUnless(have('first', 'dlg_guild', 'prep_pandora'), 'recorded helper screens not found (set TOS_SHOTS)')
class ReadFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gallery = helper.Gallery.load(GALLERY)
        cls.reader = helper.Reader(cls.gallery)

    def view(self, name):
        return helper.read_view(helper.load_png(SHOTS / FILES[name]), self.reader)

    def test_list_rows_marks_and_portraits(self):
        view = self.view('first')
        self.assertEqual(view.kind, 'list')
        rows = view.rows
        self.assertEqual(len(rows), 10)
        self.assertEqual([r.mark for r in rows[:4]], ['guild', 'official', 'official', 'friend'])
        self.assertEqual([r.card for r in rows[:3]], ['2860'] * 3)
        # unknown stays unknown; the mini gallery knows one more card (闇遊戲＆三幻神 of row 8, a friend's card), the full gallery does not
        self.assertEqual([r.card for r in rows[3:]], [None, None, None, None, None, 'mimi', None])
        self.assertEqual([r.via for r in rows[:3]], ['portrait', 'portrait+name', 'portrait+name'])
        self.assertEqual(rows[0].owner, 'Player7fc')
        self.assertEqual(rows[0].owner_level, 494)
        self.assertEqual(rows[3].owner_level, 314)
        self.assertEqual(rows[0].cd, 'CD6')
        self.assertTrue(all(r.complete for r in rows[:9]))
        self.assertFalse(rows[9].complete)                                       # the tenth row is cut by the tab bar
        self.assertEqual([r.y for r in rows[:3]], [214, 425, 636])
        self.assertEqual(rows[1].tap, (540, 475))

    def test_scrolled_list_has_its_own_phase_and_no_known_card(self):
        if not have('p1'):
            self.skipTest('frame missing')
        view = self.view('p1')
        self.assertEqual(view.kind, 'list')
        self.assertEqual(view.rows[0].y, 377)                                   # the rows of a scrolled list sit at another offset
        self.assertTrue(all(r.card is None for r in view.rows))

    def test_dialog_and_prep(self):
        dialog = self.view('dlg_guild').dialog
        self.assertEqual((dialog.card, dialog.level, dialog.skill_level, dialog.owner, dialog.owner_level), ('2860', 99, 10, 'Player7fc', 494))
        self.assertTrue(helper.title_reads(dialog.title, '希望吞蝕 ‧ 潘朵拉'))
        self.assertEqual(dialog.select_tap, (676, 1613))                         # the label of the 選擇 tile (work order 80); the recorded tap of 2026-12-12 was 680,1610
        if have('dlg_official'):
            official = self.view('dlg_official').dialog
            self.assertEqual((official.card, official.owner, official.mark, official.select_tap), ('2860', '', 'official', (676, 1512)))
        prep = self.view('prep_pandora')
        self.assertEqual(prep.kind, 'prep')
        self.assertIsNone(prep.prep.helper['card'])                               # work order 86 round 3: a slot never names a card by portrait
        self.assertEqual([x['card'] for x in prep.prep.helper['near']], ['2860'])
        empty = self.view('prep_empty')
        self.assertIsNone(empty.prep.helper['card'])
        self.assertEqual(empty.prep.helper['near'], [])                           # an empty slot is not a candidate

    def test_recorded_list_frames_match_the_chrome_reference_and_a_dim_does_not(self):
        names = [n for n in ('first', 'p0', 'p1', 'p2', 'friends', 'arena_list') if have(n)]
        for name in names:
            self.assertLess(helper.chrome_diff(helper.load_png(SHOTS / FILES[name])), helper.CHROME_MAX_DIFF, name)
        frame = helper.load_png(SHOTS / FILES['first'])
        self.assertGreater(helper.chrome_diff((frame * 0.55).astype(np.uint8)), 3 * helper.CHROME_MAX_DIFF)
        self.assertGreater(helper.chrome_diff(helper.load_png(SHOTS / FILES['dlg_guild'])), helper.CHROME_MAX_DIFF)   # a dialog over the list

    def test_a_dialog_is_not_a_list_and_a_list_is_not_a_dialog(self):
        self.assertEqual(self.view('dlg_guild').kind, 'helper-dialog')
        self.assertEqual(self.view('first').kind, 'list')

    def test_the_real_gallery_when_present(self):
        try:
            full = helper.Gallery.load()
        except helper.Stop:
            self.skipTest('no cards-export folder')
        view = helper.read_view(helper.load_png(SHOTS / FILES['first']), helper.Reader(full))
        self.assertEqual([r.card for r in view.rows[:3]], ['2860'] * 3)
        self.assertEqual([r.card for r in view.rows[3:]], [None] * 7)

    def test_a_look_alike_art_is_a_conflict_not_a_match(self):
        """Synthetic (stated): the art of the three Pandora rows is replaced by the crop of 冥界指揮官 ‧ 潘朵拉 (card 10078). The official rows
        still say 希望吞蝕 ‧ 潘朵拉: name and portrait disagree, so no card is accepted for them."""
        frame = helper.load_png(SHOTS / FILES['first'])
        crop = cv2.imread(str(HERE / 'fixtures/helper-gallery/crops/10078.png'))
        for b in (214, 425, 636):
            frame[b + helper.ART_DY:b + helper.ART_DY + 116, helper.ART_X:helper.ART_X + 116] = crop
        view = helper.read_view(frame, self.reader)
        self.assertEqual(view.rows[0].card, '10078')
        self.assertEqual([r.via for r in view.rows[1:3]], ['conflict', 'conflict'])
        self.assertEqual([r.card for r in view.rows[1:3]], [None, None])
        self.assertFalse(any(r.eligible('2860') for r in view.rows))
        self.assertTrue(view.rows[1].eligible('10078') is False)


class Pure(unittest.TestCase):
    def test_similar_and_title(self):
        self.assertTrue(helper.similar('希望吞触潘朵拉', helper.normalize('希望吞蝕 ‧ 潘朵拉')))
        self.assertFalse(helper.similar('冥界指揮官潘朵拉', helper.normalize('希望吞蝕 ‧ 潘朵拉')))
        self.assertTrue(helper.title_reads('游&三幻神', '闇遊戲＆三幻神'))        # characters dropped by the OCR
        self.assertFalse(helper.title_reads('三幻', '闇遊戲＆三幻神'))             # too short
        self.assertFalse(helper.title_reads('潘朵拉', '希望吞蝕 ‧ 潘朵拉'))       # less than half of the name (review 71 L3)
        self.assertFalse(helper.title_reads('冥界指揮官 ‧ 潘朵拉', '希望吞蝕 ‧ 潘朵拉'))

    def test_badges(self):
        self.assertEqual(helper.read_badge('官方友')[0], 'official')
        self.assertEqual(helper.read_badge('公會成員Lv.494'), ('guild', 'badge', 494))
        self.assertEqual(helper.read_badge('朋友Lv.314'), ('friend', 'badge', 314))
        self.assertEqual(helper.read_badge('+10友情點數'), ('friend', 'points', None))
        self.assertEqual(helper.read_badge('+5友情點數')[0], 'guild')
        self.assertEqual(helper.read_badge('???')[0], 'unknown')

    def test_classify_needs_the_tab_bar_and_the_buttons(self):
        box = lambda t, x, y: (t, 0.9, x, y)
        self.assertEqual(helper.classify([box('選友', 262, 84), box('招募慵兵', 791, 2299)]), 'list')
        self.assertEqual(helper.classify([box('選友', 262, 84)]), 'unknown')                         # no tab bar
        self.assertEqual(helper.classify([box('選友', 262, 84), box('招募慵兵', 791, 2299), box('取消', 500, 1500)]), 'dialog')   # a dialog over the list
        self.assertEqual(helper.classify([box('個人紀錄', 397, 1613), box('選', 677, 1613)]), 'helper-dialog')
        self.assertEqual(helper.classify([box('隧伍1-26', 184, 440), box('確定', 887, 2234)]), 'prep')

    def test_prefer_and_owner(self):
        mk = lambda i, mark: helper.Row(index=i, y=0, complete=True, owner='', mark=mark, mark_source='badge')
        rows = [mk(0, 'guild'), mk(1, 'official'), mk(2, 'friend')]
        self.assertEqual([r.mark for r in sorted(rows, key=lambda r: helper.rank(r, ['official', 'friend', 'guild']))], ['official', 'friend', 'guild'])
        self.assertEqual([r.mark for r in sorted(rows, key=lambda r: helper.rank(r, ['guild']))][0], 'guild')
        self.assertTrue(helper.owner_matches('Player7fc', 'guild', 'player7fc'))
        self.assertTrue(helper.owner_matches('', 'official', 'official'))
        self.assertFalse(helper.owner_matches('Player7fc', 'guild', 'official'))
        with self.assertRaises(helper.Stop):
            helper.parse_prefer('official,stranger')


@unittest.skipUnless(have('first', 'dlg_guild', 'dlg_official', 'prep_pandora'), 'recorded helper screens not found (set TOS_SHOTS)')
class SelectPandora(unittest.TestCase):
    def test_wanted_helper_first_in_the_list_guild_owner(self):
        phone = pandora_phone()
        code, out, err, log, names = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.OK, err + out)
        self.assertIn('HELPER_SELECTED card=2860', out)
        self.assertEqual(phone.screen, 'prep')
        self.assertEqual(len(phone.taps), 2)                                       # one row, one 選擇, nothing else
        self.assertEqual(phone.taps[0][:2], (540, 264))
        self.assertEqual(phone.taps[1][:2], (676, 1613))
        phone.only_expected_taps(self, ['list', 'dialog'])
        self.assertEqual(phone.swipes, [])
        self.assertIn('tap 540,264 | helper row 0: guild Player7fc', log)
        self.assertIn('tap 676,1613 | 選擇 helper', log)
        self.assertEqual(len(names), 4)                                           # list, list-again, dialog, prep: one file each, never overwritten
        self.assertEqual(len(set(names)), 4)

    def test_official_is_preferred_by_default(self):
        phone = pandora_phone(official=True)
        code, out, err, log, _ = run_select(self, phone, '--card', '2860')
        self.assertEqual(code, helper.OK, err + out)
        self.assertIn('official', out.split('CHOSEN', 1)[1].splitlines()[0])
        self.assertEqual([t[:2] for t in phone.taps], [(540, 475), (676, 1512)])
        phone.only_expected_taps(self)

    def test_prefer_guild(self):
        phone = pandora_phone()
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--prefer', 'guild,official')
        self.assertEqual(code, helper.OK, err + out)
        self.assertEqual(phone.taps[0][:2], (540, 264))

    def test_the_press_of_the_entry_button_is_never_part_of_it(self):
        phone = pandora_phone()
        run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertFalse([t for t in phone.taps if t[1] > 2100])
        source = (HERE / 'helper.py').read_text(encoding='utf-8')
        self.assertNotIn('2234', source)
        self.assertNotIn('889', source.replace('889, 450', ''))                     # the position of the entry button of enter.sh is not in the tool

    def test_dialog_names_another_card_stops_after_one_tap(self):
        if not have('dlg_mimi'):
            self.skipTest('frame missing')
        frames = {'list': 'first', 'dialog': 'dlg_mimi', 'prep': 'prep_pandora'}
        phone = FakePhone(frames, 'list', {'list': [('tap', rows_of('first')[0], 'dialog')], 'dialog': [('tap', select_rect(1613), 'prep')]})
        code, out, err, log, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.UNCERTAIN)
        self.assertIn('does not confirm', err)
        self.assertIn('not 2860', err)
        self.assertEqual(len(phone.taps), 1)                                       # the row only: 選擇 was not pressed
        self.assertEqual(phone.screen, 'dialog')
        self.assertNotIn('HELPER_SELECTED', out)

    def test_prep_without_the_helper_is_uncertain(self):
        phone = pandora_phone(prep='prep_empty')
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.UNCERTAIN)
        self.assertIn('does not confirm the helper', err)
        self.assertEqual(len(phone.taps), 2)
        self.assertNotIn('HELPER_SELECTED', out)

    def test_row_tap_that_opens_nothing_is_uncertain_and_taps_nothing_more(self):
        phone = FakePhone({'list': 'first'}, 'list', {})        # the tap lands but the list stays
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.UNCERTAIN)
        self.assertIn('not the helper dialog', err)
        self.assertEqual(len(phone.taps), 1)


@unittest.skipUnless(have('first', 'dlg_guild', 'p0', 'p1', 'p2', 'arena_list'), 'recorded helper screens not found (set TOS_SHOTS)')
class SelectRefusals(unittest.TestCase):
    def test_a_dialog_over_the_list_is_refused_without_a_tap(self):
        phone = FakePhone({'list': 'dlg_guild'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860')
        self.assertEqual(code, helper.REFUSED)
        self.assertIn('helper-dialog', err)
        self.assertEqual(phone.taps, [])
        self.assertEqual(phone.swipes, [])

    def test_wrong_screen_is_refused_without_a_tap(self):
        phone = FakePhone({'list': 'prep_pandora'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860')
        self.assertEqual(code, helper.REFUSED)
        self.assertEqual(phone.taps, [])

    def test_absent_card_scrolls_to_the_end_and_taps_nothing(self):
        """Three real consecutive pages of a list without Pandora (two real swipes), then the end: the same page again."""
        frames = {'p0': 'p0', 'p1': 'p1', 'p2': 'p2', 'p2b': 'p2'}
        rules = {'p0': [('swipe', None, 'p1')], 'p1': [('swipe', None, 'p2')], 'p2': [('swipe', None, 'p2b')], 'p2b': [('swipe', None, 'p2b')]}
        phone = FakePhone(frames, 'p0', rules)
        code, out, err, log, names = run_select(self, phone, '--card', '2860')
        self.assertEqual(code, helper.NOT_FOUND, out + err)
        self.assertIn('NOT FOUND', err)
        self.assertIn('the end was reached', err)
        self.assertEqual(phone.taps, [])                                           # no row, no button
        self.assertEqual(len(phone.swipes), 3)
        self.assertEqual(set(phone.swipes), {tuple(map(str, helper.SWIPE))})
        self.assertIn('swipe 540,1800 to 540,800', log)
        self.assertEqual(log.count(' | tap '), 0)

    def test_scroll_bound(self):
        frames = {'p0': 'p0', 'p1': 'p1', 'p2': 'p2'}
        rules = {'p0': [('swipe', None, 'p1')], 'p1': [('swipe', None, 'p2')], 'p2': [('swipe', None, 'p2')]}
        phone = FakePhone(frames, 'p0', rules)
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--max-scrolls', '1')
        self.assertEqual(code, helper.NOT_FOUND)
        self.assertEqual(len(phone.swipes), 1)
        self.assertEqual(phone.taps, [])
        phone = FakePhone(frames, 'p0', rules)
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--max-scrolls', '0')
        self.assertEqual(code, helper.NOT_FOUND)
        self.assertEqual((phone.swipes, phone.taps), ([], []))
        with self.assertRaises(SystemExit) as stop:                                # a usage error is exit 1, not 2 (review 71 L1)
            with contextlib.redirect_stderr(io.StringIO()):
                helper.main(['select', '.', '--card', '1', '--max-scrolls', 'x'])
        self.assertEqual(stop.exception.code, helper.REFUSED)

    def test_a_scroll_that_may_have_skipped_rows_is_not_trusted(self):
        """The page after the swipe has no row of the page before: rows may be missing, so it is not 'not found' but uncertain."""
        frames = {'p2': 'p2', 'jump': 'arena_list'}
        phone = FakePhone(frames, 'p2', {'p2': [('swipe', None, 'jump')]})
        code, out, err, _, _ = run_select(self, phone, '--card', '10078')
        # the page after the swipe (an arena list) shares no row with the page before
        self.assertEqual(code, helper.UNCERTAIN, out + err)
        self.assertIn('not verified', err)
        self.assertEqual(phone.taps, [])

    def test_look_alike_version_is_not_found(self):
        """Card 10078 (冥界指揮官 ‧ 潘朵拉) is asked for; the list holds only 希望吞蝕 ‧ 潘朵拉: nothing may be tapped."""
        phone = FakePhone({'list': 'first', 'end': 'first'}, 'list', {'list': [('swipe', None, 'end')], 'end': [('swipe', None, 'end')]})
        code, out, err, _, _ = run_select(self, phone, '--card', '10078')
        self.assertEqual(code, helper.NOT_FOUND, out + err)
        self.assertEqual(phone.taps, [])

    def test_look_alike_art_on_a_pandora_named_row_is_not_selected(self):
        frame = helper.load_png(SHOTS / FILES['first'])
        crop = cv2.imread(str(HERE / 'fixtures/helper-gallery/crops/10078.png'))
        for b in (214, 425, 636):
            frame[b + helper.ART_DY:b + helper.ART_DY + 116, helper.ART_X:helper.ART_X + 116] = crop
        ok, png = cv2.imencode('.png', frame)
        phone = FakePhone({'list': png.tobytes(), 'end': png.tobytes()}, 'list', {'list': [('swipe', None, 'end')], 'end': [('swipe', None, 'end')]})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860')
        self.assertEqual(code, helper.NOT_FOUND, out + err)
        self.assertEqual(phone.taps, [])

    def test_owner_filter_never_taps_another_owner(self):
        phone = pandora_phone()
        phone.rules['list'].append(('swipe', None, 'list'))
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Somebody Else', '--max-scrolls', '0')
        self.assertEqual(code, helper.NOT_FOUND)
        self.assertEqual(phone.taps, [])

    def test_device_problem_after_a_tap_is_uncertain_not_exit_4(self):
        """Review 71 L1: the phone goes to sleep right after the row tap; the capture of the dialog fails. Exit 3, not 4 (4 means nothing was tapped)."""
        class Sleeps(FakePhone):
            def adb(self, cmd, **kw):
                out = super().adb(cmd, **kw)
                if self.taps:
                    self.awake = False
                return out
        phone = Sleeps({'list': 'first', 'dialog': 'dlg_guild'}, 'list', {'list': [('tap', rows_of('first')[0], 'dialog')]})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.UNCERTAIN, err)
        self.assertIn('TAPPED 1 time', err)
        self.assertIn('do not repeat', err)
        self.assertEqual(len(phone.taps), 1)

    def test_list_covered_between_read_and_tap_is_refused(self):
        """A dim layer appears after the read (a popup): the second capture is the dimmed list."""
        dim = dimmed(FILES['first'])

        class Covered(FakePhone):
            def png(self):
                return super().png() if len(self.shown) == 1 else dim
        phone = Covered({'list': 'first'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.REFUSED)
        self.assertIn('covered', err)
        self.assertEqual(phone.taps, [])

    def test_another_helper_in_the_chosen_row_on_the_second_capture_is_refused(self):
        """Review 80 round 1 (M2): the mean difference of the whole list accepted 1 to 3 rows with another helper. The chosen row (row 0, Player7fc) now shows the
        picture of another row on the second capture: nothing is tapped. The recorded resting captures of the other tests stay accepted."""
        frame = cv2.imread(str(SHOTS / FILES['first']))
        other = frame.copy()
        y = helper.LIST_TOP
        other[y:y + 211] = frame[y + 211 * 3:y + 211 * 4]       # the first 211 px of the list: the content of row 3

        class Swapped(FakePhone):
            def png(self):
                return super().png() if len(self.shown) == 1 else cv2.imencode('.png', other)[1].tobytes()
        phone = Swapped({'list': 'first'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.REFUSED, out + err)
        self.assertIn('shows another helper', err)
        self.assertEqual(phone.taps, [])

    def test_same_row_needs_the_same_band_and_the_same_portrait(self):
        frame = cv2.imread(str(SHOTS / FILES['first']))

        class Row:
            y, card = 214 + 211, '2860'

        class Gallery:
            def __init__(self, card):
                self.card = card

            def identify(self, window):
                return self.card, 1.0, 0.0
        row = Row()
        self.assertTrue(helper.same_row(frame, frame, row, Gallery('2860')))
        self.assertFalse(helper.same_row(frame, frame, row, Gallery('1111')))          # the portrait is another card
        swapped = frame.copy()
        swapped[row.y - 25:row.y + 130] = frame[row.y - 25 + 633:row.y + 130 + 633]
        self.assertFalse(helper.same_row(frame, swapped, row, Gallery('2860')))        # the band shows another row
        noisy = np.clip(frame.astype(np.int16) + np.random.RandomState(1).randint(-8, 9, frame.shape), 0, 255).astype(np.uint8)
        self.assertTrue(helper.same_row(frame, noisy, row, Gallery('2860')))           # an animation is no other helper

    def test_a_dimmed_list_is_not_a_list(self):
        """Review 71 M1: the words of a list under a popup layer (dimmed to 55 %, and with a popup box that has an OK button) still read as a
        list; the header and tab bar differ from the undimmed screen, so the screen is unknown and nothing is tapped."""
        for name, png in (('dim', dimmed(FILES['first'])), ('dim+popup', dimmed(FILES['first'], popup=True))):
            phone = FakePhone({'list': png}, 'list', {})
            code, out, err, _, _ = run_select(self, phone, '--card', '2860')
            self.assertEqual(code, helper.REFUSED, name + err)
            self.assertIn('not the helper list', err)
            self.assertEqual((phone.taps, phone.swipes), ([], []), name)

    def test_the_list_moving_between_read_and_tap_is_refused(self):
        class Moving(FakePhone):
            def png(self):
                n = len(self.shown)
                return super().png() if n == 1 else (SHOTS / FILES['p0']).read_bytes()      # the second capture shows another page
        phone = Moving({'list': 'first'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '2860', '--owner', 'Player7fc')
        self.assertEqual(code, helper.REFUSED)
        self.assertIn('between the read and the tap', err)
        self.assertEqual(phone.taps, [])

    def test_unknown_card_number_is_refused_before_any_capture(self):
        phone = FakePhone({'list': 'first'}, 'list', {})
        code, out, err, _, _ = run_select(self, phone, '--card', '99999')
        self.assertEqual(code, helper.REFUSED)
        self.assertEqual(phone.shown, [])

    def test_phone_asleep_or_wrong_app_taps_nothing(self):
        for kw in ({'awake': False}, {'foreground': False}):
            phone = FakePhone({'list': 'first'}, 'list', {})
            phone.awake, phone.foreground = kw.get('awake', True), kw.get('foreground', True)
            code, out, err, _, _ = run_select(self, phone, '--card', '2860')
            self.assertEqual(code, helper.DEVICE, err)
            self.assertEqual((phone.taps, phone.shown), ([], []))


@unittest.skipUnless(have('p0', 'friends', 'dlg_mimi', 'prep_mimi'), 'recorded helper screens not found (set TOS_SHOTS)')
class SelectAfterScroll(unittest.TestCase):
    def test_wanted_helper_further_down(self):
        """Scripted pages (see the module docstring): the list starts at a page without Playerb8e; one swipe shows the page of the recorded
        session in which Playerb8e was chosen (the pages share the row Player02f of Lv 837, so the scroll is verified); row 6 opens the recorded
        dialog and 選擇 the recorded preparation screen."""
        frames = {'page0': 'p1', 'page1': 'friends', 'dialog': 'dlg_mimi', 'prep': 'prep_mimi'}
        rules = {'page0': [('swipe', None, 'page1')],
                 'page1': [('tap', row_rect(214 + ROW_PITCH * 6), 'dialog')],
                 'dialog': [('tap', select_rect(1613), 'prep')]}
        phone = FakePhone(frames, 'page0', rules)
        code, out, err, log, _ = run_select(self, phone, '--card', 'mimi', '--owner', 'Playerb8e')   # five rows of the page show this card: the owner picks one
        self.assertEqual(code, helper.OK, out + err)
        self.assertIn('HELPER_SELECTED card=mimi', out)
        self.assertEqual(len(phone.swipes), 1)
        self.assertEqual([t[:2] for t in phone.taps], [(540, 1479 + 50), (676, 1613)])
        phone.only_expected_taps(self, ['page1', 'dialog'])
        self.assertLess(log.index('swipe'), log.index('tap 540,1529'))


@unittest.skipUnless(have('prep_pandora', 'prep_mimi'), 'recorded helper screens not found (set TOS_SHOTS)')
class Preset(unittest.TestCase):
    def run_preset(self, name):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = helper.main(['preset', str(SHOTS / FILES[name]), '--gallery', GALLERY])
        return code, out.getvalue(), err.getvalue()

    def test_my_team_tab_shows_nothing_about_the_preset_tab(self):
        code, out, err = self.run_preset('prep_pandora')
        self.assertEqual(code, helper.OK, err)
        self.assertIn('lit=my', out)
        self.assertIn('NOT visible', out)
        self.assertIn('unrecorded', out)
        self.assertIn('SLOT 5 (helper): NOT NAMED by portrait alone, near [2860 ', out)

    def test_arena_prep_has_no_tab_bar(self):
        code, out, err = self.run_preset('prep_mimi')
        self.assertEqual(code, helper.OK, err)
        self.assertIn('TABS=none', out)
        self.assertIn('SLOT 5 (helper): NOT NAMED by portrait alone, near [mimi ', out)

    def test_a_list_is_not_a_prep_screen(self):
        code, out, err = self.run_preset('first')
        self.assertEqual(code, helper.REFUSED)
        self.assertIn('not 戰鬥準備', out)


@unittest.skipUnless(have('first'), 'recorded helper screens not found (set TOS_SHOTS)')
class ReadCommand(unittest.TestCase):
    def test_json_of_a_saved_frame(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = helper.main(['read', str(SHOTS / FILES['first']), '--json', '--gallery', GALLERY])
        self.assertEqual(code, helper.OK)
        data = json.loads(out.getvalue())
        self.assertEqual(data['screen'], 'list')
        self.assertEqual([r['card'] for r in data['rows'][:3]], ['2860'] * 3)
        self.assertEqual(data['rows'][1]['tap'], [540, 475])

    def test_live_read_captures_and_sends_no_input(self):
        phone = FakePhone({'list': 'first'}, 'list', {})
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, phone.install(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = helper.main(['read', tmp, '--live', '--gallery', GALLERY])
            files = sorted(p.name for p in Path(tmp).iterdir())
        self.assertEqual(code, helper.OK, err.getvalue())
        self.assertIn('SCREEN=list', out.getvalue())
        self.assertEqual((phone.taps, phone.swipes), ([], []))
        self.assertEqual(files, ['actions.log', 'helper-01-01-read.png'])

    def test_a_frame_that_is_not_a_helper_screen_is_unknown(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = helper.main(['read', str(HERE / 'fixtures/s3-special-water.png'), '--gallery', GALLERY])   # a battle board
        self.assertEqual(code, helper.REFUSED)
        self.assertIn('SCREEN=unknown', out.getvalue())

    def test_a_cropped_frame_is_a_device_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = helper.main(['read', str(HERE / 'fixtures/turn-native.png'), '--gallery', GALLERY])
        self.assertEqual(code, helper.DEVICE)
        self.assertIn('uncropped', err.getvalue())


class Safety(unittest.TestCase):
    def test_no_tap_in_the_bottom_band(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TOS_SERIAL': SERIAL}):
            phone = helper.Phone(tmp)
            for x, y in ((889, 2234), (540, 2299), (791, 2100)):   # the entry button, the tab bar
                with self.assertRaises(helper.Stop) as stop:
                    phone.tap(x, y, 'x', before=Path(tmp) / 'a.png')
                self.assertEqual(stop.exception.code, helper.REFUSED)
            self.assertEqual(phone.taps, [])

    def test_no_real_adb_in_the_tests(self):
        phone = FakePhone({'list': b'x'}, 'list', {})
        with phone.install():
            with self.assertRaises(fd.RecordingEnded):
                subprocess.Popen(['adb', 'devices'])

    def test_help_documents_the_commands(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            helper.main(['--help'])
        self.assertEqual(stop.exception.code, 0)
        text = out.getvalue()
        for word in ('select', 'preset', '--card', 'Exit codes', '確定'):
            self.assertIn(word, text)


if __name__ == '__main__':
    unittest.main()
