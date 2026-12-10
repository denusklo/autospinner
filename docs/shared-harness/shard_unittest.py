"""Run one shard of the unittest cases of a test file (work order 60).

Usage: python -B docs/shared-harness/shard_unittest.py TEST_FILE INDEX COUNT
Loads the module of TEST_FILE (its folder goes first on sys.path, as when the file runs as a script), flattens its test cases in
the order of the loader and runs every COUNT-th one, starting at INDEX. The shards of a file together run each test once.
run-tests.js uses it for the files listed under "shards" in test-tiers.json, so that one long file does not set the wall time.
Exit code 0 only when all tests of the shard passed (skips are fine).
"""
import importlib
import sys
import unittest
from pathlib import Path


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def main(argv):
    file, index, count = Path(argv[1]).resolve(), int(argv[2]), int(argv[3])
    if not 0 <= index < count:
        raise SystemExit('INDEX must be 0 <= INDEX < COUNT')
    sys.path.insert(0, str(file.parent))
    module = importlib.import_module(file.stem)
    tests = list(flatten(unittest.defaultTestLoader.loadTestsFromModule(module)))
    mine = [test for position, test in enumerate(tests) if position % count == index]
    print(f'shard {index + 1}/{count} of {file.name}: {len(mine)} of {len(tests)} tests')
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(mine))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
