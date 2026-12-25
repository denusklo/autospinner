"""Run one shard of the unittest cases of a test file (work order 60).

Usage: python -B docs/shared-harness/shard_unittest.py TEST_FILE INDEX COUNT
Loads the module of TEST_FILE (its folder goes first on sys.path, as when the file runs as a script), flattens its test cases in
the order of the loader and runs every COUNT-th one, starting at INDEX. The shards of a file together run each test once.
run-tests.js uses it for the files listed under "shards" in test-tiers.json, so that one long file does not set the wall time.
Exit code 0 only when all tests of the shard passed (skips are fine).

Work order 98 (review round 1): a test module may define SHARD_GROUPS, a list of COUNT lists. An entry is a test class name (`Shape`: all its tests, so that a class with an expensive setUpClass is paid
once) or `Class.test_method`. A test that no group lists goes round-robin (by its position) to a shard, so a test that is added later is never lost; a name in a group that matches no test is an error
(a typo would drop a test). Without SHARD_GROUPS the split is the one by position, as before.
Work order 135: under run-tests.js the shard writes the result of every test to a report (py_report.install; without RUN_TESTS_REPORT nothing changes).
"""
import importlib
import sys
import unittest
from pathlib import Path

import py_report   # this folder is sys.path[0]


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def plan(tests, module, count):
    """The tests of each shard: [list of COUNT lists]. Every test is in exactly one shard."""
    groups = getattr(module, 'SHARD_GROUPS', None)
    if not groups:
        return [[test for position, test in enumerate(tests) if position % count == index] for index in range(count)]
    if len(groups) != count:
        raise SystemExit(f'SHARD_GROUPS has {len(groups)} groups, the shard count is {count}')
    where = {}
    for index, group in enumerate(groups):
        for entry in group:
            where[entry] = index
    shards, used = [[] for _ in range(count)], set()
    for position, test in enumerate(tests):
        cls, method = type(test).__name__, test._testMethodName
        key = next((k for k in (f'{cls}.{method}', cls) if k in where), None)
        if key is None:
            shards[position % count].append(test)
        else:
            used.add(key)
            shards[where[key]].append(test)
    unknown = sorted(set(where) - used)
    if unknown:
        raise SystemExit(f'SHARD_GROUPS names no test: {unknown}')
    return shards


def main(argv):
    file, index, count = Path(argv[1]).resolve(), int(argv[2]), int(argv[3])
    if not 0 <= index < count:
        raise SystemExit('INDEX must be 0 <= INDEX < COUNT')
    py_report.install()
    sys.path.insert(0, str(file.parent))
    module = importlib.import_module(file.stem)
    tests = list(flatten(unittest.defaultTestLoader.loadTestsFromModule(module)))
    mine = plan(tests, module, count)[index]
    print(f'shard {index + 1}/{count} of {file.name}: {len(mine)} of {len(tests)} tests')
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(mine))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
