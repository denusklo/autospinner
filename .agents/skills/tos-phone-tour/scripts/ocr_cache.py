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

import ocr_scrub
import strict_cache

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / 'fixtures' / 'ocr-cache.json'
WRITE = os.environ.get('OCR_CACHE_WRITE') == '1'
# Test files whose OCR calls fill the cache (run with OCR_CACHE_WRITE=1 by --regenerate).
SOURCES = [
    HERE / 'test_ocr.py', HERE / 'test_screen.py', HERE / 'test_wifi_observer.py', HERE / 'test_wave_id.py',
    HERE / 'test_turn.py', HERE / 'test_wo68.py', HERE / 'test_wo89_heart_run.py', HERE / 'test_status.py', HERE / 'test_wo90_defenders.py', HERE / 'test_wo114_dialog.py', HERE / 'test_wo90_wave.py', HERE / 'test_helper.py', HERE / 'test_wo86_helper.py', HERE / 'test_stage_info.py', HERE / 'test_stage_info_recorded.py', HERE / 'test_wo97_stage_info.py', HERE.parents[1] / 'tos-team-glossary/scripts/test_card_numbers.py',
    HERE.parents[1] / 'tos-team-glossary/scripts/test_glossary.py', HERE.parents[1] / 'tos-backpack/scripts/test_growth.py',
    HERE.parents[1] / 'tos-backpack/scripts/test_growth_tap.py', HERE.parents[1] / 'tos-backpack/scripts/test_growth_window.py',
    HERE.parents[1] / 'tos-backpack/scripts/test_growth_points.py',
    HERE.parents[1] / 'tos-backpack/scripts/test_growth_82.py',
    HERE.parents[3] / 'phone/tools/test_feedback.py', HERE.parents[3] / 'phone/tools/test_shadow_portraits.py',
    HERE.parents[3] / 'phone/tools/test_known_states.py', HERE.parents[3] / 'phone/tools/test_labelled.py',
]

_cache = None
_dirty = False
META_KEY = '__meta__'   # not an image hash: the model files and library versions that the recorded outputs came from


def current_meta():
    """SHA-256 of every ONNX model file of RapidOCR and the versions of rapidocr-onnxruntime and onnxruntime (work order 60, review M2:
    the cache key is the image only, so a new model or library would leave every test green on old recorded output)."""
    import importlib.metadata as metadata
    import rapidocr_onnxruntime
    models = Path(rapidocr_onnxruntime.__file__).resolve().parent / 'models'
    files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(models.glob('*.onnx'))}
    return {'rapidocr-onnxruntime': metadata.version('rapidocr-onnxruntime'), 'onnxruntime': metadata.version('onnxruntime'), 'models': files}


def stale_reason():
    """None when the fixture was recorded with the installed model and libraries, else the reason (with the regenerate hint)."""
    recorded = _load().get(META_KEY)
    if recorded is None:
        return 'fixtures/ocr-cache.json has no ' + META_KEY + ' entry'
    now = current_meta()
    if recorded != now:
        return f'fixtures/ocr-cache.json was recorded with {recorded}, installed: {now}'
    return None


def _load():
    global _cache
    if _cache is None:
        _cache = json.loads(FIXTURE.read_text(encoding='utf-8')) if FIXTURE.exists() else {}
    return _cache


def _save():
    if WRITE and _dirty:
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        _cache[META_KEY] = current_meta()
        ocr_scrub.scrub_cache(_cache)   # work order 100 (issue #62): no player ID, name, balance or stamina of a recorded screen is written
        FIXTURE.write_text(ocr_scrub.dump(_cache), encoding='utf-8')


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
        if not WRITE and strict_cache.enabled():   # work order 60: a miss runs the model (seconds per call); the file fails instead
            strict_cache.miss(f'ocr cache miss (image {getattr(image, "shape", None)})')
        result, timings = self._real()(image, *args, **options)
        stored = _plain(result)
        if WRITE:   # work order 100 round 2: a regeneration run must see the text that a replay run sees, or the placeholder-based assertions fail
            ocr_scrub.scrub_result(stored)
            result = stored
        cache[key] = stored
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
