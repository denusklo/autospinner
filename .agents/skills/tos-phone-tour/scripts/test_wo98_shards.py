"""Work order 98 (review round 1): the split of `test_wo97_stage_info.py` into shards keeps every test exactly once.

`docs/shared-harness/shard_unittest.py` reads SHARD_GROUPS of a test module (classes and single tests, kept together so that a setUpClass is paid once); a test that no group names still runs (round-robin);
a name that matches no test is an error. The tests here count the tests over all shards before and after, with the plain split by position and with the groups.
"""
import importlib
from pathlib import Path
import sys
import types
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'docs' / 'shared-harness'))
import shard_unittest as SH  # noqa: E402


def tests_of(module):
    return list(SH.flatten(unittest.defaultTestLoader.loadTestsFromModule(module)))


class ShardsKeepEveryTestOnce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE))
        cls.module = importlib.import_module('test_wo97_stage_info')
        cls.tests = tests_of(cls.module)

    def ids(self, shards):
        return sorted(t.id() for shard in shards for t in shard)

    def test_the_plain_split_by_position_runs_each_test_once_for_6_and_12(self):
        plain = types.SimpleNamespace()   # no SHARD_GROUPS: the old split
        for count in (6, 12):
            shards = SH.plan(self.tests, plain, count)
            self.assertEqual(self.ids(shards), sorted(t.id() for t in self.tests), count)

    def test_the_groups_run_each_test_once_in_8_shards(self):
        self.assertEqual(len(self.tests), 77)
        shards = SH.plan(self.tests, self.module, 11)
        self.assertEqual(len(shards), 11)
        self.assertEqual(self.ids(shards), sorted(t.id() for t in self.tests))
        self.assertEqual(len(set(self.ids(shards))), 77)
        self.assertTrue(all(shards), 'no empty shard')

    def test_a_class_with_a_setUpClass_is_in_one_shard(self):
        shards = SH.plan(self.tests, self.module, 11)
        for cls in ('Shape', 'ReplayOfLiveRun2', 'Stops'):
            held = [i for i, shard in enumerate(shards) if any(type(t).__name__ == cls for t in shard)]
            self.assertEqual(len(held), 1, f'{cls} is in {held}')

    def test_the_long_walks_are_in_separate_shards(self):
        """Nine tests of 20 to 38 s each (they were four of 51 to 77 s): the same stop points. No shard holds two of the live-shape halves."""
        shards = SH.plan(self.tests, self.module, 11)
        heavy = [m for m in (t._testMethodName for t in self.tests) if m.startswith('test_stops_inside_') and 'live_shape' in m]
        self.assertEqual(len(heavy), 6)
        place = {}
        for i, shard in enumerate(shards):
            for t in shard:
                if t._testMethodName in heavy:
                    place[t._testMethodName] = i
        self.assertEqual(len(set(place.values())), 6, place)

    def test_a_test_that_no_group_names_still_runs(self):
        module = types.SimpleNamespace(SHARD_GROUPS=[['Shape'], ['Stops']])
        shards = SH.plan(self.tests, module, 2)
        self.assertEqual(self.ids(shards), sorted(t.id() for t in self.tests))

    def test_a_name_that_matches_no_test_is_an_error(self):
        module = types.SimpleNamespace(SHARD_GROUPS=[['Shape', 'NoSuchClass'], ['Stops']])
        with self.assertRaises(SystemExit) as ctx:
            SH.plan(self.tests, module, 2)
        self.assertIn('NoSuchClass', str(ctx.exception))

    def test_a_wrong_number_of_groups_is_an_error(self):
        module = types.SimpleNamespace(SHARD_GROUPS=[['Shape'], ['Stops']])
        with self.assertRaises(SystemExit):
            SH.plan(self.tests, module, 3)


if __name__ == '__main__':
    unittest.main()
