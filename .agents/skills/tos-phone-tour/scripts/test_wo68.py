"""Work order 68: turn.py plays whole arena battles. The five false stops of REPLAY-FINDINGS C1 to C5 are gone, from the saved frames, and the
true stops stay (a real dialog, a real defender change, a real HP below the stop level, a real special cell).
No device, no input. Saved frames: TOS_SHOTS=<main folder>/phone/screenshots in a builder worktree (a test is skipped when its frame is absent).
The OCR output is replayed from fixtures/ocr-cache.json (regenerate with `python ocr_cache.py --regenerate`)."""
import atexit
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

import drag
import ocr_cache
import turn

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')
ARENA1, ARENA2 = SHOTS/'arena-1209', SHOTS/'arena-t1'

# The answer store of the user must not decide a test (the tests of test_turn.py do the same).
_ISOLATED = tempfile.mkdtemp(prefix='wo68-no-review-')
atexit.register(shutil.rmtree, _ISOLATED, True)
os.environ['TOS_REVIEW'] = str(Path(_ISOLATED)/'review')
import known_states
import review_queue
known_states.REVIEW = review_queue.REVIEW = Path(_ISOLATED)/'review'

ocr_cache.install()
_reader = None


def reader():
    global _reader
    if _reader is None:
        import screen
        _reader = screen.engine()
    return _reader


def raw(path):
    if not path.is_file():
        raise unittest.SkipTest(f'saved frame not available: {path.name}')
    return path.read_bytes()


def frame(path):
    return drag.raw_frame(raw(path))


def gate(name):
    """The frame inside the drag (before the touch) and the last frame after it, of arena-1209 (`drag-gate-ID`)."""
    return ARENA1/f'drag-gate-{name}.raw', ARENA1/f'drag-gate-{name}.post.raw'


def plan_of(wave, waves=5):
    return SimpleNamespace(stage=dict(kind='arena', waves=list(range(1, waves + 1))), wave=wave, min_hp_percent=50, stop_cd=None)


class ArenaCase(unittest.TestCase):
    def setUp(self):
        turn.ARENA = True
        self.addCleanup(setattr, turn, 'ARENA', False)


# ---- C1: the HP strip --------------------------------------------------------------------------------------------------------------
class HpStrip(ArenaCase):
    def strips(self, a, b):
        return frame(ARENA1/a)[596:620], frame(b if isinstance(b, Path) else ARENA1/b)[596:620]

    def test_blinking_arrows_and_the_shimmer_of_the_strip_are_no_change(self):
        for ref, live in (('t6.ref.raw', gate('1796815327703582700')[0]), ('c5a.ref.raw', gate('1796830753979177800')[0]),
                          ('y3.ref.raw', 'y5.ref.raw')):   # y3 and y5: the icon and the end cap shimmer, 47 pixels of at most 12
            before, after = self.strips(ref, live)
            turn.arena_same_hp(before, after, (232750, 232750), (232750, 232750))   # no Stop
            turn.arena_same_hp(before, after, None, None)                            # the pre-touch check has no reading and passes too

    def test_same_scene_in_the_arena_takes_the_blinking_arrows(self):
        """The whole scene check (header, bottom, enemy and party panels) of the planning frame and the gate frame of t6."""
        a, b = frame(ARENA1/'t6.ref.raw'), frame(gate('1796815327703582700')[0])
        turn.same_scene(a, b)

    def test_a_real_hp_change_is_explained_by_the_reading(self):
        before, after = self.strips('y5.ref.raw', 'y6.ref.raw')   # 232750/232750 -> 229271/232750
        turn.arena_same_hp(before, after, (232750, 232750), (229271, 232750))
        # no reading, a wrong or a swapped reading: the pixels are not explained
        for old, new in ((None, None), ((232750, 232750), (232750, 232750)), ((232750, 232750), (100000, 232750)),
                         ((232750, 232750), (229271, 100000))):
            with self.assertRaises(turn.Stop, msg=(old, new)) as raised:
                turn.arena_same_hp(before, after, old, new)
            self.assertIn(str(raised.exception), ('hp_hud_changed', 'hp_reading_changed_without_pixels'))

    def test_a_large_drop_is_explained_and_the_floor_of_the_plan_stops_it(self):
        base = frame(ARENA1/'y5.ref.raw')[596:620]
        low = base.copy()
        end = turn.HP_BAR[0] + int((turn.HP_BAR[1] + 1 - turn.HP_BAR[0]) * 0.40)
        low[1:21, end:turn.HP_BAR[1] + 1] = (8, 8, 10)           # the empty part of the bar
        reading = (93100, 232750)                                 # 40%
        turn.arena_same_hp(base, low, (232750, 232750), reading)   # explained: the bar ends where the reading says
        for wrong in ((200000, 232750), (232750, 232750)):         # the bar says 40%, the reading says something else
            with self.assertRaises(turn.Stop):
                turn.arena_same_hp(base, low, (232750, 232750), wrong)
        data = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=reading, enemy_cd=None, cd_complete=False)
        with self.assertRaises(turn.Stop) as raised:
            turn.hud_state(data, plan_of(1))
        self.assertEqual(str(raised.exception), 'low_team_hp')                   # 40% is below the plan's 50%
        self.assertEqual(turn.hud_state(dict(data, hp=(150000, 232750)), plan_of(1)), 'battle')   # 64%: above the level, goes on

    def test_a_changed_hud_is_still_a_stop(self):
        before, dimmed = self.strips('y5.ref.raw', gate('1796815327703582700')[1])   # t6 after the move: the VICTORY banner dims the whole screen
        for new in ((232750, 232750), (229271, 232750)):
            with self.assertRaises(turn.Stop):
                turn.arena_same_hp(before, dimmed, (232750, 232750), new)
        black = self.strips('y5.ref.raw', gate('1796815780640852100')[1])[1]            # the loading screen: nearly black
        with self.assertRaises(turn.Stop):
            turn.arena_same_hp(before, black, (232750, 232750), (232750, 232750))
        covered = before.copy()
        covered[3:20, 60:300] = 255                                              # something white over the left of the bar
        with self.assertRaises(turn.Stop):
            turn.arena_same_hp(before, covered, (232750, 232750), (232750, 232750))
        with self.assertRaises(turn.Stop):
            turn.arena_same_hp(before, covered, (232750, 232750), (229271, 232750))


# ---- C4: the identity of a defender ------------------------------------------------------------------------------------------------
class Defender(ArenaCase):
    @staticmethod
    def panel(path):
        return frame(path)[120:503]

    def unchanged(self, a, b):
        return turn.arena_panel_unchanged('enemy', self.panel(a), self.panel(b))

    def test_the_glowing_shards_of_arena_t1_q5_and_j5_are_the_same_defender(self):
        for name, gate_id in (('q5', '1796750798780939900'), ('j5', '1796762344473795400')):
            ref, gate_frame = ARENA2/f'{name}.ref.raw', ARENA2/f'drag-gate-{gate_id}.raw'
            self.assertFalse(turn.edge_miss(self.panel(ref), self.panel(gate_frame)) <= turn.ARENA_LIMITS['enemy'], 'the first rule refused this pair (C4)')
            self.assertTrue(self.unchanged(ref, gate_frame), name)

    def test_other_frames_of_the_same_defenders_still_pass(self):
        for a, b in ((ARENA1/'c4a.ref.raw', ARENA1/'c4b.ref.raw'), (ARENA1/'t4.ref.raw', ARENA1/'t5.ref.raw'),
                     (ARENA2/'c1.ref.raw', ARENA2/'q4.ref.raw'), (ARENA2/'t5.ref.raw', ARENA2/'t6.ref.raw')):
            self.assertTrue(self.unchanged(a, b), (a.name, b.name))

    def test_two_different_defenders_are_a_change(self):
        """The 8 nearest pairs of different defenders in both arena sessions (whole edges 20 to 24% away) and 4 pairs against the shard
        defender (28% away). The glow reading must not accept any of them."""
        pairs = [(ARENA1/'fa4.ref.raw', ARENA2/'drag-gate-1796749715290796800.raw'), (ARENA1/'u3.ref.raw', ARENA1/'y8.ref.raw'),
                 (ARENA1/'drag-gate-1796817369028895100.raw', ARENA1/'u3.ref.raw'), (ARENA1/'r5.ref.raw', ARENA1/'z1d.ref.raw'),
                 (ARENA1/'drag-gate-1796816181588235600.raw', ARENA1/'q6.ref.raw'), (ARENA1/'drag-gate-1796829682025945300.raw', ARENA1/'r5.ref.raw'),
                 (ARENA1/'q6.ref.raw', ARENA1/'v3b.ref.raw'), (ARENA1/'drag-gate-1796816091615892200.raw', ARENA2/'bB.ref.raw'),
                 (ARENA1/'drag-gate-1796815094183112200.raw', ARENA2/'c3x.ref.raw'), (ARENA2/'q2.ref.raw', ARENA2/'q5.ref.raw'),
                 (ARENA2/'q4.ref.raw', ARENA2/'u1.ref.raw'), (ARENA2/'drag-gate-1796747327238374200.raw', ARENA2/'f1c.ref.raw')]
        for a, b in pairs:
            self.assertFalse(self.unchanged(a, b), (a.name, b.name))
            self.assertFalse(turn.arena_panel_unchanged('enemy', self.panel(b), self.panel(a)), (b.name, a.name))

    def test_a_white_picture_has_no_evidence_left_for_the_glow_reading(self):
        """The glow reading leaves bright areas out of the comparison. A panel that is mostly bright is never accepted by it."""
        white = np.full((383, 540, 3), 255, np.uint8)
        other = white.copy()
        cv2.rectangle(other, (100, 100), (400, 300), (0, 0, 0), 12)
        self.assertFalse(turn.enemy_unchanged_but_glow(white, other))
        real = self.panel(ARENA2/'q5.ref.raw')
        self.assertFalse(turn.enemy_unchanged_but_glow(real, np.clip(255 - real.astype(np.int16), 0, 255).astype(np.uint8)))   # inverted: another picture


class CdBadge(ArenaCase):
    def test_a_badge_that_ocr_misses_on_the_same_defender_is_no_change(self):
        """arena-t1 p2 and p4: the same defender, `CD 1` is read on p2 and not on p4, the badge is on both."""
        ref, live = frame(ARENA2/'p2.ref.raw'), frame(ARENA2/'p4.ref.raw')
        self.assertTrue(turn.arena_cd_unchanged([(106, 1)], [], ref, live))
        self.assertTrue(turn.arena_cd_unchanged([], [(106, 1)], ref, live))
        self.assertFalse(turn.arena_cd_unchanged([(106, 1)], []))                  # without the frames the rule is as before (review 63)
        self.assertTrue(turn.arena_cd_unchanged([(106, 1)], [(106, 1)], ref, live))
        self.assertTrue(turn.arena_cd_unchanged([(106, 1)], [(104, 2)], ref, live))    # the digit may change, the badge stays

    def test_a_badge_that_is_really_gone_or_new_is_a_change(self):
        ref = frame(ARENA2/'p2.ref.raw')
        for gone in (frame(gate('1796815780640852100')[1]), frame(gate('1796814966167964300')[1])):   # the loading screen, a banner
            self.assertFalse(turn.arena_cd_unchanged([(106, 1)], [], ref, gone))
        live = frame(ARENA2/'p4.ref.raw').copy()
        live[223:248, 60:150] = np.roll(live[223:248, 60:150], 40, axis=1)          # the badge moved somewhere else
        self.assertFalse(turn.arena_cd_unchanged([(106, 1)], [], ref, live))
        second = frame(ARENA2/'p4.ref.raw').copy()
        second[223:248, 274:326] = ref[223:248, 80:132]                                  # a second badge is drawn at x 300
        self.assertFalse(turn.arena_cd_unchanged([(106, 1)], [(106, 1), (300, 2)], ref, second))
        self.assertFalse(turn.arena_cd_unchanged([(106, 1)], [(200, 1)], ref, live))


class NextDefenderAfterTheBanner(ArenaCase):
    def test_a_defender_with_an_unreadable_bar_needs_the_banner_of_the_move_before(self):
        """arena-1209 y7 (a red, glowing bar: no bar is read) and y8 (the next defender, a full bar)."""
        old, new = frame(ARENA1/'y7.ref.raw'), frame(ARENA1/'y8.ref.raw')
        data = turn.scan(new, reader())
        a, hp = plan_of(4), (232750, 232750)
        self.assertIsNone(turn.arena_next_wave(a, old, new, data, hp))                       # no proof that the old defender is dead
        self.assertEqual(turn.arena_next_wave(a, old, new, data, hp, banner=True), 5)        # its banner was on screen after the move
        self.assertIsNone(turn.arena_next_wave(a, old, old, data, hp, banner=True))          # the same defender: the edge rule says same
        damaged = new.copy()
        damaged[447:451, 134 + int(272 * 0.6):406] = (8, 12, 14)                              # a bar that is readable and damaged
        self.assertIsNone(turn.arena_next_wave(a, old, damaged, data, hp, banner=True))
        self.assertIsNone(turn.arena_next_wave(plan_of(5), old, new, data, hp, banner=True))   # no next wave in the plan
        self.assertIsNone(turn.arena_next_wave(a, old, new, dict(data, dialog=['確定']), hp, banner=True))


# ---- C3: the end of the battle -------------------------------------------------------------------------------------------------------
class BattleEnd(ArenaCase):
    def scan(self, path):
        return turn.scan(frame(path), reader())

    def test_the_loading_screen_is_the_end_of_the_battle(self):
        loading = self.scan(gate('1796815780640852100')[1])   # arena-1209 u4: 正在結算戰利品...
        self.assertTrue(loading['settling'], loading)
        self.assertIsNone(loading['hp'])
        self.assertEqual(turn.hud_state(loading, plan_of(5)), 'ended')
        turn.ARENA = False
        with self.assertRaises(turn.Stop) as raised:             # outside the arena the stop is as before
            turn.hud_state(loading, plan_of(5))
        self.assertEqual(str(raised.exception), 'unknown_team_hp')

    def test_the_victory_banner_is_the_end_of_the_battle(self):
        victory = self.scan(gate('1796815327703582700')[1])   # t6
        self.assertTrue(victory['victory'])
        self.assertEqual(turn.hud_state(victory, plan_of(5)), 'ended')

    def test_a_battle_screen_and_a_dark_screen_without_the_words_are_not_the_end(self):
        settled = self.scan(ARENA1/'t3.ref.raw')
        self.assertFalse(settled['settling'])
        self.assertEqual(turn.hud_state(settled, plan_of(2)), 'battle')
        dark = turn.scan(np.zeros((1170, 540, 3), np.uint8), reader())
        self.assertFalse(dark['settling'])
        with self.assertRaises(turn.Stop):
            turn.hud_state(dark, plan_of(2))

    def test_drag_counts_the_loading_screen_as_evidence_that_the_move_was_played(self):
        before, after = raw(gate('1796815535875345800')[0]), raw(gate('1796815780640852100')[1])
        self.assertIn('正在結算戰利品', drag.end_reason(before, after, reader()))
        dimmed = raw(gate('1796815226600899900')[1])   # t5: a dimmed battle screen, the attack animation: no evidence
        self.assertIsNone(drag.end_reason(raw(gate('1796815226600899900')[0]), dimmed, reader()))

    def test_post_inspection_ends_the_run_without_a_stop(self):
        post = turn.PostSamples()
        post.add(raw(gate('1796815780640852100')[1]))
        with tempfile.TemporaryDirectory() as tmp:
            record = dict()
            state = post.inspect(reader(), plan_of(5), frame(ARENA1/'t6.ref.raw'), record, Path(tmp)/'post.png', [], (232750, 232750))
        self.assertEqual(state, 'ended')
        self.assertEqual(turn.end_evidence(True, state, post, None, 5, plan_of(5)), 'battle-ended screen after the release (loading screen or VICTORY banner)')


# ---- C2: the banner of the next defender ---------------------------------------------------------------------------------------------
class Banner(ArenaCase):
    def banner(self, gate_id, ref):
        f = frame(gate(gate_id)[1])
        return f, turn.scan(f, reader()), frame(ARENA1/ref)

    def test_the_banner_after_the_killing_move_is_a_wave_advance(self):
        for gate_id, ref, wave in (('1796814966167964300', 't2.ref.raw', 1), ('1796816537365777400', 'y1.ref.raw', 1),
                                   ('1796816754093257500', 'y3.ref.raw', 3)):
            f, data, ref_frame = self.banner(gate_id, ref)
            self.assertTrue(data['transition'], gate_id)
            with self.assertRaises(turn.Stop) as raised:
                turn.hud_state(data, plan_of(wave))
            self.assertEqual(str(raised.exception), 'wave_transition')       # what stopped the loop before
            self.assertTrue(turn.arena_banner(plan_of(wave), ref_frame, f, data, (232750, 232750)), gate_id)
            self.assertEqual(turn.arena_sample_state(plan_of(wave), ref_frame, f, data, (232750, 232750)), 'banner')
            self.assertTrue(data['new_wave'])

    def test_a_banner_that_is_not_the_next_defender_stops(self):
        f, data, ref = self.banner('1796814966167964300', 't2.ref.raw')
        a, hp = plan_of(1), (232750, 232750)
        self.assertFalse(turn.arena_banner(plan_of(5), ref, f, data, hp))                     # the last wave of the plan has no next one
        self.assertFalse(turn.arena_banner(a, ref, f, dict(data, wave_counters=[(4, 5)]), hp))  # a counter that says another wave
        self.assertFalse(turn.arena_banner(a, ref, f, dict(data, wave_counters=[(2, 7)]), hp))  # another total
        self.assertTrue(turn.arena_banner(a, ref, f, dict(data, wave_counters=[(2, 5)]), hp))   # the right counter
        self.assertTrue(turn.arena_banner(a, ref, f, dict(data, wave_counters=[None]), hp))      # one that still slides in
        self.assertFalse(turn.arena_banner(a, ref, f, data, (232750, 300000)))                # another HP maximum
        self.assertFalse(turn.arena_banner(a, ref, f, dict(data, dialog=['確定']), hp))
        self.assertFalse(turn.arena_banner(a, ref, f, dict(data, warnings=['x']), hp))
        self.assertFalse(turn.arena_banner(a, ref, f, dict(data, result=True), hp))
        header = f.copy()
        header[10:60] = 250
        self.assertFalse(turn.arena_banner(a, ref, header, data, hp))                          # another header
        party = f.copy()
        party[503:596] = np.roll(f[503:596], 45, axis=1)   # the portraits stand somewhere else
        self.assertFalse(turn.arena_banner(a, ref, party, data, hp))                           # another team
        low = dict(data, hp=(60000, 232750))
        with self.assertRaises(turn.Stop):
            turn.arena_banner(a, ref, f, low, hp)                                                # a low HP still stops (hud_state)
        with self.assertRaises(turn.Stop) as raised:
            turn.arena_sample_state(a, ref, party, data, hp)                                       # and with another team the banner is a stop
        self.assertEqual(str(raised.exception), 'wave_transition')

    def test_the_planning_frame_waits_until_the_banner_has_left(self):
        banner, settled = frame(gate('1796814966167964300')[1]), frame(ARENA1/'t3.ref.raw')
        shown = [banner, banner, settled]
        calls = []

        def capture(adb, deadline=None):
            calls.append('capture')
            return cv2.cvtColor(shown.pop(0), cv2.COLOR_BGR2RGB).tobytes()

        first = turn.scan(banner, reader())
        with tempfile.TemporaryDirectory() as tmp, patch.object(drag, 'capture_raw', capture), patch.object(drag, 'capture_ready'), \
                patch.object(turn.time, 'sleep'):
            path = Path(tmp)/'settled.png'
            got, data, _ = turn.wait_for_defender(None, banner, first, reader(), path, 0.0)
            self.assertTrue(path.is_file())
        self.assertEqual(len(calls), 3)
        self.assertFalse(data['transition'])
        self.assertTrue(np.array_equal(got, settled))
        # a banner that never leaves: the last frame comes back and the checks stop as before
        shown[:] = [banner] * turn.SETTLE_TRIES
        with tempfile.TemporaryDirectory() as tmp, patch.object(drag, 'capture_raw', capture), patch.object(drag, 'capture_ready'), \
                patch.object(turn.time, 'sleep'):
            _, data, _ = turn.wait_for_defender(None, banner, first, reader(), Path(tmp)/'never.png', 0.0)
        self.assertTrue(data['transition'])


# ---- C5: frames that are not settled, and a new board that is judged on its own planning frame -----------------------------------------
class Unsettled(ArenaCase):
    def test_the_attack_animation_is_not_judged(self):
        dimmed = frame(gate('1796815226600899900')[1])                   # t5: board V mean 75, the HP strip dimmed
        self.assertTrue(turn.arena_unsettled(dimmed))
        data = turn.scan(dimmed, reader())
        self.assertEqual(turn.arena_sample_state(plan_of(4), frame(ARENA1/'t5.ref.raw'), dimmed, data, (232750, 232750)), 'unsettled')
        combo = frame(gate('1796830753979177800')[1])                    # c5a: the combo counter hides the HP number
        data = turn.scan(combo, reader())
        self.assertEqual(turn.arena_sample_state(plan_of(5), frame(ARENA1/'c5a.ref.raw'), combo, data, (232750, 232750)), 'unsettled')
        for settled in (ARENA1/'t3.ref.raw', ARENA1/'t5.ref.raw', gate('1796815005983921800')[1]):
            self.assertFalse(turn.arena_unsettled(frame(settled)), settled.name)

    def test_a_dialog_or_a_low_hp_on_a_dimmed_frame_still_stops(self):
        dimmed = frame(gate('1796815226600899900')[1])
        data = turn.scan(dimmed, reader())
        ref = frame(ARENA1/'t5.ref.raw')
        with self.assertRaises(turn.Stop) as raised:
            turn.arena_sample_state(plan_of(4), ref, dimmed, dict(data, dialog=['確定']), (232750, 232750))
        self.assertEqual(str(raised.exception), 'dialog_or_menu')
        with self.assertRaises(turn.Stop) as raised:
            turn.arena_sample_state(plan_of(4), ref, dimmed, dict(data, warnings=['x']), (232750, 232750))
        self.assertEqual(str(raised.exception), 'warning_or_unreadable_scan')
        with self.assertRaises(turn.Stop) as raised:
            turn.arena_sample_state(plan_of(4), ref, dimmed, dict(data, hp=(60000, 232750)), (232750, 232750))
        self.assertEqual(str(raised.exception), 'low_team_hp')
        # an unreadable HP number plus a dialog is a stop, not an unsettled screen
        with self.assertRaises(turn.Stop):
            turn.arena_sample_state(plan_of(4), ref, dimmed, dict(data, hp=None, dialog=['確定']), (232750, 232750))

    def test_the_first_frame_of_the_next_defender_is_not_judged_cell_by_cell(self):
        """arena-1209 t3 and v2 kill defender 2; the frame after the move shows defender 3 (a puzzle wave: outlines, enhanced runes)."""
        for ref, gate_id, wave in (('t3.ref.raw', '1796815005983921800', 2), ('v2.ref.raw', '1796816017724000600', 2)):
            post = turn.PostSamples()
            post.add(raw(gate(gate_id)[1]))
            record = dict()
            with tempfile.TemporaryDirectory() as tmp:
                state = post.inspect(reader(), plan_of(wave), frame(ARENA1/ref), record, Path(tmp)/'post.png', [], (232750, 232750))
            self.assertEqual(state, 'battle', ref)
            self.assertTrue(post.final[0]['new_wave'], ref)
            self.assertIsNone(record['post_layout'])

    def test_a_real_special_cell_still_stops_on_the_settled_planning_frame(self):
        """The same two frames as a planning frame: the cell gate stops on the board of defender 3 (labels: the node reader's ORDINARY_CELLS)."""
        cases = ((gate('1796815005983921800')[1], 'Dark,Heart,Heart,Water,Light,Dark,Heart,Wood,Light,Wood,Water,Wood,Fire,Water,Fire,Water,Dark,Fire,Wood,Water,Light,Water,Light,Heart,Light,Wood,Fire,Fire,Dark,Fire', 'unknown_or_special_cell:3,0: a line along an edge of the rune (50 pixels)'),   # issue #95: the border of the shape under 3,0 (before: 2,1)
                 (gate('1796816017724000600')[1], 'Fire,Heart,Wood,Wood,Light,Dark,Wood,Dark,Fire,Dark,Dark,Light,Light,Wood,Light,Light,Wood,Dark,Wood,Fire,Wood,Fire,Water,Heart,Wood,Water,Dark,Wood,Heart,Wood', 'unknown_or_special_cell:1,0'))
        for path, labels, stop in cases:
            with self.assertRaises(turn.Stop) as raised:
                turn.ordinary(drag.board(frame(path)), labels.split(','), turn.atlas())
            self.assertEqual(str(raised.exception), stop)


# ---- review 68, round 2 --------------------------------------------------------------------------------------------------------------
class Round2(ArenaCase):
    def capture_stub(self, frames, calls):
        shown = list(frames)

        def capture(adb, deadline=None):
            calls.append(1)
            return cv2.cvtColor(shown.pop(0), cv2.COLOR_BGR2RGB).tobytes()
        return capture

    def wait(self, first, frames):
        calls = []
        data = turn.scan(first, reader())
        with tempfile.TemporaryDirectory() as tmp, patch.object(drag, 'capture_raw', self.capture_stub(frames, calls)),                 patch.object(drag, 'capture_ready'), patch.object(turn.time, 'sleep'):
            got, data, _ = turn.wait_for_defender(None, first, data, reader(), Path(tmp)/'w.png', 0.0)
        return got, data, len(calls)

    def test_m1_the_wait_stops_on_the_end_screens(self):
        dim = frame(gate('1796815226600899900')[1])          # t5: the attack animation
        for end in (gate('1796815780640852100')[1], gate('1796815327703582700')[1]):    # the loading screen, VICTORY
            got, data, calls = self.wait(dim, [frame(end), dim, dim])
            self.assertEqual(calls, 1, end.name)
            self.assertTrue(data['settling'] or data['victory'])
            self.assertEqual(turn.hud_state(data, plan_of(5)), 'ended')
        self.assertTrue(turn.arena_end_screen(dict(settling=False, victory=False, result=True)))
        self.assertFalse(turn.arena_end_screen(turn.scan(dim, reader())))

    def test_l3_a_frame_that_stays_unsettled_after_the_wait_is_a_stop(self):
        dim = frame(gate('1796815226600899900')[1])          # readable HP, dimmed board: never settles in this stub
        with self.assertRaises(turn.Stop) as raised:
            self.wait(dim, [dim] * turn.SETTLE_TRIES)
        self.assertEqual(str(raised.exception), 'arena_unsettled')

    def sequence(self, paths, ref='t6.ref.raw', wave=5):
        post = turn.PostSamples()
        for path in paths:
            post.add(raw(path))
        with tempfile.TemporaryDirectory() as tmp:
            return post.inspect(reader(), plan_of(wave), frame(ARENA1/ref), dict(), Path(tmp)/'p.png', [], (232750, 232750))

    def test_m2_a_later_unsettled_frame_keeps_the_end_of_the_battle(self):
        loading, dim = gate('1796815780640852100')[1], gate('1796815226600899900')[1]
        self.assertEqual(self.sequence([loading, dim]), 'ended')
        self.assertEqual(self.sequence([dim, loading]), 'ended')

    def test_m2_an_unknown_bright_screen_after_the_loading_screen_stops(self):
        """A bright screen with no HP and no combo counter (another app, a menu) is no animation: the stop stays (unknown_team_hp)."""
        bright = np.full((1170, 540, 3), 150, np.uint8)
        data = turn.scan(bright, reader())
        self.assertFalse(turn.arena_unsettled(bright))
        with self.assertRaises(turn.Stop) as raised:
            turn.arena_sample_state(plan_of(5), frame(ARENA1/'t6.ref.raw'), bright, data, (232750, 232750))
        self.assertIn(str(raised.exception), ('unknown_team_hp', 'warning_or_unreadable_scan'))   # a stop, never `unsettled`

    def test_l2_the_crop_reading_needs_the_bar_to_agree(self):
        p4 = frame(ARENA2/'p4.ref.raw')                    # full row `224200/2327501`, crop `224200/232750`
        self.assertEqual(turn.scan(p4, reader())['hp'], (224200, 232750))
        self.assertTrue(turn.bar_matches(p4[596:620], (224200, 232750)))
        self.assertFalse(turn.bar_matches(p4[596:620], (15000, 23275)))      # a crop that lost its last digit would read 6.4% as 64%: the bar (96%) says no
        with patch.object(turn, 'bar_matches', return_value=False):
            self.assertIsNone(turn.scan(p4, reader())['hp'])                  # without the bar as witness the disagreement stays unknown

    def test_l5_the_wave_line_of_a_battle_end_does_not_say_stage_finished_early(self):
        a = plan_of(2)
        self.assertEqual(turn.wave_lines(a, 2, {2: 1}, 0, 'battle_ended'), ['WAVE 2/5 battle ended moves=1'])
        self.assertEqual(turn.wave_lines(plan_of(5), 5, {5: 1}, 0, 'battle_ended'), ['WAVE 5/5 cleared moves=1 (stage finished)'])
        self.assertEqual(turn.wave_lines(plan_of(5), 5, {5: 1}, 0, 'stage_finished'), ['WAVE 5/5 cleared moves=1 (stage finished)'])


if __name__ == '__main__':
    unittest.main()
