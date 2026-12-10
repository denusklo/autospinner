"""Work order 46c: the chat ticker banner and the chat room (no phone, no network).

Fake device replays the saved frames of the live run 2026-12-09 (cards-20261209-1041-scanA): s00011-detail.png
(banner on the detail page) and stop-20261209-104343.png (chat room 官方頻道), read from the main folder."""
from pathlib import Path
import unittest

import cv2
import numpy as np

import scan_backpack as sb
import inventory as inv
from test_scan_backpack import Base, CARDS, FakeDevice, need_archive, png, read_image

LIVE = next((p for p in (inv.ROOT / 'phone/screenshots/cards-20261209-1041-scanA',
                         Path(r'C:\Projects\autospinner\phone\screenshots\cards-20261209-1041-scanA'))
             if (p / 's00011-detail.png').is_file()), None)
need_live = unittest.skipUnless(LIVE and CARDS, 'live fixtures not present')


class Scripted(FakeDevice):
    """Screens are served from a script: a list of frames per input (the last frame repeats)."""

    def __init__(self, grid, press, backs, taps=()):
        super().__init__([grid], None)
        self.grid_png = png(grid, 3)
        self.queue, self.press, self.backs, self.taps = [], press, list(backs), list(taps)
        self.tapped, self.grabs = [], 0

    def screencap(self):
        self.grabs += 1
        if not self.queue:
            return self.grid_png
        return self.queue.pop(0) if len(self.queue) > 1 else self.queue[0]

    def longpress(self, x, y, ms):
        self.inputs.append(('press', x, y))
        self.presses.append(self.slot_under(x, y))
        self.queue = list(self.press)

    def back(self):
        self.inputs.append(('back',))
        self.queue = list(self.backs.pop(0)) if self.backs else [self.grid_png]

    def tap(self, x, y):
        self.inputs.append(('tap', x, y))
        self.tapped.append((x, y))
        self.queue = list(self.taps.pop(0))


@need_live
@need_archive
class Ticker(Base):
    def setUp(self):
        super().setUp()
        self.grid = read_image(str(CARDS / '0001-grid.png'))
        self.clean = png(read_image(str(CARDS / '0001-detail.png')), 3)
        self.banner_img = read_image(str(LIVE / 's00011-detail.png'))
        self.banner = png(self.banner_img, 3)
        self.chat_img = read_image(str(LIVE / 'stop-20261209-104343.png'))
        self.chat = png(self.chat_img, 3)

    def device(self, press, backs=(), taps=()):
        return Scripted(self.grid, press, backs, taps)

    def kinds(self, device):
        return [i[0] for i in device.inputs]

    def test_the_anchors_tell_the_screens_apart(self):
        detail = read_image(str(CARDS / '0001-detail.png'))
        self.assertTrue(sb.has_ticker(self.banner_img))
        self.assertTrue(sb.is_detail(self.banner_img))  # the old gate alone accepted the banner page
        self.assertFalse(sb.has_ticker(detail))
        self.assertFalse(sb.has_ticker(self.grid))
        self.assertIsNone(sb.chat_room(detail))
        self.assertIsNone(sb.chat_room(self.grid))
        self.assertIsNone(sb.chat_room(self.banner_img))
        self.assertFalse(sb.has_ticker(self.chat_img))
        x, y = sb.chat_room(self.chat_img)
        self.assertLessEqual(abs(x - 1004) + abs(y - 75), 3)

    def test_banner_then_gone_sends_back_only_after_it_is_gone(self):
        d = self.device([self.banner, self.banner, self.banner, self.clean])
        scanner = self.scanner(d, max_slots=1)
        scanner.scan()
        self.assertEqual(self.kinds(d), ['swipe', 'press', 'back'])
        self.assertEqual(d.queue, [d.grid_png])  # BACK came after the four detail captures were consumed
        saved = (self.run_dir / 's00001-detail.png').read_bytes()
        self.assertEqual(saved, self.clean)  # the recorded detail is the banner-free frame
        self.assertTrue(any('banner gone' in l for l in self.lines))

    def test_banner_never_gone_stops_with_no_back(self):
        d = self.device([self.banner])
        with self.assertRaisesRegex(sb.ScanStop, 'did not clear'):
            self.scanner(d, max_slots=1).scan()
        self.assertEqual(self.kinds(d), ['swipe', 'press'])
        self.assertTrue(list(self.run_dir.glob('stop-*.png')))

    def test_chat_room_after_back_gets_one_tap_on_the_anchored_x_then_goes_on(self):
        d = self.device([self.clean], backs=[[self.chat], [self.grid_png_of()]], taps=[[self.grid_png_of()]])
        scanner = self.scanner(d, max_slots=2)
        scanner.scan()
        self.assertEqual(self.kinds(d), ['swipe', 'press', 'back', 'tap', 'press', 'back'])
        self.assertEqual(d.tapped, [sb.chat_room(self.chat_img)])
        self.assertTrue(any('recovery 1/3' in l for l in self.lines))
        self.assertIn('input tap', (self.run_dir / 'actions.log').read_text(encoding='utf-8'))

    def test_chat_room_then_detail_with_banner_waits_and_backs_again(self):
        d = self.device([self.clean], backs=[[self.chat], [self.grid_png_of()]], taps=[[self.banner, self.banner, self.clean]])
        self.scanner(d, max_slots=1).scan()
        self.assertEqual(self.kinds(d), ['swipe', 'press', 'back', 'tap', 'back'])

    def test_chat_room_twice_in_one_slot_stops(self):
        d = self.device([self.clean], backs=[[self.chat], [self.chat]], taps=[[self.clean]])
        with self.assertRaisesRegex(sb.ScanStop, 'chat room opened again'):
            self.scanner(d, max_slots=1).scan()
        self.assertEqual(self.kinds(d), ['swipe', 'press', 'back', 'tap', 'back'])
        self.assertEqual(len(d.tapped), 1)

    def test_a_fourth_recovery_in_one_run_stops(self):
        g = self.grid_png_of()
        d = self.device([self.clean], backs=[[self.chat]] * 4, taps=[[g]] * 4)
        with self.assertRaisesRegex(sb.ScanStop, 'chat room opened again'):
            self.scanner(d, max_slots=6).scan()
        self.assertEqual(len(d.tapped), 3)

    def test_a_screen_that_merely_looks_dark_gets_no_tap(self):
        black = png(np.zeros_like(self.grid), 3)
        dimmed = png((self.chat_img * .3).astype(np.uint8), 3)
        shifted = self.chat_img.copy()
        shifted[:300, :] = np.roll(shifted[:300, :], 120, axis=0)  # the title bar at another place
        for name, frame in (('black', black), ('dimmed chat room', dimmed), ('moved chat room', png(shifted, 3))):
            with self.subTest(name):
                d = self.device([self.clean], backs=[[frame]])
                with self.assertRaisesRegex(sb.ScanStop, 'unexpected screen after BACK'):
                    self.scanner(d, max_slots=1).scan()
                self.assertEqual(d.tapped, [])
                self.assertEqual(self.kinds(d), ['swipe', 'press', 'back'])
                self.run_dir = self.run_dir  # one run dir; each stop writes its own frame

    def grid_png_of(self):
        return png(self.grid, 3)


@need_archive
class Timing(Base):
    def test_time_breakdown_and_no_wiki_in_the_loop(self):
        grid = read_image(str(CARDS / '0001-grid.png'))
        d = Scripted(grid, [png(read_image(str(CARDS / '0001-detail.png')), 3)], [])
        calls = []
        scanner = self.scanner(d, max_slots=3, fetch=True, debug=True, resolver=lambda run, fetch: calls.append(fetch) or dict(resolved=0, still_pending=[]))
        scanner.scan()
        text = '\n'.join(self.lines)
        self.assertEqual(text.count(' time (s): press '), 3)
        self.assertIn('average per slot over 3 slots', text)
        self.assertEqual(calls, [True])  # one wiki pass, after the loop
        self.assertLess(text.index('average per slot'), text.index('wiki lookup after the scan'))


class SmallFrame(unittest.TestCase):
    def test_a_frame_smaller_than_the_anchor_is_no_match_not_an_error(self):   # review 46c L
        tiny = np.zeros((10, 10, 3), np.uint8)
        for name in sb.TICKER + sb.CHAT:
            self.assertGreater(sb.find_anchor(tiny, name)[0], 1e6)
        self.assertFalse(sb.has_ticker(tiny))
        self.assertIsNone(sb.chat_room(tiny))


if __name__ == '__main__':
    unittest.main()
