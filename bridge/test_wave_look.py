"""Work order 130: the better readings of the wave answer (bar_ends.py, counter.py, wave_look.py) and the question if another capture can help. The bars are the small crops of the tools (fixtures/wo117),
the rest is drawn here. No service, no device; the class Recorded needs the recordings (skipped without them). Through HTTP: test_bridge.py, class Looks. On every recorded move: `auto_stops.py --pictures`."""
import itertools
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402  (the frames of the bridge tests)
import auto_stops  # noqa: E402
import bar_ends  # noqa: E402
import counter  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import enemy  # noqa: E402
import numpy as np  # noqa: E402
import replay_session  # noqa: E402
import rules  # noqa: E402
import screen  # noqa: E402
import wave_change  # noqa: E402
import wave_look  # noqa: E402

COUNT = (1, 250)
SCENES = json.loads((HERE / 'golden' / 'count-scenes.json').read_text(encoding='utf-8'))['pairs']
replay_session.use_main_folder_data()
SHOTS = replay_session.data_root()
veil = base.veil


def shot(percent=80, **look):
    return base.filled(percent, **look)


class Counter(unittest.TestCase):
    def same(self, one, two):
        said = {counter.same(one, two), counter.same(two, one)}
        self.assertEqual(len(said), 1)
        return said.pop()

    def test_the_scene_behind_the_numbers(self):
        for sky in (0, 90, 160, 230, 255):
            self.assertIs(self.same(shot(count=COUNT), shot(count=COUNT, sky=sky)), True, sky)

    def test_every_digit_against_every_other(self):
        """One digit of three is another one, in the coins and in the chests."""
        for frames in ([shot(count=(1, 200 + n)) for n in range(10)], [shot(count=(n, 250)) for n in range(10)]):
            for a in range(10):
                for b in range(a):
                    self.assertIs(counter.same(frames[a], frames[b]), False, (a, b))
        self.assertIs(self.same(shot(count=(1, 250)), shot(count=(1, 2500))), False)   # one digit more

    def test_no_number_is_no_answer(self):
        """The arena, a practice stage, a dark screen, a frame without the counts: nobody can say that no enemy died."""
        one = shot(count=COUNT)
        for other in (shot(), shot(arena=True), (one // 3).astype(np.uint8), np.full_like(one, 255)):
            self.assertIsNone(self.same(one, other))
            self.assertIsNone(self.same(other, other))
        chests = one.copy()
        chests[100:135, 90:190] = 45   # only one of the two numbers
        self.assertIsNone(self.same(chests, chests))

    def test_a_cloud_in_the_colour_of_the_digits(self):
        """White and yellow parts beside the numbers have another box than a digit: they are not compared."""
        one, two = (shot(count=COUNT) for _ in range(2))
        two[100:135, 145:189] = (40, 215, 250)
        two[100:107, 34:60] = 255
        self.assertIs(self.same(one, two), True)
        three = shot(count=(1, 375))
        three[100:135, 145:189] = (40, 215, 250)
        self.assertIs(self.same(one, three), False)

    def test_a_battle_that_has_given_coins(self):
        """Work order 162: more than one digit in the coin count. A battle begins with 0."""
        for coins, some in ((0, False), (9, False), (10, True), (125, True), (38539, True)):
            for sky in (45, 230):
                self.assertIs(counter.collected(shot(count=(0, coins), sky=sky)), some, coins)
        for blind in (shot(), shot(arena=True), np.full_like(shot(), 255)):
            self.assertIs(counter.collected(blind), False)


class Ends(unittest.TestCase):
    """bar_ends.py: a bar is read from its two gold ends when something translucent is in front of its middle."""

    def fixture(self, name):
        return drag.raw_frame(base.frame(bars=name))

    def test_whole_bars_are_the_reading_of_the_tools(self):
        for name in ('alone_25', 'alone_pair', 'one_a100', 'one_b100', 'one_b5', 'one_c100', 'two_a11', 'two_a40', 'two_a81', 'two_b100', 'two_b67'):
            tools = enemy.hp_stack(self.fixture(name))
            self.assertTrue(wave_change.readable(tools), name)
            for found in (bar_ends.read(self.fixture(name)), bar_ends.stack(self.fixture(name))):
                self.assertEqual(len(found), len(tools), name)
                for a, b in zip(found, tools):
                    self.assertTrue(abs(a[0] - b[0]) <= 3 and abs(a[1] - b[1]) <= 3 and abs(a[2] - b[2]) <= 1 and a[3] == b[3], (name, a, b))
        for percent in (0, 1, 50, 99, 100):
            plain = shot(percent)
            self.assertEqual(bar_ends.read(plain), enemy.hp_stack(plain))

    def test_a_ring_in_front_of_the_bar(self):
        """The number behind the ring, or none. Behind a thin ring the tools say `100%` for every bar: two numbers for one bar are no reading."""
        for percent in (0, 3, 50, 97, 100):
            plain = shot(percent)
            (a, b, wanted, _), = enemy.hp_stack(plain)
            for strength in (0.1, 0.2, 0.35):   # the recorded rings: 0.2 to 0.35
                hidden = veil(plain, strength=strength)
                (x0, x1, lower, upper), = bar_ends.stack(hidden)
                self.assertTrue(abs(x0 - a) <= 1 and abs(x1 - b) <= 1 and abs(lower - wanted) <= 1 and upper is None, (strength, percent, lower))
                tools = [bar[2] for bar in enemy.hp_stack(hidden) if abs(bar[0] - a) <= enemy.CAP_SHIFT and abs(bar[1] - b) <= enemy.CAP_SHIFT and bar[2] != '?']
                self.assertEqual([bar[2] for bar in bar_ends.read(hidden)], ['?' if tools and abs(tools[0] - lower) > 1 else tools[0] if tools else lower], (strength, percent, tools))
        ring = shot(50)
        x0, x1, _ = enemy.hp_bars(ring)[0]
        ring[447:451, x1:x1 + 4] = ring[447:451, x0:x0 + 4]   # coloured columns behind the end of the empty track, and a thin ring
        self.assertEqual([bar[2] for bar in enemy.hp_stack(veil(ring, strength=0.1))], [100])   # the fault of the tools that this rule catches
        self.assertEqual([bar[2] for bar in bar_ends.read(veil(ring, strength=0.1))], ['?'])

    def test_two_readers_and_one_bar(self):
        for said, own, wanted in ((80, 80, 80), (80, 79, 80), (80, 78, '?'), ('?', 80, 80), ('?', '?', '?'), (80, '?', '?'), (None, None, None), (None, 100, '?'), (100, None, '?'), ('?', None, None)):
            self.assertEqual(bar_ends._agreed(said, own), wanted, (said, own))

    def test_two_bars_behind_a_ring(self):
        for name, wanted in (('two_a40', (100, 40)), ('two_a81', (100, 81)), ('two_a11', (100, 11)), ('two_b67', (100, 67))):
            hidden = veil(self.fixture(name))
            self.assertFalse(wave_change.readable(enemy.hp_stack(hidden)))
            (lower, active), = [bar[2:] for bar in bar_ends.read(hidden)]
            self.assertTrue(lower == wanted[0] and abs(active - wanted[1]) <= 1, (name, lower, active))
            for side in (slice(90, 112), slice(428, 446)):   # one end of the upper bar is hidden: nobody can say how far it goes
                covered = hidden.copy()
                covered[424:440, side] = 128
                self.assertFalse(wave_change.readable(bar_ends.read(covered)), name)

    def test_the_recorded_glows(self):
        """The four crops of work order 117 on which the tools say `?`. What the bars really show is in its test: two full bars behind a glow (gods-night/pc/w9g, w9l), one bar at 22 percent, a frame of a lossy video."""
        for name, wanted in (('glow_left', (100, 100)), ('glow_right', (100, 100)), ('one_glow22', (22, None)), ('video_a', (100, 81))):
            self.assertFalse(wave_change.readable(enemy.hp_stack(self.fixture(name))), name)
            (lower, upper), = [bar[2:] for bar in bar_ends.read(self.fixture(name))]
            self.assertTrue(abs(lower - wanted[0]) <= 1 and upper == wanted[1], (name, lower, upper))

    def test_what_looks_wrong_is_no_reading(self):
        plain, (left, right) = shot(50), enemy.hp_stack(shot(50))[0][:2]
        middle, own = (left + right) // 2, tuple(int(v) for v in np.median(plain[447:451, left + 5:left + 40], axis=(0, 1)))
        for what, frame in (('something dark in front of the fill', veil(plain, left + 30, left + 60, 1.0, (10, 10, 10))), ('something in front of the edge of the fill', veil(plain, middle - 20, middle + 20, 1.0)),
                            ('a circle in the colour of the fill at its edge', veil(plain, middle - 5, middle + 60, 0.6, own)), ('something in front of the left end of the fill', veil(plain, left, left + 30, 0.7, (200, 40, 200)))):
            self.assertEqual([bar[2] for bar in bar_ends.stack(frame)], ['?'], what)
        for what, frame in (('a flash in front of the fill', veil(plain, left + 30, left + 60, 1.0)), ('a coloured circle in front of the empty part', veil(plain, middle + 40, middle + 90, 0.4, (200, 40, 200))),
                            ('a coloured circle in front of the fill', veil(plain, left + 40, left + 90, 0.5, (200, 40, 200))), ('a circle in the colour of the fill, behind its edge', veil(plain, middle + 40, middle + 90, 0.4, own))):
            self.assertEqual([bar[2] for bar in bar_ends.stack(frame)], [50], what)   # the edge itself is clear
        for end in (slice(left - 14, left), slice(right, right + 13)):   # an end without its partner: the reading of the tools stays
            covered = veil(plain)
            covered[443:456, end] = 90
            self.assertIsNone(bar_ends.stack(covered))
            self.assertEqual(bar_ends.read(covered), enemy.hp_stack(covered))

    def test_no_bar_is_invented(self):
        rng = np.random.default_rng(4)
        for frame in (drag.raw_frame(base.frame(bars=None)), rng.integers(0, 256, (1170, 540, 3), np.uint8), np.zeros((1170, 540, 3), np.uint8), np.full((1170, 540, 3), 255, np.uint8)):
            self.assertEqual((bar_ends.stack(frame), bar_ends.read(frame)), ([], []))

    def test_a_piece_is_completed(self):
        """A heart in front of the left end of the frame rows: the tools call the rest a whole bar at another place (gods-night/b m153, dmg-1218 n6). The ends say the whole bar."""
        frame = drag.raw_frame(base.frame(bars='one_c100'))
        frame[445:447, 118:138] = (180, 120, 255)
        frame[443:456, 124:138] = frame[443:456, 88:102]   # and the heart looks like an end to `enemy._cap`
        tools = enemy.hp_stack(frame)
        self.assertNotEqual([bar[:2] for bar in tools], [(102, 438)])
        ends = bar_ends.stack(frame)
        self.assertTrue(ends is None or [bar[:2] for bar in ends] != [bar[:2] for bar in tools])

    def test_a_third_bar(self):
        """golden/three-bars.png is a crop of a recorded enemy with three full bars (gods-night/b m43). The tools read the two lower ones as whole bars: a move that ends the third one and damages the
        next one would say `same`. Here the active bar is not readable, so auto-wave stops with the right reason."""
        frame = base.three_bars()
        self.assertEqual([bar[2:] for bar in enemy.hp_stack(frame)], [(100, 100)])
        self.assertEqual([bar[2:] for bar in bar_ends.read(frame)], [(100, '?')])
        frame[408:425, 88:456] = 45   # without the third bar: two bars
        self.assertEqual([bar[2:] for bar in bar_ends.read(frame)], [(100, 100)])

    def test_the_arena_has_the_reading_of_the_tools(self):
        hidden = veil(shot(80, arena=True))
        self.assertTrue(wave_change.readable(bar_ends.read(hidden)))
        self.assertEqual(bar_ends.read(hidden, arena=True), enemy.hp_stack(hidden))
        self.assertEqual(rules.bars(hidden, arena=True), rules.bars(hidden, True))
        self.assertEqual((rules.hp_text(rules.bars(hidden)), rules.hp_text(rules.bars(hidden, True))), ('80%', enemy.text_of(enemy.hp_stack(hidden))))


def read_once(case):
    """In the test CASE each frame object is read once (the bars and the picture grid of a frame take 50 ms): for a test that compares many pairs of a few frames. Nobody changes a reading, so it is not copied. Returns
    the readings: a test that lets its frames go empties them."""
    known = {}

    def once(name, real):
        return lambda frame, *a: known[(name, id(frame), *a)] if (name, id(frame), *a) in known else known.setdefault((name, id(frame), *a), real(frame, *a))
    for module, name in ((wave_change, 'fingerprint'), (bar_ends, 'seen')):
        case.enterContext(patch.object(module, name, once(name, getattr(module, name))))
    return known


def key(frame, glow=0):
    """FRAME of the free stage: its key at the place of the counts, as it is lit, and the sign on the key, which glows (GLOW: how bright it is)."""
    x0, y0, x1, y1 = screen.PREVIEW_AT
    out = frame.copy()
    out[100:135, 0:150] = 45
    out[y0:y1, x0:x1] = cv2.imread(str(screen.PREVIEW_KEY))
    cv2.circle(out, (30, 122), 9, (glow,) * 3, -1)
    return out


class Judge(unittest.TestCase):
    """Review 130 round 1 (High): the rule of the tools on the HP bars of the service is the whole answer. The skill icon decides nothing, and the digits of the two counts say one thing only: if a count stepped
    (issue #90)."""

    def judge(self, before, after, **kw):
        return wave_look.judge_frames(before, after, **kw)

    def said(self, verdict):
        return verdict.changed, verdict.code, verdict.sub_wave, verdict.note, wave_look.is_same(verdict)

    def read_once(self):
        read_once(self)

    def between(self, percent, **look):
        """The picture moved by a share between the two limits: 3 of the 14 rows of the enemy picture."""
        out = shot(percent, **look)
        out[150:212] = 230
        return out

    def test_another_enemy_with_the_same_counts(self):
        """The High row. Two captures without a move: the same bar place, a full bar before and after, another enemy picture, and the same digits in both counts. Round 1 said `the same wave`. The note says that it was
        this pair (issue #113)."""
        one, two = shot(100, count=COUNT), shot(100, count=COUNT, art=200)
        for moved in (False, True):
            self.assertEqual(self.said(self.judge(one, two, moved=moved)), ('yes', 'picture', 'same' if not moved else 'unknown', 'coins_yes', False), moved)
        for other in (dict(count=(1, 375)), dict()):   # the two controls of the review: the counts of the next wave, and no counts
            self.assertEqual(self.said(self.judge(one, shot(100, art=200, **other), moved=False))[::4] + (self.judge(one, shot(100, art=200, **other)).note,), ('yes', False, ''), other)

    def test_the_digits_say_if_a_count_stepped(self):
        """Issue #90: the rule compares the scene behind the numbers. Clouds, rays or books move there while each digit stays the same (class Recorded), and the answer was `the chest or coin counter stepped`. With the same
        bars and the same picture such a pair is the same enemy now. Every neighbour stops as before."""
        still, moved = dict(count=COUNT), dict(count=COUNT, sky=230)
        for before, after, move in ((80, 60, True), (80, 80, True), (80, 80, False), (100, 100, False), (100, 80, True)):
            one, two = shot(before, **still), shot(after, **moved)
            self.assertEqual(wave_change.judge_frames(one, two, moved=move).code, 'counter')   # the tools: as before
            for near in (False, True):
                verdict = self.judge(one, two, moved=move, near=near)
                self.assertEqual((verdict.changed, verdict.sub_wave, verdict.note, wave_look.is_same(verdict)), ('no', 'same', '', True), (before, after, move, near))
        for name, before, after, look, move in (
                ('a digit is another one', 100, 100, dict(count=(1, 251), sky=230), False), ('the chests', 100, 100, dict(count=(2, 250), sky=230), False), ('one digit more', 80, 60, dict(count=(1, 2500), sky=230), True),
                ('a full bar before and after a move', 100, 100, moved, True), ('a bar that is full again', 60, 100, moved, True), ('a bar that rose', 60, 80, moved, False), ('an empty bar', 60, 0, moved, True),
                ('another picture', 100, 100, dict(moved, art=200), False), ('another picture, a damaged bar', 80, 60, dict(moved, art=200), True)):
            self.assertFalse(wave_look.is_same(self.judge(shot(before, **still), shot(after, **look), moved=move)), name)
        for name, one, two in (('the picture moved', shot(100, **still), self.between(100, **moved)), ('no bar', shot(100, **still), drag.raw_frame(base.frame(bars=None, **moved)))):
            self.assertFalse(wave_look.is_same(self.judge(one, two, moved=False)), name)
        beside = shot(100, **moved)
        beside[424:458, 200:456] = 45
        self.assertFalse(wave_look.is_same(self.judge(shot(100, **still), beside, moved=False)), 'a shorter bar')

    def test_a_count_that_stepped_a_little(self):
        """gods-night/b p1: the next wave has the same two enemies with full bars at the same places, and only the count tells the two apart (0, then 250). A digit moves so few pixels that the rule does not always see it:
        15 recorded captures of a new enemy. The digits say it."""
        one = shot(100, count=COUNT)
        for count in ((1, 251), (1, 260), (1, 258)):
            two = shot(100, count=count)
            self.assertEqual((wave_change.judge_frames(one, two, moved=False).changed, counter.same(one, two)), ('no', False), count)
            for near in (False, True):
                verdict = self.judge(one, two, moved=False, near=near)
                self.assertEqual((verdict.changed, verdict.code, verdict.digits, verdict.held, wave_look.is_same(verdict)), ('unsure', 'counter', False, False, False), count)
                self.assertIsNone(wave_look.again(rules.stack(rules.bars(one)), rules.stack(rules.bars(two)), verdict))   # final: nothing to look at again

    def test_a_count_that_nobody_can_read(self):
        """The scene moved, and one of the numbers is covered: nobody can say that no enemy died."""
        one, two = shot(100, count=COUNT), shot(100, count=COUNT, sky=230)
        two[104:130, 36:60] = 240   # a white thing in front of the chests
        for before, after in ((one, two), (two, one)):
            verdict = self.judge(before, after, moved=False)
            self.assertEqual((verdict.changed, verdict.code, verdict.digits, wave_look.is_same(verdict)), ('unsure', 'counter', None, False))

    def test_the_free_stage_has_no_counts(self):
        """The sign on the key of the free stage glows at the place of the counts: 22 of the 616 recorded pairs of review 133. With the lit key on BOTH frames there is no count that can step. A dim key (a dialog, a banner of a
        wave) or a frame without it is another screen."""
        for before, after, move in ((100, 100, False), (80, 60, True)):
            one, two = key(shot(before)), key(shot(after), 255)
            self.assertEqual((screen.preview_key(one), screen.preview_key(two), counter.same(one, two), wave_change.judge_frames(one, two, moved=move).code), ('lit', 'lit', None, 'counter'))
            for near in (False, True):
                self.assertTrue(wave_look.is_same(self.judge(one, two, moved=move, near=near)), (before, after, near))
            self.assertFalse(wave_look.is_same(self.judge(one, key(shot(after, art=200), 255), moved=move)))   # another enemy
        one, dim = key(shot(100)), key(shot(100), 255)
        x0, y0, x1, y1 = screen.PREVIEW_AT
        dim[y0:y1, x0:x1] = dim[y0:y1, x0:x1] // 2
        self.assertEqual(screen.preview_key(dim), 'dim')
        for two in (dim, shot(100, sky=230, count=COUNT)):
            for before, after in ((one, two), (two, one)):
                verdict = self.judge(before, after, moved=False)
                self.assertEqual((verdict.changed, verdict.code, wave_look.is_same(verdict)), ('unsure', 'counter', False))
        self.assertFalse(wave_look.is_same(self.judge(key(shot(100, arena=True)), key(shot(100, arena=True), 255), arena=True, moved=False)))   # the arena has the answer of the tools

    def test_no_second_reading_turns_unsure_into_same(self):
        """Every pair with another picture on which round 1 let a count decide, with and without a move: the answer is the one of the rule, and the count is only a note."""
        self.read_once()
        for before, after, code, note in (
                (shot(80, count=COUNT), shot(60, count=COUNT, art=200), 'picture', 'coins'),            # a damaged bar that fell, a wholly other picture
                (shot(80, count=COUNT), shot(80, count=COUNT, art=200), 'picture', 'coins'),            # the same damaged bar (the row `not rated` of the review)
                (shot(80, count=COUNT), self.between(60, count=COUNT), 'between', 'coins'),
                (shot(100, count=COUNT), self.between(100, count=COUNT), 'between', 'coins')):          # full and full: `same` for the bars without a move only
            for moved in (True, False):
                verdict = self.judge(before, after, moved=moved)
                full = moved and enemy.hp_stack(before)[0][2] == 100
                self.assertEqual(self.said(verdict), ('unsure', code, 'unknown' if full else 'same', '' if full else note, False), (code, moved))
                tools = wave_change.judge_frames(before, after, moved=moved)   # every bar of these frames is readable for the tools: one answer
                self.assertEqual((verdict.changed, verdict.code, verdict.reason, verdict.sub_wave, verdict.bar_changed), (tools.changed, tools.code, tools.reason, tools.sub_wave, tools.bar_changed))

    def test_a_note_needs_the_same_digits_and_the_same_bars(self):
        one = shot(80, count=COUNT)
        for after in (shot(60, count=(1, 375), art=200), shot(60, count=(1, 251), art=200), shot(60, count=(2, 250), sky=230), shot(60, art=200),   # a real step of a count; no counts
                      shot(90, count=COUNT, sky=230), drag.raw_frame(base.frame(bars=None, count=COUNT))):          # a bar that rose, that is hidden
            verdict = self.judge(one, after)
            self.assertEqual((verdict.note, wave_look.is_same(verdict)), ('', False))
        verdict = self.judge(one, shot(100, count=COUNT, art=200))   # a bar that is full again behind another picture: another enemy for the rule (issue #113)
        self.assertEqual(self.said(verdict), ('yes', 'picture', 'ended', 'coins_yes', False))
        verdict = self.judge(base.scene(shot(80), 45), base.scene(shot(60), 230))   # a practice stage: no number is there
        self.assertEqual(self.said(verdict), ('unsure', 'counter', 'same', '', False))
        same = self.judge(one, shot(60, count=COUNT))
        self.assertEqual(self.said(same), ('no', 'same', 'same', '', True))   # the rule itself says it: nothing to note

    def test_the_note_is_no_answer(self):
        """is_same reads the answer of the rule. A verdict that carries a note, whatever it is, is the same wave only when the rule says so."""
        refused = self.judge(shot(80, count=COUNT), shot(60, count=COUNT, art=200))
        self.assertEqual((refused.note, wave_look.is_same(refused)), ('coins', False))
        for note in ('coins', 'coins_yes', 'icon', ''):
            refused.note = note
            self.assertFalse(wave_look.is_same(refused), note)
        source = Path(wave_look.__file__).read_text(encoding='utf-8')
        body = source[source.index('def is_same('):source.index('def again(')]
        self.assertNotIn('note', body.split('"""')[2])
        self.assertNotIn('digits', body.split('"""')[2])
        self.assertNotIn('icon_of', source)   # the service reads no skill icon for the wave answer

    def test_a_bar_behind_a_ring_is_judged_as_any_other(self):
        for before, after, same, sub in ((80, 60, True, 'same'), (80, 80, True, 'same'), (60, 100, False, 'ended'), (100, 100, False, 'unknown'), (60, 75, False, 'unknown'), (60, 0, False, 'ended')):
            verdict = self.judge(veil(shot(before)), veil(shot(after)))
            self.assertEqual((wave_look.is_same(verdict), verdict.sub_wave), (same, sub), (before, after))
        verdict = self.judge(veil(shot(100)), veil(shot(100, art=200)))   # another enemy behind the same ring
        self.assertEqual((verdict.changed, wave_look.is_same(verdict)), ('yes', False))
        for before, after in ((80, 60), (80, 80), (100, 100)):   # the bars of the service give the rule its bars, not its picture: behind a ring too, another picture is never the same wave
            for count in (None, COUNT):
                one, two = veil(shot(before, count=count)), veil(shot(after, count=count, art=200))
                self.assertEqual([wave_look.is_same(self.judge(one, two, moved=moved)) for moved in (True, False)], [False, False], (before, after, count))
        one, two = (veil(shot(p, arena=True)) for p in (80, 60))
        self.assertFalse(wave_look.is_same(self.judge(one, two, arena=True)))   # the arena: the tools cannot read it, so nobody says `same`

    def test_a_yes_of_the_tools_stays(self):
        """A bar that only the service calls unreadable (the third one) must not turn `another wave` into `unsure`."""
        one, three = shot(100), base.three_bars(art=200)
        self.assertEqual(wave_change.judge_frames(one, three).changed, 'yes')
        verdict = self.judge(one, three)
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.note, wave_look.is_same(verdict)), ('yes', 'unknown', '', False))
        self.assertIsNone(wave_look.again(*(rules.stack(rules.bars(f)) for f in (one, three)), verdict))
        verdict = self.judge(base.three_bars(), base.three_bars(), moved=False)   # the same picture: the tools say `same`, the service cannot see the active bar
        self.assertEqual((verdict.changed, verdict.sub_wave, wave_look.is_same(verdict)), ('no', 'unknown', False))

    def test_a_skill_icon_decides_nothing(self):
        """Round 1 took a known and equal skill icon as a second witness for a picture between the two limits (the arena, two captures without a move), and two known and different icons against the
        count. The service reads no icon here any more: the answer is the one of the rule, whatever the icons are."""
        stage = shot(80, count=COUNT), shot(60, count=COUNT, art=200)
        arena = shot(100, arena=True), self.between(100, arena=True)
        self.read_once()
        with patch.object(wave_change, 'icon_of', side_effect=AssertionError('no icon is read for the wave answer')):
            for pair, kw in ((stage, {}), (stage, dict(moved=False)), (arena, dict(arena=True, moved=False)), (arena, dict(arena=True))):
                verdict = self.judge(*pair, **kw)
                tools = wave_change.judge_frames(*pair, **kw)
                self.assertEqual((verdict.changed, verdict.code, wave_look.is_same(verdict)), (tools.changed, tools.code, False), kw)
        with patch.object(wave_change, 'icon_of', return_value='shock'):   # the pair that the icon opened in round 1: the bars the same, the share between the limits, the icon known and equal
            verdict = self.judge(*arena, arena=True, moved=False)
            self.assertEqual((verdict.changed, verdict.code, verdict.sub_wave, wave_look.is_same(verdict)), ('unsure', 'between', 'same', False))

    def test_the_arena_has_the_answer_of_the_tools(self):
        """In the arena the service has the bars of the tools, so its answer is theirs for every pair of frames. An arena frame has no note: its numbers are no counts."""
        looks = [shot(100, arena=True), shot(80, arena=True), shot(60, arena=True), self.between(100, arena=True), self.between(60, arena=True), shot(100, arena=True, art=200), shot(60, arena=True, art=200),
                 veil(shot(80, arena=True)), shot(60, arena=True, count=COUNT, art=200), shot(80, arena=True, count=COUNT)]
        self.read_once()
        for before in looks[:3] + looks[-1:]:
            for after in looks:
                for moved in (True, False):
                    verdict, tools = self.judge(before, after, arena=True, moved=moved), wave_change.judge_frames(before, after, arena=True, moved=moved)
                    self.assertEqual((verdict.changed, verdict.code, verdict.sub_wave, verdict.bar_changed, verdict.note), (tools.changed, tools.code, tools.sub_wave, tools.bar_changed, ''))
                    self.assertEqual(wave_look.is_same(verdict), tools.changed == 'no' and not tools.bar_changed and tools.sub_wave == 'same')

    def test_same_only_where_the_rule_on_the_bars_of_the_service_says_so(self):
        """The property behind the fix, on frames of every kind that the fixtures can make (a ring, counts, a moving picture, another picture, the scene behind the counts): `the same wave` is exactly
        the `no` of wave_change.judge on the fingerprints of the service, with its HP-bar answer `same` and no next bar. The digits say if a count stepped (issue #90): the same digits, no step; another one, never `same`."""
        ring = lambda percent, **look: veil(shot(percent, **look))   # noqa: E731
        afters = [f(percent, **look) for percent in (100, 80, 60) for look in (dict(count=COUNT), dict(count=COUNT, art=200), dict(count=COUNT, sky=230), dict()) for f in (shot, ring)]
        afters += [self.between(80, count=COUNT), self.between(100, count=COUNT), base.three_bars(count=COUNT)] + [shot(percent, count=(1, 251), sky=sky) for percent in (100, 80, 60) for sky in (45, 230)]
        seen = set()
        self.read_once()
        for before in (shot(100, count=COUNT), shot(80, count=COUNT), ring(100, count=COUNT), ring(80, count=COUNT), shot(80)):
            for after in afters:
                for moved in (True, False):
                    verdict, digits = self.judge(before, after, moved=moved), counter.same(before, after)
                    old, now = (wave_look._fingerprints(frame, False)[1] for frame in (before, after))
                    rule = wave_change.judge(old, dict(now, counter=old['counter']) if digits else now, moved=moved)
                    self.assertEqual(wave_look.is_same(verdict), rule.changed == 'no' and rule.sub_wave == 'same' and not rule.bar_changed and digits is not False)
                    if wave_look.is_same(verdict):
                        self.assertLessEqual(verdict.share, enemy.SAME_SHARE)   # never with a picture that moved
                        self.assertEqual((verdict.code, verdict.note), ('same', ''))
                    seen.add((verdict.changed, verdict.code, wave_look.is_same(verdict)))
        self.assertTrue({('no', 'same', True), ('no', 'same', False), ('yes', 'picture', False), ('unsure', 'picture', False), ('unsure', 'counter', False), ('unsure', 'between', False)} <= seen, seen)


class Again(unittest.TestCase):
    def ask(self, before, after, **kw):
        bars = [rules.stack(rules.bars(f)) for f in (before, after)]
        return wave_look.again(*bars, wave_look.judge_frames(before, after, **kw))

    def bars(self, *found, share=0.0, moved=True):
        """`again` for made-up bars [(x0, x1, percent)] before and after."""
        before, after = ([(x0, x1, lower, None) for x0, x1, lower in side] for side in found)
        grid = lambda value: np.full((14, 27, 3), value).tolist()   # noqa: E731
        fp = lambda side, value: dict(bars=[[x0, x1, 0 if lower == '?' else lower] for x0, x1, lower, _ in side], stack=[[lower, upper] for _, _, lower, upper in side], art=grid(value), counter=[[0]])   # noqa: E731
        verdict = wave_change.judge(fp(before, 0), fp(after, 200 if share else 0), moved=moved)
        return wave_look.again(before, after, verdict)

    def test_what_another_capture_can_clear(self):
        hidden = drag.raw_frame(base.frame(bars=None))
        self.assertEqual(self.ask(shot(80), hidden), 'bar_hidden')
        self.assertEqual(self.ask(shot(80), shot(60, art=200)), 'picture_moves')
        one, two = (100, 440, 80), (30, 90, 60)
        for after in ([(100, 440, '?')], [(100, 300, '?')], [(100, 300, 100)], [(250, 440, 100)]):   # a `?`, a piece at the left, a piece that looks like a whole bar at either end
            self.assertEqual(self.bars([one], after), 'bar_hidden', after)
        self.assertEqual(self.bars([two, one], [one]), 'bar_hidden')   # one enemy less: killed, or behind a heart

    def test_what_no_capture_can_clear(self):
        hidden = drag.raw_frame(base.frame(bars=None))
        for before, after in ((hidden, shot(60)), (hidden, hidden), (shot(80), shot(60)), (shot(100), shot(100)), (shot(60), shot(100)), (shot(60), shot(75)), (shot(80, count=COUNT), shot(60, count=(1, 375), sky=230))):
            self.assertIsNone(self.ask(before, after))
        one = (100, 440, 80)
        for after in ([(60, 400, 100)], [(100, 440, 80), (30, 90, 60)], [(20, 60, 100)], [(100, 440, 0)]):   # another place, one enemy more, an empty bar
            self.assertIsNone(self.bars([one], after), after)
        self.assertIsNone(self.bars([one], [(100, 440, 100)], share=1.0))   # another enemy with a full bar: `changed`
        self.assertIsNone(self.ask(shot(100), shot(100, art=200), moved=False))   # the same between two captures without a move

    def test_every_wish_has_a_bound(self):
        for code, (wait, most, _) in wave_look.AGAIN.items():
            self.assertTrue(200 <= wait <= 5000, code)
            self.assertTrue(most is None if code in ('board_moves', 'too_old') else 1 <= most <= 5, code)   # these two: 30 s after the move, and the live frames of one plan


class Another(unittest.TestCase):
    """Work order 162 round 2: `another_enemy`, for the one question of auto-wave with Enemy read OFF. On the recorded planning frames of stages, each one with the next one: True on 198 of 206 changes and on 0 of
    319 pairs of one wave; the `yes` of the rule alone on 197 and on 21."""
    ZERO = (0, 0)

    def pair(self, **look):
        """Two enemies with a full bar each."""
        return drag.raw_frame(base.frame(bars='alone_pair', **look)).copy()

    def one_left(self, percent=100, **look):
        """The same wave after the right one died."""
        out = self.pair(**look)
        out[424:458, 270:456] = 45
        if percent < 100:
            out[447:451, 166 + round(85 * percent / 100):251] = (12, 13, 12)
        return out

    def test_the_table(self):
        boss = dict(art=200)

        def moved(percent, rows):
            """The same enemy with something in front of him: ROWS of the 14 rows of his picture are other ones (3: a share of 0.21, 5: 0.36)."""
            out = shot(percent)
            out[150:150 + 21 * rows] = 230
            return out
        for name, before, after, answer in (
                ('the same enemy with less HP', shot(80), shot(60), False), ('the same with counts', shot(80, count=COUNT), shot(60, count=COUNT), False),
                ('another picture with a full bar, and no counts', shot(80), shot(100, **boss), True), ('two battles of one wave', shot(80, count=self.ZERO), shot(100, count=self.ZERO, **boss), True),
                ('the next bar of a boss: another picture at his place, and nobody died', shot(20, count=COUNT), shot(100, count=COUNT, **boss), False),
                ('the same number of coins in another battle: other places and another picture', self.pair(count=COUNT), shot(100, count=COUNT, **boss), True),
                ('an enemy that looks the same, and one died since', shot(80, count=COUNT), shot(100, count=(1, 375)), True), ('the same enemy at the start of another battle', shot(80, count=COUNT), shot(100, count=self.ZERO), True),
                ('another enemy that was hit already, and one died since', shot(80, count=COUNT), shot(70, count=(1, 375), **boss), True),
                ('the same without counts: his picture is another one, so the bar needs not be full', shot(80), shot(70, **boss), True), ('and in two battles of one wave', shot(80, count=self.ZERO), shot(70, count=self.ZERO, **boss), True),
                ('a third of the picture moved, and the bar is not full: an effect, or another enemy', shot(80), moved(70, 5), None), ('the same with a full bar', shot(80), moved(100, 5), True), ('a picture between the limits', shot(100), moved(100, 3), None),
                ('the next stage of the same chapter: small enemies at other places, the same scene, 0 coins', self.pair(count=self.ZERO), shot(100, count=self.ZERO), True), ('the same without counts', shot(100), self.pair(), True),
                ('one of two enemies died', self.pair(count=COUNT), self.one_left(count=(1, 375)), None), ('and the other one is hit', self.pair(count=COUNT), self.one_left(40, count=(1, 375)), False)):
            with self.subTest(name):
                said, why = wave_look.another_enemy(before, after)
                self.assertIs(said, answer, why)
                self.assertTrue(why)

    def test_a_sign_in_front_of_one_end_of_the_bar(self):
        """2026-12-25, 23:27 (the practice stage, no counts): 228 to 313, then 234 to 313, with the same picture. The place alone is `another line-up` for the rule, four times in one battle."""
        one, two = shot(100), shot(100)
        with patch.object(bar_ends, 'seen', lambda frame, arena=False: [self.full(228 if frame is one else 234, 313)]):
            self.assertEqual(wave_look.judge_frames(one, two, moved=False).changed, 'yes')
            self.assertIsNone(wave_look.another_enemy(one, two)[0])
            two = shot(100, art=200)
            self.assertIs(wave_look.another_enemy(one, two)[0], True)

    @staticmethod
    def full(x0, x1):
        """One full bar of bar_ends.seen."""
        return x0, x1, 100, None, (x1 - x0, x1 - x0)

    def test_full_bars_at_other_places(self):
        """Review 159 round 2, R2-L1: the next stage of the same chapter has the same scene and 0 coins again, and small enemies. Only their bars say it, and a sign moves one end of one bar."""
        one, two = shot(100, count=self.ZERO), shot(100, count=self.ZERO)
        for name, before, after, answer in (
                ('one enemy at another place', [(228, 313)], [(140, 225)], True), ('a wider bar at his place', [(228, 313)], [(200, 340)], True), ('one enemy between the places of two', [(100, 185), (300, 385)], [(200, 285)], True),
                ('two enemies, each with one end elsewhere', [(100, 185), (300, 385)], [(100, 200), (300, 400)], True), ('three enemies in the place of two', [(100, 185), (300, 385)], [(60, 140), (190, 270), (330, 440)], True),
                ('a bar that an effect had hidden as a whole is back (recorded: gods-night/b m398)', [(289, 456)], [(53, 251), (289, 456)], None), ('the same with two others (stone-run/r5a w3)', [(219, 336), (374, 456)], [(64, 181), (219, 336), (374, 456)], None),
                ('a sign in front of the left end', [(228, 313)], [(234, 313)], None), ('a sign in front of the right end', [(228, 313)], [(228, 307)], None), ('a sign in front of one of two', [(100, 185), (300, 385)], [(100, 185), (306, 385)], None),
                ('the same places', [(228, 313)], [(230, 311)], False), ('one of two died', [(100, 185), (300, 385)], [(300, 385)], None)):
            with self.subTest(name), patch.object(bar_ends, 'seen', lambda frame, arena=False: [self.full(*bar) for bar in (before if frame is one else after)]):   # noqa: B023  (called inside)
                self.assertIs(wave_look.another_enemy(one, two)[0], answer)

    def test_nothing_else_reads_it(self):
        """It is a question to the user. No plan, no GO and no judgement asks it: the one caller is core.Bridge._other_enemy (two calls: work order 172, one line for each other enemy)."""
        found = [(p.name, line.strip()) for p in sorted(HERE.glob('*.py')) if not p.name.startswith('test_') for line in p.read_text(encoding='utf-8').splitlines() if 'another_enemy(' in line]
        self.assertEqual([name for name, _ in found], ['core.py', 'core.py', 'wave_look.py'], found)
        self.assertEqual([p.name for p in sorted(HERE.glob('*.py')) if not p.name.startswith('test_') and 'counter.collected(' in p.read_text(encoding='utf-8')], ['twos.py', 'wave_look.py'])   # (work order 171: the sign for another battle, also only a question)


@unittest.skipUnless(all((SHOTS / folder).is_dir() for folder in SCENES), 'the recordings of the main folder are not on this machine')
class Recorded(unittest.TestCase):
    def test_what_moves_behind_the_counts(self):
        """Issue #90, on the recorded captures of golden/count-scenes.json. One enemy with something that moves behind the counts goes on. The next enemy stops, also the one that looks as the enemy before him."""
        known = read_once(self)
        for folder, pairs in SCENES.items():
            captures = auto_stops.Captures(replay_session.resolve(folder))
            for one, two, move in [(*pair[:2], pair[2] if len(pair) > 2 else None) for kind in ('same', 'another') for pair in pairs.get(kind, ())]:
                with self.subTest(f'{folder}: {one}, {two}'):
                    before, after = captures.frame(one), captures.frame(two)
                    for moved, near in itertools.product((True, False) if move is None else (move,), (True, False)):
                        verdict = wave_look.judge_frames(before, after, moved=moved, near=near)
                        self.assertIs(wave_look.is_same(verdict), move is not None, verdict)
                    if move is not None:   # the rule by itself
                        self.assertEqual(wave_change.judge(*(wave_look._fingerprints(frame, False)[1] for frame in (before, after)), moved=move).code, 'counter')
                known.clear()
                captures.kept.clear()


class Moves(unittest.TestCase):
    def test_the_list_of_the_recorded_moves(self):
        """golden/auto-moves.json: names of files and what happened, nothing else."""
        data = json.loads((HERE / 'golden' / 'auto-moves.json').read_text(encoding='utf-8'))
        rows = [row for rows in data['moves'].values() for row in rows]
        self.assertGreater(len(rows), 600)
        self.assertEqual({row[-1] for row in rows}, {'same', 'ended', 'changed'})
        for name, ref, gate, after, next_ref, next_gate, _ in rows:
            self.assertRegex(name + ref + next_ref, r'\A[\w.#+-]+\Z')
            self.assertRegex(gate + 'x' + next_gate, r'\A\d{19}x(\d{19})?\Z')
            self.assertIn(after, ('', 'p', 's', 'a', 'ps', 'pa'))


if __name__ == '__main__':
    unittest.main()
