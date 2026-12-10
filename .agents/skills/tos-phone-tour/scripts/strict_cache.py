"""Strict mode of the test caches (work order 60, review round 1, M1).

Under FREEZE_CACHE=strict (run-tests.js sets it) a cache miss must FAIL the test file; it must never be turned into a normal result.
Production code under test catches broad exceptions and reports them as an exit code or a reason, so an AssertionError raised in the
middle of it can make a test that expects a refusal pass for the wrong reason. Therefore:
  - a miss raises StrictCacheMiss, a BaseException that `except Exception` does not catch, and
  - it is also recorded in MISSES, and an atexit hook ends the process with exit code 70 and the hint if any miss was recorded,
    even when the code under test swallowed the exception.
"""
import atexit
import os
import sys

HINT = ('run `node docs/shared-harness/regen-test-caches.js` (solver caches) or `python ocr_cache.py --regenerate` (OCR cache); '
        'run-tests.js sets FREEZE_CACHE=strict so that a stale cache fails instead of starting the real program')
MISSES = []


class StrictCacheMiss(BaseException):
    """A test cache has no entry for this call. Not an Exception on purpose."""


def enabled():
    return os.environ.get('FREEZE_CACHE') == 'strict'


def miss(what):
    """Record a miss and raise StrictCacheMiss."""
    text = f'{what}; {HINT}'
    MISSES.append(text)
    raise StrictCacheMiss(text)


def _check_at_exit():
    if MISSES:
        sys.stderr.write(f'STRICT CACHE: {len(MISSES)} miss(es), the file fails even if the tests passed. First: {MISSES[0]}\n')
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(70)


atexit.register(_check_at_exit)
