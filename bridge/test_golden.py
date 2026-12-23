"""Work order 122, test E1 of the design: the finished event list of the bridge is, packet by packet and pause by pause, what drag.py writes for the same path and profile. No device: the stream is a list.
golden/touch-events.json is the same comparison for the tests of the app; its format is in golden_events.py."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import golden_events as golden  # noqa: E402
import core  # noqa: E402
import drag  # noqa: E402
import replay_session  # noqa: E402
import seam  # noqa: E402
import touch_profile  # noqa: E402

replay_session.use_main_folder_data()
HAVE = all((replay_session.data_root() / name / 'actions.log').is_file() for name in ('arena-1209', 'relic-run', 'yz-1217', 'sat-1212/b3'))


class Golden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file = json.loads(golden.FILE.read_text(encoding='utf-8'))

    def test_the_head(self):
        profile = touch_profile.named('fast-hold')
        self.assertEqual((self.file['format'], len(self.file['plans'])), (1, golden.CHOICE))
        self.assertEqual(self.file['profile'], {k: getattr(profile, k) for k in ('name', 'steps', 'pause_ms', 'dwell', 'end_hold', 'end_rest_ms')})
        self.assertEqual(seam.PROFILE, 'fast-hold')

    def test_each_plan_of_the_file(self):
        """The file against drag.py of today, and against the bridge of today."""
        for plan in self.file['plans']:
            with self.subTest(plan['name']):
                path = [tuple(map(int, cell.split(','))) for cell in plan['path']]
                written = golden.written(path)
                self.assertEqual(plan['packets'].encode('ascii'), b''.join(packet for _, packet in written))
                self.assertEqual(golden.packets(plan['events']), written)   # each packet and its time
                touch = core.Bridge._touch(dict(path=path))
                self.assertEqual((touch['events'], touch['ms'], touch['profile']), (plan['events'], plan['ms'], 'fast-hold'))

    def test_what_the_player_of_the_app_may_expect(self):
        for plan in self.file['plans']:
            events = plan['events']
            kinds = [e[1] for e in events]
            self.assertEqual((kinds[0], kinds[-1], set(kinds[1:-1])), ('d', 'u', {'m'}))
            self.assertEqual((events[0][0], events[-1][0]), (0, plan['ms']))
            self.assertEqual({b[0] - a[0] for a, b in zip(events, events[1:-1])}, {8})
            self.assertTrue(all(90 <= x <= 990 and 1330 <= y <= 2050 for _, _, x, y in events[:-1]))

    def test_another_profile_is_another_list(self):
        self.assertNotEqual(golden.written([(0, 0), (1, 0)], touch_profile.WIFI_HOLD), golden.written([(0, 0), (1, 0)]))

    @unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
    def test_recorded_plans(self):
        """Every 10th recorded plan. All of them: `golden_events.py --check`."""
        plans = golden.recorded()
        self.assertGreater(len(plans), 500)
        for path in list(plans)[::10]:
            self.assertEqual(golden.packets(core.Bridge._touch(dict(path=path))['events']), golden.written(path), plans[path])
            drag.check_steps(path)


if __name__ == '__main__':
    unittest.main()
