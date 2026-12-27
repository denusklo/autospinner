"""Work order 167 (issue #146): an enemy whose HP bar is lower after ONE move is the same enemy, because a new enemy and a new bar stand at 100 percent. Three parts:
  Limits   how far the fill of a bar goes at least and at most, from the part of the bar that is free (bar_ends.py), on small crops of recorded bars (golden/bars-behind-signs.png: rows of the bar only)
  Rule     the bars as a witness (wave_change.by_the_bar through wave_look.judge_frames), and what it never changes: a full bar, a bar that rose, another place, a count that stepped, the arena, the tools
  Service  the same through HTTP: which question is gone, which one stays
No recording, no device, no search of the tools beside the small one of test_bridge.py."""
import itertools
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402  (the frames and the service of the bridge tests)
import bar_ends  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import enemy  # noqa: E402
import numpy as np  # noqa: E402
import phone_texts  # noqa: E402
import rules  # noqa: E402
import wave_change  # noqa: E402
import wave_look  # noqa: E402

COUNT = (1, 250)
raw, other_board, PLAIN = base.raw, base.other_board, base.PLAIN
# name -> (limits in columns, the number of the reader, the column where the fill ends by eye). The first five and `planning` are one boss whose three signs turn in front of a ring; `foot` and `planning` are two
# captures of ONE untouched screen. The three circles are another boss. `99` is an enemy with much HP.
STRIPS = {'foot': ((236, 320), '?', 267), 'arc': ((194, 234), '?', 215), 'arc again': ((194, 220), '?', 215), 'stroke': ((118, 161), '?', 160), 'narrow': ((106, 110), 32, 109), 'green rim': ((17, 123), '?', 21),
          'green circle': ((58, 175), '?', 63), 'purple circle': ((155, 276), '?', 248), '99': ((339, 340), 99, 339), 'planning': ((267, 268), 80, 267)}
PICTURE = cv2.imread(str(HERE / 'golden' / 'bars-behind-signs.png'))


def strip(name, **look):
    """A frame with the crop NAME of a recorded bar."""
    out, n = drag.raw_frame(base.frame(bars=None, **look)).copy(), list(STRIPS).index(name)
    out[424:458, 88:456] = PICTURE[34 * n:34 * n + 34]
    return out


def shot(percent, **look):
    return base.filled(percent, **look)


def turned(frame, rows=3):
    """FRAME with an enemy picture that moved by a share between the two limits: 3 of the 14 rows of its grid (2 for the crops of recorded bars: the signs above the bar are in the picture too)."""
    out = frame.copy()
    out[150:150 + 62 * rows // 3] = 230
    return out


def sign(name):
    return turned(strip(name), 2)


def beside(frame, columns):
    """FRAME with its bar COLUMNS farther to the right: another enemy has its bar there."""
    out = frame.copy()
    out[424:458, 88 + columns:456 + columns] = frame[424:458, 88:456]
    return out


def two(first, second=None):
    """A frame with two enemies: the ends of the real bar with 120 columns between them, at FIRST and SECOND percent. Without SECOND: one enemy with a small bar inside the place of the wide ones."""
    out, bar = drag.raw_frame(base.frame(bars=None)).copy(), cv2.imread(str(base.FIX / 'wo117' / 'bars-one_a100.png'))
    x0, x1, _ = enemy.hp_bars(shot(100))[0]
    for left, percent in ((60, first), (300, second)) if second is not None else ((200, first),):
        piece = np.hstack([bar[:, :x0 - 88 + 60], bar[:, x1 - 88 - 60:]])
        piece[23:27, x0 - 88 + round(120 * percent / 100):x0 - 88 + 120 + 4 * (percent < 100)] = (12, 13, 12)
        out[424:458, left - 40:left - 40 + piece.shape[1]] = piece
    return out


class Limits(unittest.TestCase):
    def one(self, frame, **kw):
        (x0, x1, lower, upper, limits), = bar_ends.seen(frame, **kw)
        return limits, enemy.active(lower, upper), x1 - x0

    def test_the_recorded_bars(self):
        for name, (limits, number, end) in STRIPS.items():
            with self.subTest(name):
                self.assertEqual(self.one(strip(name))[:2], (limits, number))
                self.assertTrue(limits[0] <= end + 1 and end - 1 <= limits[1], (limits, end))   # the true end lies between them
                self.assertEqual(bar_ends.read(strip(name)), [bar[:4] for bar in bar_ends.seen(strip(name))])

    def test_a_whole_bar(self):
        """A bar that everybody can read: the limits hold its number, and only a full bar has no empty column. The fill of a full bar goes on behind X1, so 99 percent of a wide bar is surely below full."""
        for percent in (1, 2, 3, 10, 50, 80, 95, 97, 99, 100):
            for frame in (shot(percent), base.veil(shot(percent))):
                limits, number, width = self.one(frame)
                self.assertTrue(abs(number - percent) <= 1 and min(limits[0], width) - 1 <= percent * width / 100 <= limits[1] + 1, (percent, limits, number, width))
                self.assertEqual(limits[1] >= width, percent == 100, (percent, limits, width))
        self.assertEqual(self.one(shot(0))[:2], ((0, 2), 0))   # empty: nothing is filled for certain
        for name in ('alone_25', 'alone_pair', 'one_a100', 'one_b100', 'one_b5', 'one_c100', 'two_a11', 'two_a40', 'two_a81', 'two_b100', 'two_b67'):   # recorded crops of the tools
            for x0, x1, lower, upper, limits in bar_ends.seen(drag.raw_frame(base.frame(bars=name))):
                value = enemy.active(lower, upper)
                self.assertTrue(limits[0] - 2 <= value * (x1 - x0) / 100 <= limits[1] + 2 or value == 100 and limits[1] >= x1 - x0, (name, value, limits))
                self.assertEqual(limits[1] >= x1 - x0, value == 100, (name, value, limits))

    def test_something_in_front_of_a_full_bar_is_no_empty_track(self):
        """Dark, white, grey or coloured, over the last quarter of a full bar: nobody can say how full it is, and it is never SURELY below full. The empty track has its gold frame above and below."""
        (x0, x1, _), = enemy.hp_bars(shot(100))
        for colour in ((10, 10, 10), (0, 0, 0), (40, 40, 40), (90, 90, 90), (255, 255, 255), (200, 40, 200), (40, 200, 60)):
            for strength in (0.5, 0.8, 1.0):
                for end in (x1 - 30, x1 + 5):
                    covered = base.veil(shot(100), x1 - 80, end, strength, colour)
                    for *_, limits in bar_ends.seen(covered):
                        self.assertTrue(limits is None or limits[1] >= x1 - x0, (colour, strength, end, limits))

    def test_the_end_of_a_full_bar(self):
        """A heart in front of the last columns: the fill behind it is seen at the very end, so the bar is full. When the heart hides the end too, nobody knows it."""
        (x0, x1, _), = enemy.hp_bars(shot(100))
        spot = base.veil(shot(100), x1 - 8, x1 - 1, 0.8, rows=slice(446, 452))
        self.assertEqual((bar_ends._percent(spot, x0, x1, enemy.FILL_ROWS), self.one(spot)[1], self.one(spot)[0][0] >= x1 - x0), ('?', 100, True))
        spot = base.veil(shot(100), x1 - 8, x1 + 4, 0.8, rows=slice(446, 452))
        limits, number, width = self.one(spot)
        self.assertTrue(number == '?' and (limits is None or limits[1] >= width), (limits, number))

    def test_the_empty_track_is_three_columns_wide_and_no_fill_stands_behind_it(self):
        """Issue #156, L6: two parts of `surely below full` that no test held."""
        (x0, x1, _), = enemy.hp_bars(shot(100))
        spark = shot(100)
        spark[447:451, x1 - 1:x1 + 1], spark[447:451, x1 + 1:x1 + 4] = (12, 13, 12), 255   # two dark columns at the end of a full bar and something white behind them
        limits = bar_ends._limits(spark, x0, x1, 'lower')
        self.assertTrue(limits is None or limits[1] >= x1 - x0, limits)
        torn = shot(50)
        torn[447:451, x0 + 250:x0 + 270] = torn[447:451, x0 + 20:x0 + 40]   # a fill behind the empty track is a contradiction: nobody knows this bar
        self.assertIsNotNone(bar_ends._limits(shot(50), x0, x1, 'lower'))
        self.assertIsNone(bar_ends._limits(torn, x0, x1, 'lower'))

    def test_no_limits_where_the_bar_is_not_known(self):
        self.assertEqual([bar[4] for bar in bar_ends.seen(base.three_bars())], [None])   # the third bar is the active one
        ring = shot(50)
        x0, x1, _ = enemy.hp_bars(ring)[0]
        ring[447:451, x1:x1 + 4] = ring[447:451, x0:x0 + 4]   # a thin ring, and coloured columns behind the end: the tools say 100 percent and the ends say 50
        ring = base.veil(ring, strength=0.1)
        self.assertEqual((enemy.hp_stack(ring)[0][2], self.one(ring)[:2]), (100, (None, '?')))
        spark = base.veil(shot(100), x1 - 8, x1, 0.8, rows=slice(447, 451))   # a white spark on the last 8 columns: 97 percent for the tools, and the fill is seen behind it
        self.assertEqual((enemy.hp_stack(spark)[0][2], bar_ends._limits(spark, x0, x1, 'lower')[0] >= x1 - x0, self.one(spark)[:2]), (97, True, (None, '?')))
        hidden = base.veil(drag.raw_frame(base.frame(bars='two_a81')))
        self.assertIsNotNone(self.one(hidden)[0])
        hidden[424:440, 90:112] = 128   # one end of the upper bar is hidden
        self.assertIsNone(self.one(hidden)[0])
        for name in ('99', 'planning', 'arc'):
            self.assertTrue(all(limits is None for *_, limits in bar_ends.seen(strip(name, arena=True), arena=True)))   # the arena has the reading of the tools

    def test_the_text_and_who_is_known(self):
        self.assertEqual([rules.hp_text(rules.bars(strip(name))) for name in ('foot', 'arc again', 'narrow', '99')], ['70-96%', '57-66%', '32%', '99%'])
        self.assertEqual([(rules.readable(bars), rules.known(bars)) for bars in map(rules.bars, (strip('arc'), strip('narrow'), base.three_bars(), drag.raw_frame(base.frame(bars=None))))],
                         [(False, True), (True, True), (False, False), (False, False)])
        two_bars = base.veil(drag.raw_frame(base.frame(bars='two_a81')))
        self.assertRegex(rules.hp_text(rules.bars(two_bars)), r'\A8[01]%\+100%\Z')
        almost = shot(100)   # the last column that the tools count, and the four behind it, are empty (pot-1217, bm3): 99.7 percent, which is 100 rounded
        x0, x1, _ = enemy.hp_bars(almost)[0]
        almost[447:451, x1 - 1:x1 + 4] = (12, 13, 12)
        self.assertEqual((enemy.hp_text(almost), bar_ends.read(almost)[0][2], rules.hp_text(rules.bars(almost)), rules.hp_text(rules.bars(shot(100)))), ('100%', 100, '99%', '100%'))
        self.assertTrue(wave_look.is_same(wave_look.judge_frames(shot(100), turned(almost), near=True)))
        hidden = lambda *limits: [dict(x0=100, x1=440, text='?', upper=None, lower='?', limits=limits)]   # noqa: E731  (issue #156, L6: auto-wave plans no bar that can be full)
        self.assertEqual([rules.known(hidden(200, end)) for end in (339, 340, 344)], [True, False, False])


class Rule(unittest.TestCase):
    """The answer with NEAR (what the service asks) beside the answer without it (every answer of the tools, and of the service before this order)."""

    def judge(self, before, after, **kw):
        return wave_look.judge_frames(before, after, near=True, **kw)

    def said(self, before, after, **kw):
        new, old = self.judge(before, after, **kw), wave_look.judge_frames(before, after, **{k: v for k, v in kw.items() if k != 'earlier'})
        return (new.changed, new.sub_wave), (old.changed, old.sub_wave)

    def test_a_lower_bar_is_the_same_enemy(self):
        """Each kind of question of the battles of 2026-12-26: `full` at 99, 97 and 95 percent, a picture between the two limits, something that flies behind the count."""
        for before, after in ((100, 99), (100, 97), (99, 97), (97, 95), (95, 93), (100, 60), (80, 60), (60, 3)):
            for name, one, new in (('the same picture', shot(before), shot(after)), ('a sign turned', shot(before), turned(shot(after))),
                                   ('a book behind the count', shot(before, count=COUNT), shot(after, count=COUNT, sky=230)), ('both', shot(before, count=COUNT), turned(shot(after, count=COUNT, sky=230)))):
                with self.subTest((before, after, name)):
                    verdict = self.judge(one, new)
                    self.assertTrue(wave_look.is_same(verdict), verdict)
                    if name != 'the same picture':
                        self.assertEqual(verdict.code, 'bar')
                        self.assertIn(f'a bar is lower at its place ({before}% to {after}%): the same enemy, a new one has a full bar (', verdict.reason)
                    plain = wave_look.judge_frames(one, new)   # without NEAR neither a picture that moved nor a bar that is full for the rule before and after is the same enemy. (The digits say that no count stepped: issue #90)
                    self.assertEqual(wave_look.is_same(plain), name in ('the same picture', 'a book behind the count') and after < enemy.FRESH_PCT, plain)

    def test_full_means_full(self):
        """`Full before and after` only when both really read full: then nobody can tell a move without damage from a new enemy."""
        for picture in (lambda f: f, turned):
            verdict = self.judge(shot(100), picture(shot(100)))
            self.assertEqual((verdict.sub_wave, verdict.proof, wave_look.is_same(verdict)), ('unknown', '', False))
            self.assertIn('was full before and after the move', verdict.sub_reason)
        for percent in (99, 97, 95):   # no damage, and surely below full: the same bars. The picture between the limits needs a bar that FELL
            self.assertEqual(self.said(shot(percent), shot(percent)), (('no', 'same'), ('no', 'unknown')))
            self.assertEqual(self.said(shot(percent), turned(shot(percent))), (('unsure', 'same'), ('unsure', 'unknown')))
        self.assertEqual(self.said(shot(60), turned(shot(60))), (('unsure', 'same'), ('unsure', 'same')))

    def test_a_bar_that_rose_or_ended(self):
        for before, after, sub in ((60, 100, 'ended'), (60, 96, 'ended'), (60, 75, 'unknown'), (60, 0, 'ended'), (1, 0, 'ended')):
            for new in (shot(after), turned(shot(after))):
                verdict = self.judge(shot(before), new)
                self.assertEqual((verdict.sub_wave, verdict.proof), (sub, ''), (before, after))
        for before in (99, 98, 97):   # a kill in one move of an enemy that had lost a little: the next one stands at 100. Before this order: `full before and after`
            verdict = self.judge(shot(before), shot(100))
            self.assertEqual((verdict.sub_wave, verdict.sub_reason, wave_look.is_same(verdict)), ('ended', 'an enemy HP bar is full again', False), before)
            self.assertEqual(wave_look.judge_frames(shot(before), shot(100), moved=False).sub_wave == 'same', before == 99)   # a live frame with the next enemy behind a plan at 99 percent: it passed
            self.assertFalse(wave_look.is_same(self.judge(shot(before), shot(100), moved=False)))
        self.assertEqual((self.judge(shot(95), shot(98)).sub_wave, self.judge(shot(95), shot(98)).sub_reason), ('ended', 'an enemy HP bar is full again'))   # as before: FRESH_PCT and more
        made = lambda number, limits: dict(bars=[[100, 440, 0 if number == '?' else number]], stack=[[number, None]], limits=[limits])   # noqa: E731
        self.assertEqual(wave_change.by_the_bar(made(50, (170, 171)), made('?', (0, 90)), True, 'unknown', 'hidden'), ('unknown', 'hidden', False, ''))   # nothing of it is surely filled: it can be empty
        self.assertEqual(wave_change.by_the_bar(made(50, (170, 171)), made('?', (3, 90)), True, 'unknown', 'hidden')[0], 'same')
        verdict = self.judge(shot(96), shot(97))   # 3 columns higher: no reading errs by that
        self.assertEqual((verdict.sub_wave, verdict.sub_reason), ('unknown', 'an enemy HP bar rose'))
        self.assertEqual(core.Bridge._enemy_code(verdict, (verdict.before, rules.stack(rules.bars(shot(97))))), 'bar_unclear')   # and not the text of a full bar (issue #156, L6)

    def test_the_parts_of_surely_lower(self):
        """Issue #156, L6: the margin of the reading, two bars of one enemy, and a banner."""
        made = lambda limits, lower=50, upper=None: dict(bars=[[100, 440, lower]], stack=[[lower, upper]], limits=[limits])   # noqa: E731
        proof = lambda new, moved=True, old=(170, 171): wave_change.by_the_bar(made(old), made(new), moved, 'same', '')[3]   # noqa: E731
        self.assertEqual([bool(proof(new)) for new in ((168, 169), (167, 168))], [False, True])   # one column can be the reading; two are a lower bar
        self.assertEqual([bool(proof(new, False)) for new in ((172, 172), (173, 173))], [True, False])   # the same between two captures without a move: it stands where it stood, or it rose
        two_bars = lambda lower: wave_change.by_the_bar(made((272, 273), 100, 80), made((136, 137), lower, 40), True, 'unknown', 'x')   # noqa: E731
        self.assertTrue(two_bars(100)[3])
        self.assertEqual(two_bars(60), ('unknown', 'x', False, ''))   # the lower bar cannot fall while the upper one is there
        old, new = (wave_look._fingerprints(f, False)[1] for f in (shot(80), turned(shot(60))))
        self.assertEqual([wave_change.judge(old, new, near=True, banner=banner).changed for banner in (False, True)], ['no', 'unsure'])   # (no caller gives both today)

    def test_a_new_enemy(self):
        """Another place, another picture, a count that really stepped: as before, also with a lower bar (a new enemy that an effect hit at once: none is recorded, and these are the witnesses that hold it)."""
        self.assertEqual(self.said(shot(80), beside(shot(60), 3)), (('no', 'same'), ('no', 'same')))   # the rule of the tools (5 columns), the same picture: as before
        for columns in (3, 5):   # with a picture that moved the bar is no witness 3 columns beside the old place: the bar of ONE enemy stays within 1
            self.assertEqual(self.said(shot(80), beside(turned(shot(60)), columns))[0][0], 'unsure', columns)
        self.assertEqual(self.said(shot(80), turned(beside(shot(60), 2)))[0], ('no', 'same'))
        for before, after in ((80, 60), (100, 97)):
            old, new = shot(before, count=COUNT), shot(after, art=200, count=COUNT)
            self.assertEqual(self.judge(old, new).changed, 'unsure', 'another picture: a share of 0.25 and more')
            for count in ((1, 375), (2, 250), (1, 251)):   # an enemy died
                for sky in (45, 230):
                    verdict = self.judge(old, turned(shot(after, count=count, sky=sky)))
                    self.assertEqual((verdict.changed, verdict.proof, verdict.held), ('unsure', '', False), (count, sky))
        verdict = self.judge(shot(100, count=COUNT), shot(97, count=(1, 251)))   # the digits say it and the grid of the picture does not (issue #90: then the digits count)
        self.assertEqual((verdict.changed, verdict.code, verdict.sub_wave, wave_look.is_same(verdict)), ('unsure', 'counter', 'unknown', False))
        self.assertEqual(self.said(shot(99), shot(97, art=200)), (('unsure', 'same'), ('yes', 'unknown')))   # a bar at 97 percent is no bar of a new enemy: not `another wave`
        self.assertEqual(self.said(shot(99), shot(100, art=200))[0][0], 'yes')
        verdict = self.judge(strip('foot'), two(100))   # a smaller bar inside the place of the old one, whose edge was hidden: another enemy, and nothing to look at again
        self.assertEqual((verdict.changed, verdict.known, wave_look.again(verdict.before, rules.stack(rules.bars(two(100))), verdict)), ('yes', True, None))

    def test_a_count_that_nobody_can_read(self):
        """Something moved at the place of the counts and the digits cannot be read: no proof. With counts on the frame before, another capture can show them; a stage without counts has none to show."""
        before, dirty = shot(80, count=COUNT), shot(60, count=COUNT, sky=230)
        dirty[104:130, 36:60] = 240   # a white thing over the number of the chests
        for after in (dirty, turned(dirty)):
            verdict = self.judge(before, after)
            self.assertEqual((verdict.changed, verdict.held, wave_look.again(verdict.before, rules.stack(rules.bars(after)), verdict)), ('unsure', True, 'picture_moves'))
        verdict = self.judge(base.scene(shot(80), 45), base.scene(shot(60), 230))
        self.assertEqual((verdict.changed, verdict.code, verdict.held, wave_look.again(verdict.before, rules.stack(rules.bars(shot(60))), verdict)), ('unsure', 'counter', False, None))

    def test_a_bar_behind_a_sign(self):
        """The four moves of the owner behind the signs that turn: 80, 64, 48, 32 percent. On `foot`, `arc` and `stroke` nobody can give a number."""
        order = ['foot', 'arc', 'stroke', 'narrow']
        for one, new in zip(order, order[1:]):
            for after in (strip(new), sign(new)):
                verdict = self.judge(strip(one), after)
                self.assertTrue(wave_look.is_same(verdict), (one, new, verdict))
                self.assertEqual(wave_look.judge_frames(strip(one), after).sub_wave, 'unknown')
        for one, new in (('arc', 'arc again'), ('stroke', 'planning'), ('green rim', 'green circle'), ('purple circle', 'green circle'), ('narrow', 'stroke')):   # limits that do not say if the bar is lower, or say that it rose
            verdict = self.judge(strip(one), strip(new))
            self.assertEqual((verdict.sub_wave, verdict.proof), ('unknown', ''), (one, new))

    def test_two_captures_of_the_screen_before_the_move(self):
        hidden, covered = drag.raw_frame(base.frame(bars=None)), strip('planning')
        covered[440:458, 424:456] = 235   # the sign stands in front of the right end: the live frame has no whole bar
        for live in (hidden, covered):
            self.assertFalse(wave_look.is_same(self.judge(live, sign('arc'))))
            verdict = self.judge(live, sign('arc'), earlier=strip('planning'))
            self.assertTrue(wave_look.is_same(verdict), verdict)
            self.assertIn('(80% to 57-70%)', verdict.proof)
            self.assertEqual([bar[2] for bar in verdict.before], [80])
        verdict = self.judge(strip('foot'), sign('arc'), earlier=strip('planning'))   # the two together: 80 percent
        self.assertIn('(80% to 57-70%)', verdict.proof)
        verdict = self.judge(shot(60), turned(shot(50)), earlier=shot(80))   # something hit the enemy between the two: the later capture counts
        self.assertIn('(60% to 50%)', verdict.proof)
        verdict = self.judge(strip('stroke'), sign('narrow'), earlier=strip('planning'))   # the two speak against each other
        self.assertIn('(35-49% to 32%)', verdict.proof)
        verdict = self.judge(two(50, 80), two(50, 60), earlier=shot(80))   # other bars: nothing is taken from it
        self.assertEqual([bar[2] for bar in verdict.before], [50, 80])

    def test_more_than_one_bar(self):
        """Two enemies: one that fell proves the wave, and the other one is still full: its own answer stays `full before and after`. Two bars of one enemy: the upper one falls, or it is gone."""
        verdict = self.judge(two(100, 100), turned(two(97, 100)))
        self.assertEqual((verdict.changed, verdict.sub_wave), ('no', 'unknown'), verdict)
        self.assertEqual(self.said(two(97, 80), turned(two(97, 60)))[0], ('no', 'same'))
        self.assertEqual(self.said(two(97, 80), turned(two(97, 90)))[0], ('unsure', 'unknown'))   # one lower and one higher proves nothing
        self.assertEqual(self.said(two(80, 60), turned(two(60, 80)))[0], ('unsure', 'unknown'))
        hidden = two(60, 50)   # one lower, and of the other one nobody can say that it is not higher: a white sign hides 40 to 70 percent of it
        (x0, x1), = [bar[:2] for bar in bar_ends.read(hidden)[1:]]
        hidden = base.veil(hidden, x0 + (x1 - x0) * 2 // 5, x0 + (x1 - x0) * 7 // 10, 1.0)
        self.assertEqual(rules.hp_text(rules.bars(hidden)).split(',')[0], '60%')
        verdict = self.judge(two(80, 50), turned(hidden))
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.proof), ('unsure', 'unknown', ''))
        bars = lambda name: drag.raw_frame(base.frame(bars=name))   # noqa: E731
        self.assertEqual(self.said(bars('two_a81'), turned(bars('two_a40'))), (('no', 'same'), ('unsure', 'same')))
        gone = bars('two_a11').copy()
        gone[424:441] = 45   # the upper bar ended: the next bar of the same enemy, or a new enemy
        for new in (gone, turned(gone)):
            self.assertEqual((self.judge(bars('two_a11'), new).sub_wave, self.judge(bars('two_a11'), new).proof), ('ended', ''))
        self.assertEqual(self.said(base.three_bars(), turned(base.three_bars()))[0], ('unsure', 'unknown'))

    def test_two_captures_without_a_move(self):
        """The live frame of a confirm and the next planning frame: a bar below full that stands where it stood is no new enemy. A full bar says nothing, and a bar that is lower or higher without a move does not either."""
        still = lambda a, b: wave_look.is_same(self.judge(a, b, moved=False))   # noqa: E731
        for percent in (99, 80, 3):
            self.assertTrue(still(shot(percent), turned(shot(percent))), percent)
            self.assertTrue(still(shot(percent, count=COUNT), shot(percent, count=COUNT, sky=230)), percent)
            self.assertFalse(still(shot(percent), shot(percent, art=200)), percent)   # another picture
            self.assertFalse(still(shot(percent, count=COUNT), turned(shot(percent, count=(1, 375)))), percent)
        self.assertTrue(still(strip('arc'), sign('arc again')))   # the edge stands behind the ring on every capture
        self.assertTrue(still(strip('planning'), strip('foot')))
        for before, after in ((100, 100), (80, 60), (60, 80), (99, 100), (100, 99)):
            self.assertFalse(still(shot(before), turned(shot(after))), (before, after))
        self.assertTrue(still(shot(100), shot(100)))   # as before

    def test_only_what_the_bar_proves(self):
        """The property behind the rule, on every pair of a set of frames, with and without a move: an answer that is `the same wave` only since this order has a bar surely below full at the same place, none higher, a picture
        share below 0.25 and no count that stepped. An answer that is not `the same wave` any more has a bar that is full again. In the arena, and for the fingerprints of the tools, nothing changes."""
        frames = [picture(shot(percent, **look)) for percent in (100, 99, 80, 60) for look in ({}, dict(count=COUNT), dict(count=COUNT, sky=230), dict(count=(1, 375)), dict(art=200)) for picture in (lambda f: f, turned)]
        prints = [tuple(dict(fp, art=np.array(fp['art'], float), counter=np.array(fp['counter'], float)) for fp in wave_look._fingerprints(frame, False)) for frame in frames]
        fresh = 0
        for (n, one), (m, new) in itertools.product(list(enumerate(frames))[::2], enumerate(frames)):   # before: the pictures that did not move
            digits = wave_look.counter.same(one, new) if (n + m) % 7 == 0 else None
            for moved in (True, False):
                (plain_a, a), (plain_b, b) = prints[n], prints[m]
                now, before = wave_change.judge(a, b, moved=moved, near=True, digits=digits), wave_change.judge(a, b, moved=moved)
                same, was = wave_look.is_same(now), wave_look.is_same(before)
                (_, width, low), (_, wide, high) = ((bar[0], bar[1] - bar[0], limits) for fp in (b, a) for bar, limits in zip(fp['bars'], fp['limits']))
                if same and not was:
                    fresh += 1
                    self.assertTrue(low[1] < width and 0 < low[0] and low[0] <= high[1] + wave_change.READ_COLUMNS, (n, m, moved))
                    self.assertTrue(now.share < enemy.NEW_SHARE and now.by_bar, (n, m, moved))
                    self.assertTrue(digits is not False and (digits or not wave_change._counter_stepped(a['counter'], b['counter'])), (n, m, moved))
                if was and not same:
                    self.assertTrue(high[1] < wide and low[1] >= width and now.sub_reason == 'an enemy HP bar is full again', (n, m, moved))
                for kw in (dict(arena=True, near=True, digits=digits), ):
                    x, y = wave_change.judge(a, b, moved=moved, **kw), wave_change.judge(a, b, moved=moved, arena=True)
                    self.assertEqual((x.changed, x.code, x.reason, x.sub_wave, x.sub_reason, x.proof), (y.changed, y.code, y.reason, y.sub_wave, y.sub_reason, ''))
                x, y = wave_change.judge(plain_a, plain_b, moved=moved, near=True, digits=digits), wave_change.judge(plain_a, plain_b, moved=moved)   # no limits: the tools
                self.assertEqual((x.changed, x.code, x.sub_wave, x.sub_reason), (y.changed, y.code, y.sub_wave, y.sub_reason))
        self.assertGreater(fresh, 50)

    def test_the_bars_rest(self):
        one = self.judge(shot(100), shot(97))
        self.assertTrue(wave_look.bar_rests(shot(97), one))
        self.assertTrue(wave_look.bar_rests(turned(shot(97)), one))
        for first, said in ((shot(99), False), (shot(96), False), (beside(shot(97), 4), False), (drag.raw_frame(base.frame(bars=None)), None), (strip('foot', count=COUNT), False)):
            self.assertIs(wave_look.bar_rests(first, one), said)
        self.assertIsNone(wave_look.bar_rests(drag.raw_frame(base.heart()), self.judge(drag.raw_frame(base.heart(False)), drag.raw_frame(base.heart(False)))))   # one end is hidden: nobody can say that it moved


class Service(base.Http):
    """Through HTTP, as the app plays. The clock moves only when the test moves it."""
    played = None   # the open move of one real plan and GO

    def moved(self, before, after, first=None, mode=None, earlier=None, real=False, flags=None):
        """A move from the picture BEFORE (the live frame; EARLIER: the planning frame), and the judged frame AFTER it (FIRST: another picture on the first of the two settled frames). A plan needs the
        solver (1 to 2 s), so the move of one real GO is put into the session with other pictures; REAL: with its own plan and GO. FLAGS: the rules of the wave."""
        planning = before if earlier is None else earlier
        if not real and type(self).played is None:
            self.app.start()
            self.go(raw(shot(80)), raw(shot(80)))
            type(self).played = dict(self.session.move), self.app.touch_ms
        self.auto(raw(planning)) if mode == 'auto-wave' else self.app.start()
        self.session.flags = dict(flags or {})
        if real:
            plan = self.go(raw(planning), raw(before))
        else:
            move, self.app.touch_ms = type(self).played
            live, plan = drag.raw_frame(raw(before)), move['id']
            self.session.move = dict(move, frame=live, bars=rules.bars(live), at=self.clock.monotonic(), gate=self.session.folder / 'drag-gate-1.raw', plan=dict(move['plan'], frame=drag.raw_frame(raw(planning))))
        if first is None:
            return self.judged(plan, raw(after, other_board())), plan
        self.assertFalse(self.app.result(plan, raw(first, other_board()))['settled'])
        self.clock.forward(1.5)
        return self.app.result(plan, raw(after, other_board())), plan

    def test_no_question_in_preview(self):
        """The two battles of the owner: before, each of these moves gave `Still wave 1?`, or the line about a bar that is still full."""
        cases = ((shot(100), shot(99)), (shot(99, count=COUNT), shot(97, count=COUNT, sky=230)), (shot(91), turned(shot(80))), (strip('foot'), sign('arc')))
        for n, (before, after) in enumerate(cases):
            with self.subTest(n):
                answer, _ = self.moved(before, after)
                self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled'], answer.get('again'), self.session.need_step, self.session.still_full), ('same', 'same', True, None, None, False), answer)
                if n in (0, 3):
                    plan = self.app.plan(raw(after, other_board()))   # no wave step
                    self.assertIn('plan', plan)
                    self.assertFalse([text for text in plan['warnings'] if 'HP bar' in text], plan)   # not phone_texts.STILL_FULL either

    def test_auto_goes_on(self):
        for before, after in ((shot(100, count=COUNT), turned(shot(97, count=COUNT, sky=230))), (strip('planning'), sign('arc'))):
            answer, _ = self.moved(before, after, mode='auto-wave')
            self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']), ('same', 'same', dict(may_continue=True, reason=None)), answer)
            plan = self.app.plan(frame=answer['frame_ids'][-1])   # the next turn: a bar whose edge the ring hides has limits (57-70%), and that is enough to go on
            self.assertIn('plan', plan)
            live = after.copy()
            live[150:212] = 45   # the sign turned on, and the bar stands where it stood
            self.assertTrue(self.app.confirm(plan['plan'], lambda: raw(live, other_board()))['go'])   # noqa: B023

    def test_auto_and_a_new_enemy(self):
        """The live frame of the next turn shows a full bar (another enemy), another picture, or a bar that is lower although nothing was played: no GO."""
        answer, _ = self.moved(shot(100), shot(97), mode='auto-wave')
        plan = self.app.plan(frame=answer['frame_ids'][-1])['plan']
        for live, again in ((turned(shot(95)), 'picture_moves'), (shot(97, art=200), 'picture_moves'), (shot(100), None)):   # one plan: a picture that moves is looked at again. (More pairs: Rule.test_two_captures_without_a_move)
            refused = self.app.confirm(plan, lambda: raw(live, other_board()))   # noqa: B023
            self.assertEqual((refused['go'], refused['refused']['code'], (refused.get('again') or {}).get('code')), (False, 'wave_not_same', again), refused)
        self.assertEqual(self.app.confirm(plan, lambda: raw(shot(97), other_board()))['refused']['code'], 'plan_gone')
        self.auto(raw(shot(100)))   # a full bar and a sign that turned: no witness, as before
        plan = self.app.plan(raw(shot(100)))['plan']
        refused = self.app.confirm(plan, lambda: raw(turned(shot(100))))
        self.assertEqual((refused['refused']['code'], refused['again']['code']), ('wave_not_same', 'picture_moves'), refused)

    def test_a_shield_for_shapes_that_holds(self):
        """Issue #173: such a shield makes the damage 1, and a bar below full does not show it. With a rule for L, T or + shapes a move after which no bar is lower stops auto-wave, and the rules are to check. Without
        that rule auto-wave goes on, as before. A full bar before and after a move has its own stop, with every rule."""
        fell = (shot(80), shot(79)), (shot(80), shot(60)), (shot(100, count=COUNT), turned(shot(97, count=COUNT, sky=230))), (strip('planning'), sign('arc')), (two(97, 80), two(97, 60)), (shot(80), beside(shot(60), 3))   # (the last one: only its number says that it fell)
        for flags in ({'--l-groups': '3'}, {'--shape-groups': 'T,2'}, {'--total-combos': '5+'}, {}, {'--first-runes': '13'}, {'--first-wave-have-enhanced': 'l,d'}, {'--type-runes': 'w,6'}, {'--equal-groups': 'w,f'},
                      {'--most-combos': '4'}):   # (the last five: work order 179)
            shapes = bool(flags) and '--total-combos' not in flags
            for before, after, code in [(shot(80), shot(80), 'shield_held' if shapes else None), (two(97, 80), two(97, 80), 'shield_held' if shapes else None), (shot(100), shot(100), 'no_damage'), *((*pair, None) for pair in fell[:6 if shapes else 1])]:
                answer, _ = self.moved(before, after, mode='auto-wave', flags=flags)
                self.assertEqual((answer['auto']['may_continue'], answer['auto'].get('code')), (code is None, code), (flags, answer))
                if code == 'shield_held':
                    self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['phone'], answer['rules_now']['open']), ('same', 'same', phone_texts.STOPS[code], True), answer)
        answer, _ = self.moved(shot(80), shot(80), flags={'--l-groups': '3'})   # preview: no question about the enemy. A tap on Plan that nobody looks at (the switch "no Go") waits for Go
        self.assertEqual((answer['auto'], self.session.need_step, self.session.after.code), (None, None, 'shield_held'), answer)

    def test_what_is_still_asked(self):
        """The same questions as before: a full bar with a picture that moved, a bar that is full again, another picture, a count that stepped, no damage, a new enemy at the same place."""
        cases = (('no damage, or a new enemy, behind a sign that turned', shot(100), turned(shot(100)), 'unknown', 'unknown', 'wave_unsure'), ('99 percent, then a full bar', shot(99), shot(100), 'unknown', 'ended', 'hp_bar_ended'),
                 ('another picture', shot(80), shot(60, art=200), 'unknown', 'same', 'wave_unsure'), ('an enemy died', shot(80, count=COUNT), turned(shot(60, count=(1, 375))), 'unknown', 'same', 'wave_unsure'),
                 ('no damage, and the picture moved', shot(80), turned(shot(80)), 'unknown', 'same', 'wave_unsure'), ('a new enemy', shot(80), shot(100, art=200), 'changed', 'ended', 'wave_step'))
        for name, before, after, wave, sub, code in cases:
            with self.subTest(name):
                answer, _ = self.moved(before, after)
                self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step.code), (wave, sub, code), answer)
                self.assertEqual(self.app.plan(raw(after, other_board()))['refused']['code'], code)
        answer, _ = self.moved(shot(100), shot(100))   # as before: no step, and the line that names both readings
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.still_full), ('same', 'unknown', True), answer)

    def test_a_late_result(self):
        """A result that comes more than 30 s after the GO can show what the user played by hand after that move: a bar below full is no proof then, and the question comes as before."""
        self.app.start()
        plan = self.go(raw(shot(91)), raw(shot(91)))
        self.assertFalse(self.app.result(plan, raw(turned(shot(80)), other_board()))['settled'])
        self.clock.forward(31)
        answer = self.app.result(plan, raw(turned(shot(80)), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step.code), ('unknown', 'same', 'wave_unsure'), answer)

    def test_a_bar_that_still_falls(self):
        """The board stands still and the team still attacks: the bar on the first of the two settled frames is not where it is on the second one. The next capture is compared with the second."""
        for mode in base.MODES:
            answer, plan = self.moved(shot(100), shot(97), first=shot(99), mode=mode)
            self.assertEqual((answer['settled'], answer['wave'], answer['again_ms'], answer['again']['code'], answer['again']['phone']), (False, 'unknown', 1050, 'board_moves', phone_texts.BAR_MOVES), answer)
            self.clock.forward(1.05)
            if mode == 'preview':   # it was the last hit: the next enemy stands there
                answer = self.app.result(plan, raw(shot(100), other_board()))
                self.assertEqual((answer['wave'], answer['sub_wave']), ('same', 'unknown'), answer)
                self.assertTrue(self.session.still_full)
            else:
                answer = self.app.result(plan, raw(shot(97), other_board()))
                self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue']), ('same', 'same', True), answer)

    def test_a_bar_that_was_hidden_on_the_picture_before(self):
        """Issue #156, L5: a sign stood in front of the bar on the first of the two pictures. The service asks for one more as before, but it does not say that the bar moves."""
        answer, plan = self.moved(shot(100), shot(97), first=drag.raw_frame(base.frame(bars=None)))
        self.assertEqual((answer['settled'], answer['again_ms'], answer['again']['code'], answer['again']['phone']), (False, 1050, 'board_moves', wave_look.AGAIN['bar_hidden'][2]), answer)
        self.clock.forward(1.05)
        answer = self.app.result(plan, raw(shot(97), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled']), ('same', 'same', True), answer)

    def test_the_planning_frame_helps(self):
        """The live frame of the GO shows no bar (a sign in front of it): the bar of the planning frame, 0.8 s earlier on the same untouched screen, counts."""
        hidden = strip('planning')
        hidden[440:458, 424:456] = 235
        answer, _ = self.moved(hidden, sign('arc'), earlier=strip('planning'), real=True)
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['enemy_hp']), ('same', 'same', '57-70%'), answer)
        self.assertIn('a bar is lower at its place (80% to 57-70%)', answer['why'][0])
        answer, _ = self.moved(hidden, sign('arc'))   # no capture before the move shows it
        self.assertEqual((answer['wave'], self.session.need_step.code), ('unknown', 'wave_unsure'), answer)

    def test_two_enemies(self):
        """One enemy fell and the other one is still full: the wave is the same and no line names a new enemy. Auto stops, as before: a bar is full before and after."""
        answer, _ = self.moved(two(100, 100), two(97, 100))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.still_full), ('same', 'unknown', False), answer)
        self.assertNotIn('NEW enemy', answer['why'][1])
        answer, _ = self.moved(two(100, 100), two(97, 100), mode='auto-wave')
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code']), (False, 'no_damage'), answer)

    def test_the_arena_is_not_touched(self):
        """In the arena the rule of the tools and the read of the defender decide: a bar that fell from 100 to 97 percent stops auto-wave there as before, and a picture between the limits asks for the read."""
        for after, wave, code in ((shot(97, arena=True), 'same', 'no_damage'), (turned(shot(60, arena=True)), 'unknown', 'picture_moved')):
            self.app.start(mode='auto-wave')
            self.app.read(raw(shot(100, arena=True)))
            plan = self.go(raw(shot(100, arena=True)), raw(shot(100, arena=True)))
            answer = self.judged(plan, raw(after, other_board()))
            self.assertEqual((answer['wave'], answer['auto']['code'], answer['auto']['may_continue']), (wave, code, False), answer)

    def test_the_words(self):
        answer, _ = self.moved(shot(91), turned(shot(80)))
        self.assertEqual(answer['why'], ['wave same: a bar is lower at its place (91% to 80%): the same enemy, a new one has a full bar (the picture moved by 0.21)', 'HP bar same: the same bars, none higher than before'])
        answer, _ = self.moved(shot(100), shot(97))
        self.assertEqual(answer['why'], ['wave same: the same bars and the same picture', 'HP bar same: the same bars, none higher than before, and each one is below full'])


if __name__ == '__main__':
    unittest.main()
