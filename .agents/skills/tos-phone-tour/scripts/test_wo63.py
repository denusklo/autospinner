"""Work order 63: enemy HP bars, the STATUS wave / enemy_hp / screen names, and the end evidence of drag.py, from saved frames.
No device, no input. Saved frames: TOS_SHOTS=<main folder>/phone/screenshots in a builder worktree."""
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import drag
import enemy
import screen
import status
import turn

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')
RELIC, ARENA = SHOTS/'relic-run', SHOTS/'arena-1209'
_reader = None


def reader():
    global _reader
    _reader = _reader or screen.engine()
    return _reader


def frame(path):
    if not path.is_file():
        raise unittest.SkipTest(f'saved frame not available: {path.name}')
    return drag.raw_frame(path.read_bytes()) if path.suffix == '.raw' else screen.read_frame(path)


def recorder_bytes(path):
    """A saved PNG as the raw RGB bytes of the recorder (what Attempt.last_raw holds)."""
    return cv2.cvtColor(enemy.small_frame(frame(path)), cv2.COLOR_BGR2RGB).tobytes()


def bar(base, x0, x1, pct=100):
    out = base.copy()
    for row, rgb in enemy.FRAME_ROWS:
        out[row, x0:x1] = rgb[::-1]
    out[445:454, x0 - 8:x0 - 5] = (160, 168, 150)   # the ornament caps (review 63 M1)
    out[445:454, x1 + 5:x1 + 8] = (160, 168, 150)
    for x, side in ((x0 - enemy.CAP_LEFT, -1), (x1, 1)):   # the real ornaments (review 117)
        colours, compared = enemy._ornament('lower', side)
        out[enemy.CAP_ROWS['lower']:enemy.CAP_ROWS['lower'] + enemy.CAP_HEIGHT, x:x + colours.shape[1]][compared] = colours[compared]
    cut = x0 + (x1 - x0) * pct // 100
    out[447:451, x0:cut] = (58, 230, 58)[::-1]
    out[447:451, cut:x1] = (8, 12, 14)
    return out


class Bars(unittest.TestCase):
    def test_painted_bars_are_read_with_their_fill(self):
        base = np.full((1170, 540, 3), 45, np.uint8)
        self.assertEqual(enemy.hp_bars(bar(base, 100, 440)), [(100, 440, 100)])
        self.assertEqual(enemy.hp_bars(bar(base, 100, 440, 40)), [(100, 440, 40)])
        self.assertEqual(enemy.hp_bars(bar(base, 100, 440, 0)), [(100, 440, 0)])
        two = bar(bar(base, 70, 250, 100), 285, 460, 55)
        self.assertEqual(enemy.text_of(enemy.hp_stack(two)), '100%,55%')
        self.assertIsNone(enemy.hp_text(base))
        self.assertEqual(enemy.hp_bars(cv2.resize(bar(base, 100, 440, 40), (1080, 2340), interpolation=cv2.INTER_NEAREST)), [(100, 440, 40)])   # a native frame. INTER_NEAREST: the default rounds in another way on a Mac (issue #176)

    def test_changed(self):
        base = np.full((1170, 540, 3), 45, np.uint8)
        one, other = bar(base, 100, 440), bar(base, 150, 400)
        self.assertEqual(enemy.changed(one, one), 'same')
        self.assertEqual(enemy.changed(one, other), 'new')                    # another bar layout, full
        self.assertIsNone(enemy.changed(one, bar(other, 150, 400, 60)))       # a damaged enemy is never called new
        self.assertEqual(enemy.changed(bar(bar(base, 70, 250), 285, 460), bar(base, 70, 250)), 'same')   # one enemy of two killed
        self.assertIsNone(enemy.changed(base, one))                           # no bar to compare
        picture = one.copy()
        picture[150:440, 60:480] = 255 - picture[150:440, 60:480]
        self.assertEqual(enemy.changed(one, picture), 'new')                  # same layout, another picture
        idle = one.copy()
        idle[300:330, 200:260] += 20
        self.assertEqual(enemy.changed(one, idle), 'same')                    # idle animation

    def test_saved_relic_frames(self):
        bars = enemy.hp_bars(frame(RELIC/'w1b.png'))
        self.assertEqual(len(bars), 2)
        self.assertTrue(abs(bars[0][0] - 71) <= 3 and abs(bars[0][1] - 247) <= 3 and abs(bars[1][0] - 285) <= 5 and abs(bars[1][1] - 456) <= 5, bars)
        self.assertEqual([p for _, _, p in bars], [100, 100])
        self.assertEqual(enemy.hp_text(frame(RELIC/'w1d.png')), '100%')
        self.assertEqual(enemy.changed(frame(RELIC/'w1c.png'), frame(RELIC/'w1d.png')), 'new')          # wave 1 -> wave 2
        self.assertEqual(enemy.changed(frame(RELIC/'w3a.png'), frame(RELIC/'w3b.png')), 'same')
        self.assertEqual(enemy.changed(frame(RELIC/'w1b.png'), frame(RELIC/'w1c.png')), 'same')         # idle animation of 2 enemies
        self.assertEqual(enemy.changed(frame(RELIC/'w3c.png'), frame(RELIC/'w5go.png')), 'new')

    def test_saved_partial_bars(self):
        for rel in ('enota10-20261203-115402/w1.png', 'ep9-battle-20261201-135337/turn1.png'):
            self.assertEqual(enemy.hp_text(frame(SHOTS/rel)), '50%', rel)
        posthit = frame(SHOTS/'demo703-20261206-125309/w8-posthit.png')
        self.assertEqual([p for _, _, p in enemy.hp_bars(posthit)], [0])
        self.assertEqual(enemy.hp_text(posthit), '?')        # review 117: the damage banner hides the left 43 percent of this bar (was 0%)

    def test_saved_arena_defenders(self):
        self.assertEqual(enemy.changed(frame(ARENA/'c2a.ref.raw'), frame(ARENA/'c2b.ref.raw')), 'same')
        self.assertEqual(enemy.changed(frame(ARENA/'c2b.ref.raw'), frame(ARENA/'c2bafter.png')), 'new')
        self.assertEqual(enemy.changed(frame(ARENA/'c3a.ref.raw'), frame(ARENA/'c3c.ref.raw')), 'same')
        # the glowing defender of wave 4: a ring stands in front of the bar, so the wave signal claims nothing. A person sees the full bar, and so does the text (issue #80)
        self.assertEqual((enemy.hp_stack(frame(ARENA/'c4a.ref.raw')), enemy.hp_text(frame(ARENA/'c4a.ref.raw'))), ([], '100%'))


def pair(folder, stamp):
    """(gate frame, last frame after the release) of one saved drag."""
    return frame(folder/f'drag-gate-{stamp}.raw'), frame(folder/f'drag-gate-{stamp}.post.raw')


class ReviewRound1(unittest.TestCase):
    def test_a_bar_under_the_damage_banner_is_no_bar_and_never_new(self):
        # M1: the same crowned boss, the banner over the left half of the bar: it was read as a short bar and `new`
        before, after = pair(RELIC, '1796841995056270700')
        self.assertEqual(enemy.hp_bars(before), [(103, 437, 100)])
        self.assertEqual(enemy.hp_bars(after), [])
        self.assertIsNone(enemy.changed(before, after))
        self.assertIsNone(enemy.hp_text(after))
        # one dying defender under the banner was read as two bars at 0%
        before, after = pair(ARENA, '1796815226600899900')
        self.assertIsNone(enemy.hp_text(after))
        self.assertIsNone(enemy.changed(before, after))

    def test_end_reason_gives_no_evidence_for_the_same_boss_under_the_banner(self):
        before, after = RELIC/'drag-gate-1796841995056270700.raw', RELIC/'drag-gate-1796841995056270700.post.raw'
        self.assertIsNone(drag.end_reason(before.read_bytes(), after.read_bytes(), reader()))

    def test_the_picture_rule_is_not_on_the_noise(self):
        # M2: the same real defender change measured 20.1, 19.9, 20.5 as a mean (two gave new, one same); as a share of changed
        # cells all of them are far from the limits, and the same enemy stays far on the other side
        for stamp in ('1796815005983921800', '1796815604609822800', '1796816017724000600', '1796815535875345800',
                      '1796815715564744400'):
            before, after = pair(ARENA, stamp)
            self.assertEqual(enemy.changed(before, after), 'new', stamp)
            self.assertGreater(enemy.picture_change(before, after), enemy.NEW_SHARE + 0.03, stamp)
        for folder, stamp in ((ARENA, '1796829925159563600'), (ARENA, '1796830247105843500'), (RELIC, '1796839063322628300'),
                              (RELIC, '1796840330204992500')):
            before, after = pair(folder, stamp)
            self.assertEqual(enemy.changed(before, after), 'same', stamp)
        # the sixth saved change (...6656826617800): the new bar shows no cap yet (fade-in), so it is unknown, not wrong
        self.assertIsNone(enemy.changed(*pair(ARENA, '1796816656826617800')))
        # between the limits the answer is unknown, never `same`
        base = np.full((1170, 540, 3), 45, np.uint8)
        one = bar(base, 100, 440)
        part = one.copy()
        part[150:440, 60:160] = 255 - part[150:440, 60:160]
        self.assertTrue(enemy.SAME_SHARE < enemy.picture_change(one, part) < enemy.NEW_SHARE)
        self.assertIsNone(enemy.changed(one, part))

    def test_arena_next_wave_on_the_saved_defender_pairs(self):
        a = type('A', (), {})()
        a.stage, a.wave = dict(kind='arena', waves=[1, 2, 3, 4, 5]), 1
        data = dict(hp=(232750, 232750), dialog=[], warnings=[], transition=False, result=False)
        advanced = 0
        for stamp in ('1796815005983921800', '1796815604609822800', '1796816017724000600', '1796815535875345800',
                      '1796815715564744400'):
            before, after = pair(ARENA, stamp)
            advanced += turn.arena_next_wave(a, before, after, data, (232750, 232750)) == 2
        self.assertGreaterEqual(advanced, 4)   # the header, party or bottom rule may refuse one pair; none may advance wrongly
        before, after = pair(ARENA, '1796814966167964300')   # the bar of the last frame is not readable
        self.assertIsNone(turn.arena_next_wave(a, before, after, data, (232750, 232750)))

    def test_status_py_prints_utf8_without_an_encoding_variable(self):
        # M3: result=戰鬥結算 / dialog=.. crashed the script on the default Windows code page
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
        env['PYTHONUTF8'] = '0'
        path = ARENA/'u4after.png'
        if not path.is_file():
            self.skipTest('saved frame not available')
        done = subprocess.run([sys.executable, '-B', str(turn.HERE/'status.py'), str(path)], capture_output=True, env=env, timeout=170)
        text = done.stdout.decode('utf-8')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('result=戰鬥結算', text)
        self.assertNotIn('error=', text)


class StatusFields(unittest.TestCase):
    DATA = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(120, 200), enemy_cd=[2], cd_complete=True,
                wave_counters=[])

    def test_wave_values(self):
        W = status.wave_text
        # work order 118 (issue #30): wave= is only a NUMBER; the change is said by wave_changed= alone (yes, no, unsure of wave_change.py)
        self.assertEqual(W('battle', (3, 6), 2, 6, 'yes', False), '3/6')            # the counter is on the frame
        self.assertEqual(W('battle', None, 2, 6, 'no', False), '2/6')               # declared, enemy unchanged
        self.assertIsNone(W('battle', None, 2, 6, 'yes', False))                    # declared, enemy changed: the number is stale
        self.assertIsNone(W('battle', None, 2, 6, 'unsure', False))                 # declared only: not shown (review 56)
        self.assertEqual(W('battle', None, 3, 6, 'yes', True), '3/6')               # the wave book identified it on this frame
        self.assertEqual(W('battle', None, 3, None, 'no', True), '3')
        for changed in ('yes', 'no', 'unsure'):
            self.assertIsNone(W('battle', None, None, None, changed, False))
        self.assertIsNone(W('result', None, 2, 6, 'no', True))
        self.assertEqual(status.parse_wave('2/6'), (2, 6))
        self.assertEqual(status.parse_wave('2'), (2, None))
        for bad in ('0', '7/6', 'x', '2/', '100'):
            with self.assertRaises(ValueError):
                status.parse_wave(bad)

    def test_line_fields(self):
        text = status.line(self.DATA, board='ordinary', changed='yes', wave=2, total=6, wave_info='wave_changed=no wave_seen=2', enemy_hp='100%,40%')
        self.assertTrue(text.startswith('STATUS wave_changed=no wave_seen=2 wave=2/6 hp=120/200 (60%) enemy_hp=100%,40% enemy_cd=2 board=ordinary screen=battle'), text)
        self.assertIn('enemy_hp=?', status.line(self.DATA, board='ordinary'))
        self.assertIn('enemy_hp=-', status.line(status.UNKNOWN, state='other'))
        done = status.line(dict(self.DATA, result=True, hp=None, buttons=['返回選單'], result_title=True))
        self.assertTrue(done.startswith('STATUS wave_changed=no hp='), done)
        self.assertTrue(done.endswith('screen=result changed=? combos_seen=? result=戰鬥結算'), done)
        dialog = status.line(dict(self.DATA, dialog=['確定', '取消'], buttons=['確定', '取消']))
        self.assertIn('screen=dialog', dialog)
        self.assertTrue(dialog.endswith('dialog=確定+取消'), dialog)
        self.assertNotIn('=?', dialog.split('dialog=')[1])
        self.assertNotRegex(status.line(dict(self.DATA, dialog=['a b=c']), state='dialog').split('dialog=')[1], r'[\s=]')

    def test_spin_sh_passes_the_declared_wave(self):
        text = (turn.HERE/'spin.sh').read_text(encoding='utf-8')
        self.assertIn('TOS_WAVE', text)
        self.assertIn('--wave "$TOS_WAVE"', text)
        self.assertIn('enemy_hp=?', text)

    def test_ocr_cd_with_a_hyphen(self):
        rows = [('205643/205643', .99, 780, 1217)]
        with patch('turn.screen.rows', side_effect=[rows, [], [], [], [('CD-2', .88, 215, 469), ('CD 1', .95, 700, 469)]]):
            data = turn.scan(np.zeros((1170, 540, 3), np.uint8), None)
        self.assertEqual((data['enemy_cd'], data['cd_complete']), ([2, 1], True))


@unittest.skipUnless(SHOTS.is_dir(), 'saved local frames not available')
class SavedStatus(unittest.TestCase):
    def line(self, frame_path, ref=None, **kw):
        before = frame(ref) if ref else None
        text = status.build(frame(frame_path), reader(), before=before, **kw)
        return dict(re.findall(r'(\w+)=(.*?)(?= \w+=|$)', text)), text

    def test_relic_wave_change_is_new_and_the_cd_is_read(self):
        f, text = self.line(RELIC/'w1d.png', ref=RELIC/'w1d.ref.raw')
        self.assertEqual((f['wave_changed'], f['enemy_hp'], f['enemy_cd'], f['screen']), ('yes', '100%', '2', 'battle'), text)
        self.assertNotIn('wave', f)

    def test_relic_same_wave_with_a_declared_number(self):
        f, text = self.line(RELIC/'w3b.png', ref=RELIC/'w3a.ref.raw', wave=3, total=6)
        self.assertEqual((f['wave'], f['enemy_hp']), ('3/6', '100%'), text)

    def test_result_screens_are_named(self):
        f, text = self.line(ARENA/'u4after.png')
        self.assertEqual((f['screen'], f['wave_changed'], f['enemy_hp'], f['result']), ('result', 'no', '-', '戰鬥結算'), text)


@unittest.skipUnless(SHOTS.is_dir(), 'saved local frames not available')
class EndEvidence(unittest.TestCase):
    """drag.py exit 3 on the killing turn (arena t6, u4): the screen goes on and the board never settles."""
    def reason(self, after, before=ARENA/'c4d.ref.raw'):
        after_raw = after.read_bytes() if after.suffix == '.raw' else recorder_bytes(after)
        return drag.end_reason(before.read_bytes(), after_raw, reader())

    def test_positive_evidence(self):
        self.assertIn('戰鬥結算', self.reason(ARENA/'u4after.png'))
        self.assertIn('VICTORY', self.reason(ARENA/'drag-gate-1796815327703582700.post.raw'))
        self.assertIn('new wave', self.reason(ARENA/'c2bafter.png', before=ARENA/'c2b.ref.raw'))

    def test_no_evidence(self):
        self.assertIsNone(self.reason(ARENA/'c4d.ref.raw'))                         # the same screen
        self.assertIsNone(self.reason(SHOTS/'relic-run/101-before.png'))            # a dialog
        self.assertIsNone(self.reason(ARENA/'t6after.png'))                         # a dimmed screen without a banner text

    def execute(self, after_path, before_path=ARENA/'c4d.ref.raw', error=None):
        """drag.execute_plan with a touch that ended in an expired window; AFTER_PATH is the last frame seen."""
        tmp = Path(tempfile.mkdtemp())
        ref, plan = tmp/'ref.raw', tmp/'plan.log'
        ref.write_bytes(before_path.read_bytes() if before_path.suffix == '.raw' else recorder_bytes(before_path))
        plan.write_text('[TOS] PATH=0,0 1,0\n', encoding='utf-8')
        after = after_path.read_bytes() if after_path.suffix == '.raw' else recorder_bytes(after_path)

        def send(adb, path, reference, gate, attempt, *args, **kw):
            attempt.down = True
            attempt.last_raw = after
            gate.write_bytes(ref.read_bytes())
            raise error or drag.ObservationExpired('No stable changed board within the observation window.')

        with patch('drag.send_once', side_effect=send), patch('drag.special_cells.PreTouch') as pre, \
                patch('drag.engine_for_end', create=True), patch('screen.engine', return_value=reader()), \
                patch('drag.emit', return_value=None) as emit:
            pre.return_value = Mock(notes=[], preflight=Mock(), veto=Mock())
            code = drag.execute_plan(['adb', '-s', 'x'], tmp, ref, plan, [(0, 0), (1, 0)], np.ones((450, 540, 3), np.uint8))
        return code, ' '.join(str(c.args[1]) for c in emit.call_args_list), (tmp/'actions.log').read_text(encoding='utf-8')

    def test_execute_plan_expired_window_with_a_result_screen_is_exit_0(self):
        code, message, log = self.execute(ARENA/'u4after.png')
        self.assertEqual(code, 0, message)
        self.assertIn('The move was played: result screen after the release', message)
        self.assertIn('screen_confirmed=True', message)
        self.assertIn('exit=0', log)

    def test_execute_plan_expired_window_without_evidence_stays_exit_3(self):
        code, message, log = self.execute(ARENA/'c4d.ref.raw')
        self.assertEqual(code, 3, message)
        self.assertIn('Never resend', message)
        self.assertIn('screen_confirmed=False', message)

    def test_a_fault_that_is_not_an_expired_window_never_looks_for_evidence(self):
        code, message, _ = self.execute(ARENA/'u4after.png', error=TimeoutError('Release missed the movement deadline.'))
        self.assertEqual(code, 3, message)


class Docs(unittest.TestCase):
    def test_help_says_what_the_wave_field_means(self):
        text = (turn.HERE/'help/spin.txt').read_text(encoding='utf-8') + (turn.HERE/'help/turn.txt').read_text(encoding='utf-8')
        for word in ('enemy_hp', 'TOS_WAVE', 'WAVE 1/5 cleared', 'fast-hold', 'USB 17/17 match, Wi-Fi 1/2'):
            self.assertTrue(word in text or word in (turn.HERE/'help/drag.txt').read_text(encoding='utf-8'), word)


if __name__ == '__main__':
    unittest.main()
