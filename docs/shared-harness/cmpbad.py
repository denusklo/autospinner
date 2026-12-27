"""Status: COMPLETE
Purpose: which tests failed on the second machine, and which of them never failed there before (issue #147)? Some tests fail there for every commit (local data, solver caches: issue #85), so
the list of the failures alone does not tell what a commit broke.
Usage: python docs/shared-harness/cmpbad.py REPORT.json | COMMIT      COMMIT: the first characters of its hash; the newest report of a full tier of it is taken
It reads the reports of remote-run.js (`*-full-darwin-*.json` in WATCHDOG_DIR/results, default C:/tmp/watchdog/results) and compares with those of OTHER commits.
`(file never ran in another report)`: nothing can be said about it. A test that is new in the commit is also "never failed there": read its line.
Exit codes: 0 no failure that is new, 1 at least one, 2 no such report.
Tests: test_cmpbad.py."""
import glob
import json
import os
import sys

RESULTS = os.path.join(os.environ.get('WATCHDOG_DIR') or 'C:/tmp/watchdog', 'results')
KIND = '-full-darwin-'


def failures(path):
    """({(file, test): first words of the reason}, {the files that ran}, number of tests) of a report. A test without a result (`not-run`) is no pass: it counts as failed."""
    with open(path, encoding='utf-8') as f:
        report = json.load(f)
    bad, files, count = {}, set(), 0
    for item in report['files']:
        name = item.get('base') or item['file']
        tests = item.get('tests') or []
        files.add(name)
        count += len(tests)
        failed = [row for row in tests if row[1] not in ('ok', 'skip', 'platform-skip')]
        for row in failed:
            bad[name, row[0]] = str(row[2] if len(row) > 2 else '')[:220]
        if item['status'] in ('FAIL', 'TIME') and not failed:
            bad[name, f'(the whole file: {item["status"]})'] = ''
    return bad, files, count


def main(argv):
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    reports = glob.glob(os.path.join(RESULTS, f'*{KIND}*.json'))
    path = argv[0] if os.path.isfile(argv[0]) else max((r for r in reports if os.path.basename(r).startswith(argv[0])), key=os.path.getmtime, default='')
    if not path:
        print(f'cmpbad: no report of a full tier of {argv[0]} in {RESULTS}', file=sys.stderr)
        return 2
    bad, files, count = failures(path)
    commit = os.path.basename(path).split('-')[0]
    ever, seen, compared = set(), set(), 0
    for other in reports:
        if os.path.basename(other).split('-')[0] == commit:
            continue
        old, ran, _ = failures(other)
        ever |= set(old)
        seen |= ran
        compared += 1
    new = [key for key in sorted(bad) if key not in ever]
    print(f'{os.path.basename(path)}: {len(files)} files, {count} tests, {len(bad)} failed; compared with {compared} reports of other commits')
    print(f'NEVER FAILED THERE BEFORE: {len(new)}')
    for name, test in new:
        print(f'  {name} :: {test}{"" if name in seen else " (file never ran in another report)"} | {bad[name, test]}')
    return 1 if new else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
