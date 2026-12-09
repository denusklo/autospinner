"""Test support: replay RapidOCR results from a small committed fixture instead of running the model.

Tests that call `screen.engine()` or `ocr.read_boxes()` import this module and call `install()`.
The fixture maps a hash of (image pixels, call options) to the raw RapidOCR result, so everything
downstream of the model (row grouping, matching, corrections, gates) still runs for real.
A cache miss falls back to the real model (slow but correct) unless FREEZE_CACHE=strict (run-tests.js sets it), where a miss
fails the test; nothing is written unless OCR_CACHE_WRITE=1 is set. No network, no device.

Regenerate after changing an archived screenshot, a crop or the model:
    .venv/Scripts/python .agents/skills/tos-phone-tour/scripts/ocr_cache.py --regenerate
"""
import atexit
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / 'fixtures' / 'ocr-cache.json'
WRITE = os.environ.get('OCR_CACHE_WRITE') == '1'
# Test files whose OCR calls fill the cache (run with OCR_CACHE_WRITE=1 by --regenerate).
SOURCES = [
    HERE / 'test_ocr.py', HERE / 'test_screen.py', HERE / 'test_wifi_observer.py', HERE / 'test_wave_id.py',
    HERE / 'test_turn.py', HERE / 'test_status.py', HERE.parents[1] / 'tos-team-glossary/scripts/test_card_numbers.py',
    HERE.parents[1] / 'tos-team-glossary/scripts/test_glossary.py',
    HERE.parents[3] / 'phone/tools/test_feedback.py', HERE.parents[3] / 'phone/tools/test_shadow_portraits.py',
    HERE.parents[3] / 'phone/tools/test_known_states.py', HERE.parents[3] / 'phone/tools/test_labelled.py',
]

_cache = None
_dirty = False


def _load():
    global _cache
    if _cache is None:
        _cache = json.loads(FIXTURE.read_text(encoding='utf-8')) if FIXTURE.exists() else {}
    return _cache


def _save():
    if WRITE and _dirty:
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps(_cache, ensure_ascii=False, sort_keys=True, separators=(',', ':')), encoding='utf-8')


atexit.register(_save)


def _key(image, kwargs):
    digest = hashlib.sha1()
    digest.update(repr((getattr(image, 'shape', None), sorted(kwargs.items()))).encode())
    digest.update(image.tobytes())
    return digest.hexdigest()


def _plain(value):
    if hasattr(value, 'tolist'):
        return value.tolist()
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


class CachedEngine:
    """Same call shape as RapidOCR: engine(image, **options) -> (result, timings)."""

    def __init__(self, real_class, args, kwargs):
        self._real_class, self._args, self._kwargs, self._real_engine = real_class, args, kwargs, None

    def _real(self):
        if self._real_engine is None:
            self._real_engine = self._real_class(*self._args, **self._kwargs)
        return self._real_engine

    def __call__(self, image, *args, **options):
        global _dirty
        key = _key(image, options)
        cache = _load()
        if key in cache and not WRITE:
            return cache[key], [0.0, 0.0, 0.0]
        if not WRITE and os.environ.get('FREEZE_CACHE') == 'strict':   # work order 60: a miss runs the model (seconds per call); the suites fail instead
            raise AssertionError(f'ocr cache miss (image {getattr(image, "shape", None)}): regenerate with ocr_cache.py --regenerate')
        result, timings = self._real()(image, *args, **options)
        cache[key] = _plain(result)
        _dirty = True
        return result, timings

    def __getattr__(self, name):
        if name.startswith('_'):   # never delegate private/dunder lookups (copy, pickle) to the model
            raise AttributeError(name)
        return getattr(self._real(), name)


def install():
    """Replace RapidOCR in the `ocr` and `screen` modules by the caching engine (idempotent)."""
    import ocr
    import screen
    real = getattr(ocr, '_real_RapidOCR', None) or ocr.RapidOCR

    def factory(*args, **kwargs):
        return CachedEngine(real, args, kwargs)

    ocr._real_RapidOCR = real
    ocr.RapidOCR = factory
    screen.RapidOCR = factory


def regenerate():
    env = {**os.environ, 'OCR_CACHE_WRITE': '1'}
    if FIXTURE.exists():
        FIXTURE.unlink()
    for path in SOURCES:
        if path.exists():
            code = subprocess.run([sys.executable, '-B', str(path)], env=env).returncode
            print(path.name, 'exit', code)


if __name__ == '__main__':
    if '--regenerate' in sys.argv:
        regenerate()
    else:
        print(__doc__)
