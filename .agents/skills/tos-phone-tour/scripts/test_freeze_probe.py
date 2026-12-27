"""Archive tests. No ADB, touch stream, or process control."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import freeze_probe as probe


class ArchiveTests(unittest.TestCase):
    def cli(self, *args, archive=True):
        out = StringIO()
        with patch('subprocess.Popen', side_effect=AssertionError('unexpected external command')), redirect_stdout(out):
            code = probe.main((['--archive'] if archive else []) + list(args))
        result = json.loads(out.getvalue())
        self.assertIs(result['archive_only'], True)
        self.assertIs(result['down_attempted'], False)
        return code, result

    def test_no_implicit_archive_success(self):
        for args in [('weather', 'w7'), ('reveal',), ('orbs',), ('budget',)]:
            with self.subTest(args=args), patch.object(Path, 'read_bytes', side_effect=AssertionError('unexpected read')):
                code, result = self.cli(*args, archive=False)
                self.assertEqual(code, 1)
                self.assertFalse(result['complete'])
                self.assertNotIn('plan', result)

    def test_three_crack_cases(self):
        for case, expected in [('cursor', []), ('w4', []), ('w7', [dict(col=5, row=1, score=.13)])]:
            with self.subTest(case=case):
                code, result = self.cli('weather', case)
                self.assertEqual((code, result['candidates']), (0, expected))

    def test_weather_masks_from_saved_color_pixels(self):
        for case in ('cursor', 'w4', 'w7'):
            with self.subTest(case=case):
                color = probe.image(f'{case}-color.png', (1200, 720, 3))
                expected = probe.image(f'{case}.png', (1200, 720))
                np.testing.assert_array_equal(probe.crack_mask(color), expected)

    def test_weather_reacts_to_color_change_without_precomputed_mask(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(probe, 'FIXTURES', Path(tmp)):
            color = np.zeros((1200, 720, 3), np.uint8)
            # On W4 (3,1) is the cursor. The adjacent cell (4,1) is visible.
            dest = str(Path(tmp)/'w4-color.png')
            color[720:840, 360:600] = 255
            self.assertTrue(cv2.imwrite(dest, color))
            self.assertEqual(probe.weather('w4'), [dict(col=4, row=1, score=1.0)])
            color[720:840, 480:600] = (0, 0, 255)  # Still bright, but saturated.
            self.assertTrue(cv2.imwrite(dest, color))
            self.assertEqual(probe.weather('w4'), [])

    def test_crack_mask_threshold_edges(self):
        # At V=255, lowering one channel by 44 or 45 gives exactly that saturation.
        colors = np.uint8([[(215,215,215), (216,216,216), (211,255,255), (210,255,255)]])
        np.testing.assert_array_equal(probe.crack_mask(colors), [[0,255,255,0]])

    def test_revealed_board(self):
        code, result = self.cli('reveal')
        self.assertEqual((code, result['rows']), (0, ['hwllgf', 'ghwfgd', 'dgwwdd', 'llgwll', 'lwddhf']))

    def test_overlay_hue_disagrees(self):
        with patch.object(probe, 'overlay_hue', return_value=None):
            code, result = self.cli('reveal')
        self.assertEqual(code, 1)
        self.assertEqual(result['rows'][1:3], ['ghw?gd', 'dgw?dd'])

    def test_substituted_or_malformed_plan_refused(self):
        original = Path.read_text
        reveal = (probe.FIXTURES/'285-plan.txt').read_text(encoding='utf-8-sig')
        orbs = (probe.FIXTURES/'703-plan-3.txt').read_text(encoding='utf-8-sig')
        for case, text in [('703 on 285', orbs), ('one changed cell', reveal.replace('Heart', 'Fire', 1)),
                           ('duplicate row', reveal.replace('[TOS] r2', '[TOS] r1', 1)),
                           ('missing header', reveal.replace(' DETECTED', ' OTHER', 1)),
                           ('two boards', reveal + '\n' + reveal)]:
            with self.subTest(case=case), patch.object(Path, 'read_text', lambda p, *a, **k:
                    text if p.name == '285-plan.txt' else original(p, *a, **k)):
                code, result = self.cli('reveal')
                self.assertEqual(code, 1)
                self.assertFalse(result['complete'])
                self.assertNotIn('plan', result)

    def test_portable_model_without_local_dataset(self):
        # Copy only the runtime sources and versionable fixtures. No dataset or model-store directory.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts = root/'.agents/skills/tos-phone-tour/scripts'
            shutil.copytree(probe.FIXTURES, scripts/'fixtures/freeze-archive')
            for name in ('freeze_probe.py', 'drag.py', 'adb_seam.py', 'touch_profile.py', 'special_cells.py', 'helptext.py', 'taps.py', 'route_limit.py', 'plan_replay.py'):   # (plan_replay: drag.py imports it since order 173)
                shutil.copy(probe.HERE/name, scripts/name)
            tools = root/'phone/tools'
            tools.mkdir(parents=True)
            for name in ('train_cell_classifier.py', 'rune_data.py', 'layout.py'):
                shutil.copy(probe.HERE.parents[3]/'phone/tools'/name, tools/name)
            shutil.copytree(probe.HERE.parent/'layouts', root/'.agents/skills/tos-phone-tour/layouts')   # drag.py reads the board geometry from the layout
            def run():
                p = subprocess.run([sys.executable, '-B', str(scripts/'freeze_probe.py'), '--archive', 'reveal'],
                                   cwd=root, capture_output=True, text=True, timeout=120)
                return p.returncode, json.loads(p.stdout)
            code, data = run()
            self.assertEqual((code,data['rows']),(0,['hwllgf','ghwfgd','dgwwdd','llgwll','lwddhf']))
            (scripts/'fixtures/freeze-archive/285-neighbors-v1.npz').write_bytes(b'wrong model')
            code, data = run()
            self.assertEqual((code,data['complete']), (1,False))
            self.assertIn('checksum mismatch', data['error'])

    def test_archive_plan_refusals(self):
        rows = ['hwllgf','ghwfgd','dgwwdd','llgwll','lwddhf']
        with self.assertRaises(ValueError):
            probe.audit_plan('703-plan-4.txt', (3, 2), expected_rows=probe.saved_board('703-board.txt'), exact=3)
        with self.assertRaises(ValueError):
            probe.audit_plan('w7-plan.txt', (5, 0), expected_rows=probe.saved_board('w7-board.txt'), blocked={(4, 1)})
        with self.assertRaises(ValueError):
            probe.audit_plan('285-plan.txt', (0, 0), expected_rows=rows)
        text = (probe.FIXTURES/'285-plan.txt').read_text(encoding='utf-8')
        for bad in ('MISS\n'+text, 'ABORT\n'+text, text.replace('DRY_RUN=1', 'unfinished')):
            with patch.object(Path, 'read_text', return_value=bad), self.assertRaises(ValueError):
                probe.audit_plan('285-plan.txt', (3, 2), expected_rows=rows)

    def test_four_combo_path_in_three_combo_log(self):
        three = probe.FIXTURES/'703-plan-3.txt'
        four = probe.FIXTURES/'703-plan-4.txt'
        def path_line(text):
            return next(line for line in text.splitlines() if line.startswith('[TOS] PATH='))
        text = three.read_text(encoding='utf-8')
        other = four.read_text(encoding='utf-8')
        substituted = text.replace(path_line(text), path_line(other))  # Retain first=3 and both board tables.
        read_text = Path.read_text
        with patch.object(Path, 'read_text', lambda path, *a, **k:
                          substituted if path == three else read_text(path, *a, **k)):
            code, result = self.cli('orbs', '--answer', str(probe.FIXTURES/'703-count.txt'))
        self.assertEqual((code,result['complete'],result['count']), (1,False,3))
        self.assertNotIn('plan', result)
        self.assertIn('replay: 4', result['error'])

    def test_first_batch_counts_only_connected_matching_runs(self):
        # The base board has no runs. Empty paths here isolate the counting rules from swaps.
        base = ['wfgldh','fgldhw','gldhwf','ldhwfg','dhwfgl']
        for cells, expected in [((),0), (((0,0),(1,1),(2,2)),0),
                                (((0,0),(1,0),(2,0),(1,1),(1,2)),1),
                                (((0,0),(1,0),(2,0),(3,1),(4,1),(5,1)),2)]:
            with self.subTest(cells=cells):
                rows = [list(row) for row in base]
                for x,y in cells:
                    rows[y][x] = 'h'
                self.assertEqual(probe.first_batch(rows, []), expected)

    def test_orb_answer(self):
        code, data = self.cli('orbs')
        self.assertEqual((code,data['count']), (1,None))
        self.assertEqual(self.cli('orbs','--answer',str(probe.FIXTURES/'703-count.txt'))[1]['count'], 3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'answer.txt'
            for data, expected in [(None, None), (b'', None), (b'3+', None), (b'03', None),
                                   (b'3 4', None), (b'6', None), (b'\xff', None), (b' '*32+b'5', None),
                                   (b'4\r\n', 4), (b'5', 5)]:
                if data is not None:
                    path.write_bytes(data)
                code, result = self.cli('orbs', '--answer', str(path))
                self.assertEqual((code, result['count']), (int(expected is None), expected))
                self.assertEqual(result.get('plan', {}).get('first_combos'), expected)


class MoveTimeBudget(unittest.TestCase):
    """Work order 119, issue #44: the budget rule on the ten recorded probes (numbers read from the timer bar in the videos and from the logs)."""
    @classmethod
    def setUpClass(cls):
        cls.cases = probe.budget_cases()
        cls.raw = json.loads((probe.FIXTURES/'budget-cases.json').read_text(encoding='utf-8'))

    def test_the_rule_gives_the_numbers_of_the_three_logged_refusals(self):
        refused = {n: c for n, c in self.cases.items() if 'needed' in c}
        self.assertEqual(sorted(refused), ['204-refused', '285-refused', 'high2-refused'])
        for name, c in refused.items():
            logged = self.raw[name]['logged']
            self.assertEqual((c['needed'], c['left_default'], c['fits_default']), (logged['need'], logged['left'], False), name)

    def test_the_measured_move_time_passes_two_good_routes_and_still_refuses_the_long_one(self):
        self.assertEqual({n: c['fits_measured'] for n, c in self.cases.items() if 'needed' in c},
                         {'204-refused': True, 'high2-refused': True, '285-refused': False})

    def test_the_move_time_from_the_bar(self):
        for name, c in self.cases.items():
            low, high = (6.7, 7.1) if name.startswith('285') else (9.5, 10.1)
            self.assertTrue(low <= c['move_time'] <= high, (name, c['move_time']))
        for bad in ([(t / 10, 900) for t in range(8)], [(t / 10, 800 + t) for t in range(8)], [(0, 1000), (.1, 990)]):
            with self.assertRaisesRegex(ValueError, 'do not shrink'):
                probe.move_time(bad)

    def test_the_loss_at_the_resume_and_the_packet_cost_cover_every_sent_route(self):
        sent = {n: c for n, c in self.cases.items() if c['sent']}
        self.assertEqual(len(sent), 6)
        for name, c in sent.items():
            self.assertTrue(0 < c['resume_loss'] < probe.RESUME_LOSS_S, (name, c['resume_loss']))
            # from the confirmed CONT to the release: the check before the route (0.16 to 0.30 s in the logs) and the packets
            self.assertLessEqual(self.raw[name]['cont_to_up_s'], c['packets'] * probe.PACKET_S + (.45 if name == '204-demo-2' else .30), name)

    def test_the_boundary_and_values_that_are_not_a_time(self):
        self.assertEqual(probe.move_budget(10), 9.0)
        self.assertFalse(probe.route_fits(100, 3.0, 5.0)[0])   # needs exactly what is left
        self.assertTrue(probe.route_fits(99, 3.0, 5.0)[0])
        for bad in (1.0, 0, -5, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                probe.move_budget(bad)

    def test_the_live_tool_uses_the_same_packet_cost_and_every_freeze_ended_long_before_its_limit(self):
        import freeze_live
        self.assertEqual(freeze_live.PACKET_COST, probe.PACKET_S)
        for name, c in self.cases.items():
            limit = freeze_live.FREEZE_LIMIT + (freeze_live.ORB_WAIT if name.startswith('703') else 0)
            self.assertLess(c['frozen'], limit / 2, name)

    def test_the_command_prints_the_cases(self):
        code, result = ArchiveTests.cli(self, 'budget')
        self.assertEqual((code, result['cases']), (0, self.cases))


if __name__ == '__main__':
    unittest.main()
