"""Work order 120: recorded sends through the HTTP interface, as the app would send them. Needs the run folders of the main folder (skipped without them). No device, no adb.
The whole table is `python bridge/replay_client.py` (about 370 sends)."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay_client  # noqa: E402
import replay_session  # noqa: E402

replay_session.use_main_folder_data()
SHOTS = replay_session.data_root()
HAVE = (SHOTS / 'sat-1212' / 'b3').is_dir() and (SHOTS / 'yz-1217').is_dir()


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import known_states
        review = Path(os.environ.get('TOS_REVIEW') or SHOTS.parent / 'datasets' / 'review')
        cls.before, known_states.REVIEW = known_states.REVIEW, review
        cls.tmp = tempfile.TemporaryDirectory()
        cls.service = replay_client.Service(Path(cls.tmp.name), search=('--search-ms=0', f'--search-states={replay_session.WORK_STATES}'))
        cls.cases = {c[0]: c for c in replay_client.cases()}

    @classmethod
    def tearDownClass(cls):
        import known_states
        cls.service.__exit__()
        cls.tmp.cleanup()
        known_states.REVIEW = cls.before

    def setUp(self):
        self.app = self.service.app()
        self.addCleanup(self.app.http.close)

    def one(self, name):
        return replay_client.one(self.app, *self.cases[name], bridge=self.service.bridge)

    def test_the_path_and_the_gate_of_recorded_sends(self):
        for name in ('arena-1209/t2', 'relic-run/w3c', 'yz-1217/w1f'):   # the last one: glass shields and other marks, the saved answers of the user are needed
            with self.subTest(name):
                row = self.one(name)
                self.assertEqual((row['plan'], row['confirm'], row['cells'], row['from_zero']), ('equal', 'pass', 0, True), row)

    def test_the_live_frame_of_another_send(self):
        _, folder, turn = self.cases['arena-1209/t2']
        _, _, other = self.cases['arena-1209/t3']
        self.app.start(flags={'--first-combos': '5+'})
        plan = self.app.plan((folder / turn.ref).read_bytes())['plan']
        self.assertEqual(self.app.confirm(plan, lambda: (folder / other.gate['id']).read_bytes())['refused']['code'], 'board_changed')

    def test_the_result_after_a_kill(self):
        """sat-1212 b3 w1m1 killed wave 1: the picture after it shows the next enemy. The OCR of the service is the real one."""
        _, folder, turn = self.cases['sat-1212/b3/w1m1']
        self.app.start()
        plan = self.app.plan((folder / turn.ref).read_bytes())['plan']
        self.assertTrue(self.app.confirm(plan, lambda: (folder / turn.gate['id']).read_bytes())['go'])
        after = (folder / 'w1m1.png').read_bytes()
        self.assertFalse(self.app.result(plan, after)['settled'])
        time.sleep(1.05)
        answer = self.app.result(plan, after)
        self.assertEqual((answer['wave'], answer['settled'], answer['screen'], answer['battle_over']), ('changed', True, 'battle', False), answer)
        self.assertIsNotNone(answer['team_hp'])
        self.assertEqual(self.app.plan(after)['refused']['code'], 'wave_step')


if __name__ == '__main__':
    unittest.main()
